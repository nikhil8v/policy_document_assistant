from pathlib import Path

from policy_assistant.extract import (
    Line,
    PageContent,
    Table,
    clean_text,
    extract_pages,
    remove_running_lines,
)


def test_reads_lines_and_tables_in_order_with_page_numbers(sample_pdf: Path) -> None:
    pages = extract_pages(sample_pdf)
    assert [page.number for page in pages] == [1, 2]
    kinds = [type(item) for item in pages[0].items]
    assert kinds == [Line, Line, Table, Line, Line]
    assert pages[0].items[0].text == "1. Contributions"
    assert pages[0].items[0].bold


def test_table_text_is_not_repeated_as_lines(sample_pdf: Path) -> None:
    lines = [item.text for item in extract_pages(sample_pdf)[0].items if isinstance(item, Line)]
    assert not any("1080" in text for text in lines)


def test_page_headers_and_numbers_are_removed() -> None:
    def page(number: int) -> PageContent:
        texts = ["Scheme guidelines", f"Rule for topic {chr(64 + number)}", f"Page {number}"]
        return PageContent(number, [Line(text, 11, False, 0) for text in texts])

    cleaned = remove_running_lines([page(number) for number in range(1, 7)])
    assert [item.text for item in cleaned[0].items] == ["Rule for topic A"]


def test_lost_letters_and_control_characters_are_repaired() -> None:
    assert clean_text("Effec\x00ve from Kharif") == "Effective from Kharif"
    assert clean_text("\uf0b7 First point\x01\nNext line") == "• First point\nNext line"
