import os

from config.settings import get_settings
from models.state import WorkflowState
from utils.observability import build_run_config, configure_observability, instrumented


def test_tracing_off_by_default():
    assert configure_observability() is False
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_tracing_enabled_with_key(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-key")
    monkeypatch.setenv("LANGSMITH_PROJECT", "proj")
    get_settings.cache_clear()
    try:
        assert configure_observability() is True
        assert os.environ["LANGSMITH_PROJECT"] == "proj"
    finally:
        os.environ["LANGSMITH_TRACING"] = "false"  # keep other tests offline


def test_tracing_requires_key(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    get_settings.cache_clear()
    assert configure_observability() is False
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_run_config_has_tags_and_metadata():
    config = build_run_config("Rust", force_refresh=True)
    assert config["metadata"] == {"topic": "Rust", "force_refresh": True}
    assert "youtube-learning-agent" in config["tags"]


def test_instrumented_records_trace():
    @instrumented("demo")
    def node(state):
        return {"study_guide": "hi"}

    update = node(WorkflowState(topic="t"))
    assert update["study_guide"] == "hi"
    entry = update["execution_trace"][-1]
    assert entry.node == "demo" and entry.status == "ok" and entry.duration_ms >= 0


def test_instrumented_converts_exceptions_to_fatal_error():
    @instrumented("explode")
    def node(state):
        raise ValueError("bad thing")

    update = node(WorkflowState(topic="t"))
    assert "bad thing" in update["fatal_error"]
    assert update["errors"] == [update["fatal_error"]]
    assert update["execution_trace"][-1].status == "error"
