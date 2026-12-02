"""SmartConvert AI API entry point."""

from fastapi import FastAPI

app = FastAPI(
    title="SmartConvert AI",
    description="A private, accuracy-first document conversion service.",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a basic service health response."""
    return {"status": "ok", "project": "SmartConvert AI"}
