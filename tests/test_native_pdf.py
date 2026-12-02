import fitz
import pytest

from backend.app.extraction.native_pdf import (
    PDFExtractionError,
    extract_native_pdf,
)


def make_pdf(path, page_texts):
    document = fitz.open()
    for text in page_texts:
        page = document.new_page()
        if text is not None:
            page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_extracts_native_text_and_preserves_page_boundaries(tmp_path):
    pdf_path = tmp_path / "statement.pdf"
    make_pdf(pdf_path, ["Opening Balance 1000.00", "ATM Withdrawal 200.00"])

    result = extract_native_pdf(pdf_path)

    assert result.page_count == 2
    assert result.pages[0].page_number == 1
    assert "Opening Balance 1000.00" in result.pages[0].text
    assert "ATM Withdrawal 200.00" in result.pages[1].text
    assert result.likely_scanned_pages == []


def test_flags_page_without_extractable_text_as_likely_scanned(tmp_path):
    pdf_path = tmp_path / "mixed.pdf"
    make_pdf(pdf_path, ["A page with text", None])

    result = extract_native_pdf(pdf_path)

    assert result.likely_scanned_pages == [2]
    assert result.pages[1].has_native_text is False


def test_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(PDFExtractionError, match="does not exist"):
        extract_native_pdf(tmp_path / "missing.pdf")


def test_to_dict_includes_scan_diagnostics(tmp_path):
    pdf_path = tmp_path / "one-page.pdf"
    make_pdf(pdf_path, ["Test page"])

    payload = extract_native_pdf(pdf_path).to_dict()

    assert payload["page_count"] == 1
    assert payload["likely_scanned_pages"] == []
    assert payload["pages"][0]["word_count"] >= 2
