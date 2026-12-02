"""Native PDF text extraction with page-level diagnostics.

This module deliberately preserves source text and page boundaries. It does not
attempt to guess transaction rows; reconstruction is a later pipeline stage.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import fitz


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    word_count: int
    has_native_text: bool
    blocks: list[dict[str, Any]]


@dataclass(frozen=True)
class PDFExtraction:
    file_name: str
    page_count: int
    pages: list[ExtractedPage]

    @property
    def likely_scanned_pages(self) -> list[int]:
        """Return 1-based page numbers with no extractable native text."""
        return [page.page_number for page in self.pages if not page.has_native_text]

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "page_count": self.page_count,
            "likely_scanned_pages": self.likely_scanned_pages,
            "pages": [asdict(page) for page in self.pages],
        }


class PDFExtractionError(ValueError):
    """Raised when the input cannot be opened as a readable PDF."""


def extract_native_pdf(pdf_path: str | Path) -> PDFExtraction:
    """Extract text and positioned text blocks from each PDF page.

    Text is not normalized or joined across pages so that later stages can
    reconstruct wrapped descriptions without losing the original page context.
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise PDFExtractionError(f"PDF file does not exist: {path}")

    try:
        document = fitz.open(path)
    except (fitz.FileDataError, OSError) as exc:
        raise PDFExtractionError("Input is not a readable PDF file.") from exc

    try:
        if document.is_encrypted and not document.authenticate(""):
            raise PDFExtractionError("The PDF is password-protected.")

        pages: list[ExtractedPage] = []
        for index, page in enumerate(document):
            text = page.get_text("text", sort=True)
            words = page.get_text("words", sort=True)
            raw_blocks = page.get_text("dict").get("blocks", [])
            text_blocks: list[dict[str, Any]] = []

            for block in raw_blocks:
                if block.get("type") != 0:
                    continue
                lines = []
                for line in block.get("lines", []):
                    line_text = "".join(span.get("text", "") for span in line.get("spans", []))
                    if line_text:
                        lines.append(line_text)
                block_text = "\n".join(lines)
                if block_text.strip():
                    text_blocks.append({
                        "bbox": [round(float(value), 2) for value in block.get("bbox", [])],
                        "text": block_text,
                    })

            pages.append(ExtractedPage(
                page_number=index + 1,
                text=text,
                word_count=len(words),
                has_native_text=bool(text.strip()),
                blocks=text_blocks,
            ))

        return PDFExtraction(
            file_name=path.name,
            page_count=len(document),
            pages=pages,
        )
    finally:
        document.close()
