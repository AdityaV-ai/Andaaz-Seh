"""Cooking-video recipes: link parsing, captions, description parsing, the yt-dlp adapter (faked), pipeline, API."""

from __future__ import annotations

import json

import pytest
from conftest import ManualScheduler, make_service
from fastapi.testclient import TestClient

import urllib.error

from andaaz.adapters.youtube_source import YtDlpVideoSource, _iso_seconds, classify_failure
from andaaz.api.app import create_app
from andaaz.extraction.offline_extractor import OfflineExtractor
from andaaz.extraction.postprocess import finalize
from andaaz.schema import ApproxRange
from andaaz.service import InvalidRequest
from andaaz.status import Status
from andaaz.video import (
    VideoUnavailable,
    assemble_captions,
    combined_text,
    parse_video_id,
    pick_caption_track,
    recipe_section,
    short_title,
)

VID = "aj1LoBHtCY8"

DESCRIPTION = """Nothing beats the comfort of a simple Ghar Wali Aloo Gobhi.

Ghar Wali Aloo Gobhi
Ingredients
Potato, large (आलू) - 2 nos
Cauliflower, large (गोभी) - 1 no
Salt (नमक) - 1 tsp
Mustard oi (सरसों तेल) - 5 tbsp
Coriander powder (धनिया पाउडर) - 1½ tbsp
Water (पानी) - a dash
Garam masala (गर्म मसाला) - a pinch
Salt (नमक) - to taste

Cooked using VB Dace cookware. Explore the collection here: https://example.com/

#AlooGobhi #IndianRecipes
👉🏻  Click here to Subscribe:  https://www.youtube.com/c/KunalKapur
"""

CAPTION_EVENTS = {"events": [
    {"tStartMs": 0, "dDurationMs": 2000, "segs": [{"utf8": "The taste of home is full of nostalgia."}]},
    {"tStartMs": 2500, "dDurationMs": 2000, "segs": [{"utf8": "Heat mustard oil in a kadhai."}]},
    {"tStartMs": 5000, "dDurationMs": 2000, "segs": [{"utf8": "When the cumin crackles, add the onions."}]},
    {"tStartMs": 7500, "dDurationMs": 2000, "segs": [{"utf8": "[Music]"}]},
    {"tStartMs": 10000, "dDurationMs": 3000, "segs": [{"utf8": "Cook the tomatoes for three to four minutes on high heat."}]},
    {"tStartMs": 13500, "dDurationMs": 2000, "segs": [{"utf8": "Don't forget to subscribe!"}]},
]}


def fake_info(**overrides) -> dict:
    info = {
        "id": VID, "title": "Aloo Gobhi Curry | Homestyle Aloo Gobhi Recipe | Kunal Kapur Recipes",
        "channel": "Kunal Kapur", "duration": 640, "language": "hi", "description": DESCRIPTION,
        "thumbnail": "https://i.ytimg.com/vi/x/hq.jpg", "live_status": "not_live",
        "subtitles": {"en-IN": [{"ext": "vtt", "url": "u-vtt"}, {"ext": "json3", "url": "u-json3"}]},
        "automatic_captions": {"hi-orig": [{"ext": "json3", "url": "u-auto"}]},
    }
    info.update(overrides)
    return info


class FakeYouTube:
    """Counts calls so caching can be checked."""

    def __init__(self, info: dict | None = None, captions: dict | None = None, fail_lookup=False, fail_fetch=False):
        self.info = info or fake_info()
        self.captions = captions or CAPTION_EVENTS
        self.fail_lookup = fail_lookup
        self.fail_fetch = fail_fetch
        self.extract_calls = 0
        self.fetched: list[str] = []

    def extract(self, url):
        self.extract_calls += 1
        if self.fail_lookup:
            raise RuntimeError("Video unavailable")
        return self.info

    def fetch(self, url):
        self.fetched.append(url)
        if self.fail_fetch:
            raise OSError("timeout")
        return json.dumps(self.captions).encode()

    def source(self) -> YtDlpVideoSource:
        return YtDlpVideoSource(extract=self.extract, fetch=self.fetch)


# ---------------------------------------------------------------- pure helpers

