import pytest

from policy_assistant.store import Passage
from policy_assistant.verify import ModelAnswer, ModelCitation, find_problems

PASSAGE = Passage(
    "p1",
    "doc",
    "Rules",
    "https://example.org",
    2,
    "Benefits",
    "Rs.2 lakh is payable on member’s death.",
)


def answered(chunk_id: str = "p1", quote: str = "Rs.2 lakh is payable") -> ModelAnswer:
    citation = ModelCitation(chunk_id=chunk_id, quote=quote)
    return ModelAnswer(status="answered", answer="Rs 2 lakh.", citations=[citation])


@pytest.mark.parametrize(
    "quote", ["Rs.2 lakh is payable", "Rs. 2  lakh\nis payable", "payable on member's death"]
)
def test_real_quotes_pass_whatever_their_spacing(quote: str) -> None:
    assert find_problems(answered(quote=quote), [PASSAGE]) == []


@pytest.mark.parametrize(
    ("quote", "problem"),
    [("Rs.5 lakh is payable", "not in p1"), ("payable", "too short"), ("", "too short")],
)
def test_quotes_that_prove_nothing_are_caught(quote: str, problem: str) -> None:
    assert problem in find_problems(answered(quote=quote), [PASSAGE])[0]


def test_a_passage_that_was_not_supplied_is_caught() -> None:
    assert "not one of the passages" in find_problems(answered(chunk_id="p9"), [PASSAGE])[0]


def test_an_answer_without_citations_is_caught() -> None:
    answer = ModelAnswer(status="answered", answer="Rs 2 lakh.", citations=[])
    assert find_problems(answer, [PASSAGE]) == ["There are no citations."]


def test_one_bad_citation_spoils_the_answer() -> None:
    answer = answered()
    answer.citations.append(ModelCitation(chunk_id="p1", quote="an invented sentence"))
    assert len(find_problems(answer, [PASSAGE])) == 1
