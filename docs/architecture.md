# Architecture

## The whole system

```mermaid
flowchart TB
    subgraph prepare [Preparing documents: make ingest]
        PDF[Government PDFs] --> X[Extract text and tables, page by page]
        X --> S[Split into passages, never across a page]
        S --> E[Turn into vectors on the CPU]
    end
    E --> DB[(Postgres with pgvector)]
    subgraph answer [Answering a question]
        WEB[Streamlit page] -->|POST /ask| API[FastAPI service]
    end
    API <-->|search| DB
    API -->|question and 5 passages| GEM[Gemini]
    REC[Recorded answers] -.->|when there is no key| API
```

The web page only talks to the API. Only `store.py` contains SQL, and only `model.py` calls Gemini.

## One question, step by step

```mermaid
sequenceDiagram
    actor User
    participant Web as Web page
    participant API
    participant DB as Postgres
    participant Gemini
    User->>Web: Question
    Web->>API: POST /ask
    API->>DB: Search by meaning and by words
    DB-->>API: Up to 20 passages from each
    API->>API: Merge the lists, keep the best 5
    alt Nothing is close enough
        API-->>Web: Early refusal, Gemini is not called
    else
        API->>Gemini: Question and 5 passages
        Gemini-->>API: Quotes, answer and status
        API->>API: Check every passage ID and quote
        opt A check fails
            API->>Gemini: Try again, with the problems listed
            Gemini-->>API: New reply, checked again
        end
        alt Not covered, or the checks failed twice
            API-->>Web: Refusal with the documents searched
        else
            API-->>Web: Answer with pages, quotes and links
        end
    end
    API->>DB: Log the outcome, without the question text
    Web-->>User: Result
```

If Gemini is unavailable or its daily limit is reached, the API returns the five passages and a clear message.
It never returns an answer without a checked citation.

## The tables

```mermaid
erDiagram
    documents ||--o{ chunks : "is split into"
    documents |o--o{ documents : "is replaced by"
    documents {
        text doc_id PK
        text title
        text publisher
        text source_url
        text sha256
        date effective_date
        text replaced_by FK
    }
    chunks {
        text chunk_id PK
        text doc_id FK
        int page
        text heading
        text text
        vector embedding
        tsvector search_text
    }
    question_log {
        uuid request_id PK
        timestamptz asked_at
        text status
        text refusal_reason
        text[] chunk_ids
        text model
        int input_tokens
        int output_tokens
        int search_ms
        int model_ms
    }
```

- Search only reads documents whose `replaced_by` is empty, so an old version can never be used in an answer.
- `question_log` has no link to a person and no question text.

## A code change

```mermaid
flowchart LR
    P[Push or pull request] --> S[Install, download PDFs]
    S --> L[Code checks]
    L --> T[Unit and integration tests, with a real Postgres]
    T -->|all pass| OK[Green]
    T -->|any fail| NO[Red]
    subgraph local [On the developer's computer]
        C[Prompt, model or passages changed] --> F{Does the recording's fingerprint still match?}
        F -->|yes| R[Replay the answer]
        F -->|no| O[Stop: run make record-demo]
    end
```

CI does not score answers yet. The scoring code is in `evals/score.py`. Adding it to CI needs one saved live run
to compare with.