class TestLinks:
    @pytest.mark.parametrize("url", [
        f"https://www.youtube.com/watch?v={VID}", f"https://youtube.com/watch?v={VID}&t=42s&list=PL1",
        f"https://youtu.be/{VID}", f"https://youtu.be/{VID}?si=abc", f"youtu.be/{VID}",
        f"https://www.youtube.com/shorts/{VID}", f"https://m.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/embed/{VID}", f"https://www.youtube.com/live/{VID}?feature=share",
        f"https://music.youtube.com/watch?v={VID}", f"  https://www.youtube.com/watch?v={VID}  ", VID,
    ])
    def test_accepted_forms(self, url):
        assert parse_video_id(url) == VID

    @pytest.mark.parametrize("url", [
        "", "hello", "https://vimeo.com/123456", "https://www.youtube.com/watch?v=short", "https://evil.com/watch?v=" + VID,
        "https://www.youtube.com/channel/UCabc", "https://www.youtube.com/watch", "javascript:alert(1)",
    ])
    def test_rejected(self, url):
        assert parse_video_id(url) is None

    def test_short_title(self):
        assert short_title("Aloo Gobhi Curry | Homestyle Aloo Gobhi Recipe | Kunal Kapur") == "Aloo Gobhi Curry"
        assert short_title("Dal Tadka - Easy Dhaba Style #shorts") == "Dal Tadka"
        assert short_title("Masala Chai") == "Masala Chai"


class TestCaptions:
    def test_creator_captions_become_lines_without_music_tags(self):
        text = assemble_captions(CAPTION_EVENTS["events"])
        lines = text.split("\n")
        assert lines[1] == "Heat mustard oil in a kadhai." and "[Music]" not in text and len(lines) == 5

    def test_auto_captions_are_split_at_pauses(self):
        events = [
            {"tStartMs": 0, "dDurationMs": 500, "segs": [{"utf8": "pehle"}, {"utf8": " tel"}]},
            {"tStartMs": 600, "dDurationMs": 500, "segs": [{"utf8": "garam karo"}]},
            {"tStartMs": 4000, "dDurationMs": 500, "segs": [{"utf8": "phir jeera daalo"}]},
            {"tStartMs": 4600, "dDurationMs": 500, "segs": [{"utf8": "phir jeera daalo"}]},
        ]
        assert assemble_captions(events) == "pehle tel garam karo\nphir jeera daalo phir jeera daalo"

    def test_track_priority(self):
        auto = {"hi-orig": [{"ext": "json3"}], "en": [{"ext": "json3"}]}
        assert pick_caption_track({"en-IN": [{"ext": "json3"}]}, auto, "hi") == ("en-IN", "creator")
        assert pick_caption_track({}, auto, "hi") == ("hi-orig", "auto")
        assert pick_caption_track({}, {"en": [{"ext": "json3"}]}, None) == ("en", "auto")
        assert pick_caption_track({"fr": [{"ext": "vtt"}]}, {}, "fr") is None
        # Regression (round 005, a real music-only video): YouTube "heard" Polish; those captions are noise.
        assert pick_caption_track({}, {"pl-orig": [{"ext": "json3"}], "hi": [{"ext": "json3"}]}, "pl") is None
        assert pick_caption_track({}, {"ta-orig": [{"ext": "json3"}]}, "ta") == ("ta-orig", "auto")


