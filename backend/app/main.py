"""SmartConvert AI API and responsive web dashboard.

The upload endpoint is intentionally rate/size constrained, but this first MVP
is not an authenticated private service. Do not upload sensitive statements
until private authentication and abuse protection are enabled.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
import io
import shutil

from backend.app.processing import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    ProcessingError,
    export_result,
    process_files,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_FILES = 10
MAX_BATCH_BYTES = 50 * 1024 * 1024

app = FastAPI(
    title="SmartConvert AI",
    description="An accuracy-first document conversion service.",
    version="0.3.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "project": "SmartConvert AI"}


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/convert", include_in_schema=False)
async def convert_documents(
    files: Annotated[list[UploadFile], File(description="PDF or image files")],
    output_format: Annotated[str, Form()] = "xlsx",
):
    if output_format not in {"xlsx", "csv", "docx"}:
        raise HTTPException(status_code=400, detail="Choose Excel, CSV or Word output.")
    if not files or len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Upload between 1 and {MAX_FILES} files.")

    temp_dir = Path(tempfile.mkdtemp(prefix="smartconvert-"))
    paths: list[Path] = []
    total = 0
    try:
        for index, upload in enumerate(files):
            original_name = Path(upload.filename or f"upload-{index}").name
            suffix = Path(original_name).suffix.lower()
            if suffix not in ALLOWED_EXTENSIONS:
                raise HTTPException(status_code=415, detail=f"Unsupported file type: {original_name}")
            destination = temp_dir / f"{index}{suffix}"
            size = 0
            with destination.open("wb") as target:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    total += len(chunk)
                    if size > MAX_FILE_BYTES:
                        raise HTTPException(status_code=413, detail=f"{original_name} exceeds 15 MB.")
                    if total > MAX_BATCH_BYTES:
                        raise HTTPException(status_code=413, detail="Combined upload exceeds 50 MB.")
                    target.write(chunk)
            if size == 0:
                raise HTTPException(status_code=400, detail=f"{original_name} is empty.")
            # Check file signatures instead of trusting only the extension.
            head = destination.read_bytes()[:16]
            valid = (
                (suffix == ".pdf" and head.startswith(b"%PDF-"))
                or (suffix in {".jpg", ".jpeg"} and head.startswith(b"\xff\xd8\xff"))
                or (suffix == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n"))
            )
            if not valid:
                raise HTTPException(status_code=415, detail=f"{original_name} does not match its file extension.")
            destination.original_name = original_name
            paths.append(destination)

        # Use original names for exported source traceability.
        for path in paths:
            path.name = getattr(path, "original_name", path.name)

        transactions, review, raw, methods = process_files(paths)
        payload, media_type, filename = export_result(
            transactions, review, raw, methods, output_format
        )
        return StreamingResponse(
            io.BytesIO(payload),
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
        )
    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    except ProcessingError as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail="Conversion failed. Please try another file.") from exc
    finally:
        for upload in files:
            await upload.close()
