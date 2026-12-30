"""Split page content into passages that each stay on one page and under one heading."""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from statistics import median

from policy_assistant.extract import Line, PageContent, Row, Table

# The embedding model reads at most 512 tokens. This leaves room for the title and heading.
MAX_TOKENS = 300

CLAUSE = re.compile(r"^\d+(\.\d+)+\.?\s")  # "5.2.1 ..."
LIST_ITEM = re.compile(r"^(\d+[.)]|\(?[a-zA-Z]{1,4}[.)]|[•Ÿ●▪])\s")  # "5. ...", "a) ...", "• ..."
# "5. Benefits: Rs.2 lakh ..." gives the label "5. Benefits".
LABEL = re.compile(r"^((?:\d+(?:\.\d+)*\.?\s+)?[A-Z][A-Za-z /,&()'’-]{2,80}):(\s|$)")


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    page: int
    heading: str
    text: str


@dataclass
class Block:
    """A paragraph or one table row, with the heading above it."""

    heading: str
    text: str
    is_table_row: bool = False


def chunk_pages(
    doc_id: str,
    pages: list[PageContent],
    count_tokens: Callable[[str], int],
    max_tokens: int = MAX_TOKENS,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for number, blocks in _pages_to_blocks(pages):
        passages = _pack(blocks, count_tokens, max_tokens)
        for position, block in enumerate(passages, start=1):
            chunk_id = f"{doc_id}-p{number}-c{position}"
            chunks.append(Chunk(chunk_id, doc_id, number, block.heading, block.text))
    return chunks


def _pages_to_blocks(pages: list[PageContent]) -> list[tuple[int, list[Block]]]:
    builder = _BlockBuilder(pages)
    return [(page.number, builder.read_page(page)) for page in pages]


class _BlockBuilder:
    """Reads pages in order, remembering what carries over from one page to the next."""

    def __init__(self, pages: list[PageContent]) -> None:
        lines = [item for page in pages for item in page.items if isinstance(item, Line)]
        self.body_size = most_common([line.size for line in lines for _ in line.text])
        self.usual_gap = median([line.gap for line in lines]) if lines else 0
        self.known_words = {
            word for line in lines for word in re.findall(r"[A-Za-z]+", line.text.lower())
        }
        self.section = ""  # the last heading, such as "5. Coverage of Risks"
        self.label = ""  # the last label inside it, such as "5.2.1 Prevented Sowing"
        self.table_header: list[Row] = []
        self.table_ended_page = False
        self.paragraph: list[str] = []
        self.blocks: list[Block] = []

    def read_page(self, page: PageContent) -> list[Block]:
        self.blocks = []
        after_heading = False
        for position, item in enumerate(page.items):
            if isinstance(item, Table):
                self._finish_paragraph()
                self._add_table(item, continues=position == 0 and self.table_ended_page)
                after_heading = False
            elif is_heading(item, page.items[position + 1 : position + 3], self.body_size) or (
                after_heading and _continues_heading(item, self.body_size)
            ):
                self._finish_paragraph()
                wrapped = after_heading and _continues_heading(item, self.body_size)
                self._add_heading(item.text, wrapped)
                after_heading = True
            else:
                self._add_line(item)
                after_heading = False
        self._finish_paragraph()
        self.table_ended_page = bool(page.items) and isinstance(page.items[-1], Table)
        return self.blocks

    def _heading(self) -> str:
        return _join_heading(self.section, self.label)

    def _finish_paragraph(self) -> None:
        if self.paragraph:
            self.blocks.append(Block(self._heading(), join_lines(self.paragraph)))
            self.paragraph = []

    def _add_heading(self, text: str, wrapped: bool) -> None:
        # A heading that wraps onto a second line is one heading.
        self.section = (f"{self.section} {text}" if wrapped else text)[:200].rstrip(":")
        self.label = ""
        # Keep the heading's words in the text too, so they can be quoted.
        self.blocks.append(Block(self.section, text))

    def _add_line(self, line: Line) -> None:
        clause = CLAUSE.match(line.text)
        if clause or LIST_ITEM.match(line.text) or line.gap > self.usual_gap + 0.4:
            self._finish_paragraph()
        if not self.paragraph:
            label = LABEL.match(line.text)
            if label and re.match(r"\d+\.?\s", label.group(1)):
                # "8. Master Policy Holder: ..." is a section of its own.
                self.section, self.label = label.group(1), ""
            elif label:
                self.label = label.group(1)
            elif clause:
                self.label = ""
        self.paragraph.append(line.text)

    def _add_table(self, table: Table, continues: bool) -> None:
        header, body = split_header(table.rows)
        same_width = bool(self.table_header) and len(self.table_header[0]) == len(table.rows[0])
        if continues and same_width and header != self.table_header:
            # The table carries on from the page before, without repeating its header.
            header, body = self.table_header, table.rows
        self.table_header = header
        for text in table_to_rows(header, body, self.known_words):
            self.blocks.append(Block(self._heading(), text, is_table_row=True))


def most_common(values: list[float]) -> float:
    return Counter(values).most_common(1)[0][0] if values else 0


def is_heading(line: Line, next_items: list[Line | Table], body_size: float) -> bool:
    text = line.text
    if len(text) > 120 or text.endswith((".", ",")):
        return False
    if re.match(r"ANNEX", text, re.IGNORECASE):
        return True
    if not re.match(r"(\d+(\.\d+)*[.)]?\s+)?\(?[A-Z][A-Za-z]", text):
        return False
    if line.bold or line.size >= body_size + 1:
        return True
    # "33 Assessment of Performance" followed by "33.1 ..." is a heading in plain type.
    number = re.match(r"(\d+)\.?\s", text)
    return number is not None and any(
        isinstance(item, Line) and item.text.startswith(f"{number.group(1)}.1")
        for item in next_items
    )


def _continues_heading(line: Line, body_size: float) -> bool:
    stands_out = line.bold or line.size >= body_size + 1
    starts_with_words = re.match(r"\(?[A-Za-z]{2}", line.text) is not None
    return stands_out and starts_with_words and len(line.text) <= 120


def _join_heading(section: str, label: str) -> str:
    return f"{section} > {label}" if section and label else section or label


def join_lines(lines: list[str]) -> str:
    """Join wrapped lines. 'non-' followed by 'loanee' becomes 'non-loanee'."""
    text = lines[0]
    for line in lines[1:]:
        text += line if re.search(r"\w-$", text) else f" {line}"
    return text


def split_header(rows: list[Row]) -> tuple[list[Row], list[Row]]:
    """Separate a table's header rows from its body.

    The first row is a header. If it has merged cells, its columns are named further
    down, so the header continues until a row without merged cells.
    """
    last = 0
    if None in rows[0]:
        for number, row in enumerate(rows[:4]):
            if None not in row:
                last = number
                break
    return rows[: last + 1], rows[last + 1 :]


def table_to_rows(header: list[Row], body: list[Row], known_words: set[str]) -> list[str]:
    """Write each table row as 'column: value; ...' so a number keeps its meaning."""
    names = [clean_cell(cell, known_words).rstrip(":") for cell in header[-1]]
    groups = _group_names(header[:-1], known_words)
    result = []
    for row in body:
        parts = []
        previous_group = ""
        for column, cell in enumerate(row):
            value = clean_cell(cell, known_words)
            if not value:
                continue
            name = names[column] if column < len(names) else ""
            group = groups[column] if column < len(groups) else ""
            if group and group != previous_group:
                name = f"{group}, {name}"
            previous_group = group
            parts.append(f"{name}: {value}" if name else value)
        if parts:
            result.append("; ".join(parts))
    if not result:  # a table with only a header still has words worth keeping
        result = ["; ".join(name for name in names if name)]
    return [text for text in result if text]


def _group_names(rows: list[Row], known_words: set[str]) -> list[str]:
    """Combine the upper header rows, giving each merged cell's name to every column it covers."""
    if not rows:
        return []
    groups = [""] * len(rows[0])
    for row in rows:
        row_label = clean_cell(row[0], known_words)
        current = ""
        for column, cell in enumerate(row):
            if cell is not None:
                current = clean_cell(cell, known_words)
            if column == 0 or not current or current == row_label:
                continue
            text = f"{row_label} {current}" if row_label else current
            groups[column] = f"{groups[column]}, {text}" if groups[column] else text
    return groups


def clean_cell(cell: str | None, known_words: set[str]) -> str:
    """Put a cell on one line, repairing words that a narrow column cut in two."""
    if not cell:
        return ""
    lines = [line.strip() for line in cell.split("\n") if line.strip()]
    text = lines[0] if lines else ""
    for line in lines[1:]:
        end = re.search(r"[A-Za-z]+$", text)
        start = re.match(r"[a-z]+", line)
        cut = False
        if end and start:
            left, right = end.group().lower(), start.group()
            both_are_words = left in known_words and right in known_words
            cut = left + right in known_words and not both_are_words
        text += line if cut or re.search(r"\w-$", text) else f" {line}"
    return text


def _pack(blocks: list[Block], count_tokens: Callable[[str], int], max_tokens: int) -> list[Block]:
    """Join neighbouring blocks under the same heading while they fit.

    Table rows are not joined to the paragraph above them. When they were, a table's first
    row was hidden behind its introduction, and search found every row except that one.
    """
    packed: list[Block] = []
    size = 0
    for block in blocks:
        for text in _split_long(block.text, count_tokens, max_tokens):
            tokens = count_tokens(text)
            belongs_together = (
                bool(packed)
                and packed[-1].heading == block.heading
                and packed[-1].is_table_row == block.is_table_row
            )
            # A heading's own line joins the paragraph below it, even if that has a label.
            only_heading = bool(packed) and packed[-1].text.rstrip(":") == packed[-1].heading
            if (belongs_together or only_heading) and size + tokens <= max_tokens:
                packed[-1].text += "\n" + text
                packed[-1].heading = block.heading
                packed[-1].is_table_row = block.is_table_row
                size += tokens
            else:
                packed.append(Block(block.heading, text, block.is_table_row))
                size = tokens
    return packed


def _split_long(text: str, count_tokens: Callable[[str], int], max_tokens: int) -> list[str]:
    """Split text that is too long, at the end of a sentence where possible."""
    if count_tokens(text) <= max_tokens:
        return [text]
    pieces = re.split(r"(?<=[.;])\s+", text)
    if len(pieces) == 1:
        words = text.split()
        if len(words) == 1:
            return [text]
        middle = len(words) // 2
        pieces = [" ".join(words[:middle]), " ".join(words[middle:])]
    parts: list[str] = []
    for piece in pieces:
        for part in _split_long(piece, count_tokens, max_tokens):
            if parts and count_tokens(f"{parts[-1]} {part}") <= max_tokens:
                parts[-1] = f"{parts[-1]} {part}"
            else:
                parts.append(part)
    return parts
