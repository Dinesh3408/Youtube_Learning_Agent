import json
from datetime import UTC, datetime, timedelta

from memory.store import MemoryStore


def test_roundtrip_is_case_insensitive(tmp_path):
    store = MemoryStore(tmp_path / "m.json")
    store.save_topic("Kubernetes", {"study_guide": "x"})
    assert store.get_topic("  kubernetes ", ttl_days=7) == {"study_guide": "x"}
    assert store.get_topic("docker", ttl_days=7) is None


def test_ttl_disabled_and_expired(tmp_path):
    path = tmp_path / "m.json"
    store = MemoryStore(path)
    store.save_topic("Go", {"a": 1})
    assert store.get_topic("Go", ttl_days=0) is None  # caching disabled

    data = json.loads(path.read_text())
    old = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    data["topics"]["go"]["saved_at"] = old
    path.write_text(json.dumps(data))
    assert store.get_topic("Go", ttl_days=7) is None  # expired
    assert store.get_topic("Go", ttl_days=60) == {"a": 1}


def test_recent_topics_newest_first(tmp_path):
    store = MemoryStore(tmp_path / "m.json")
    for name in ["A", "B", "C"]:
        store.save_topic(name, {})
    assert store.recent_topics(2) == ["C", "B"]


def test_delete_topic(tmp_path):
    store = MemoryStore(tmp_path / "m.json")
    store.save_topic("A", {})
    assert store.delete_topic("a") is True
    assert store.delete_topic("a") is False


def test_progress_and_scores(tmp_path):
    store = MemoryStore(tmp_path / "m.json")
    store.set_progress("Rust", "Beginner::ownership", True)
    store.set_progress("Rust", "Beginner::traits", False)
    assert store.get_progress("rust") == {"Beginner::ownership": True, "Beginner::traits": False}
    store.record_quiz_score("Rust", 7, 10)
    assert store.get_quiz_scores("RUST")[0]["score"] == 7


def test_corrupt_file_is_recovered(tmp_path):
    path = tmp_path / "m.json"
    path.write_text("{not json")
    store = MemoryStore(path)
    assert store.list_topics() == []
    store.save_topic("A", {})  # can write again
    assert store.recent_topics() == ["A"]