class TestDescription:
    def test_keeps_ingredient_block_and_drops_links_and_sponsors(self):
        text, has_list = recipe_section(DESCRIPTION)
        assert has_list and "Salt (नमक) - 1 tsp" in text
        assert "http" not in text and "cookware" not in text and "#AlooGobhi" not in text and "Subscribe" not in text

    def test_without_headings_uses_first_paragraphs(self):
        text, has_list = recipe_section("Soak dal overnight.\n\nPressure cook for 3 whistles.\n\nhttps://x.y")
        assert not has_list and "Soak dal" in text and "https" not in text

    def test_other_real_list_formats(self):
        # Regression (round 003, from real descriptions): "500gr", "⅕ tsp", "1 1/2 tsp", a blank line after the
        # heading, a sub-heading inside the list, and quantity-first lines that must not become steps.
        text = (
            "Ingredients:-\n\n500gr Cauliflower ( Gobhi Ka Phool )\n⅕ Tsp Turmeric Powder\n1 Handful Coriander Leaves\n\n"
            "Masala Coating ke lie\nMirchi - 1 1/2 tsp\nNamak - 1 tsp\n\nhow to make aloo gobhi sabzi\n"
            "Now add 1 cup of oil in a pan. 2 minutes later add the gobhi and fry it."
        )
        r = finalize(OfflineExtractor().extract(text), text, [], "offline")
        ing = {i.name: i.quantity.approx for i in r.ingredients}
        assert ing["Cauliflower ( Gobhi Ka Phool )"] == ApproxRange(min=500, max=500, unit="g")
        assert ing["Turmeric Powder"].min == 0.2
        assert ing["Mirchi"].min == 1.5 and "Namak" in ing
        assert not any("Handful" in s.instruction for s in r.steps), "list lines aren't steps"
        assert any(s.instruction.startswith("2 minutes later") for s in r.steps), "a step starting with a number stays"

    def test_written_list_is_extracted_exactly(self):
        text = "From the video description:\n" + recipe_section(DESCRIPTION)[0]
        r = finalize(OfflineExtractor().extract(text), text, [], "offline")
        ing = {i.name: i for i in r.ingredients if i.name != "Salt (नमक)"}
        salts = [i for i in r.ingredients if i.name == "Salt (नमक)"]
        assert ing["Potato, large (आलू)"].quantity.approx == ApproxRange(min=2, max=2, unit="piece")
        assert ing["Coriander powder (धनिया पाउडर)"].quantity.approx.min == 1.5, "1½ is one and a half"
        assert not ing["Mustard oi (सरसों तेल)"].needs_confirmation
        assert ing["Water (पानी)"].quantity.text == "a dash" and ing["Water (पानी)"].needs_confirmation
        assert ing["Garam masala (गर्म मसाला)"].needs_confirmation, "a pinch is a guess"
        assert [s.quantity.text for s in salts] == ["1 tsp", "to taste"], "both salt lines are kept, in order"
        assert all(i.quote_verified for i in r.ingredients)


# ---------------------------------------------------------------- adapter

class TestAdapter:
    def test_lookup_describes_the_video_and_caches(self):
        yt = FakeYouTube()
        src = yt.source()
        info = src.lookup(VID)
        assert info.usable and info.title.startswith("Aloo Gobhi Curry") and info.channel == "Kunal Kapur"
        assert (info.caption_language, info.caption_kind, info.has_ingredient_list) == ("en-IN", "creator", True)
        src.read(VID)
        assert yt.extract_calls == 1, "preview and read share one lookup"
        assert yt.fetched == ["u-json3"]

    @pytest.mark.parametrize("overrides,problem", [
        ({"live_status": "is_live"}, "live stream"),
        ({"duration": 2 * 3600}, "over an hour"),
        ({"subtitles": {}, "automatic_captions": {}, "description": "Just a vlog."}, "no captions"),
    ])
    def test_unusable_videos_say_why(self, overrides, problem):
        info = FakeYouTube(info=fake_info(**overrides)).source().lookup(VID)
        assert not info.usable and problem in info.problem
        with pytest.raises(VideoUnavailable):
            FakeYouTube(info=fake_info(**overrides)).source().read(VID)

    def test_unavailable_video(self):
        with pytest.raises(VideoUnavailable) as e:
            FakeYouTube(fail_lookup=True).source().lookup(VID)
        assert e.value.code == "VIDEO_REMOVED" and "removed" in e.value.message

    def test_caption_failure_falls_back_to_the_written_list(self):
        content = FakeYouTube(fail_fetch=True).source().read(VID)
        assert content.captions == "" and "Salt" in content.recipe_text

    def test_caption_failure_without_a_list_is_an_error(self):
        yt = FakeYouTube(info=fake_info(description="A lovely vlog."), fail_fetch=True)
        with pytest.raises(VideoUnavailable) as e:
            yt.source().read(VID)
        assert e.value.code == "CAPTIONS_FAILED"

    def test_auto_captions_used_when_no_creator_track(self):
        yt = FakeYouTube(info=fake_info(subtitles={}))
        content = yt.source().read(VID)
        assert content.info.caption_kind == "auto" and yt.fetched == ["u-auto"]


# ---------------------------------------------------------------- YouTube refusing our server (AWS)

BOT_CHECK = "ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies"
AGE_GATE = "ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate for some users."
OEMBED = {"title": "Masala Chai | Tapri Style", "author_name": "Chai Wala"}


def raising(message):
    def extract(url):
        raise RuntimeError(message)
    return extract


class Web:
    """Answers oEmbed / Data API requests by URL prefix; records what was asked."""

    def __init__(self, routes):
        self.routes = routes
        self.asked: list[str] = []

    def __call__(self, url):
        self.asked.append(url)
        for prefix, answer in self.routes.items():
            if url.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return json.dumps(answer).encode()
        raise OSError("no route: " + url)


