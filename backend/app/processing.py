"""Multi-path PDF/image extraction and workbook export.

Native PDF text and detected PDF tables are extracted independently. Scanned
pages/images use OCR. Transaction classification remains conservative: fields
are not inferred when the source layout does not establish their meaning.
"""
from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path

import fitz
import pandas as pd
import pdfplumber
import pytesseract
from docx import Document
from PIL import Image

from backend.app.extraction.transactions import parse_statement_lines

MAX_FILE_BYTES = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
COLUMNS = ["Date", "Description", "Reference/Cheque No.", "Debit", "Credit", "Balance", "Source Page", "Source File"]


class ProcessingError(ValueError):
    pass


def _ocr_image(image: Image.Image) -> str:
    try:
        # Preserve table-like spacing where possible; OCR text remains reviewable.
        return pytesseract.image_to_string(image, config="--psm 6")
    except pytesseract.TesseractNotFoundError as exc:
        raise ProcessingError("OCR engine is unavailable on the server.") from exc


def extract_document(path: Path):
    """Return page tuples (page number, extracted text, extraction method)."""
    ext = path.suffix.lower()
    page_texts: list[tuple[int, str, str]] = []
    if ext == ".pdf":
        try:
            doc = fitz.open(path)
        except Exception as exc:
            raise ProcessingError("This PDF could not be opened.") from exc
        try:
            if doc.is_encrypted and not doc.authenticate(""):
                raise ProcessingError("Password-protected PDFs are not supported yet.")
            if len(doc) > 100:
                raise ProcessingError("PDF exceeds the 100-page limit.")
            for i, page in enumerate(doc, start=1):
                native = page.get_text("text", sort=True).strip()
                method = "Native PDF text"
                if len(native) < 12:
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                    native = _ocr_image(image)
                    method = "OCR"
                page_texts.append((i, native, method))
        finally:
            doc.close()
    else:
        try:
            with Image.open(path) as image:
                if image.width * image.height > 30_000_000:
                    raise ProcessingError("Image dimensions exceed the processing limit.")
                page_texts.append((1, _ocr_image(image.convert("RGB")), "OCR"))
        except ProcessingError:
            raise
        except Exception as exc:
            raise ProcessingError("This image could not be opened.") from exc
    return page_texts


def _extract_pdf_tables(path: Path):
    """Extract layout tables without assuming they are bank transactions."""
    extracted = []
    if path.suffix.lower() != ".pdf":
        return extracted
    try:
        with pdfplumber.open(path) as pdf:
            for page_no, page in enumerate(pdf.pages, start=1):
                try:
                    tables = page.extract_tables()
                except Exception:
                    tables = []
                for table_no, table in enumerate(tables or [], start=1):
                    for row_no, row in enumerate(table or [], start=1):
                        cells = [str(cell).strip() if cell is not None else "" for cell in row]
                        if any(cells):
                            extracted.append({
                                "File": path.name,
                                "Page": page_no,
                                "Table": table_no,
                                "Row": row_no,
                                "Cells": cells,
                                "Row Text": " | ".join(cells),
                            })
    except Exception:
        # The text/OCR path still supplies a useful raw-data workbook.
        return extracted
    return extracted


def _verify(rows: list[dict]):
    checks = []
    previous = None
    for row in rows:
        try:
            balance = Decimal(str(row["Balance"]).replace(",", "")) if row["Balance"] else None
            debit = Decimal(str(row["Debit"]).replace(",", "")) if row["Debit"] else Decimal("0")
            credit = Decimal(str(row["Credit"]).replace(",", "")) if row["Credit"] else Decimal("0")
        except (InvalidOperation, TypeError):
            checks.append({"Check": "Running balance", "Result": "Review", "Details": "Unrecognised amount format"})
            previous = None
            continue
        if balance is not None and previous is not None and (debit or credit):
            expected = previous - debit + credit
            checks.append({
                "Check": "Running balance",
                "Result": "Pass" if expected == balance else "Review",
                "Details": f"Expected {expected}; extracted {balance}",
            })
        elif balance is not None:
            checks.append({"Check": "Running balance", "Result": "Not checked", "Details": "Previous balance or debit/credit direction unavailable"})
        previous = balance
    if not rows:
        checks.append({"Check": "Transactions", "Result": "Review", "Details": "No confident transaction rows extracted; see Raw Data and Extracted Tables"})
    return checks


def process_files(paths: list[Path]):
    transactions, review, raw, methods, tables = [], [], [], [], []
    for path in paths:
        tables.extend(_extract_pdf_tables(path))
        for page_number, page_text, method in extract_document(path):
            methods.append({"File": path.name, "Page": page_number, "Method": method})
            lines = page_text.splitlines()
            for line in lines:
                if line.strip():
                    raw.append({"File": path.name, "Page": page_number, "Raw Text": line.strip()})
            rows, uncertain = parse_statement_lines(lines, page_number=page_number)
            for item in rows:
                data = item.to_dict()
                data["file_name"] = path.name
                transactions.append(data)
            for item in uncertain:
                item["file_name"] = path.name
                review.append(item)
    return transactions, review, raw, methods, tables


def export_result(transactions, review, raw, methods, tables, output_format: str) -> tuple[bytes, str, str]:
    tx_rows = [{
        "Date": x.get("date", ""),
        "Description": x.get("description", ""),
        "Reference/Cheque No.": x.get("reference", ""),
        "Debit": x.get("debit", ""),
        "Credit": x.get("credit", ""),
        "Balance": x.get("balance", ""),
        "Source Page": x.get("source_page", ""),
        "Source File": x.get("file_name", ""),
    } for x in transactions]
    if output_format == "csv":
        # CSV contains every extracted text row, not just recognised transactions.
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["File", "Page", "Raw Text"])
        writer.writeheader()
        writer.writerows(raw)
        return buffer.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "smartconvert-raw-data.csv"
    if output_format == "docx":
        doc = Document()
        doc.add_heading("SmartConvert AI — Extracted Document Data", 0)
        doc.add_paragraph("Verify extracted text and values against the original PDF.")
        for item in raw:
            doc.add_paragraph(f'{item["File"]} | Page {item["Page"]}: {item["Raw Text"]}')
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "smartconvert-extracted-data.docx"

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(tx_rows, columns=COLUMNS).to_excel(writer, sheet_name="Transactions", index=False)
        pd.DataFrame(tables, columns=["File", "Page", "Table", "Row", "Cells", "Row Text"]).to_excel(writer, sheet_name="Extracted Tables", index=False)
        pd.DataFrame(raw, columns=["File", "Page", "Raw Text"]).to_excel(writer, sheet_name="Raw Data", index=False)
        pd.DataFrame(review, columns=["file_name", "source_page", "raw_text", "reason"]).to_excel(writer, sheet_name="Review Required", index=False)
        pd.DataFrame(_verify(tx_rows)).to_excel(writer, sheet_name="Verification", index=False)
        pd.DataFrame(methods).to_excel(writer, sheet_name="Extraction Log", index=False)
        # Keep the original extracted rows visible even for PDFs with no detected table.
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for column_cells in sheet.columns:
                max_len = min(max((len(str(c.value or "")) for c in column_cells), default=10), 60)
                sheet.column_dimensions[column_cells[0].column_letter].width = max(12, max_len + 2)
    return buffer.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "smartconvert-result.xlsx"
