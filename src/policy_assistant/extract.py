"""Read a PDF into lines of text and tables, page by page."""

import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

# A cell is None when it is covered by a merged cell to its left or above.
Row = list[str | None]

# Characters these PDFs' fonts store wrongly, found by checking the extracted text.
# The 2020 crop guidelines lose "ti": "Effec\x00ve" should be "Effective".
WRONG_CHARACTERS = {"\x00": "ti", "\uf0b7": "•"}


@dataclass
class Line:
    text: str
    size: float
    bold: bool
    gap: float  # empty space above the line, measured in line heights


@dataclass
class Table:
    rows: list[Row]


@dataclass
class PageContent:
    number: int
    items: list[Line | Table]  # in reading order, top to bottom


def extract_pages(path: Path, workers: int = 4) -> list[PageContent]:
    """Read every page. Long documents are shared between processes because this is slow."""
    with pdfplumber.open(path) as pdf:
        total = len(pdf.pages)
    if total < 20:
        pages = read_pages(path, list(range(1, total + 1)))
    else:
        groups = [list(range(start, total + 1, workers)) for start in range(1, workers + 1)]
        with ProcessPoolExecutor(workers) as pool:
            results = pool.map(read_pages, [path] * workers, groups)
        pages = sorted((page for group in results for page in group), key=lambda p: p.number)
    return remove_running_lines(pages)


def read_pages(path: Path, numbers: list[int]) -> list[PageContent]:
    with pdfplumber.open(path) as pdf:
        pages = []
        for number in numbers:
            page = pdf.pages[number - 1]
            pages.append(PageContent(number, _read_page(page)))
            page.close()  # frees memory
        return pages


def _read_page(page: Page) -> list[Line | Table]:
    placed: list[tuple[float, Line | Table]] = []
    outside_tables = page
    for table in page.find_tables():
        rows = [[cell and clean_text(cell) for cell in row] for row in table.extract()]
        filled = [cell for row in rows for cell in row if cell]
        # A single row or column is usually a decorated box, so its text is read as lines.
        if len(rows) < 2 or len(rows[0]) < 2 or len(filled) < 4:
            continue
        placed.append((table.bbox[1], Table(rows)))
        outside_tables = outside_tables.outside_bbox(table.bbox, strict=False)

    previous_bottom = 0.0
    for raw in outside_tables.extract_text_lines():
        chars = [char for char in raw["chars"] if char["text"].strip()]
        height = max(raw["bottom"] - raw["top"], 1)
        line = Line(
            text=clean_text(raw["text"]).strip(),
            size=round(Counter(char["size"] for char in chars).most_common(1)[0][0], 1),
            bold=all("bold" in char["fontname"].lower() for char in chars),
            gap=(raw["top"] - previous_bottom) / height,
        )
        previous_bottom = raw["bottom"]
        placed.append((raw["top"], line))
    placed.sort(key=lambda pair: pair[0])
    return [item for _, item in placed]


def clean_text(text: str) -> str:
    """Repair known wrong characters and drop any other invisible control characters."""
    for wrong, right in WRONG_CHARACTERS.items():
        text = text.replace(wrong, right)
    return re.sub(r"[\x00-\x09\x0b-\x1f]", "", text)


def remove_running_lines(pages: list[PageContent]) -> list[PageContent]:
    """Drop headers, footers and page numbers: lines repeated on most pages."""
    if len(pages) < 5:
        return pages
    counts = Counter(
        key
        for page in pages
        for key in {_without_digits(item.text) for item in page.items if isinstance(item, Line)}
    )
    repeated = {key for key, count in counts.items() if count > len(pages) / 2}
    return [
        PageContent(
            page.number,
            [
                item
                for item in page.items
                if isinstance(item, Table) or _without_digits(item.text) not in repeated
            ],
        )
        for page in pages
    ]


def _without_digits(text: str) -> str:
    """Make 'Page 7' and 'Page 8' look the same."""
    return re.sub(r"\d+", "#", text)
