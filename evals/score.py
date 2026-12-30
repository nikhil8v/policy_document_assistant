"""Score the app on the 50 test questions.

    python -m evals.score            search runs live, answers come from recordings
    python -m evals.score --live     ask Gemini, save its replies and write a new report

Scores say how the app is doing. They must not be used to tune it: that is what the
development questions are for.
"""

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from statistics import median

import psycopg

from evals.questions import EVALS_DIR, Question, load_questions
from policy_assistant import store
from policy_assistant.answer import Result, answer_question
from policy_assistant.embed import Embedder
from policy_assistant.model import (
    AnswerModel,
    GeminiModel,
    OutdatedRecordingError,
    RecordedModel,
    RecordingModel,
)
from policy_assistant.settings import Settings

RESULTS_DIR = EVALS_DIR / "results"
BASELINE_FILE = RESULTS_DIR / "baseline.json"
# Kept apart from the demo's recordings, because a live run clears out old ones.
RECORDINGS = "test_questions"
ALLOWED_DROP = 5.0  # percentage points
LIVE_TRIES = 3  # how often one question is asked again if Gemini is unavailable

# Google's paid price in dollars per million tokens, read on 31 December 2026 from
# https://ai.google.dev/gemini-api/docs/pricing
PRICED_MODEL = "gemini-3.5-flash-lite"
INPUT_PRICE = 0.30
OUTPUT_PRICE = 2.50


@dataclass
class Row:
    """How the app did on one question."""

    id: str
    kind: str
    question: str
    status: str
    reason: str | None
    answer: str
    citations: list[dict[str, str | int]]
    page_found: bool | None  # None when the question has no right page
    missing_facts: list[str]
    right_page_cited: bool | None
    input_tokens: int
    output_tokens: int
    total_ms: int

    @property
    def answerable(self) -> bool:
        return self.kind != "not_covered"


@dataclass(frozen=True)
class Measure:
    passed: int
    total: int

    @property
    def percent(self) -> float:
        return 100 * self.passed / self.total if self.total else 0.0


def right_page(question: Question, doc_id: str, page: int) -> bool:
    return doc_id == question.doc_id and page in {question.page, *question.other_pages}


def missing_facts(answer: str, required_facts: list[str]) -> list[str]:
    """Return the facts an answer does not contain.

    Each fact lists accepted wordings, split by "|". A wording must stand alone, so that
    "55" is not found inside "155" and "no" is not found inside "nominee".
    """
    answer = _simplify(answer)
    return [
        fact
        for fact in required_facts
        if not any(
            re.search(rf"(?<!\w)(?<!\d\.){re.escape(_simplify(option))}(?!\w|\.\d)", answer)
            for option in fact.split("|")
        )
    ]


def _simplify(text: str) -> str:
    """Ignore capitals, curly quotes and the commas inside numbers."""
    text = text.lower().replace("’", "'")
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def score_question(question: Question, result: Result) -> Row:
    pages = {passage.chunk_id: (passage.doc_id, passage.page) for passage in result.passages}
    answered = result.status == "answered"
    return Row(
        id=question.id,
        kind=question.kind,
        question=question.question,
        status=result.status,
        reason=result.reason,
        answer=result.answer,
        citations=[asdict(citation) for citation in result.citations],
        page_found=(
            any(right_page(question, *page) for page in pages.values())
            if question.answerable
            else None
        ),
        missing_facts=missing_facts(result.answer, question.required_facts) if answered else [],
        right_page_cited=(
            any(right_page(question, *pages[c.chunk_id]) for c in result.citations)
            if question.answerable and answered
            else None
        ),
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        total_ms=result.search_ms + result.model_ms,
    )


def measure(rows: list[Row]) -> dict[str, Measure]:
    """Count passes. Every measure is worded so that a higher number is better."""
    answerable = [row for row in rows if row.answerable]
    uncovered = [row for row in rows if not row.answerable]
    answered = [row for row in answerable if row.status == "answered"]
    correct = [row for row in answered if not row.missing_facts]
    return {
        "search_hit_rate": Measure(sum(bool(r.page_found) for r in answerable), len(answerable)),
        "answer_accuracy": Measure(len(correct), len(answerable)),
        "citation_support": Measure(sum(bool(r.right_page_cited) for r in answered), len(answered)),
        "correct_refusals": Measure(
            sum(row.status == "refused" for row in uncovered), len(uncovered)
        ),
        "not_wrongly_refused": Measure(len(answered), len(answerable)),
    }


def compare_with_baseline(measures: dict[str, Measure], baseline: dict[str, float]) -> list[str]:
    """Return one line for each measure that fell too far."""
    return [
        f"{name} fell from {approved:.1f}% to {measures[name].percent:.1f}%"
        for name, approved in baseline.items()
        if measures[name].percent < approved - ALLOWED_DROP
    ]


