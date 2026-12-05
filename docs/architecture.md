# Architecture

The workflow is a LangGraph `StateGraph` over a typed Pydantic state (`models/state.py`).
Solid arrows are unconditional edges; labelled arrows are **conditional routes**
(`graph/routing.py`). Every node is wrapped by `@instrumented`, which logs latency, records
an execution trace and opens a LangSmith span.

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

## Routing rules

| Router | Decision |
| --- | --- |
| `route_after_memory` | `cache_hit` to END, `fail` on empty topic, otherwise `planner` |
| `route_after_search` | `fail` if the API errored or returned nothing, otherwise `transcripts` |
| `route_after_transcripts` | `retry` while transient failures remain and `retry_count < MAX_TRANSCRIPT_RETRIES`; `summarize` if any transcript or video description exists (degraded mode); otherwise `fail` |
| `route_after_roadmap` | skips `quiz_agent` when the planner set `include_quiz=false` |
| `route_on_error` | guards every other hop: `fail` as soon as a node sets `fatal_error` |

## Observability

```mermaid
flowchart LR
    UI["Streamlit run"] -->|"run_name, tags, metadata"| G["LangGraph run"]
    G --> N["Node span<br/>@instrumented / langsmith.traceable"]
    N --> L["Gemini call<br/>auto-traced by LangChain"]
    N --> T["Tool call<br/>run_type=tool"]
    N --> F["logs/app.log<br/>latency, errors"]
    G --> LS[("LangSmith project")]
    N --> LS
    L --> LS
    T --> LS
```
