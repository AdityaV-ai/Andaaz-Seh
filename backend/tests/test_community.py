"""Community: identities, publishing, feed, loves, comments, ownership. Plus the Whisper adapter."""

from __future__ import annotations

import time
from types import SimpleNamespace

import boto3
import pytest
from conftest import ALOO_GOBHI, FakeTranscriber, make_community, make_service
from fastapi.testclient import TestClient
from moto import mock_aws

from andaaz.adapters.dynamodb_repository import (
    FEED_INDEX,
    DynamoAuthorRepository,
    DynamoCommentRepository,
    DynamoRecipeRepository,
)
from andaaz.adapters.whisper_transcriber import WhisperTranscriber
from andaaz.api.app import AUTHOR_HEADER, create_app
from andaaz.community import CommunityService, Forbidden, NeedsIdentity
from andaaz.ports import JobState
from andaaz.records import Visibility
from andaaz.service import InvalidRequest

H = lambda token: {AUTHOR_HEADER: token}  # noqa: E731


@pytest.fixture
def world(tmp_path):
    service = make_service(tmp_path)
    return service, make_community(tmp_path, service)


def ready(service, owner_id=None):
    return service.get(service.create_text(ALOO_GOBHI, owner_id=owner_id).recipe_id)


class TestService:
    def test_identity_roundtrip_stores_only_a_hash(self, world):
        _, community = world
        author, token = community.create_author("  Sharma   aunty ")
        assert author.display_name == "Sharma aunty" and token not in author.token_hash
        assert community.identify(token).author_id == author.author_id
        assert community.identify("wrong") is None and community.identify(None) is None
        assert community.rename(token, "Nani").display_name == "Nani"
        with pytest.raises(InvalidRequest):
            community.create_author("   ")

    def test_publish_feed_unpublish(self, world):
        service, community = world
        me, _ = community.create_author("Dadi")
        rec = ready(service)
        with pytest.raises(NeedsIdentity):
            community.publish(rec.recipe_id, None, False)
        shared = community.publish(rec.recipe_id, me, share_transcript=False)
        assert shared.visibility == Visibility.PUBLIC and shared.owner_id == me.author_id
        assert shared.expires_at is None, "shared recipes are kept"
        assert [r.recipe_id for r in community.feed()] == [rec.recipe_id]
        assert community.feed(query="gobhi haldi") and not community.feed(query="paneer")
        other, _ = community.create_author("Stranger")
        with pytest.raises(Forbidden):
            community.unpublish(rec.recipe_id, other)
        with pytest.raises(Forbidden):
            community.publish(rec.recipe_id, other, True)
        community.unpublish(rec.recipe_id, me)
        assert community.feed() == []

    def test_only_ready_named_recipes_can_be_published(self, world, tmp_path):
        service, community = world
        me, _ = community.create_author("A")
        failed = service.create_text("A note about the weather, which was lovely all week, nothing more.")
        with pytest.raises(InvalidRequest):
            community.publish(failed.recipe_id, me, False)

    def test_loves_toggle_and_sort(self, world):
        service, community = world
        me, _ = community.create_author("A")
        fan, _ = community.create_author("B")
        a, b = ready(service), ready(service)
        community.publish(a.recipe_id, me, False)
        time.sleep(0.01)
        community.publish(b.recipe_id, me, False)
        assert community.toggle_love(a.recipe_id, fan).lovers == [fan.author_id]
        assert [r.recipe_id for r in community.feed(sort="loved")][0] == a.recipe_id
        assert [r.recipe_id for r in community.feed(sort="new")][0] == b.recipe_id
        assert community.toggle_love(a.recipe_id, fan).lovers == []
        with pytest.raises(NeedsIdentity):
            community.toggle_love(a.recipe_id, None)

    def test_comments_delete_report_and_rate_limit(self, world):
        service, community = world
        owner, _ = community.create_author("Owner")
        guest, _ = community.create_author("Guest")
        rec = ready(service)
        with pytest.raises(InvalidRequest):  # not public yet
            community.add_comment(rec.recipe_id, guest, "Wah!")
        community.publish(rec.recipe_id, owner, False)
        c = community.add_comment(rec.recipe_id, guest, "  Made this tonight, loved it  ")
        assert c.text == "Made this tonight, loved it" and service.get(rec.recipe_id).comment_count == 1
        stranger, _ = community.create_author("Stranger")
        with pytest.raises(Forbidden):
            community.delete_comment(rec.recipe_id, c.comment_id, stranger)
        community.delete_comment(rec.recipe_id, c.comment_id, owner)  # recipe owner moderates
        assert community.list_comments(rec.recipe_id) == [] and service.get(rec.recipe_id).comment_count == 0

        spam = community.add_comment(rec.recipe_id, guest, "spam")
        for name in ("r1", "r2", "r3"):
            reporter, _ = community.create_author(name)
            community.report_comment(rec.recipe_id, spam.comment_id, reporter)
        assert community.list_comments(rec.recipe_id) == [], "hidden after 3 reports"

        for i in range(3):  # 2 already used this minute
            community.add_comment(rec.recipe_id, guest, f"c{i}")
        with pytest.raises(InvalidRequest) as e:
            community.add_comment(rec.recipe_id, guest, "too many")
        assert e.value.code == "SLOW_DOWN"
        with pytest.raises(InvalidRequest):
            community.add_comment(rec.recipe_id, owner, "x" * 1001)


