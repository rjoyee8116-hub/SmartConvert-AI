"""SmartConvert AI application entry point.

The initial public landing page does not require login.
Document upload and conversion endpoints are not implemented yet.
Authentication must be enabled before adding public document upload features.
"""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(
    title="SmartConvert AI",
    description="An accuracy-first document conversion service.",
    version="0.2.1",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Public health endpoint used by the hosting platform."""
    return {"status": "ok", "project": "SmartConvert AI"}


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home():
    return HTMLResponse("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartConvert AI</title><style>
body{font-family:Arial,sans-serif;background:#f3f5f9;margin:0;color:#172033}
main{max-width:850px;margin:8vh auto;padding:24px}.panel{background:white;padding:28px;border-radius:16px;box-shadow:0 8px 30px #18243a12}
</style></head><body><main><section class="panel"><h1>SmartConvert AI</h1>
<p>Your document conversion workspace.</p>
<p><strong>Setup stage:</strong> Website foundation is online-ready.</p>
<p>PDF/image conversion tools are still under development and are not available yet.</p>
</section></main></body></html>""")
