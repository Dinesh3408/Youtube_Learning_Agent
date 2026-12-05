"""Streamlit front-end for the YouTube Learning Agent."""

import uuid

import streamlit as st

from config.settings import get_settings
from graph.workflow import EXPECTED_STEPS, NODE_LABELS, run_workflow
from memory.store import get_memory_store
from models.schemas import QuizSet
from models.state import WorkflowState
from utils.helpers import format_views, slugify
from utils.observability import configure_observability

st.set_page_config(page_title="YouTube Learning Agent", page_icon="🎓", layout="wide")

settings = get_settings()
tracing_enabled = configure_observability()
store = get_memory_store()

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; max-width: 1200px;}
    .hero {padding: 1.2rem 1.5rem; border-radius: 14px; margin-bottom: 1rem;
           background: linear-gradient(120deg, #ff4b4b22, #6c5ce722);}
    .hero h1 {margin: 0; font-size: 2.1rem;}
    .hero p {margin: .3rem 0 0 0; opacity: .8;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.session_state.setdefault("history", [])
st.session_state.setdefault("current", None)
st.session_state.setdefault("run_id", "init")


# ------------------------------------------------------------------ callbacks --
def queue_topic(topic: str) -> None:
    st.session_state["topic_input"] = topic
    st.session_state["autorun"] = True


def restore_run(index: int) -> None:
    entry = st.session_state["history"][index]
    st.session_state["current"] = entry["state"]
    st.session_state["run_id"] = entry["run_id"]
    st.session_state["topic_input"] = entry["topic"]


def toggle_progress(topic: str, item_id: str, widget_key: str) -> None:
    store.set_progress(topic, item_id, st.session_state[widget_key])


# -------------------------------------------------------------------- sidebar --
with st.sidebar:
    st.header("⚙️ Settings")
    for key in ("GEMINI_API_KEY", "YOUTUBE_API_KEY"):
        present = key not in settings.missing_keys()
        st.write(("✅" if present else "❌") + f" `{key}`")
    st.write(("✅" if tracing_enabled else "⚪") + " LangSmith tracing")
    st.caption(f"Model: `{settings.gemini_model}`")
    force_refresh = st.toggle("Ignore saved results", help="Skip the memory cache and re-run.")

    st.divider()
    st.subheader("🕑 Session history")
    history = st.session_state["history"]
    if not history:
        st.caption("No runs yet in this session.")
    for i, entry in enumerate(reversed(history)):
        real_index = len(history) - 1 - i
        st.button(f"📘 {entry['topic']}", key=f"hist_{real_index}", on_click=restore_run,
                  args=(real_index,), width="stretch")

    st.divider()
    st.subheader("🧠 Saved topics")
    saved = store.list_topics()
    if not saved:
        st.caption("Generated packs are remembered here.")
    for i, item in enumerate(saved[:8]):
        st.button(f"💾 {item['topic']}", key=f"saved_{i}", on_click=queue_topic,
                  args=(item["topic"],), width="stretch")


# ----------------------------------------------------------------- generation --
def generate(topic: str, refresh: bool) -> WorkflowState | None:
    progress = st.progress(0.0, text="Starting…")
    done = 0
    with st.status("Running the learning agent…", expanded=True) as status:

        def on_update(node: str, _update: dict) -> None:
            nonlocal done
            done += 1
            label = NODE_LABELS.get(node, node)
            status.write(f"✅ {label}")
            progress.progress(min(done / EXPECTED_STEPS, 1.0), text=label)

        try:
            final = run_workflow(topic, refresh, on_update)
        except Exception as exc:  # last-resort guard; nodes already convert errors
            status.update(label="The workflow crashed", state="error")
            st.error(f"Unexpected error: {exc}")
            return None
        if final.fatal_error:
            status.update(label="Finished with errors", state="error")
        else:
            label = "Loaded from memory" if final.cache_hit else "Learning pack ready"
            status.update(label=f"{label} 🎉", state="complete", expanded=False)
    progress.empty()
    return final


# ------------------------------------------------------------------ renderers --
def render_videos(state: WorkflowState) -> None:
    if not state.videos:
        st.info("No videos available.")
    for i, video in enumerate(state.videos, start=1):
        left, right = st.columns([1, 3])
        with left:
            st.image(video.thumbnail_url, width=260)
        with right:
            st.markdown(f"### {i}. [{video.title}]({video.url})")
            st.caption(
                f"📺 {video.channel}  ·  👁 {format_views(video.views)} views  ·  "
                f"⏱ {video.duration or 'n/a'}"
            )
            if video.video_id in state.transcripts:
                st.success("Transcript analysed", icon="📝")
            else:
                st.warning("No transcript – metadata only", icon="⚠️")
        st.divider()


def render_summary(state: WorkflowState) -> None:
    summary = state.summary
    if not summary:
        st.info("No summary available.")
        return
    st.subheader("Executive summary")
    st.write(summary.executive_summary)
    st.subheader("Key concepts")
    for concept in summary.key_concepts:
        st.markdown(f"- **{concept.name}** — {concept.explanation}")
    st.subheader("Practical applications")
    for app_item in summary.practical_applications:
        st.markdown(f"- {app_item}")
    st.subheader("Common interview questions")
    for qa in summary.interview_questions:
        with st.expander(qa.question):
            st.write(qa.answer)


def render_roadmap(state: WorkflowState) -> None:
    if not state.roadmap:
        st.info("No roadmap available.")
        return
    progress = store.get_progress(state.topic)
    items = [
        f"{lvl.level}::{concept}" for lvl in state.roadmap.levels for concept in lvl.concepts
    ]
    done = sum(1 for item in items if progress.get(item))
    st.progress(done / len(items) if items else 0.0, text=f"Progress: {done}/{len(items)} concepts")
    icons = {"Beginner": "🌱", "Intermediate": "🌿", "Advanced": "🌳", "Expert": "🚀"}
    for lvl in state.roadmap.levels:
        with st.expander(f"{icons.get(lvl.level.title(), '📍')} {lvl.level}", expanded=True):
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("**Concepts** (tick when learned)")
                for n, concept in enumerate(lvl.concepts):
                    item_id = f"{lvl.level}::{concept}"
                    widget_key = f"prog_{st.session_state['run_id']}_{lvl.level}_{n}"
                    st.checkbox(concept, value=progress.get(item_id, False), key=widget_key,
                                on_change=toggle_progress,
                                args=(state.topic, item_id, widget_key))
            with col_b:
                st.markdown("**Learning goals**")
                for goal in lvl.learning_goals:
                    st.markdown(f"- {goal}")
            st.markdown("**Recommended sequence**")
            for step, text in enumerate(lvl.recommended_sequence, start=1):
                st.markdown(f"{step}. {text}")


def render_quiz(state: WorkflowState) -> None:
    quiz: QuizSet | None = state.quiz
    if not quiz:
        st.info("No quiz was generated for this run.")
        return
    run_id = st.session_state["run_id"]
    for i, question in enumerate(quiz.questions, start=1):
        st.markdown(f"**Q{i}. {question.question}**")
        st.radio("Answer", [f"{'ABCD'[n]}. {opt}" for n, opt in enumerate(question.options)],
                 index=None, key=f"quiz_{run_id}_{i}", label_visibility="collapsed")

    result_key = f"quiz_result_{run_id}"
    if st.button("Check answers", type="primary", key=f"check_{run_id}"):
        score, details = 0, []
        for i, question in enumerate(quiz.questions, start=1):
            choice = st.session_state.get(f"quiz_{run_id}_{i}")
            correct = choice is not None and choice[0] == question.correct_answer
            score += int(correct)
            details.append((i, question, choice, correct))
        store.record_quiz_score(state.topic, score, len(quiz.questions))
        st.session_state[result_key] = (score, details)

    if result_key in st.session_state:
        score, details = st.session_state[result_key]
        st.success(f"Score: {score}/{len(quiz.questions)}")
        for i, question, choice, correct in details:
            icon = "✅" if correct else "❌"
            with st.expander(f"{icon} Q{i}: {question.question}"):
                st.write(f"Your answer: {choice or 'not answered'}")
                right = f"{question.correct_answer}. {question.options[question.correct_index]}"
                st.write(f"Correct answer: **{right}**")
                st.info(question.explanation)
    scores = store.get_quiz_scores(state.topic)
    if scores:
        best = max(s["score"] for s in scores)
        st.caption(f"Attempts: {len(scores)} · Best score: {best}/{scores[-1]['total']}")
    st.download_button("⬇️ Export quiz as JSON", quiz.model_dump_json(indent=2),
                       file_name=f"{slugify(state.topic)}_quiz.json", mime="application/json")


def render_study_guide(state: WorkflowState) -> None:
    if not state.study_guide:
        st.info("No study guide available.")
        return
    st.download_button("⬇️ Download study guide (.md)", state.study_guide,
                       file_name=f"{slugify(state.topic)}_study_guide.md", mime="text/markdown")
    st.markdown(state.study_guide)


def render_run_details(state: WorkflowState) -> None:
    cols = st.columns(4)
    cols[0].metric("Memory", "cache hit" if state.cache_hit else "fresh run")
    cols[1].metric("Transcript retries", state.retry_count)
    cols[2].metric("Transcripts", f"{len(state.transcripts)}/{len(state.videos)}")
    cols[3].metric("Source", state.transcript_source or "n/a")
    for warning in state.warnings:
        st.warning(warning)
    for error in state.errors:
        st.error(error)
    st.subheader("Execution trace")
    st.dataframe(
        [{"node": t.node, "status": t.status, "latency_ms": t.duration_ms, "detail": t.detail}
         for t in state.execution_trace],
        width="stretch", hide_index=True,
    )
    if tracing_enabled:
        st.caption(f"Full traces are in LangSmith project `{settings.langsmith_project}`.")
    else:
        st.caption("Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY to enable LangSmith traces.")


def render_results(state: WorkflowState) -> None:
    if state.fatal_error:
        st.error(state.fatal_error)
    tabs = st.tabs(["🎬 Video Recommendations", "📝 Summary", "🗺️ Roadmap", "🧪 Quiz",
                    "📚 Study Guide", "🔍 Run Details"])
    for tab, renderer in zip(
        tabs,
        [render_videos, render_summary, render_roadmap, render_quiz, render_study_guide,
         render_run_details],
        strict=True,
    ):
        with tab:
            renderer(state)


# ----------------------------------------------------------------------- main --
st.markdown(
    '<div class="hero"><h1>🎓 YouTube Learning Agent</h1>'
    "<p>Enter a topic and get videos, a summary, a roadmap, a quiz and a study guide.</p></div>",
    unsafe_allow_html=True,
)
topic_input = st.text_input("What do you want to learn?", key="topic_input",
                            placeholder="e.g. Kubernetes")
clicked = st.button("Generate Learning Pack", type="primary")
autorun = st.session_state.pop("autorun", False)

if clicked or autorun:
    if not topic_input.strip():
        st.warning("Please enter a topic first.")
    elif settings.missing_keys():
        st.error("Missing configuration: " + ", ".join(settings.missing_keys())
                 + ". Add them to your .env file.")
    else:
        result = generate(topic_input.strip(), force_refresh)
        if result is not None:
            st.session_state["current"] = result
            st.session_state["run_id"] = uuid.uuid4().hex[:8]
            if result.completed:
                st.session_state["history"].append(
                    {"topic": result.topic, "state": result, "run_id": st.session_state["run_id"]}
                )
                st.session_state["history"] = st.session_state["history"][-10:]

if st.session_state["current"] is not None:
    render_results(st.session_state["current"])