class TestApi:
    @pytest.fixture
    def client(self, container_factory):
        return TestClient(create_app(container_factory(transcriber=FakeTranscriber())), raise_server_exceptions=False)

    def me(self, client, name="Dadi"):
        r = client.post("/api/authors", json={"display_name": name})
        assert r.status_code == 201
        return r.json()["token"]

    def test_owner_flow_and_privacy(self, client):
        token = self.me(client)
        created = client.post("/api/recipes", json={"source": "text", "text": ALOO_GOBHI}, headers=H(token)).json()["recipe"]
        rid = created["recipe_id"]
        assert created["is_owner"] and created["can_edit"]

        # Anonymous visitors can't edit an owned recipe.
        r = client.patch(f"/api/recipes/{rid}", json={"title": "hacked"})
        assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
        assert client.patch(f"/api/recipes/{rid}", json={"title": "Dadi ki"}, headers=H(token)).status_code == 200

        assert client.post(f"/api/recipes/{rid}/publish", json={}).status_code == 401
        pub = client.post(f"/api/recipes/{rid}/publish", json={"share_transcript": False}, headers=H(token)).json()
        assert pub["visibility"] == "public" and pub["author_name"] == "Dadi" and pub["transcript"]  # owner sees it

        public_view = client.get(f"/api/recipes/{rid}").json()
        assert public_view["transcript"] is None, "transcript stays private unless shared"
        assert not public_view["can_edit"] and not public_view["is_owner"]

        feed = client.get("/api/community?sort=loved").json()
        assert feed[0]["recipe_id"] == rid and feed[0]["author_name"] == "Dadi" and "Potato" in feed[0]["highlights"]
        assert client.get("/api/community?sort=weird").status_code == 422

    def test_love_and_comments_endpoints(self, client):
        owner = self.me(client, "Owner")
        guest = self.me(client, "Guest")
        rid = client.post("/api/recipes", json={"source": "text", "text": ALOO_GOBHI}, headers=H(owner)).json()["recipe"]["recipe_id"]
        client.post(f"/api/recipes/{rid}/publish", json={}, headers=H(owner))

        assert client.post(f"/api/recipes/{rid}/love", headers=H(guest)).json() == {"love_count": 1, "loved_by_me": True}
        assert client.get(f"/api/recipes/{rid}", headers=H(guest)).json()["loved_by_me"] is True

        c = client.post(f"/api/recipes/{rid}/comments", json={"text": "Wah!"}, headers=H(guest)).json()
        assert c["mine"] and c["can_delete"] and c["author_name"] == "Guest"
        as_owner = client.get(f"/api/recipes/{rid}/comments", headers=H(owner)).json()
        assert as_owner[0]["can_delete"] and not as_owner[0]["mine"]
        anon = client.get(f"/api/recipes/{rid}/comments").json()
        assert not anon[0]["can_delete"]
        assert client.post(f"/api/recipes/{rid}/comments", json={"text": "hi"}).status_code == 401
        assert client.delete(f"/api/recipes/{rid}/comments/{c['comment_id']}").status_code == 403
        assert client.delete(f"/api/recipes/{rid}/comments/{c['comment_id']}", headers=H(owner)).status_code == 204
        assert client.get(f"/api/recipes/{rid}/comments").json() == []

    def test_whoami_and_rename(self, client):
        token = self.me(client, "A")
        assert client.get("/api/authors/me", headers=H(token)).json()["display_name"] == "A"
        assert client.patch("/api/authors/me", json={"display_name": "Nani"}, headers=H(token)).json()["display_name"] == "Nani"
        assert client.get("/api/authors/me").status_code == 401
        assert client.post("/api/authors", json={"display_name": ""}).json()["code"] == "BAD_NAME"

    def test_cors_allows_author_header_and_delete(self, client):
        r = client.options("/api/recipes/x/comments/y", headers={
            "Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": AUTHOR_HEADER,
        })
        assert r.status_code == 200 and AUTHOR_HEADER.lower() in r.headers["access-control-allow-headers"].lower()