def data_api(description=DESCRIPTION, **content):
    return {"items": [{
        "snippet": {"title": "Aloo Gobhi Curry | Kunal Kapur", "channelTitle": "Kunal Kapur", "description": description,
                    "thumbnails": {"high": {"url": "https://i.ytimg.com/vi/x/hq.jpg"}}, "liveBroadcastContent": "none",
                    "defaultAudioLanguage": "hi"},
        "contentDetails": {"duration": "PT10M40S", **content},
    }]}


OEMBED_URL = "https://www.youtube.com/oembed"
DATA_URL = "https://www.googleapis.com/youtube/v3/videos"


class TestBlockedByYouTube:
    @pytest.mark.parametrize("message,code,definitive", [
        (BOT_CHECK, "YOUTUBE_BLOCKED", False),
        (AGE_GATE, "VIDEO_AGE_RESTRICTED", False),
        ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access to this video", "VIDEO_PRIVATE", True),
        ("ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader", "VIDEO_REMOVED", True),
        ("ERROR: [youtube] abc: Join this channel to get access to members-only content", "VIDEO_MEMBERS_ONLY", True),
        ("HTTP Error 429: Too Many Requests", "YOUTUBE_BLOCKED", False),
        ("timed out", "YOUTUBE_BLOCKED", False),
    ])
    def test_failures_are_named_honestly(self, message, code, definitive):
        got_code, msg, got_definitive = classify_failure(message)
        assert (got_code, got_definitive) == (code, definitive) and msg

    def test_bot_check_still_shows_the_video_and_offers_paste(self):
        web = Web({OEMBED_URL: OEMBED})
        info = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=web).lookup(VID)
        assert info.title == "Masala Chai | Tapri Style" and info.channel == "Chai Wala"
        assert info.thumbnail_url == f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg"
        assert not info.usable and info.can_paste and "didn't let us read" in info.problem

    def test_age_gate_says_so(self):
        info = YtDlpVideoSource(extract=raising(AGE_GATE), fetch=Web({OEMBED_URL: OEMBED})).lookup(VID)
        assert not info.usable and info.can_paste and "signed-in adults" in info.problem

    def test_definitive_failures_do_not_fall_back(self):
        web = Web({OEMBED_URL: OEMBED})
        with pytest.raises(VideoUnavailable) as e:
            YtDlpVideoSource(extract=raising("Private video"), fetch=web).lookup(VID)
        assert e.value.code == "VIDEO_PRIVATE" and web.asked == []

    def test_missing_video_behind_the_bot_check(self):
        gone = urllib.error.HTTPError(OEMBED_URL, 404, "Not Found", {}, None)
        with pytest.raises(VideoUnavailable) as e:
            YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=Web({OEMBED_URL: gone})).lookup(VID)
        assert e.value.code == "VIDEO_REMOVED"

    def test_youtube_unreachable(self):
        with pytest.raises(VideoUnavailable) as e:
            YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=Web({})).lookup(VID)
        assert e.value.code == "YOUTUBE_UNREACHABLE"

    def test_data_api_key_reads_the_description_list(self):
        web = Web({DATA_URL: data_api()})
        source = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=web, api_key="k")
        info = source.lookup(VID)
        assert info.usable and info.has_ingredient_list and info.caption_kind is None
        assert info.duration_seconds == 640 and info.channel == "Kunal Kapur"
        content = source.read(VID)
        assert content.captions == "" and "Salt (नमक) - 1 tsp" in content.recipe_text
        assert all("oembed" not in u for u in web.asked) and "key=k" in web.asked[0]

    def test_data_api_without_a_list_offers_paste(self):
        web = Web({DATA_URL: data_api(description="Today we make chai. Subscribe!", contentRating={"ytRating": "ytAgeRestricted"})})
        info = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=web, api_key="k").lookup(VID)
        assert not info.usable and info.can_paste and "signed-in adults" in info.problem

    def test_data_api_failure_falls_back_to_oembed(self):
        web = Web({DATA_URL: OSError("quota"), OEMBED_URL: OEMBED})
        info = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=web, api_key="k").lookup(VID)
        assert info.title.startswith("Masala Chai") and info.can_paste

    def test_iso_durations(self):
        assert _iso_seconds("PT10M40S") == 640 and _iso_seconds("PT1H") == 3600 and _iso_seconds("P0D") is None
        assert _iso_seconds("garbage") is None

    def test_live_and_long_videos_cannot_be_pasted(self):
        info = FakeYouTube(info=fake_info(live_status="is_live")).source().lookup(VID)
        assert not info.can_paste


