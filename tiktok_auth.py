"""OAuth 2.0 helper for TikTok Content Posting API (video.upload)."""

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TOKENS_FILE = Path(__file__).parent / "tokens.json"
SCOPES = "video.upload"


def get_config() -> tuple[str, str, str]:
    client_key = os.getenv("TIKTOK_CLIENT_KEY", "").strip()
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("TIKTOK_REDIRECT_URI", "http://localhost:8080/callback").strip()
    if not client_key or not client_secret or client_key == "tu_client_key_aqui":
        raise RuntimeError(
            "Configura TIKTOK_CLIENT_KEY y TIKTOK_CLIENT_SECRET en tu archivo .env"
        )
    return client_key, client_secret, redirect_uri


def save_tokens(token_data: dict) -> dict:
    """Persist tokens with an explicit expiration timestamp."""
    now = int(time.time())
    expires_in = int(token_data.get("expires_in", 86400))
    token_data["obtained_at"] = now
    token_data["expires_at"] = now + expires_in
    TOKENS_FILE.write_text(json.dumps(token_data, indent=2), encoding="utf-8")
    return token_data


def load_tokens() -> dict:
    if not TOKENS_FILE.exists():
        raise FileNotFoundError(
            f"No se encontró {TOKENS_FILE.name}. Ejecuta primero: py tiktok_auth.py"
        )
    return json.loads(TOKENS_FILE.read_text(encoding="utf-8"))


def generate_pkce_pair() -> tuple[str, str]:
    """Generate (code_verifier, code_challenge) for OAuth 2.0 PKCE (S256)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def exchange_code_for_token(
    code: str,
    client_key: str,
    client_secret: str,
    redirect_uri: str,
    code_verifier: str,
) -> dict:
    resp = requests.post(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"Error al obtener token: {data}")
    return save_tokens(data)


def refresh_access_token() -> dict:
    """Refresh the stored access_token using refresh_token."""
    client_key, client_secret, _ = get_config()
    tokens = load_tokens()
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        raise RuntimeError("No hay refresh_token guardado. Vuelve a ejecutar: py tiktok_auth.py")

    resp = requests.post(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"Error al refrescar token: {data}")
    return save_tokens(data)


def get_valid_access_token() -> str:
    """Return a valid access_token, refreshing it automatically if close to expiry."""
    tokens = load_tokens()
    if int(time.time()) >= int(tokens.get("expires_at", 0)) - 120:
        tokens = refresh_access_token()
    return tokens["access_token"]


def run_oauth_flow() -> None:
    client_key, client_secret, redirect_uri = get_config()
    parsed_redirect = urllib.parse.urlparse(redirect_uri)
    host = parsed_redirect.hostname or "localhost"
    port = parsed_redirect.port or 8080
    callback_path = parsed_redirect.path or "/callback"

    state = secrets.token_urlsafe(16)
    code_verifier, code_challenge = generate_pkce_pair()
    params = urllib.parse.urlencode(
        {
            "client_key": client_key,
            "scope": SCOPES,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    auth_url = f"{AUTH_URL}?{params}"

    auth_result: dict[str, str | None] = {"code": None, "error": None}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            req_url = urllib.parse.urlparse(self.path)
            if req_url.path != callback_path:
                self.send_response(404)
                self.end_headers()
                return

            query = urllib.parse.parse_qs(req_url.query)
            if query.get("state", [""])[0] != state:
                auth_result["error"] = "Estado OAuth inválido (posible CSRF)."
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Invalid state.")
                return

            if "error" in query:
                auth_result["error"] = query.get("error_description", query["error"])[0]
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Authorization failed. Check terminal.")
                return

            auth_result["code"] = query.get("code", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"<h2>Autorizacion completada.</h2><p>Ya puedes cerrar esta pestana y volver a la terminal.</p>"
            )

        def log_message(self, format: str, *args) -> None:
            return  # Silence default HTTP server logs

    server = HTTPServer((host, port), CallbackHandler)
    print("\nAbre esta URL en tu navegador para autorizar tu cuenta de TikTok:\n")
    print(auth_url)
    print(f"\nEsperando callback en {redirect_uri} ...")
    webbrowser.open(auth_url)

    while auth_result["code"] is None and auth_result["error"] is None:
        server.handle_request()
    server.server_close()

    if auth_result["error"]:
        raise RuntimeError(f"Error de autorización: {auth_result['error']}")

    tokens = exchange_code_for_token(
        code=auth_result["code"],  # type: ignore[arg-type]
        client_key=client_key,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        code_verifier=code_verifier,
    )
    print(f"\nTokens guardados en {TOKENS_FILE.name}. Scope: {tokens.get('scope')}")


if __name__ == "__main__":
    run_oauth_flow()
