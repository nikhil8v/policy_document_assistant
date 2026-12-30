# Policy document assistant

Answers questions about Indian government insurance and pension schemes, shows the exact page and quote
behind every answer, and says so when the documents do not cover a question.

[![CI](https://github.com/nikhil8v/policy_document_assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/nikhil8v/policy_document_assistant/actions/workflows/ci.yml)

| An answer, with its source | A refusal |
|---|---|
| ![An answer with a quote and page number](docs/images/answer.png) | ![A refusal that lists the documents searched](docs/images/refusal.png) |

## The problem

Scheme rules sit in long PDFs. One crop insurance guideline alone has 213 pages. A person, or the bank worker
helping them, needs to know who qualifies, what is covered and how to claim. A confident wrong answer can cost
someone a claim, so this app would rather refuse than guess.

## Key features

- Every answer shows the document, the exact page and a quote that code has checked.
- Refuses when the documents do not cover a question, instead of guessing.
- Merges vector search and word search, both in PostgreSQL.
- Shows the closest passages if Gemini is unavailable.
- Runs a demo from recorded answers, with no API key.

## Technology stack

| Area | Tools |
|---|---|
| Language | Python 3.12, SQL |
| Database and search | PostgreSQL with pgvector, fastembed |
| Model | Gemini API |
| API and web page | FastAPI, Pydantic, Streamlit |
| PDF reading | pdfplumber |
| Quality and packaging | pytest, Ruff, GitHub Actions, uv, Docker Compose |

No LangChain or LlamaIndex: every step is plain code you can read.

## Results

Measured on 31 December 2026 with `gemini-3.5-flash-lite`.

| What was measured | Result | Based on |
|---|---|---|
| Right page in the top 5 search results | 9 of 10 | 10 development questions |
| Right row found in a 23-row pension table | 226 of 226 | Generated questions |
| Development questions handled correctly, live | 14 of 15 | 10 answerable, 5 not covered |
| Answer accuracy on the 50 separate test questions | **Not measured yet** | |

The development questions were used to tune the app, so the first three rows are **not** an accuracy score.
The 50 test questions are written and checked by hand, and the scoring code is ready.
[How it was evaluated](docs/evaluation.md)

## How it works

```mermaid
flowchart LR
    Q[Question] --> V[Search by meaning]
    Q --> W[Search by words]
    V --> M[Merge, keep best 5 passages]
    W --> M
    M -->|too weak| R[Refuse]
    M --> G[Gemini answers with quotes]
    G --> C{Code checks every quote}
    C -->|all found| A[Answer with page and link]
    C -->|not found: retry once| G
    C -->|still not found| R
    G -->|not covered| R
```

More diagrams: [docs/architecture.md](docs/architecture.md)

**How citations are checked.** The model returns the ID of a passage and an exact quote. Code then confirms
that the passage was one of the five supplied and that the quote is in it. Titles, page numbers and links come
from the database, never from the model. This proves that a quote is real. It does not prove that the model
understood it.

**When it refuses.** Search finds nothing close enough, the model says the passages do not answer the question,
or a quote fails the check twice. If Gemini is unavailable, the app shows the closest passages instead of an
answer.

## Quick start

You need [uv](https://docs.astral.sh/uv/), `make` and Docker with Compose. No API key is needed.

```bash
git clone https://github.com/nikhil8v/policy_document_assistant.git
cd policy_document_assistant
make setup
make demo
```

Open http://localhost:8501 and pick an example question. The first run downloads about 15 MB of PDFs and an
embedding model, then takes several minutes to prepare the documents. Later runs reuse that work.

- **On Windows:** use Git Bash, and install make with `winget install ezwinports.make`.
- **With Podman instead of Docker:** first run `export COMPOSE="uvx podman-compose==1.6.0"`.
- **If a port is already in use:** run `export WEB_PORT=8502 API_PORT=8001` first, then open port 8502.
- **If a PDF does not download:** `make setup` names the page to open and where to save the file.

### Live answers

1. Create a free key in [Google AI Studio](https://aistudio.google.com/apikey), in a project with no billing
   account.
2. Run `cp .env.example .env` and put the key in `.env`.
3. Run `make run`.

**Privacy:** on the free tier, Google may use what you send to improve its products. Do not type personal
details. The app never stores the text of a question.

## Commands

| Command | What it does |
|---|---|
| `make setup` | Install everything, and download the PDFs and the embedding model |
| `make demo` | Start the app with recorded answers to 10 example questions |
| `make run` | Start the app with live Gemini answers |
| `make ingest` | Extract, split, embed and store the documents |
| `make ask Q="..."` | Ask one question from the terminal |
| `make test` / `make lint` | Run the tests / the code checks |
| `make compare-search` | Compare the search methods on the development questions |
| `make eval-live` | Ask Gemini the 50 test questions and write a report (not run yet) |
| `make eval` | Score again from saved answers, after one `make eval-live` |
| `make record-demo` | Record the 10 example answers again |
| `make review` | Make local pages for checking passages against the PDFs |
| `make db` / `make stop` | Start the database / stop the containers |

| Variable in `.env` | Meaning | Default |
|---|---|---|
| `GEMINI_API_KEY` | Leave empty to use recorded answers | empty |
| `GEMINI_MODEL` | Which Gemini model answers | `gemini-3.5-flash-lite` |
| `GEMINI_REQUESTS_PER_MINUTE` | Keeps calls below your free limit | `10` |
| `DATABASE_URL` | Where Postgres is | the local container |

## Tests and CI

There are 121 tests. They cover invented quotes, citations to passages that were never supplied, broken model
output, rate limits, timeouts, and instructions hidden inside a document. The model tests use the real Gemini
library against a fake local server.

GitHub Actions runs the code checks and tests on every push and pull request. Scoring is not part of CI yet.

Recorded answers carry a fingerprint of the model, prompt, question and passages. If any of them changes, the
app refuses to replay the old answer.

## Project structure

```
├── src/policy_assistant/   the app
│   ├── documents.py        list of PDFs, safe downloads
│   ├── extract.py          PDF pages to text and tables
│   ├── chunk.py            pages to passages
│   ├── embed.py            passages to vectors, on the CPU
│   ├── ingest.py           runs the four steps above
│   ├── store.py            all database access
│   ├── search.py           both searches and the merge
│   ├── model.py            Gemini and recorded answers
│   ├── prompts/            the instructions to the model
│   ├── verify.py           citation checks
│   ├── answer.py           joins the steps together
│   ├── api.py              FastAPI service
│   ├── cli.py              terminal commands
│   └── settings.py
├── web/app.py              Streamlit page, which only calls the API
├── sql/schema.sql          three tables
├── data/                   document list, example questions, one PDF
├── evals/                  65 questions, search comparison, scoring, recordings
├── scripts/                recording and review tools
├── tests/                  unit and integration tests
└── docs/                   architecture, decisions, evaluation, document checks
```

## What went wrong, and what I learned

1. **An average hid a complete failure.** Search found the right pension table row 96% of the time, which looked
   fine. But all 10 misses were for age 18, the first row, which was stored in the same passage as the table's
   introduction. Keeping rows and paragraphs apart fixed all of them.
2. **The order of output fields changed the answers.** The model sometimes refused a question whose rule was
   right in front of it. It had to write `status` first, before looking for evidence. Asking for quotes first and
   the verdict last fixed it: 8 correct out of 8 repeats.
3. **It only worked on my computer.** Testing from a fresh clone showed that Python could not download three PDFs,
   because a government server sends an incomplete certificate chain. I supplied the missing certificate instead
   of turning the check off.

One development question still fails. The user asks about a "late" payment, but the document says "beyond
stipulated timelines", and neither search connects them. The app refuses, which is the safe failure.

## Main decisions

| Choice | Why | What it costs |
|---|---|---|
| Postgres for everything | One database for text, vectors and word search | Less specialised than a vector database |
| Two searches, merged | Words find names and numbers, vectors find other wordings | More to explain |
| Passages stay on one page | Every citation has an exact page | A rule that crosses a page is split |
| Quotes checked in code | A model cannot be trusted to check itself | Some correct answers may be refused |

All eight, with reasons: [docs/decisions.md](docs/decisions.md)

## Documents and reuse terms

| Document | In force from | Used for answers |
|---|---|---|
| [PMJJBY life insurance rules](https://jansuraksha.gov.in/Files/PMJJBY/ENGLISH/Rules.pdf) | June 2022 | Yes |
| [PMSBY accident insurance rules](https://jansuraksha.gov.in/Files/PMSBY/ENGLISH/Rules.pdf) | June 2022 | Yes |
| [Atal Pension Yojana details](https://jansuraksha.gov.in/Files/APY/ENGLISH/APY.pdf) | 2023 | Yes |
| [PMFBY crop insurance guidelines](https://pmfby.amnex.co.in/pmfby/pdf/operational_guidelines_pmfby.pdf) | 2023 | Yes |
| [Ayushman Vay Vandana Card press note](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/nov/doc20241118436001.pdf) | 2024 | Yes |
| PMFBY guidelines, 2020 and 2018 | | No, replaced |

Only the press note may clearly be copied, so it is the only PDF in this repository. It comes from the Press
Information Bureau, Government of India. The others are downloaded from their publishers.
[Terms and checks](docs/document-notes.md).

## Limits

- **This is not official advice.** Check the linked document or the scheme's helpline.
- Answer accuracy is not measured yet.
- The 2023 crop guidelines may miss later changes to wild animal and paddy flooding cover.
- English only, one question at a time, and no scanned PDFs.
- It is not deployed, and it has no sign-in.

## Future improvements

1. Score the 50 test questions and publish the result.
2. Rewrite a question in official wording before searching, which could fix the "late payment" miss.
3. Deploy it: a container service such as Cloud Run, a managed Postgres with pgvector, the key in a secret
   manager, a separate job to prepare the documents, and sign-in with a limit on requests per user.

## Licence

[MIT](LICENSE), for the code only. The documents belong to their publishers.