class TestPastedVideoRecipe:
    PASTED = "Ingredients\n2 cups water\n1 cup milk\n2 tsp chai patti\n\nMethod\nBoil the water, add chai patti, then milk."

    def blocked_service(self, tmp_path, scheduler=None):
        service = make_service(tmp_path, scheduler=scheduler)
        service.videos = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=Web({OEMBED_URL: OEMBED}))
        return service

    def test_paste_becomes_a_credited_recipe(self, tmp_path):
        service = self.blocked_service(tmp_path)
        with pytest.raises(InvalidRequest) as e:
            service.create_video(VID)
        assert e.value.code == "VIDEO_NOT_USABLE"
        rec = service.create_video(f"https://youtu.be/{VID}", text=self.PASTED)
        got = service.get(rec.recipe_id)
        assert got.status == Status.READY and got.source.value == "video"
        assert got.video.video_id == VID and got.video.usable and got.cook_name == "Chai Wala" and got.title == "Masala Chai"
        assert got.transcript.startswith("Pasted from the video:\n")
        names = [i.name.lower() for i in got.recipe.ingredients]
        assert any("milk" in n for n in names) and all(i.quote_verified for i in got.recipe.ingredients)

    def test_paste_too_short_or_for_a_live_stream(self, tmp_path):
        service = self.blocked_service(tmp_path)
        with pytest.raises(InvalidRequest) as e:
            service.create_video(VID, text="chai")
        assert e.value.code == "TEXT_TOO_SHORT"
        service.videos = FakeYouTube(info=fake_info(live_status="is_live")).source()
        with pytest.raises(InvalidRequest) as e:
            service.create_video(VID, text=self.PASTED)
        assert e.value.code == "VIDEO_NOT_USABLE"

    def test_failed_paste_recipe_retries_from_the_text(self, tmp_path):
        service = self.blocked_service(tmp_path, scheduler=ManualScheduler())
        rec = service.create_video(VID, text=self.PASTED)
        assert service.scheduler.structure_calls == [rec.recipe_id]

    def test_api_accepts_pasted_text(self, container_factory):
        container = container_factory()
        container.service.videos = YtDlpVideoSource(extract=raising(BOT_CHECK), fetch=Web({OEMBED_URL: OEMBED}))
        client = TestClient(create_app(container), raise_server_exceptions=False)
        info = client.post("/api/videos/lookup", json={"url": VID}).json()
        assert info["usable"] is False and info["can_paste"] is True
        r = client.post("/api/recipes", json={"source": "video", "url": VID, "text": self.PASTED})
        assert r.status_code == 201 and r.json()["recipe"]["video"]["title"].startswith("Masala Chai")


# ---------------------------------------------------------------- pipeline + API

def video_service(tmp_path, yt=None, scheduler=None):
    service = make_service(tmp_path, scheduler=scheduler)
    service.videos = (yt or FakeYouTube()).source()
    return service


