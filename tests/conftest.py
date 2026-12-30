"""Shared test helpers. The sample PDF is invented, so it has no copyright problem."""

from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


@pytest.fixture(scope="session")
def sample_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two pages: headings, a table with merged cells, and a section that crosses the page."""
    path = tmp_path_factory.mktemp("pdf") / "sample.pdf"
    styles = getSampleStyleSheet()
    table = Table(
        [
            ["Age", "Pension of Rs.1000", "", "Pension of Rs.2000", ""],
            ["", "Monthly", "Yearly", "Monthly", "Yearly"],
            ["18", "42", "500", "84", "990"],
            ["19", "46", "550", "92", "1080"],
        ]
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("SPAN", (1, 0), (2, 0)),
                ("SPAN", (3, 0), (4, 0)),
            ]
        )
    )
    SimpleDocTemplate(str(path), pagesize=A4).build(
        [
            Paragraph("1. Contributions", styles["Heading2"]),
            Paragraph("The amount depends on your age when you join.", styles["BodyText"]),
            Spacer(1, 12),
            table,
            Paragraph("2. Leaving the scheme", styles["Heading2"]),
            Paragraph("Tell your bank in writing.", styles["BodyText"]),
            PageBreak(),
            Paragraph("Your bank must reply within seven days.", styles["BodyText"]),
        ]
    )
    return path
