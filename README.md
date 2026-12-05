# 🎓 YouTube Learning Agent

![CI](https://github.com/<your-org>/youtube-learning-agent/actions/workflows/ci.yml/badge.svg)

An agentic AI application that turns any topic into a complete **learning pack**: top YouTube
videos, transcript-based summary, a four-level roadmap, a 10-question quiz and a markdown
study guide. It is built with **LangGraph**, **LangChain + Gemini 2.0 Flash**, the
**YouTube Data API v3**, **Streamlit** and **Pydantic**.

## Features

- **Conditional LangGraph workflow**: cache short-circuit, quiz skipping, degraded mode and a failure handler
- **Memory node**: saved learning packs are served instantly on repeat topics; past topics feed the planner; quiz scores and roadmap progress persist
- **Retry node** for transient transcript failures, with exponential backoff and a bounded retry budget; permanent failures (captions disabled) are never retried
- **Graceful degradation**: if no transcripts exist, the run falls back to video descriptions and tells the user
- **Observability**: LangSmith traces for every node, tool and LLM call, plus structured logs with per-node latency (`logs/app.log`) and an in-app execution trace
- **Streamlit UI** with live per-node progress, six tabs, quiz grading, progress tracker, session history, and markdown/JSON exports
- **Quality gates**: pytest suite (fully mocked, no network), ruff lint, GitHub Actions CI and a Docker image

## Architecture

```mermaid
flowchart TD
    START(["START"]) --> ML["memory_load<br/>Memory node: read cache and history"]

    ML -->|"cache hit"| FIN(["END"])
    ML -->|"cache miss"| PL["planner_agent<br/>execution plan JSON"]
    ML -->|"error"| HF["handle_failure"]

    PL -->|"ok"| YS["youtube_search<br/>YouTube Data API v3"]
    PL -->|"error"| HF

    YS -->|"videos found"| TF["transcript_fetch<br/>youtube-transcript-api"]
    YS -->|"no videos / API error"| HF

    TF -->|"transient failures and retries left"| RT["retry_transcripts<br/>exponential backoff"]
    RT --> TF
    TF -->|"transcripts or descriptions available"| SU["summarizer_agent"]
    TF -->|"nothing usable"| HF

    SU -->|"ok"| RM["roadmap_agent"]
    SU -->|"error"| HF

    RM -->|"plan.include_quiz"| QZ["quiz_agent"]
    RM -->|"quiz skipped"| SG["study_guide_agent"]
    RM -->|"error"| HF

    QZ -->|"ok"| SG
    QZ -->|"error"| HF

    SG -->|"ok"| MS["memory_save<br/>Memory node: persist pack"]
    SG -->|"error"| HF

    MS --> FIN
    HF --> FIN

    classDef agent fill:#e8f0fe,stroke:#4285f4,color:#111;
    classDef tool fill:#fef7e0,stroke:#f9ab00,color:#111;
    classDef memory fill:#e6f4ea,stroke:#34a853,color:#111;
    classDef fail fill:#fce8e6,stroke:#ea4335,color:#111;
    class PL,SU,RM,QZ,SG agent;
    class YS,TF,RT tool;
    class ML,MS memory;
    class HF fail;
```

See [docs/architecture.md](docs/architecture.md) for the routing table and the observability diagram.

## Agent workflow

| Node | Type | What it does |
| --- | --- | --- |
| `memory_load` | memory | Normalises the topic, loads recent topics, returns a cached pack when fresh |
| `planner_agent` | agent | Produces a structured plan: search query, objectives, focus areas, `include_quiz` |
| `youtube_search` | tool | Top 5 videos plus metadata (channel, views, duration, description) |
| `transcript_fetch` | tool | Fetches and cleans transcripts, classifying failures as permanent or transient |
| `retry_transcripts` | retry | Backs off and loops back to `transcript_fetch` for transient failures |
| `summarizer_agent` | agent | Executive summary, key concepts, applications, interview questions |
| `roadmap_agent` | agent | Beginner, Intermediate, Advanced, Expert with concepts, goals and sequence |
| `quiz_agent` | agent | 10 MCQs with four options, the answer and an explanation |
| `study_guide_agent` | agent | Final markdown study guide |
| `memory_save` | memory | Persists the finished pack |
| `handle_failure` | terminal | Reports an unrecoverable error to the UI |

## Screenshots

> Add screenshots here after your first run.
>
> `docs/screenshots/home.png` · `docs/screenshots/quiz.png` · `docs/screenshots/study-guide.png`

## Installation

```bash
git clone https://github.com/<your-org>/youtube-learning-agent.git
cd youtube-learning-agent
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Requires Python 3.11+.

## Configuration

```bash
cp .env.example .env
```

| Variable | Required | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | yes | Google AI Studio key |
| `YOUTUBE_API_KEY` | yes | YouTube Data API v3 key (enable the API in Google Cloud) |
| `GEMINI_MODEL` | no | Defaults to `gemini-3.8-flash`; change it if Google retires or renames the model |
| `LANGSMITH_TRACING` | no | `true` to send traces (also needs `LANGSMITH_API_KEY`) |
| `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT` | no | LangSmith credentials and project name |
| `MEMORY_PATH`, `MEMORY_TTL_DAYS` | no | Memory file location and cache lifetime (`0` disables caching) |
| `MAX_TRANSCRIPT_RETRIES`, `RETRY_BACKOFF_SECONDS` | no | Retry-node budget and base delay |

Secrets are only read from the environment or `.env`; nothing is hardcoded.

## Running locally

```bash
streamlit run app.py
```

### Docker

```bash
cp .env.example .env            # fill in your keys
docker compose up --build       # http://localhost:8501
```

or without Compose:

```bash
docker build -t youtube-learning-agent .
docker run --rm -p 8501:8501 --env-file .env \
  -v agent-data:/app/data -v agent-logs:/app/logs youtube-learning-agent
```

The image runs as a non-root user and exposes a health check on `/_stcore/health`.

## Testing

```bash
pip install -r requirements-dev.txt
pytest --cov=.
ruff check .
```

Tests mock the YouTube API, the transcript API and Gemini, so they run offline and need no
keys. They cover the routing functions, the retry loop (recovery and budget exhaustion),
degraded mode, cache hits, failure routing, quiz skipping and the memory store.

## CI

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:
**lint** (ruff), **tests** (Python 3.11 and 3.12 with coverage), then a **Docker build** with a smoke test
that compiles the graph inside the image.

## Observability with LangSmith

```bash
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=ls__...
LANGSMITH_PROJECT=youtube-learning-agent
```

Each run appears as `youtube_learning_agent`, tagged with the model and carrying the topic as
metadata. Child spans are created for each node (`@instrumented`), tool call and Gemini call.
Without LangSmith, the **Run Details** tab and `logs/app.log` show the same node, latency and
error information.

## Project structure

```
app.py                  Streamlit UI
agents/                 planner, summarizer, roadmap, quiz, study guide (+ base LLM helpers)
tools/                  youtube_search, transcript_fetcher
graph/                  workflow.py (graph), nodes.py (memory/tool/retry nodes), routing.py
memory/                 JSON-backed MemoryStore
models/                 state.py (workflow state), schemas.py (domain models)
config/ utils/          settings, logging, helpers, observability
tests/                  pytest suite
docs/architecture.md    Mermaid diagrams and routing table
```

## Future enhancements

- Swap the JSON memory for SQLite or Redis and add per-user profiles
- Parallel transcript fetching and map-reduce summarisation for very long videos
- Use the learner's quiz history to adapt roadmap difficulty
- Spaced-repetition flashcards and Anki export
- Proxy support for transcript fetching on cloud hosts, where YouTube often blocks requests
- LangSmith datasets and evaluators for summary and quiz quality
