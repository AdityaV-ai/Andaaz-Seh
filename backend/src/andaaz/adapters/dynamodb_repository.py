"""Recipe store on DynamoDB. One item per recipe; optimistic concurrency on updated_at."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from andaaz.adapters.record_updates import is_expired, with_fields, with_transition
from andaaz.ports import RecordNotFound
from andaaz.records import RecipeRecord
from andaaz.status import Status

_MAX_RETRIES = 5


class DynamoRecipeRepository:
    """Item layout: recipe_id (PK), status, expires_at (TTL), updated_at, version, doc (JSON of the full record).

    status/expires_at/updated_at are top-level so they can be used in conditions, TTL and future GSIs.
    """

    def __init__(self, table: Any):
        self._table = table

    @staticmethod
    def _item(record: RecipeRecord) -> dict[str, Any]:
        return {
            "recipe_id": record.recipe_id,
            "status": record.status.value,
            "expires_at": record.expires_at,
            "updated_at": record.updated_at,
            "version": record.version,
            "doc": record.model_dump_json(),
        }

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
