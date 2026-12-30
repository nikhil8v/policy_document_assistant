from collections import Counter

from evals.questions import load_questions
from policy_assistant.documents import load_documents
from policy_assistant.settings import Settings


def test_question_counts_match_the_plan() -> None:
    dev, test = load_questions("dev"), load_questions("test")
    assert len(dev) == 15
    assert len(test) == 50
    assert sum(question.answerable for question in test) == 35
    assert Counter(question.kind for question in test)["older_version"] >= 3


def test_no_question_is_used_for_both_tuning_and_scoring() -> None:
    questions = load_questions("dev") + load_questions("test")
    assert len({question.id for question in questions}) == 65
    assert len({question.question.lower() for question in questions}) == 65


def test_answers_come_from_current_documents_and_older_ones_from_replaced() -> None:
    documents = {d.doc_id: d for d in load_documents(Settings(_env_file=None).documents_file)}
    for question in load_questions("dev") + load_questions("test"):
        if question.doc_id:
            assert documents[question.doc_id].replaced_by is None, question.id
        if question.older_version:
            assert documents[question.older_version.doc_id].replaced_by, question.id
