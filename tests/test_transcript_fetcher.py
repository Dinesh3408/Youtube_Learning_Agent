import pytest
from youtube_transcript_api import TranscriptsDisabled, VideoUnavailable

from tools import transcript_fetcher as tf


class FakeFetched:
    def __init__(self, texts):
        self._texts = texts

    def to_raw_data(self):
        return [{"text": t, "start": 0, "duration": 1} for t in self._texts]


def install_api(monkeypatch, behaviour):
    calls = {"n": 0}

    class FakeApi:
        def fetch(self, video_id, languages=None):
            calls["n"] += 1
            return behaviour(calls["n"])

    monkeypatch.setattr(tf, "YouTubeTranscriptApi", FakeApi)
    return calls


def test_success_is_cleaned(monkeypatch):
    install_api(monkeypatch, lambda n: FakeFetched(["[Music]", "Hello", "world"]))
    result = tf.fetch_transcript("abc")
    assert result.status == tf.STATUS_OK and result.text == "Hello world"


@pytest.mark.parametrize("exc", [TranscriptsDisabled("abc"), VideoUnavailable("abc")])
def test_permanent_errors_are_not_retried(monkeypatch, exc):
    def behaviour(n):
        raise exc

    calls = install_api(monkeypatch, behaviour)
    result = tf.fetch_transcript("abc")
    assert result.status == tf.STATUS_UNAVAILABLE
    assert calls["n"] == 1


def test_transient_error_retries_in_call_then_reports(monkeypatch):
    def behaviour(n):
        raise RuntimeError("blocked")

    calls = install_api(monkeypatch, behaviour)
    result = tf.fetch_transcript("abc")
    assert result.status == tf.STATUS_TRANSIENT and "blocked" in result.error
    assert calls["n"] == 2  # transcript_attempts_per_call default


def test_transient_error_recovers_in_call(monkeypatch):
    def behaviour(n):
        if n == 1:
            raise RuntimeError("blip")
        return FakeFetched(["ok"])

    install_api(monkeypatch, behaviour)
    assert tf.fetch_transcript("abc").status == tf.STATUS_OK


def test_empty_transcript_is_unavailable(monkeypatch):
    install_api(monkeypatch, lambda n: FakeFetched(["[Music]"]))
    assert tf.fetch_transcript("abc").status == tf.STATUS_UNAVAILABLE
