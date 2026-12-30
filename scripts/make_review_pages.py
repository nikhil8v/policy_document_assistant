"""Make two local web pages for checking work by hand against the PDFs.

review/chunks.html     10 random stored chunks beside their PDF pages
review/questions.html  all 65 questions beside their PDF pages

The pages contain images of the PDFs, so the review folder is never committed.
"""

import html
import random
import re
from functools import cache
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

from evals.questions import Question, load_questions
from policy_assistant import store
from policy_assistant.chunk import Chunk
from policy_assistant.documents import Document, check_pdf, load_documents
from policy_assistant.settings import PROJECT_ROOT, Settings

REVIEW_DIR = PROJECT_ROOT / "review"
STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; margin: 2rem auto; max-width: 1300px; padding: 0 1rem }
article { border-top: 2px solid #999; padding: 1rem 0 2rem }
.columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 1.5rem }
@media (max-width: 800px) { .columns { grid-template-columns: 1fr } }
img { width: 100%; border: 1px solid #bbb }
pre { white-space: pre-wrap; font: inherit; background: #f2f2f2; padding: .8rem }
textarea { width: 100%; height: 3.5rem; font: inherit }
"""
SAVE_SCRIPT = """
<script>
// Ticks and notes stay in this browser. The button gathers them into one message.
const fields = [...document.querySelectorAll('input, textarea')];
for (const field of fields) {
  const saved = localStorage.getItem(field.id);
  if (field.type === 'checkbox') field.checked = saved === 'yes';
  else field.value = saved || '';
  field.addEventListener('input', () => {
    const value = field.type === 'checkbox' ? (field.checked ? 'yes' : '') : field.value;
    localStorage.setItem(field.id, value);
    count();
  });
}
function count() {
  const done = fields.filter(f => f.type === 'checkbox' && f.checked).length;
  document.getElementById('count').textContent = done;
}
function gather() {
  const ids = fields.filter(f => f.type === 'checkbox').map(f => f.id);
  const open = ids.filter(id => !document.getElementById(id).checked);
  const notes = ids.map(id => [id, document.getElementById('note-' + id).value.trim()])
    .filter(([, note]) => note).map(([id, note]) => id + ': ' + note);
  document.getElementById('result').value =
    'Correct: ' + (ids.length - open.length) + ' of ' + ids.length + '\\n' +
    'Not ticked: ' + (open.join(', ') || 'none') + '\\n' + notes.join('\\n');
}
count();
</script>
"""


def save_page_image(page: Page, name: str, quote: str | None) -> str:
    """Save a picture of the page, with the quote's words marked if they can be found."""
    image = page.to_image(resolution=100)
    words = page.extract_words()
    if quote:
        joined, owners = "", []
        for number, word in enumerate(words):
            joined += word["text"]
            owners += [number] * len(word["text"])
        start = joined.find(re.sub(r"\s+", "", quote))
        if start >= 0:
            end = start + len(re.sub(r"\s+", "", quote)) - 1
            image.draw_rects(words[owners[start] : owners[end] + 1])
    image.save(REVIEW_DIR / name)
    return name


def write_page(name: str, title: str, intro: str, articles: list[str], script: str = "") -> None:
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>{title}</title><style>{STYLE}</style>
<h1>{title}</h1><p>{intro}</p>{"".join(articles)}{script}</html>"""
    (REVIEW_DIR / name).write_text(page, encoding="utf-8")


@cache
def open_pdf(path: Path) -> pdfplumber.PDF:
    """Opening a long PDF is slow, so each one is opened once."""
    return pdfplumber.open(path)


def open_page(path: Path, number: int, image_name: str, quote: str | None) -> str:
    return save_page_image(open_pdf(path).pages[number - 1], image_name, quote)


def chunk_article(chunk: Chunk, document: Document, path: Path) -> str:
    image = open_page(path, chunk.page, f"{chunk.chunk_id}.png", None)
    return f"""<article><h2>{chunk.chunk_id}</h2>
<p>{html.escape(document.title)}, page {chunk.page}</p><div class="columns"><div>
<p><b>Heading:</b> {html.escape(chunk.heading)}</p><pre>{html.escape(chunk.text)}</pre></div>
<img src="{image}" alt="PDF page {chunk.page}" loading="lazy"></div></article>"""


def question_article(question: Question, documents: dict[str, Document], pdf_dir: Path) -> str:
    left = f"<p><b>Type:</b> {question.kind.replace('_', ' ')}</p>"
    right = ""
    if question.answerable:
        document = documents[question.doc_id]
        path = check_pdf(document, pdf_dir)
        image = open_page(path, question.page, f"{question.id}.png", question.quote)
        facts = "".join(
            f"<li>{html.escape(fact.replace('|', ' or '))}</li>" for fact in question.required_facts
        )
        left += f"""<p><b>Source:</b> <a href="../data/pdfs/{path.name}#page={question.page}">
{html.escape(document.title)}, page {question.page}</a></p>
<p><b>Quote:</b> {html.escape(question.quote)}</p>
<p><b>A correct answer must contain:</b></p><ul>{facts}</ul>"""
        if question.older_version:
            older = question.older_version
            left += f"""<p><b>An older version says:</b> {html.escape(older.quote)}
(<a href="../data/pdfs/{older.doc_id}.pdf#page={older.page}">{older.doc_id}, page {older.page}</a>)
</p>"""
        right = f'<img src="{image}" alt="PDF page {question.page}" loading="lazy">'
    else:
        left += f"<p><b>Should be refused:</b> {html.escape(question.why_not_covered)}</p>"
    return f"""<article><h2>{question.id}: {html.escape(question.question)}</h2>
<div class="columns"><div>{left}
<p><label><input type="checkbox" id="{question.id}"> I checked this and it is right</label></p>
<label>Correction, if any <textarea id="note-{question.id}"></textarea></label></div>
{right}</div></article>"""


def main() -> None:
    settings = Settings()
    REVIEW_DIR.mkdir(exist_ok=True)
    documents = {d.doc_id: d for d in load_documents(settings.documents_file)}

    questions = load_questions("dev") + load_questions("test")
    intro = """For each question, check that the page supports the answer and the listed facts are
right. For "should be refused" questions, check that no document answers it. Marked words show the
quote; quotes from tables are not marked. Checked: <b><span id="count">0</span> of 65</b>."""
    finish = """<h2>When you finish</h2><button onclick="gather()">Gather my results</button>
<p><textarea id="result" style="height:12rem"></textarea></p>"""
    write_page(
        "questions.html",
        "Check the 65 questions",
        intro,
        [question_article(q, documents, settings.pdf_dir) for q in questions],
        finish + SAVE_SCRIPT.replace("'input, textarea'", "'article input, article textarea'"),
    )
    print("review/questions.html is ready", flush=True)

    with store.connect(settings.database_url) as connection:
        chunks = store.load_chunks(connection)
    articles = []
    for chunk in random.Random(2026).sample(chunks, 10):
        document = documents[chunk.doc_id]
        articles.append(chunk_article(chunk, document, check_pdf(document, settings.pdf_dir)))
    intro = "Check that the text matches the page and that table numbers keep the right headings."
    write_page("chunks.html", "10 random chunks beside their pages", intro, articles)
    print("review/chunks.html is ready")


if __name__ == "__main__":
    main()
