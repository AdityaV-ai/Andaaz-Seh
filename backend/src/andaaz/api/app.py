"""The HTTP API (FastAPI). Runs on uvicorn locally and inside Lambda via Mangum on AWS."""

from __future__ import annotations

import logging
import re
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import Field

from andaaz.adapters.local_storage import LocalBlobStorage
from andaaz.api.models import (
    ConfigView,
    CreateAudioRecipe,
    CreatedView,
    CreateTextRecipe,
    RecipeSummary,
    RecipeView,
    UpdateRecipe,
    UploadView,
)
from andaaz.audio_formats import MAX_UPLOAD_BYTES, base_type
from andaaz.container import Container
from andaaz.ports import RecordNotFound
from andaaz.service import InvalidRequest, recipe_id_from_audio_key

log = logging.getLogger("andaaz.api")

_ID = re.compile(r"^[0-9a-z]{26}$")
MAX_BOOK_IDS = 100


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "message": message})


def _check_id(recipe_id: str) -> None:
    if not _ID.match(recipe_id):
        raise RecordNotFound(recipe_id)


def create_app(container: Container) -> FastAPI:
    service = container.service
    settings = container.settings
    app = FastAPI(title="Andaaz Se API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

    # Unexpected errors become a readable JSON 500 *inside* the CORS middleware, so a browser on another
    # origin can still read the message (an Exception handler would run outside CORS and lose the headers).
    @app.middleware("http")
    async def _unexpected_errors(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"path": request.url.path})
            return _error(500, "SERVER_ERROR", "Something went wrong on our side. Please try again.")

    # Added last, so it is the outermost middleware and wraps every response, errors included.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "PATCH", "PUT", "OPTIONS"],
        allow_headers=["Content-Type"],
        max_age=600,
    )

    @app.exception_handler(RecordNotFound)
    async def _not_found(_: Request, __: RecordNotFound) -> JSONResponse:
        return _error(404, "NOT_FOUND", "We couldn't find that recipe. Drafts are kept for 7 days.")

    @app.exception_handler(InvalidRequest)
    async def _invalid(_: Request, exc: InvalidRequest) -> JSONResponse:
        return _error(422 if exc.code not in ("NOT_READY", "NOT_FAILED") else 409, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", [])[1:])
        return _error(422, "INVALID_REQUEST", f"Invalid request{f' ({where})' if where else ''}: {first.get('msg', '')}".strip())

    def view(record) -> RecipeView:
        return RecipeView.of(record, service.can_retry(record))

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/config", response_model=ConfigView)
    def config() -> ConfigView:
        return ConfigView.of(service.capabilities())

    @app.post("/api/recipes", response_model=CreatedView, status_code=201)
    def create(body: Annotated[CreateAudioRecipe | CreateTextRecipe, Field(discriminator="source")]) -> CreatedView:
        if isinstance(body, CreateAudioRecipe):
            record, target = service.create_audio(body.content_type, body.size_bytes)
            return CreatedView(recipe=view(record), upload=UploadView(**target.__dict__))
        record = service.create_text(body.text, body.cook_name)
        return CreatedView(recipe=view(service.get(record.recipe_id)))

    @app.get("/api/recipes", response_model=list[RecipeSummary])
    def book(ids: Annotated[str, Query(max_length=MAX_BOOK_IDS * 27)] = "") -> list[RecipeSummary]:
        wanted = [i for i in dict.fromkeys(ids.split(",")) if _ID.match(i)][:MAX_BOOK_IDS]
        out = []
        for r in service.get_many(wanted):
            v = view(r)
            out.append(RecipeSummary(
                recipe_id=r.recipe_id, status=r.status, title=v.title, created_at=r.created_at,
                ingredient_count=len(r.recipe.ingredients) if r.recipe else 0,
                step_count=len(r.recipe.steps) if r.recipe else 0,
                pending_confirmations=v.pending_confirmations,
            ))
        out.sort(key=lambda s: s.created_at, reverse=True)
        return out

    @app.get("/api/recipes/{recipe_id}", response_model=RecipeView)
    def get(recipe_id: str) -> RecipeView:
        _check_id(recipe_id)
        return view(service.get(recipe_id))

    @app.patch("/api/recipes/{recipe_id}", response_model=RecipeView)
    def update(recipe_id: str, body: UpdateRecipe) -> RecipeView:
        _check_id(recipe_id)
        record = service.update(
            recipe_id, confirmations=body.confirmations, title=body.title,
            cook_name=body.cook_name, clear=body.clear_confirmations,
        )
        return view(record)

    @app.post("/api/recipes/{recipe_id}/uploaded", response_model=RecipeView)
    def uploaded(recipe_id: str) -> RecipeView:
        """The browser calls this after its PUT succeeds. On AWS the S3 event does the same; both are safe."""
        _check_id(recipe_id)
        record = service.get(recipe_id)
        if record.audio_key and record.status.value == "UPLOADING":
            if not service.storage.exists(record.audio_key):
                raise InvalidRequest("UPLOAD_MISSING", "The recording didn't arrive. Please try uploading again.")
            service.on_audio_uploaded(record.audio_key)
        return view(service.get(recipe_id))

    @app.post("/api/recipes/{recipe_id}/retry", response_model=RecipeView)
    def retry(recipe_id: str) -> RecipeView:
        _check_id(recipe_id)
        return view(service.retry(recipe_id))

    if isinstance(service.storage, LocalBlobStorage):
        storage: LocalBlobStorage = service.storage

        @app.put("/api/local-uploads/{key:path}", status_code=204)
        async def local_upload(
            key: str, request: Request, expires: int, size: int, sig: str,
        ) -> Response:
            content_type = request.headers.get("content-type", "")
            if not storage.verify_upload(key, content_type, size, expires, sig):
                return _error(403, "UPLOAD_LINK_INVALID", "This upload link has expired. Please try again.")
            if recipe_id_from_audio_key(key) is None or base_type(content_type) == "":
                return _error(400, "BAD_UPLOAD", "Unexpected upload.")
            body = await request.body()
            if len(body) != size or len(body) > MAX_UPLOAD_BYTES:
                return _error(400, "SIZE_MISMATCH", "The upload was incomplete. Please try again.")
            storage.write_bytes(key, body, content_type)
            return Response(status_code=204)

    return app
