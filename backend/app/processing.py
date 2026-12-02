"""Document processing and export pipeline.

OCR requires the Tesseract binary installed by the container image.
Ambiguous statement rows are retained in Review Required rather than guessed.
"""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import fitz
import pandas as pd
import pytesseract
from docx import Document
from PIL import Image

from backend.app.extraction.transactions import parse_statement_lines

MAX_FILE_BYTES = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
COLUMNS = ["Date", "Description", "Reference/Cheque No.", "Debit", "Credit", "Balance", "Source Page"]


class ProcessingError(ValueError):
    pass


def _ocr_image(image: Image.Image) -> str:
    try:
        return pytesseract.image_to_string(image, config="--psm 6")
    except pytesseract.TesseractNotFoundError as exc:
        raise ProcessingError("OCR engine is unavailable on the server.") from exc


def extract_document(path: Path):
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
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), alpha=False)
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
            ok = expected == balance
            checks.append({
                "Check": "Running balance",
                "Result": "Pass" if ok else "Review",
                "Details": f"Expected {expected}; extracted {balance}",
            })
        elif balance is not None:
            checks.append({"Check": "Running balance", "Result": "Not checked", "Details": "Previous balance or debit/credit direction unavailable"})
        previous = balance
    if not rows:
        checks.append({"Check": "Transactions", "Result": "Review", "Details": "No confident transaction rows extracted"})
    return checks


def process_files(paths: list[Path]):
    transactions, review, raw = [], [], []
    methods = []
    for path in paths:
        for page_number, text, method in extract_document(path):
            methods.append({"File": path.name, "Page": page_number, "Method": method})
            lines = text.splitlines()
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
    return transactions, review, raw, methods


def export_result(transactions, review, raw, methods, output_format: str) -> tuple[bytes, str, str]:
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
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(tx_rows[0].keys()) if tx_rows else COLUMNS + ["Source File"])
        writer.writeheader()
        writer.writerows(tx_rows)
        return buffer.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "smartconvert-transactions.csv"
    if output_format == "docx":
        doc = Document()
        doc.add_heading("SmartConvert AI — Extracted Transactions", 0)
        doc.add_paragraph("Review all extracted values against the original statement.")
        table = doc.add_table(rows=1, cols=6)
        table.style = "Light Shading Accent 1"
        for cell, heading in zip(table.rows[0].cells, COLUMNS[:6]):
            cell.text = heading
        for row in tx_rows:
            cells = table.add_row().cells
            for cell, key in zip(cells, COLUMNS[:6]):
                cell.text = str(row.get(key, ""))
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "smartconvert-transactions.docx"

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(tx_rows, columns=COLUMNS + ["Source File"]).to_excel(writer, sheet_name="Transactions", index=False)
        pd.DataFrame(raw, columns=["File", "Page", "Raw Text"]).to_excel(writer, sheet_name="Raw Data", index=False)
        pd.DataFrame(review, columns=["file_name", "source_page", "raw_text", "reason"]).to_excel(writer, sheet_name="Review Required", index=False)
        pd.DataFrame(_verify(tx_rows)).to_excel(writer, sheet_name="Verification", index=False)
        pd.DataFrame(methods).to_excel(writer, sheet_name="Extraction Log", index=False)
    return buffer.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "smartconvert-result.xlsx"
