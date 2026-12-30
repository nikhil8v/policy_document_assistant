from pathlib import Path

from policy_assistant.chunk import chunk_pages, clean_cell, table_to_rows
from policy_assistant.extract import Line, PageContent, Table, extract_pages


def count_words(text: str) -> int:
    return len(text.split())


def line(text: str, *, bold: bool = False, gap: float = 0.1) -> Line:
    return Line(text, 11, bold, gap)


def test_heading_table_and_page_break_from_a_real_pdf(sample_pdf: Path) -> None:
    chunks = chunk_pages("sample", extract_pages(sample_pdf), count_words)
    table = next(chunk for chunk in chunks if "1080" in chunk.text)
    # The row keeps both levels of its column headings.
    assert "Pension of Rs.2000, Monthly: 92; Yearly: 1080" in table.text
    assert table.heading == "1. Contributions"

    # The section crosses the page: its heading carries on, but the text is not joined.
    before = next(chunk for chunk in chunks if "in writing" in chunk.text)
    after = next(chunk for chunk in chunks if "seven days" in chunk.text)
    assert (before.page, after.page) == (1, 2)
    assert before.heading == after.heading == "2. Leaving the scheme"
    assert after.chunk_id == "sample-p2-c1"


def test_heading_in_plain_type_is_found_from_the_clause_below_it() -> None:
    page = PageContent(
        1,
        [
            line("2 Claims"),
            line("2.1 Tell the insurer."),
            line("33 Assessment of Performance"),
            line("33.1 Insurers are checked."),
        ],
    )
    chunks = chunk_pages("d", [page], count_words)
    assert [chunk.heading for chunk in chunks] == ["2 Claims", "33 Assessment of Performance"]


def test_bold_words_inside_a_sentence_are_not_a_heading() -> None:
    page = PageContent(1, [line("1. Costs", bold=True), line("5 below", bold=True)])
    chunks = chunk_pages("d", [page], count_words)
    assert [chunk.heading for chunk in chunks] == ["1. Costs"]


def test_label_at_the_start_of_a_paragraph_becomes_its_heading() -> None:
    page = PageContent(
        1,
        [
            line("5. Cover", bold=True),
            line("5.2.1 Prevented Sowing: Seeds could not be sown."),
            line("5.3 The insurer pays the bank."),
        ],
    )
    chunks = chunk_pages("d", [page], count_words)
    assert [chunk.heading for chunk in chunks] == ["5. Cover > 5.2.1 Prevented Sowing", "5. Cover"]


def test_table_that_continues_on_the_next_page_keeps_its_header() -> None:
    first = PageContent(1, [Table([["Year", "Yield"], ["2019", "1500"]])])
    second = PageContent(2, [Table([["2020", "1700"], ["2021", "1600"]])])
    chunks = chunk_pages("d", [first, second], count_words)
    assert chunks[1].text == "Year: 2020; Yield: 1700\nYear: 2021; Yield: 1600"


def test_a_tables_first_row_is_not_hidden_behind_its_introduction() -> None:
    table = Table([["Age", "Monthly"], ["18", "42"], ["19", "46"]])
    page = PageContent(1, [line("1. Costs", bold=True), line("What members pay."), table])
    chunks = chunk_pages("d", [page], count_words)
    assert [chunk.text for chunk in chunks] == [
        "1. Costs\nWhat members pay.",
        "Age: 18; Monthly: 42\nAge: 19; Monthly: 46",
    ]


def test_long_text_is_split_without_losing_words() -> None:
    text = " ".join(f"Sentence {number} has five words." for number in range(40))
    chunks = chunk_pages("d", [PageContent(1, [line(text)])], count_words, max_tokens=50)
    assert len(chunks) > 1
    assert all(count_words(chunk.text) <= 50 for chunk in chunks)
    assert " ".join(chunk.text for chunk in chunks).split() == text.split()


def test_words_cut_by_a_narrow_column_are_repaired() -> None:
    known = {"contribution", "half", "yearly"}
    assert clean_cell("Monthly\ncontribu\ntion", known) == "Monthly contribution"
    assert clean_cell("Half\nyearly", known) == "Half yearly"


def test_empty_cells_are_left_out() -> None:
    assert table_to_rows([["Item", "Cost"]], [["Form", ""], ["", ""]], set()) == ["Item: Form"]
