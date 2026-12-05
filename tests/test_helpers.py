from models.schemas import VideoInfo
from utils.helpers import (
    clean_transcript,
    combine_descriptions,
    combine_transcripts,
    content_to_text,
    format_views,
    normalize_topic,
    parse_iso8601_duration,
    slugify,
    topic_key,
    truncate,
)


def test_clean_transcript_removes_noise():
    raw = "[Music] Hello &amp; welcome >> to   the\n course (Applause) [Inaudible]"
    assert clean_transcript(raw) == "Hello & welcome to the course"


def test_normalize_and_key():
    assert normalize_topic("  Kubernetes   Basics ") == "Kubernetes Basics"
    assert topic_key("  KUBERNETES ") == topic_key("kubernetes")


def test_slugify():
    assert slugify("Intro to C++ & Go!") == "intro-to-c-go"
    assert slugify("???") == "topic"


def test_truncate():
    assert truncate("short", 10) == "short"
    assert truncate("alpha beta gamma delta", 12).endswith("[truncated]")


def test_parse_duration():
    assert parse_iso8601_duration("PT1H2M3S") == "1:02:03"
    assert parse_iso8601_duration("PT5M9S") == "5:09"
    assert parse_iso8601_duration("PT45S") == "0:45"
    assert parse_iso8601_duration("garbage") == ""


def test_format_views():
    assert format_views(None) == "n/a"
    assert format_views(950) == "950"
    assert format_views(12_500) == "12.5K"
    assert format_views(3_400_000) == "3.4M"


def test_combine_transcripts_skips_missing(sample_videos):
    text = combine_transcripts(sample_videos, {"vid2": "second transcript"}, 1000)
    assert "Video 2" in text and "second transcript" in text
    assert "Video 1" not in text


def test_combine_descriptions(sample_videos):
    sample_videos.append(
        VideoInfo(video_id="x", title="No desc", channel="c", url="u", description="  ")
    )
    text = combine_descriptions(sample_videos, 1000)
    assert "Description 1" in text and "No desc" not in text


def test_content_to_text():
    assert content_to_text("plain") == "plain"
    assert content_to_text([{"type": "text", "text": "a"}, "b", {"type": "image"}]) == "ab"
