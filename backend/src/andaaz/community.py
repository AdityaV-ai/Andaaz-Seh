"""The community kitchen: lightweight identities, publishing, the feed, loves and comments.

Identity is deliberately small until real accounts (Cognito) arrive: a display name plus a random token
kept on the person's device. Only its SHA-256 hash is stored. Whoever holds the token is that author.
Once a recipe has an owner, only that author can edit, publish or unpublish it.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque

from ulid import ULID

from andaaz.community_models import Author, Comment
from andaaz.ports import AuthorRepository, CommentRepository, RecipeRepository
from andaaz.records import RecipeRecord, Source, Visibility, now_iso
from andaaz.service import InvalidRequest
from andaaz.status import Status

COMMENT_MAX = 1000
COMMENTS_PER_MINUTE = 5
REPORTS_TO_HIDE = 3
FEED_SCAN = 200


class Forbidden(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.code = "FORBIDDEN"
        self.message = message


class NeedsIdentity(Exception):
    def __init__(self, message: str = "Add your name first, so others know who shared this."):
        super().__init__(message)
        self.code = "NEEDS_NAME"
        self.message = message


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def clean_name(name: str | None) -> str:
    name = " ".join((name or "").split())
    if not 1 <= len(name) <= 40:
        raise InvalidRequest("BAD_NAME", "Please use a name between 1 and 40 characters.")
    return name


def is_owner(record: RecipeRecord, author: Author | None) -> bool:
    return author is not None and record.owner_id == author.author_id


def can_edit(record: RecipeRecord, author: Author | None) -> bool:
    """Unowned recipes are editable by anyone with the link (the link is the key); owned ones only by the owner."""
    return record.owner_id is None or is_owner(record, author)


class CommunityService:
    def __init__(self, recipes: RecipeRepository, authors: AuthorRepository, comments: CommentRepository):
        self.recipes = recipes
        self.authors = authors
        self.comments = comments
        self._recent_comments: dict[str, deque[float]] = defaultdict(deque)

    # ---------- identity ----------

    def identify(self, token: str | None) -> Author | None:
        if not token or len(token) > 200:
            return None
        return self.authors.by_token_hash(hash_token(token))

    def create_author(self, display_name: str) -> tuple[Author, str]:
        token = secrets.token_urlsafe(32)
        author = Author(
            author_id=str(ULID()).lower(), token_hash=hash_token(token),
            display_name=clean_name(display_name), created_at=now_iso(),
        )
        self.authors.create(author)
        return author, token

    def rename(self, token: str, display_name: str) -> Author:
        return self.authors.rename(hash_token(token), clean_name(display_name))

    def require_editor(self, record: RecipeRecord, author: Author | None) -> None:
        if not can_edit(record, author):
            raise Forbidden("Only the person who shared this recipe can change it.")

    # ---------- publishing ----------

    def publish(self, recipe_id: str, author: Author | None, share_transcript: bool) -> RecipeRecord:
        if author is None:
            raise NeedsIdentity()
        record = self.recipes.get(recipe_id)
        self.require_editor(record, author)
        if record.status != Status.READY or record.recipe is None:
            raise InvalidRequest("NOT_READY", "Only a finished recipe can be shared.")
        if not (record.title or record.recipe.dish_name):
            raise InvalidRequest("NEEDS_TITLE", "Give the recipe a name before sharing it.")
        return self.recipes.update(
            recipe_id,
            owner_id=author.author_id,
            visibility=Visibility.PUBLIC,
            published_at=record.published_at or now_iso(),
            author_name=author.display_name,
            # A video's captions are the creator's words, not ours to republish; the recipe credits and links the video.
            share_transcript=share_transcript and record.source != Source.VIDEO,
            expires_at=None,  # shared recipes are kept
        )

    def unpublish(self, recipe_id: str, author: Author | None) -> RecipeRecord:
        record = self.recipes.get(recipe_id)
        if not is_owner(record, author):
            raise Forbidden("Only the person who shared this recipe can take it down.")
        return self.recipes.update(recipe_id, visibility=Visibility.UNLISTED, published_at=None)

    # ---------- feed ----------

    def feed(self, query: str = "", language: str = "", sort: str = "new", limit: int = 60) -> list[RecipeRecord]:
        records = self.recipes.list_public(FEED_SCAN)
        q = query.strip().casefold()
        if q:
            def matches(r: RecipeRecord) -> bool:
                hay = " ".join(filter(None, [
                    r.title, r.recipe.dish_name if r.recipe else None, r.cook_name, r.author_name,
                    *(i.name for i in (r.recipe.ingredients if r.recipe else [])),
                    # the cook's own words, so "haldi" finds turmeric
                    *(i.source_quote for i in (r.recipe.ingredients if r.recipe else [])),
                ])).casefold()
                return all(word in hay for word in q.split())
            records = [r for r in records if matches(r)]
        if language:
            records = [r for r in records if any(l.startswith(language) for l in r.languages)]
        if sort == "loved":
            records.sort(key=lambda r: (len(r.lovers), r.published_at or ""), reverse=True)
        return records[:limit]

    # ---------- loves ----------

    def toggle_love(self, recipe_id: str, author: Author | None) -> RecipeRecord:
        if author is None:
            raise NeedsIdentity("Add your name first, so the cook knows who loved it.")
        record = self._public(recipe_id)
        lovers = [a for a in record.lovers if a != author.author_id]
        if len(lovers) == len(record.lovers):
            lovers.append(author.author_id)
        return self.recipes.update(recipe_id, lovers=lovers)

    # ---------- comments ----------

    def _public(self, recipe_id: str) -> RecipeRecord:
        record = self.recipes.get(recipe_id)
        if record.visibility != Visibility.PUBLIC:
            raise InvalidRequest("NOT_PUBLIC", "This recipe isn't shared with the community.")
        return record

    def list_comments(self, recipe_id: str) -> list[Comment]:
        return [c for c in self.comments.list_for_recipe(recipe_id) if not c.hidden]

    def add_comment(self, recipe_id: str, author: Author | None, text: str) -> Comment:
        if author is None:
            raise NeedsIdentity("Add your name first, so people know who's talking.")
        self._public(recipe_id)
        text = (text or "").strip()
        if not text:
            raise InvalidRequest("EMPTY_COMMENT", "Write something first.")
        if len(text) > COMMENT_MAX:
            raise InvalidRequest("COMMENT_TOO_LONG", f"Comments can be up to {COMMENT_MAX} characters.")
        recent = self._recent_comments[author.author_id]
        now = time.monotonic()
        while recent and now - recent[0] > 60:
            recent.popleft()
        if len(recent) >= COMMENTS_PER_MINUTE:
            raise InvalidRequest("SLOW_DOWN", "You're commenting very quickly. Please wait a minute.")
        recent.append(now)
        comment = Comment(
            comment_id=str(ULID()).lower(), recipe_id=recipe_id, author_id=author.author_id,
            author_name=author.display_name, text=text, created_at=now_iso(),
        )
        self.comments.add(comment)
        self._bump_count(recipe_id, +1)
        return comment

    def delete_comment(self, recipe_id: str, comment_id: str, author: Author | None) -> None:
        comment = self.comments.get(recipe_id, comment_id)
        if comment is None or comment.hidden:
            raise InvalidRequest("NO_COMMENT", "That comment isn't there any more.")
        record = self.recipes.get(recipe_id)
        if author is None or (comment.author_id != author.author_id and not is_owner(record, author)):
            raise Forbidden("You can delete your own comments, or any comment on a recipe you shared.")
        self.comments.save(comment.model_copy(update={"hidden": True}))
        self._bump_count(recipe_id, -1)

    def report_comment(self, recipe_id: str, comment_id: str, author: Author | None) -> None:
        if author is None:
            raise NeedsIdentity()
        comment = self.comments.get(recipe_id, comment_id)
        if comment is None or comment.hidden:
            return
        if author.author_id in comment.reporters or author.author_id == comment.author_id:
            return
        reporters = [*comment.reporters, author.author_id]
        hidden = len(reporters) >= REPORTS_TO_HIDE
        self.comments.save(comment.model_copy(update={"reporters": reporters, "hidden": hidden}))
        if hidden:
            self._bump_count(recipe_id, -1)

    def _bump_count(self, recipe_id: str, delta: int) -> None:
        record = self.recipes.get(recipe_id)
        self.recipes.update(recipe_id, comment_count=max(0, record.comment_count + delta))
