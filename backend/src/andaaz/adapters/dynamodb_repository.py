"""Recipe store on DynamoDB. One item per recipe; optimistic concurrency on updated_at."""

from __future__ import annotations

from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz.adapters.record_updates import is_expired, with_fields, with_transition
from andaaz.community_models import Author, Comment
from andaaz.ports import RecordNotFound
from andaaz.records import RecipeRecord, Visibility
from andaaz.status import Status

_MAX_RETRIES = 5
FEED_INDEX = "public-feed"
FEED_PARTITION = "public"


class DynamoRecipeRepository:
    """Item layout: recipe_id (PK), status, expires_at (TTL), updated_at, version, doc (JSON of the full record).

    status/expires_at/updated_at are top-level so they can be used in conditions, TTL and future GSIs.
    """

    def __init__(self, table: Any):
        self._table = table

    @staticmethod
    def _item(record: RecipeRecord) -> dict[str, Any]:
        item: dict[str, Any] = {
            "recipe_id": record.recipe_id,
            "status": record.status.value,
            "updated_at": record.updated_at,
            "version": record.version,
            "doc": record.model_dump_json(),
        }
        if record.expires_at is not None:  # no attribute = never expires (published recipes)
            item["expires_at"] = record.expires_at
        if record.visibility == Visibility.PUBLIC and record.published_at:
            # Sparse GSI "public-feed": only published recipes carry these two attributes.
            item["feed"] = FEED_PARTITION
            item["published_at"] = record.published_at
        return item

    def create(self, record: RecipeRecord) -> None:
        self._table.put_item(Item=self._item(record), ConditionExpression="attribute_not_exists(recipe_id)")

    def _load(self, recipe_id: str, consistent: bool = True) -> RecipeRecord:
        resp = self._table.get_item(Key={"recipe_id": recipe_id}, ConsistentRead=consistent)
        item = resp.get("Item")
        if not item:
            raise RecordNotFound(recipe_id)
        record = RecipeRecord.model_validate_json(item["doc"])
        if is_expired(record):  # TTL deletion can lag by up to ~48 h
            raise RecordNotFound(recipe_id)
        return record

    def get(self, recipe_id: str) -> RecipeRecord:
        return self._load(recipe_id)

    def get_many(self, recipe_ids: list[str]) -> list[RecipeRecord]:
        out = []
        for rid in dict.fromkeys(recipe_ids):
            try:
                # Consistent: the book drops ids the server doesn't return, so a just-created recipe must be seen.
                out.append(self._load(rid, consistent=True))
            except RecordNotFound:
                continue
        return out

    def _replace(self, previous: RecipeRecord, updated: RecipeRecord) -> bool:
        try:
            self._table.put_item(
                Item=self._item(updated),
                ConditionExpression="#v = :prev AND #s = :status",
                ExpressionAttributeNames={"#s": "status", "#v": "version"},
                ExpressionAttributeValues={":prev": previous.version, ":status": previous.status.value},
            )
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def transition(self, recipe_id: str, expected: Status, target: Status, **fields) -> bool:
        for _ in range(_MAX_RETRIES):
            record = self._load(recipe_id)
            if record.status != expected:
                return False
            if self._replace(record, with_transition(record, target, **fields)):
                return True
        return False

    def update(self, recipe_id: str, **fields) -> RecipeRecord:
        for _ in range(_MAX_RETRIES):
            record = self._load(recipe_id)
            updated = with_fields(record, **fields)
            if self._replace(record, updated):
                return updated
        raise RuntimeError(f"Could not update {recipe_id}: too much contention")

    def list_public(self, limit: int) -> list[RecipeRecord]:
        resp = self._table.query(
            IndexName=FEED_INDEX,
            KeyConditionExpression=Key("feed").eq(FEED_PARTITION),
            ScanIndexForward=False,
            Limit=limit,
        )
        records = [RecipeRecord.model_validate_json(item["doc"]) for item in resp.get("Items", [])]
        # GSIs are eventually consistent: drop anything unpublished since.
        return [r for r in records if r.visibility == Visibility.PUBLIC]


class DynamoAuthorRepository:
    """Table keyed by token_hash, so each request's identity is a single GetItem."""

    def __init__(self, table: Any):
        self._table = table

    def create(self, author: Author) -> None:
        self._table.put_item(
            Item={"token_hash": author.token_hash, "doc": author.model_dump_json()},
            ConditionExpression="attribute_not_exists(token_hash)",
        )

    def by_token_hash(self, token_hash: str) -> Author | None:
        item = self._table.get_item(Key={"token_hash": token_hash}).get("Item")
        return Author.model_validate_json(item["doc"]) if item else None

    def rename(self, token_hash: str, display_name: str) -> Author:
        author = self.by_token_hash(token_hash)
        if author is None:
            raise RecordNotFound(token_hash)
        author = author.model_copy(update={"display_name": display_name})
        self._table.put_item(Item={"token_hash": token_hash, "doc": author.model_dump_json()})
        return author


class DynamoCommentRepository:
    """Table keyed by recipe_id (PK) + comment_id (SK, a ULID, so it sorts by time)."""

    def __init__(self, table: Any):
        self._table = table

    def add(self, comment: Comment) -> None:
        self.save(comment)

    def list_for_recipe(self, recipe_id: str, limit: int = 200) -> list[Comment]:
        resp = self._table.query(KeyConditionExpression=Key("recipe_id").eq(recipe_id), Limit=limit)
        return [Comment.model_validate_json(i["doc"]) for i in resp.get("Items", [])]

    def get(self, recipe_id: str, comment_id: str) -> Comment | None:
        item = self._table.get_item(Key={"recipe_id": recipe_id, "comment_id": comment_id}).get("Item")
        return Comment.model_validate_json(item["doc"]) if item else None

    def save(self, comment: Comment) -> None:
        self._table.put_item(
            Item={"recipe_id": comment.recipe_id, "comment_id": comment.comment_id, "doc": comment.model_dump_json()}
        )
