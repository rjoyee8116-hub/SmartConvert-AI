"""SmartConvert AI application entry point.

All routes except /health and /login require an authenticated session.
Set SECRET_KEY, SMARTCONVERT_USERNAME and SMARTCONVERT_PASSWORD in the
hosting provider's environment settings before using the service.
"""

import hmac
import os
import secrets
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI(
    title="SmartConvert AI",
    description="A private, accuracy-first document conversion service.",
    version="0.2.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def require_private_login(request: Request, call_next):
    """Protect every route except health check and login."""
    if request.url.path in {"/health", "/login"}:
        return await call_next(request)

    username = os.getenv("SMARTCONVERT_USERNAME")
    password = os.getenv("SMARTCONVERT_PASSWORD")
    if not username or not password:
        return JSONResponse(
            {"detail": "Private login is not configured. Set hosting environment variables."},
            status_code=503,
        )

    if not request.session.get("authenticated"):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Login required"}, status_code=401)
        return RedirectResponse(url="/login", status_code=303)

    return await call_next(request)


# SessionMiddleware must wrap the authentication middleware above.
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY") or secrets.token_urlsafe(32),
    session_cookie="smartconvert_session",
    max_age=60 * 60 * 12,
    same_site="strict",
    https_only=True,
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Public health endpoint used by the hosting platform."""
    return {"status": "ok", "project": "SmartConvert AI"}


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page(request: Request):
    username = os.getenv("SMARTCONVERT_USERNAME")
    password = os.getenv("SMARTCONVERT_PASSWORD")
    if not username or not password:
        return HTMLResponse(
            "<h2>Login setup required</h2><p>Set SMARTCONVERT_USERNAME and "
            "SMARTCONVERT_PASSWORD in the hosting environment settings.</p>",
            status_code=503,
        )

    token = secrets.token_urlsafe(32)
    request.session["login_csrf"] = token
    return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartConvert AI Login</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#f3f5f9;font-family:Arial,sans-serif;color:#172033}}
.card{{width:min(92%,390px);background:white;padding:30px;border-radius:16px;box-shadow:0 12px 40px #18243a18}}
h1{{margin:0 0 8px;font-size:25px}}p{{color:#647084;margin:0 0 24px}}
label{{display:block;margin:16px 0 7px;font-weight:600}}input{{width:100%;padding:13px;border:1px solid #ccd3df;border-radius:8px;font-size:16px}}
button{{width:100%;margin-top:22px;padding:13px;border:0;border-radius:8px;background:#193b70;color:white;font-size:16px;font-weight:700}}
</style></head><body><main class="card"><h1>SmartConvert AI</h1><p>Sign in to your private workspace</p>
<form method="post" action="/login"><input type="hidden" name="csrf_token" value="{token}">
<label>Username</label><input name="username" autocomplete="username" required>
<label>Password</label><input name="password" type="password" autocomplete="current-password" required>
<button type="submit">Login</button></form></main></body></html>""")


@app.post("/login", include_in_schema=False)
async def login(request: Request):
    configured_username = os.getenv("SMARTCONVERT_USERNAME", "")
    configured_password = os.getenv("SMARTCONVERT_PASSWORD", "")
    if not configured_username or not configured_password:
        return JSONResponse({"detail": "Login is not configured"}, status_code=503)

    form = parse_qs((await request.body()).decode("utf-8", errors="replace"))
    csrf_token = form.get("csrf_token", [""])[0]
    expected_csrf = request.session.pop("login_csrf", "")
    if not expected_csrf or not hmac.compare_digest(csrf_token, expected_csrf):
        return HTMLResponse("Login page expired. Please try again.", status_code=400)

    supplied_username = form.get("username", [""])[0]
    supplied_password = form.get("password", [""])[0]
    username_ok = hmac.compare_digest(supplied_username, configured_username)
    password_ok = hmac.compare_digest(supplied_password, configured_password)
    if not (username_ok and password_ok):
        return HTMLResponse(
            "<p>Incorrect username or password.</p><p><a href='/login'>Try again</a></p>",
            status_code=401,
        )

    request.session.clear()
    request.session["authenticated"] = True
    return RedirectResponse(url="/", status_code=303)


@app.post("/logout", include_in_schema=False)
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home():
    return HTMLResponse("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartConvert AI</title><style>
body{font-family:Arial,sans-serif;background:#f3f5f9;margin:0;color:#172033}
main{max-width:850px;margin:8vh auto;padding:24px}.panel{background:white;padding:28px;border-radius:16px;box-shadow:0 8px 30px #18243a12}
button{padding:10px 16px;border:0;border-radius:8px;background:#193b70;color:white}
</style></head><body><main><section class="panel"><h1>SmartConvert AI</h1>
<p>Your private document conversion workspace.</p>
<p><strong>Setup stage:</strong> Secure website foundation is online-ready.</p>
<p>PDF/image conversion tools are still under development and are not available yet.</p>
<form method="post" action="/logout"><button type="submit">Logout</button></form>
</section></main></body></html>""")
