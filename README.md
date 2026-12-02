# SmartConvert AI

A private, accuracy-first document conversion project. The initial development focus is bank-statement PDF/image to structured Excel, with explicit review of uncertain data.

## Project status

**Phase 0 — repository foundation:** initial Python backend structure and health endpoint.

The extraction and verification engines are not implemented yet. No accuracy claim is made until the system has been tested against representative documents.

## Planned capabilities

- PDF to Excel, CSV, and Word
- JPG/PNG and scanned PDF to Excel using OCR
- Native PDF text/layout extraction and scanned-document OCR as separate agents
- Transaction reconstruction across pages
- Verification of debit/credit totals and running balances
- A Review Required workflow for uncertain values; the system must not silently guess

## Planned bank-statement workbook

1. Transactions
2. Raw Data
3. Review Required
4. Verification

The normalized transaction columns will be Date, Description, Reference/Cheque No., Debit, Credit, and Balance.

## Repository structure

backend/app contains the API, agents, extraction, reconstruction, verification, and exporters packages. The frontend and tests directories will hold the browser interface and automated tests.

## Run locally

Use Python 3.11 or newer.

Create and activate a virtual environment, then run:

    pip install -r requirements.txt
    uvicorn backend.app.main:app --reload

On Windows PowerShell, activate with .venv\\Scripts\\Activate.ps1. On macOS/Linux, use source .venv/bin/activate.

Open http://127.0.0.1:8000/health to check the API. Interactive API documentation is at http://127.0.0.1:8000/docs.

## Development principles

- Preserve original extracted text in raw data.
- Keep each transaction on its own row.
- Handle wrapped descriptions and page continuations.
- Detect possible duplicates.
- Verify balances and totals where source data permits.
- Send ambiguous rows to review instead of inventing values.
- Never commit private statements, credentials, or generated personal documents.

## Current limitations

This is only the starting structure. OCR, bank-format detection, transaction reconstruction, verification, export, and frontend features are future phases.
