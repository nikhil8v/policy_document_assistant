"""The scoring code must be right, or every published number is wrong."""

import pytest

from evals.questions import Question
from evals.score import (
    Measure,
    Row,
    compare_with_baseline,
    measure,
    missing_facts,
    percentile_95,
    score_question,
)
from policy_assistant.answer import Citation, Result
from policy_assistant.store import Passage

QUESTION = Question(
    id="q1",
    question="What is the premium?",
    kind="plain_fact",
    doc_id="rules",
    page=2,
    other_pages=[4],
    quote="Rs.436 a year",
    required_facts=["436"],
)


def make_row(kind: str = "plain_fact", status: str = "answered", missing: bool = False) -> Row:
    return Row(
        id="q",
        kind=kind,
        question="?",
        status=status,
        reason=None,
        answer="",
        citations=[],
        page_found=True if kind != "not_covered" else None,
        missing_facts=["x"] if missing else [],
        right_page_cited=True if kind != "not_covered" and status == "answered" else None,
        input_tokens=1,
        output_tokens=1,
        total_ms=1,
    )


@pytest.mark.parametrize(
    ("answer", "fact"),
    [
        ("The premium is Rs.436/- a year.", "436"),
        ("It pays ₹2,00,000.", "2 lakh|200000"),
        ("No, she can’t join.", "can't"),
        ("At most 2% of the sum insured", "2%"),
        ("The commission is Rs. 1.", "Rs. 1"),
    ],
)
def test_facts_that_are_present(answer: str, fact: str) -> None:
    assert missing_facts(answer, [fact]) == []


@pytest.mark.parametrize(
    ("answer", "fact"),
    [
        ("Cover ends at 155.", "55"),
        ("The nominee is paid.", "no"),
        ("The rate is 1.5%.", "5%"),
        ("It costs Rs 20.50.", "20"),
        ("It costs Rs. 12.", "Rs. 1"),
    ],
)
def test_facts_that_only_look_present(answer: str, fact: str) -> None:
    assert missing_facts(answer, [fact]) == [fact]


def test_every_fact_is_needed() -> None:
    assert missing_facts("No, he cannot.", ["no|not", "50"]) == ["50"]


@pytest.mark.parametrize(("page", "expected"), [(2, True), (4, True), (3, False)])
def test_the_right_page_must_be_found_and_cited(page: int, expected: bool) -> None:
    passage = Passage("c1", "rules", "Rules", "https://example.org", page, "", "Rs.436 a year")
    citation = Citation("c1", "Rules", page, "Rs.436 a year", "https://example.org")
    result = Result("answered", "Rs.436", [citation], passages=[passage])
    row = score_question(QUESTION, result)
    assert (row.page_found, row.right_page_cited) == (expected, expected)


def test_a_wrong_refusal_also_counts_against_accuracy() -> None:
    rows = [make_row(), make_row(missing=True), make_row(status="refused")]
    measures = measure(rows)
    assert measures["answer_accuracy"] == Measure(1, 3)
    assert measures["not_wrongly_refused"] == Measure(2, 3)
    assert measures["citation_support"] == Measure(2, 2)


def test_uncovered_questions_should_be_refused() -> None:
    rows = [make_row("not_covered", "refused"), make_row("not_covered", "answered")]
    assert measure(rows)["correct_refusals"] == Measure(1, 2)


def test_only_a_drop_of_more_than_five_points_fails() -> None:
    measures = {"answer_accuracy": Measure(85, 100)}
    assert compare_with_baseline(measures, {"answer_accuracy": 90.0}) == []
    assert compare_with_baseline(measures, {"answer_accuracy": 90.1}) == [
        "answer_accuracy fell from 90.1% to 85.0%"
    ]


def test_percentile_95() -> None:
    assert percentile_95(list(range(1, 101))) == 95
    assert percentile_95([3, 1, 2]) == 3
