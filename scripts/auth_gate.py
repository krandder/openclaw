"""
Cookie-based auth gate for *.futarchy.ai dashboards.

Endpoints:
  GET  /login   - HTML login form
  POST /login   - validate credentials, set signed cookie, redirect
  GET  /verify  - check cookie -> 200 or 401
  GET  /logout  - clear cookie, redirect to login

Cookie format: username:expiry:hmac_signature
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlencode
import hashlib
import hmac
import json
import os
import time

import bcrypt

HOST = "127.0.0.1"
PORT = int(os.environ.get("AUTH_GATE_PORT", "3100"))
COOKIE_NAME = "oc_auth"
COOKIE_DOMAIN = ".futarchy.ai"
COOKIE_MAX_AGE = 86400 * 7  # 7 days

CRED_DIR = Path(__file__).resolve().parent.parent / "credentials"
USERS_FILE = CRED_DIR / "dashboard-users.json"
SECRET_FILE = CRED_DIR / "auth-gate-secret.txt"

_users: dict[str, str] = {}
_secret: bytes = b""


def load_config():
    global _users, _secret
    _users = json.loads(USERS_FILE.read_text())
    _secret = SECRET_FILE.read_text().strip().encode()


def sign_cookie(username: str, expiry: int) -> str:
    payload = f"{username}:{expiry}"
    sig = hmac.new(_secret, payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_cookie(value: str) -> str | None:
    """Return username if cookie is valid, else None."""
    parts = value.split(":")
    if len(parts) != 3:
        return None
    username, expiry_str, sig = parts
    try:
        expiry = int(expiry_str)
    except ValueError:
        return None
    if time.time() > expiry:
        return None
    expected = hmac.new(_secret, f"{username}:{expiry}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return username


def check_password(username: str, password: str) -> bool:
    hashed = _users.get(username)
    if not hashed:
        return False
    return bcrypt.checkpw(password.encode(), hashed.encode())


LOGIN_HTML = """<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Login - OpenClaw Dashboards</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0;
         display: flex; align-items: center; justify-content: center; min-height: 100vh; }
  .card { background: #1e293b; border-radius: 12px; padding: 2rem; width: 100%;
          max-width: 380px; box-shadow: 0 4px 24px rgba(0,0,0,.4); }
  h1 { font-size: 1.25rem; margin-bottom: 1.5rem; text-align: center; }
  label { display: block; font-size: .875rem; margin-bottom: .25rem; color: #94a3b8; }
  input { width: 100%; padding: .6rem .75rem; border: 1px solid #334155; border-radius: 6px;
          background: #0f172a; color: #e2e8f0; font-size: 1rem; margin-bottom: 1rem; }
  input:focus { outline: none; border-color: #3b82f6; }
  button { width: 100%; padding: .7rem; border: none; border-radius: 6px; background: #3b82f6;
           color: #fff; font-size: 1rem; cursor: pointer; }
  button:hover { background: #2563eb; }
  .error { color: #f87171; font-size: .875rem; text-align: center; margin-bottom: 1rem; }
</style>
</head><body>
<div class="card">
  <h1>OpenClaw Dashboards</h1>
  {{ERROR}}
  <form method="POST" action="/login">
    <input type="hidden" name="return" value="{{RETURN}}">
    <label for="username">Username</label>
    <input id="username" name="username" type="text" autocomplete="username" required>
    <label for="password">Password</label>
    <input id="password" name="password" type="password" autocomplete="current-password" required>
    <button type="submit">Sign in</button>
  </form>
</div>
</body></html>"""


class AuthHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # silence access logs

    def _get_cookie(self) -> str | None:
        cookies = self.headers.get("Cookie", "")
        for part in cookies.split(";"):
            part = part.strip()
            if part.startswith(f"{COOKIE_NAME}="):
                return part[len(COOKIE_NAME) + 1:]
        return None

    def _set_cookie(self, value: str):
        self.send_header(
            "Set-Cookie",
            f"{COOKIE_NAME}={value}; Path=/; Domain={COOKIE_DOMAIN}; "
            f"Max-Age={COOKIE_MAX_AGE}; HttpOnly; SameSite=Lax; Secure",
        )

    def _clear_cookie(self):
        self.send_header(
            "Set-Cookie",
            f"{COOKIE_NAME}=; Path=/; Domain={COOKIE_DOMAIN}; "
            f"Max-Age=0; HttpOnly; SameSite=Lax; Secure",
        )

    def _send_html(self, code: int, html: str):
        body = html.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/verify":
            cookie = self._get_cookie()
            if cookie:
                username = verify_cookie(cookie)
                if username:
                    self.send_response(200)
                    self.send_header("X-Auth-User", username)
                    self.end_headers()
                    return
            # Caddy forward_auth passes the original URI in X-Forwarded-Uri
            original_uri = self.headers.get("X-Forwarded-Uri", "/")
            original_host = self.headers.get("X-Forwarded-Host", "")
            return_url = f"https://{original_host}{original_uri}" if original_host else original_uri
            login_url = f"https://auth.futarchy.ai/login?{urlencode({'return': return_url})}"
            self.send_response(302)
            self.send_header("Location", login_url)
            self.end_headers()
            return

        if path == "/login":
            qs = parse_qs(parsed.query)
            return_url = qs.get("return", ["/"])[0]
            html = LOGIN_HTML.replace("{{ERROR}}", "").replace("{{RETURN}}", return_url)
            self._send_html(200, html)
            return

        if path == "/logout":
            self.send_response(302)
            self._clear_cookie()
            self.send_header("Location", "/login")
            self.end_headers()
            return

        # Default: redirect to login
        self.send_response(302)
        self.send_header("Location", "/login")
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/login":
            self.send_response(405)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode()
        params = parse_qs(body)

        username = params.get("username", [""])[0].strip().lower()
        password = params.get("password", [""])[0]
        return_url = params.get("return", ["/"])[0]

        if check_password(username, password):
            expiry = int(time.time()) + COOKIE_MAX_AGE
            cookie_val = sign_cookie(username, expiry)
            self.send_response(302)
            self._set_cookie(cookie_val)
            self.send_header("Location", return_url or "/")
            self.end_headers()
        else:
            html = LOGIN_HTML.replace(
                "{{ERROR}}", '<p class="error">Invalid username or password</p>'
            ).replace("{{RETURN}}", return_url)
            self._send_html(401, html)


if __name__ == "__main__":
    load_config()
    print(f"[auth-gate] Loaded {len(_users)} users from {USERS_FILE}")
    print(f"[auth-gate] Listening on {HOST}:{PORT}")
    server = ThreadingHTTPServer((HOST, PORT), AuthHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