class TestDynamo:
    def test_feed_index_and_community_tables(self, tmp_path):
        with mock_aws():
            ddb = boto3.resource("dynamodb", region_name="ap-south-1")
            recipes = ddb.create_table(
                TableName="recipes", BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "recipe_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in ("recipe_id", "feed", "published_at")],
                GlobalSecondaryIndexes=[{
                    "IndexName": FEED_INDEX, "Projection": {"ProjectionType": "ALL"},
                    "KeySchema": [{"AttributeName": "feed", "KeyType": "HASH"}, {"AttributeName": "published_at", "KeyType": "RANGE"}],
                }],
            )
            authors = ddb.create_table(
                TableName="authors", BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "token_hash", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "token_hash", "AttributeType": "S"}],
            )
            comments = ddb.create_table(
                TableName="comments", BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "recipe_id", "KeyType": "HASH"}, {"AttributeName": "comment_id", "KeyType": "RANGE"}],
                AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in ("recipe_id", "comment_id")],
            )
            service = make_service(tmp_path)
            service.repo = DynamoRecipeRepository(recipes)
            community = CommunityService(service.repo, DynamoAuthorRepository(authors), DynamoCommentRepository(comments))
            me, token = community.create_author("Dadi")
            assert community.identify(token).display_name == "Dadi"
            rec = service.get(service.create_text(ALOO_GOBHI).recipe_id)
            community.publish(rec.recipe_id, me, False)
            item = recipes.get_item(Key={"recipe_id": rec.recipe_id})["Item"]
            assert "expires_at" not in item and item["feed"] == "public"
            assert [r.recipe_id for r in community.feed()] == [rec.recipe_id]
            community.add_comment(rec.recipe_id, me, "first")
            assert [c.text for c in community.list_comments(rec.recipe_id)] == ["first"]
            community.unpublish(rec.recipe_id, me)
            assert "feed" not in recipes.get_item(Key={"recipe_id": rec.recipe_id})["Item"]
            assert community.feed() == []


class TestWhisper:
    def test_streams_partials_and_completes(self, tmp_path):
        from andaaz.adapters.local_storage import LocalBlobStorage

        storage = LocalBlobStorage(tmp_path, "http://x", b"k")
        storage.write_bytes("audio/r1.wav", b"RIFF....", "audio/wav")

        class FakeModel:
            def transcribe(self, path, **kwargs):
                segs = [SimpleNamespace(text=" Do chammach tel"), SimpleNamespace(text=" garam karo.")]
                return iter(segs), SimpleNamespace(language="hi")

        w = WhisperTranscriber(storage, model_factory=FakeModel)
        partials = []
        w.on_partial = lambda rid, text: partials.append(text)
        w.start("r1", "audio/r1.wav", "audio/wav")
        w.start("r1", "audio/r1.wav", "audio/wav")  # duplicate start is ignored
        for _ in range(200):
            if w.result("r1").state != JobState.RUNNING:
                break
            time.sleep(0.01)
        result = w.result("r1")
        assert result.state == JobState.COMPLETED and result.transcript == "Do chammach tel garam karo."
        assert result.languages == ["hi-IN"] and partials == ["Do chammach tel", "Do chammach tel garam karo."]

    def test_failure_and_unknown_job(self, tmp_path):
        from andaaz.adapters.local_storage import LocalBlobStorage

        storage = LocalBlobStorage(tmp_path, "http://x", b"k")
        storage.write_bytes("audio/r2.wav", b"x", "audio/wav")

        class Broken:
            def transcribe(self, *a, **k):
                raise RuntimeError("bad audio")

        w = WhisperTranscriber(storage, model_factory=Broken)
        w.start("r2", "audio/r2.wav", "audio/wav")
        for _ in range(200):
            if w.result("r2").state != JobState.RUNNING:
                break
            time.sleep(0.01)
        assert w.result("r2").state == JobState.FAILED
        assert w.result("never-started").state == JobState.FAILED

    def test_partial_transcript_is_visible_while_transcribing(self, tmp_path):
        from conftest import ManualScheduler

        t = FakeTranscriber()
        service = make_service(tmp_path, transcriber=t, scheduler=ManualScheduler())
        rec, _ = service.create_audio("audio/webm", 5)
        service.storage.write_bytes(rec.audio_key, b"12345", "audio/webm")
        service.on_audio_uploaded(rec.audio_key)
        service.record_partial_transcript(rec.recipe_id, "Aaj hum aloo")
        assert service.get(rec.recipe_id).live_transcript == "Aaj hum aloo"
        service.on_transcription_finished(rec.recipe_id)
        done = service.get(rec.recipe_id)
        assert done.live_transcript is None and done.transcript == ALOO_GOBHI
