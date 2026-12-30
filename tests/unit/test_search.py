from policy_assistant.search import merge_rankings


def test_a_passage_found_by_both_searches_beats_one_found_first_by_one() -> None:
    assert merge_rankings([["a", "b"], ["c", "b"]])[0] == "b"


def test_one_empty_search_keeps_the_other_searchs_order() -> None:
    assert merge_rankings([["a", "b", "c"], []]) == ["a", "b", "c"]


def test_nothing_found_gives_nothing() -> None:
    assert merge_rankings([[], []]) == []


def test_ties_always_come_out_in_the_same_order() -> None:
    assert merge_rankings([["b"], ["a"]]) == ["a", "b"]