def run(
    connection: psycopg.Connection,
    embedder: Embedder,
    model: AnswerModel,
    questions: list[Question],
) -> list[Row]:
    rows = []
    for question in questions:
        for _ in range(1 if model.recorded else LIVE_TRIES):
            result = answer_question(connection, embedder, model, question.question)
            if result.status != "unavailable" or result.reason == "daily_limit":
                break
            print(f"{question.id}  {result.reason}, trying again in 30 seconds")
            time.sleep(30)
        if result.status == "unavailable":
            # A missing answer says nothing about quality, so it is never scored.
            raise SystemExit(f"Stopped at {question.id}: no answer ({result.reason})")
        row = score_question(question, result)
        rows.append(row)
        if not model.recorded:
            print(f"{row.id}  {row.status}  {row.total_ms} ms")
    return rows


def percentile_95(values: list[int]) -> int:
    """The smallest value that at least 95% of the values do not exceed."""
    return sorted(values)[-(-95 * len(values) // 100) - 1]


def live_costs(rows: list[Row], model_name: str) -> dict[str, float | int | None]:
    """Time and price per question. Refusals made without a model call are left out."""
    asked = [row for row in rows if row.input_tokens]
    dollars = [
        (row.input_tokens * INPUT_PRICE + row.output_tokens * OUTPUT_PRICE) / 1_000_000
        for row in asked
    ]
    return {
        "questions_sent_to_model": len(asked),
        "median_ms": round(median(row.total_ms for row in asked)),
        "p95_ms": percentile_95([row.total_ms for row in asked]),
        "mean_input_tokens": round(sum(row.input_tokens for row in asked) / len(asked)),
        "mean_output_tokens": round(sum(row.output_tokens for row in asked) / len(asked)),
        "estimated_dollars_per_question": (
            round(sum(dollars) / len(dollars), 6) if model_name == PRICED_MODEL else None
        ),
    }


def write_report(rows: list[Row], model_name: str) -> Path:
    """Save the run, and a sheet for marking its answers by hand."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{date.today()}-{model_name}"
    report = {
        "date": str(date.today()),
        "model": model_name,
        "questions": len(rows),
        "measures": {
            key: {"passed": m.passed, "total": m.total, "percent": round(m.percent, 1)}
            for key, m in measure(rows).items()
        },
        "live": live_costs(rows, model_name),
        "rows": [asdict(row) for row in rows],
    }
    path = RESULTS_DIR / f"{name}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # The code's own verdict is left out, so that it cannot influence the person marking.
    # utf-8-sig lets Excel show the rupee sign.
    marks = RESULTS_DIR / f"{name}-marks.csv"
    with marks.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["id", "question", "answer", "quotes", "source",
             "answer_correct (y/n)", "quote_supports_answer (y/n)", "note"]
        )  # fmt: skip
        for row in rows:
            if row.status == "answered":
                quotes = "\n".join(str(citation["quote"]) for citation in row.citations)
                sources = "\n".join(str(citation["source_url"]) for citation in row.citations)
                writer.writerow([row.id, row.question, row.answer, quotes, sources, "", "", ""])
    return path


def print_scores(rows: list[Row]) -> None:
    for row in rows:
        problems = []
        if row.page_found is False:
            problems.append("right page not found")
        if row.answerable and row.status != "answered":
            problems.append(f"wrongly refused ({row.reason})")
        if not row.answerable and row.status == "answered":
            problems.append("answered, but the documents do not cover it")
        if row.missing_facts:
            problems.append(f"missing {row.missing_facts}")
        if row.right_page_cited is False:
            problems.append("cites another page")
        if problems:
            print(f"{row.id}  {'; '.join(problems)}")
    print()
    for name, result in measure(rows).items():
        print(f"{name:20} {result.passed:2} of {result.total:2}  {result.percent:5.1f}%")


def remove_old_recordings(folder: Path, started: float) -> None:
    """After a full live run, only the replies saved by that run are current."""
    for path in folder.glob("*.json"):
        if path.stat().st_mtime < started:
            path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="ask Gemini and save its replies")
    live = parser.parse_args().live
    settings = Settings()
    recordings = settings.recordings_dir / RECORDINGS
    sys.stdout.reconfigure(encoding="utf-8")

    model: AnswerModel
    if live:
        key = settings.gemini_api_key.get_secret_value()
        if not key:
            print("A live run needs GEMINI_API_KEY in .env", file=sys.stderr)
            return 1
        gemini = GeminiModel(key, settings.gemini_model, settings.gemini_requests_per_minute)
        model = RecordingModel(gemini, recordings)
    else:
        model = RecordedModel(settings.gemini_model, recordings)

    started = time.time()
    embedder = Embedder(settings.embedding_model, settings.model_cache_dir)
    with store.connect(settings.database_url) as connection:
        try:
            rows = run(connection, embedder, model, load_questions("test"))
        except OutdatedRecordingError as error:
            print(error, file=sys.stderr)
            return 1
    print_scores(rows)
    if live:
        remove_old_recordings(recordings, started)
        print(f"\nReport: {write_report(rows, model.name)}")

    if not BASELINE_FILE.exists():
        print("\nThere is no approved baseline to compare with yet.")
        return 0
    baseline = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    drops = compare_with_baseline(measure(rows), baseline["percent"])
    print("\n" + ("\n".join(drops) or "No measure fell more than 5 points below the baseline."))
    return 1 if drops else 0


if __name__ == "__main__":
    sys.exit(main())