class TestPipeline:
    def test_link_to_ready_recipe(self, tmp_path):
        service = video_service(tmp_path)
        rec = service.create_video(f"https://youtu.be/{VID}?si=x")
        got = service.get(rec.recipe_id)
        assert got.status == Status.READY and got.source.value == "video"
        assert got.title == "Aloo Gobhi Curry" and got.cook_name == "Kunal Kapur"
        assert got.video.video_id == VID and got.languages == ["en-IN"]
        assert "From the video description:" in got.transcript and "What the video says:" in got.transcript
        names = [i.name for i in got.recipe.ingredients]
        assert "Potato, large (आलू)" in names, "ingredients come from the written list"
        assert any("kadhai" in s.instruction for s in got.recipe.steps)
        assert all(i.quote_verified for i in got.recipe.ingredients)
        assert set(got.timings) >= {"TRANSCRIBING", "STRUCTURING", "READY"}

    def test_bad_links_and_unusable_videos_are_refused_up_front(self, tmp_path):
        service = video_service(tmp_path)
        with pytest.raises(InvalidRequest) as e:
            service.create_video("https://vimeo.com/1")
        assert e.value.code == "BAD_VIDEO_LINK"
        service.videos = FakeYouTube(info=fake_info(live_status="is_live")).source()
        with pytest.raises(InvalidRequest) as e:
            service.create_video(VID)
        assert e.value.code == "VIDEO_NOT_USABLE"

    def test_server_without_video_support(self, tmp_path):
        service = make_service(tmp_path)
        assert service.capabilities().video is False
        with pytest.raises(InvalidRequest) as e:
            service.preview_video(VID)
        assert e.value.code == "VIDEO_UNAVAILABLE"

    def test_read_failure_is_readable_and_retryable(self, tmp_path):
        yt = FakeYouTube()
        service = video_service(tmp_path, yt=yt, scheduler=ManualScheduler())
        rec = service.create_video(VID)
        yt.info = fake_info(description="vlog")
        yt.fail_fetch = True
        service.videos._cache.clear()
        service.process_video(rec.recipe_id)
        failed = service.get(rec.recipe_id)
        assert failed.status == Status.FAILED and failed.error.code == "CAPTIONS_FAILED" and service.can_retry(failed)

        yt.info, yt.fail_fetch = fake_info(), False
        service.videos._cache.clear()
        after = service.retry(rec.recipe_id)
        assert after.status == Status.TRANSCRIBING and service.scheduler.structure_calls == []
        service.process_video(rec.recipe_id)
        assert service.get(rec.recipe_id).status == Status.READY

    def test_duplicate_processing_is_ignored(self, tmp_path):
        yt = FakeYouTube()
        service = video_service(tmp_path, yt=yt, scheduler=ManualScheduler())
        rec = service.create_video(VID)
        service.process_video(rec.recipe_id)
        service.process_video(rec.recipe_id)
        assert yt.fetched == ["u-json3"]


class TestApi:
    @pytest.fixture
    def client(self, container_factory):
        container = container_factory()
        container.service.videos = FakeYouTube().source()
        return TestClient(create_app(container), raise_server_exceptions=False)

    def test_config_lookup_and_create(self, client):
        assert client.get("/api/config").json()["video"] is True
        info = client.post("/api/videos/lookup", json={"url": f"https://www.youtube.com/watch?v={VID}"}).json()
        assert info["usable"] and info["channel"] == "Kunal Kapur" and info["thumbnail_url"]
        r = client.post("/api/recipes", json={"source": "video", "url": f"https://youtu.be/{VID}"})
        assert r.status_code == 201
        view = r.json()["recipe"]
        assert view["source"] == "video" and view["video"]["video_id"] == VID and view["status"] == "READY"

    def test_lookup_errors(self, client):
        r = client.post("/api/videos/lookup", json={"url": "not a link"})
        assert r.status_code == 422 and r.json()["code"] == "BAD_VIDEO_LINK"
        assert client.post("/api/recipes", json={"source": "video", "url": "https://vimeo.com/123"}).json()["code"] == "BAD_VIDEO_LINK"
        assert client.post("/api/recipes", json={"source": "video"}).status_code == 422

    def test_sharing_a_video_recipe_never_republishes_the_captions(self, client):
        token = client.post("/api/authors", json={"display_name": "A"}).json()["token"]
        rid = client.post("/api/recipes", json={"source": "video", "url": VID},
                          headers={"X-Andaaz-Author": token}).json()["recipe"]["recipe_id"]
        pub = client.post(f"/api/recipes/{rid}/publish", json={"share_transcript": True},
                          headers={"X-Andaaz-Author": token}).json()
        assert pub["visibility"] == "public" and pub["share_transcript"] is False
        visitor = client.get(f"/api/recipes/{rid}").json()
        assert visitor["transcript"] is None and visitor["video"]["channel"] == "Kunal Kapur", "credit stays visible"

    def test_lambda_video_action(self, tmp_path, monkeypatch):
        import andaaz.aws_handlers as h
        from conftest import make_community

        from andaaz.container import Container
        from andaaz.settings import Settings

        service = video_service(tmp_path, scheduler=ManualScheduler())
        monkeypatch.setattr(h, "_container", Container(settings=Settings(), service=service,
                                                       community=make_community(tmp_path, service)))
        rec = service.create_video(VID)
        h.structure_handler({"action": "video", "recipe_id": rec.recipe_id}, None)
        assert service.get(rec.recipe_id).status == Status.READY

    def test_combined_text_order(self):
        from andaaz.video import VideoContent, VideoInfo

        c = VideoContent(info=VideoInfo(video_id=VID, url="u", title="t"), captions="said", recipe_text="written")
        assert combined_text(c) == "From the video description:\nwritten\n\nWhat the video says:\nsaid"
