import pytest
import requests

from tools import youtube_search as ys
from tools.youtube_search import YouTubeSearchError, search_youtube


class FakeResponse:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload or {}, text

    def json(self):
        return self._payload


SEARCH_OK = {"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}, {"id": {}}]}
VIDEOS_OK = {
    "items": [
        {
            "id": "b",
            "snippet": {"title": "B", "channelTitle": "CB", "description": "db"},
            "statistics": {"viewCount": "42"},
            "contentDetails": {"duration": "PT1H1M1S"},
        },
        {
            "id": "a",
            "snippet": {"title": "A", "channelTitle": "CA"},
            "statistics": {},
            "contentDetails": {"duration": "PT3M"},
        },
    ]
}


def _router(monkeypatch, handler):
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(url)
        return handler(url, len(calls))

    monkeypatch.setattr(ys.requests, "get", fake_get)
    return calls


def test_search_returns_ordered_enriched_videos(monkeypatch):
    def handler(url, _n):
        return FakeResponse(payload=SEARCH_OK if url == ys.SEARCH_URL else VIDEOS_OK)

    _router(monkeypatch, handler)
    videos = search_youtube("kubernetes", query="k8s course")
    assert [v.video_id for v in videos] == ["a", "b"]  # search order is preserved
    assert videos[0].views is None and videos[0].duration == "3:00"
    assert videos[1].views == 42 and videos[1].duration == "1:01:01"
    assert videos[1].url.endswith("watch?v=b")


def test_search_limits_to_top_n(monkeypatch):
    many = {"items": [{"id": {"videoId": str(i)}} for i in range(9)]}

    def handler(url, _n):
        return FakeResponse(payload=many if url == ys.SEARCH_URL else {"items": []})

    _router(monkeypatch, handler)
    assert search_youtube("x", max_results=5) == []  # no metadata -> nothing usable


def test_empty_search_returns_empty_list(monkeypatch):
    calls = _router(monkeypatch, lambda url, n: FakeResponse(payload={"items": []}))
    assert search_youtube("nothing") == []
    assert len(calls) == 1  # no metadata call when there are no ids


def test_missing_key_raises(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "")
    from config.settings import get_settings

    get_settings.cache_clear()
    with pytest.raises(YouTubeSearchError, match="YOUTUBE_API_KEY"):
        search_youtube("x")


def test_client_error_is_not_retried(monkeypatch):
    payload = {"error": {"message": "quota exceeded"}}
    calls = _router(monkeypatch, lambda url, n: FakeResponse(403, payload))
    with pytest.raises(YouTubeSearchError, match="quota exceeded") as info:
        search_youtube("x")
    assert len(calls) == 1
    assert "test-youtube-key" not in str(info.value)


def test_server_error_is_retried_then_succeeds(monkeypatch):
    def handler(url, n):
        if n == 1:
            return FakeResponse(503)
        return FakeResponse(payload=SEARCH_OK if url == ys.SEARCH_URL else VIDEOS_OK)

    calls = _router(monkeypatch, handler)
    assert len(search_youtube("x")) == 2
    assert len(calls) == 3  # 503, search ok, videos ok


def test_network_failure_exhausts_retries(monkeypatch):
    def boom(url, params=None, timeout=None):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(ys.requests, "get", boom)
    with pytest.raises(YouTubeSearchError, match="after 3 attempts"):
        search_youtube("x")
