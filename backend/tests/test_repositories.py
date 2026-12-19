"""Both repository adapters must behave identically (contract tests)."""

from __future__ import annotations

import time

import boto3
import pytest
from moto import mock_aws

from andaaz.adapters.dynamodb_repository import DynamoRecipeRepository
from andaaz.adapters.sqlite_repository import SqliteRecipeRepository
from andaaz.ports import RecordNotFound
from andaaz.records import Source, new_record
from andaaz.schema import Confirmation
from andaaz.status import InvalidTransition, Status


@pytest.fixture(params=["sqlite", "dynamodb"])
def repo(request, tmp_path):
    if request.param == "sqlite":
        yield SqliteRecipeRepository(tmp_path / "r.sqlite3")
        return
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="ap-south-1")
        table = ddb.create_table(
            TableName="recipes", KeySchema=[{"AttributeName": "recipe_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "recipe_id", "AttributeType": "S"}], BillingMode="PAY_PER_REQUEST",
        )
        yield DynamoRecipeRepository(table)


def test_create_get_roundtrip(repo):
    rec = new_record(Source.TEXT, Status.STRUCTURING, transcript="hello")
    repo.create(rec)
    got = repo.get(rec.recipe_id)
    assert got.transcript == "hello" and got.status == Status.STRUCTURING


def test_missing_raises(repo):
    with pytest.raises(RecordNotFound):
        repo.get("01aaaaaaaaaaaaaaaaaaaaaaaa")


def test_expired_is_not_found(repo):
    rec = new_record(Source.TEXT, Status.STRUCTURING).model_copy(update={"expires_at": int(time.time()) - 1})
    repo.create(rec)
    with pytest.raises(RecordNotFound):
        repo.get(rec.recipe_id)
    assert repo.get_many([rec.recipe_id]) == []


def test_transition_is_conditional(repo):
    rec = new_record(Source.AUDIO, Status.UPLOADING)
    repo.create(rec)
    assert repo.transition(rec.recipe_id, Status.UPLOADING, Status.TRANSCRIBING, transcript_key="k")
    assert not repo.transition(rec.recipe_id, Status.UPLOADING, Status.TRANSCRIBING), "second claim must lose"
    got = repo.get(rec.recipe_id)
    assert got.status == Status.TRANSCRIBING and got.transcript_key == "k"
    assert "TRANSCRIBING" in got.timings and got.version == 1


def test_illegal_transition_raises(repo):
    rec = new_record(Source.AUDIO, Status.UPLOADING)
    repo.create(rec)
    with pytest.raises(InvalidTransition):
        repo.transition(rec.recipe_id, Status.UPLOADING, Status.READY)


def test_update_fields_and_get_many(repo):
    a = new_record(Source.TEXT, Status.STRUCTURING)
    b = new_record(Source.TEXT, Status.STRUCTURING)
    repo.create(a)
    repo.create(b)
    updated = repo.update(a.recipe_id, title="Dal", confirmations={"i1": Confirmation(text="1 tsp")})
    assert updated.title == "Dal" and updated.confirmations["i1"].text == "1 tsp"
    ids = {r.recipe_id for r in repo.get_many([a.recipe_id, b.recipe_id, "01zzzzzzzzzzzzzzzzzzzzzzzz"])}
    assert ids == {a.recipe_id, b.recipe_id}


def test_round_001_sqlite_database_is_migrated(tmp_path):
    # Regression (round 002): an existing local DB had expires_at NOT NULL, so publishing (expires_at=None) crashed.
    import sqlite3

    path = tmp_path / "old.sqlite3"
    old = new_record(Source.TEXT, Status.READY)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE recipes (recipe_id TEXT PRIMARY KEY, status TEXT NOT NULL, expires_at INTEGER NOT NULL, doc TEXT NOT NULL)")
        conn.execute("INSERT INTO recipes VALUES (?, ?, ?, ?)", (old.recipe_id, "READY", old.expires_at, old.model_dump_json()))
    repo = SqliteRecipeRepository(path)
    assert repo.get(old.recipe_id).recipe_id == old.recipe_id, "existing rows survive"
    assert repo.update(old.recipe_id, expires_at=None).expires_at is None
    SqliteRecipeRepository(path)  # opening again is a no-op


def test_update_cannot_change_status(repo):
    rec = new_record(Source.TEXT, Status.STRUCTURING)
    repo.create(rec)
    with pytest.raises(ValueError):
        repo.update(rec.recipe_id, status=Status.READY)
