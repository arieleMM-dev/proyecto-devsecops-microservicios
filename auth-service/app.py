"""auth-service: Microservicio de autenticación JWT (HMAC-SHA256) y usuarios."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PBKDF2_SCHEME = "pbkdf2_sha256"
PBKDF2_DEFAULT_ITERATIONS = 600_000
PBKDF2_MIN_ITERATIONS = 120_000
PBKDF2_MAX_ITERATIONS = 2_000_000
JWT_ISSUER = os.environ.get("JWT_ISSUER", "shoplite-auth")
JWT_AUDIENCE = os.environ.get("JWT_AUDIENCE", "shoplite-api")
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def get_pbkdf2_iterations() -> int:
    raw = os.environ.get("PBKDF2_ITERATIONS", str(PBKDF2_DEFAULT_ITERATIONS))
    try:
        configured = int(raw)
    except ValueError:
        configured = PBKDF2_DEFAULT_ITERATIONS
    return max(PBKDF2_MIN_ITERATIONS, min(configured, PBKDF2_MAX_ITERATIONS))


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt if salt is not None else secrets.token_bytes(16)
    iterations = get_pbkdf2_iterations()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, iterations)
    return f"{PBKDF2_SCHEME}${iterations}${salt_bytes.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) == 4:
            scheme, iterations_raw, salt_hex, expected_hex = parts
            iterations = int(iterations_raw)
        elif len(parts) == 3:
            # Compatibilidad con hashes previos sin coste embebido.
            scheme, salt_hex, expected_hex = parts
            iterations = PBKDF2_MIN_ITERATIONS
        else:
            return False
        if scheme != PBKDF2_SCHEME or not PBKDF2_MIN_ITERATIONS <= iterations <= PBKDF2_MAX_ITERATIONS:
            return False
        salt = bytes.fromhex(salt_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()
        return hmac.compare_digest(actual, expected_hex)
    except (ValueError, TypeError):
        return False


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET", "").strip()
    if len(secret) < 16:
        raise RuntimeError("JWT_SECRET debe definirse por variable de entorno (>= 16 caracteres).")
    return secret


def issue_token(user_id: str, role: str, *, ttl_seconds: int = 900) -> str:
    secret = get_jwt_secret()
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "role": role,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + max(60, min(ttl_seconds, 3600)),
    }
    head_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    body_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{head_b64}.{body_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{head_b64}.{body_b64}.{_b64url_encode(sig)}"


def verify_token(token: str) -> dict | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        head_b64, body_b64, sig_b64 = parts
        header = json.loads(_b64url_decode(head_b64))
        if header.get("alg") != "HS256":
            return None
        secret = get_jwt_secret()
        expected_sig = hmac.new(
            secret.encode("utf-8"),
            f"{head_b64}.{body_b64}".encode("ascii"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(body_b64))
        exp = payload.get("exp")
        if not isinstance(exp, int) or exp <= int(time.time()):
            return None
        if payload.get("iss") != JWT_ISSUER or payload.get("aud") != JWT_AUDIENCE:
            return None
        if not payload.get("sub") or not payload.get("role"):
            return None
        return payload
    except Exception:  # noqa: BLE001 — fail-closed en validación de token
        return None


def build_default_users() -> dict[str, dict[str, str]]:
    admin_pwd = os.environ.get("SEED_ADMIN_PASSWORD", "")
    user_pwd = os.environ.get("SEED_USER_PASSWORD", "")
    users: dict[str, dict[str, str]] = {}
    if admin_pwd:
        users["admin"] = {"id": "usr-admin", "role": "admin", "password_hash": hash_password(admin_pwd)}
    if user_pwd:
        users["alice"] = {"id": "usr-alice", "role": "customer", "password_hash": hash_password(user_pwd)}
        users["bob"] = {"id": "usr-bob", "role": "customer", "password_hash": hash_password(user_pwd)}
    return users


def create_server(
    host: str = "127.0.0.1",
    port: int = 8001,
    users: dict | None = None,
    *,
    max_failed_attempts: int = 8,
    rate_window_seconds: int = 60,
) -> ThreadingHTTPServer:
    store = users if users is not None else build_default_users()
    failed_attempts: dict[str, list[float]] = {}
    attempts_lock = threading.Lock()

    def _is_rate_limited(client_ip: str) -> bool:
        if max_failed_attempts <= 0:
            return False
        now = time.monotonic()
        with attempts_lock:
            recent = [
                ts for ts in failed_attempts.get(client_ip, [])
                if now - ts < max(1, rate_window_seconds)
            ]
            failed_attempts[client_ip] = recent
            return len(recent) >= max_failed_attempts

    def _record_failure(client_ip: str) -> None:
        if max_failed_attempts <= 0:
            return
        with attempts_lock:
            failed_attempts.setdefault(client_ip, []).append(time.monotonic())

    def _clear_failures(client_ip: str) -> None:
        with attempts_lock:
            failed_attempts.pop(client_ip, None)

    class AuthHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _request_id(self) -> str:
            existing = getattr(self, "_cached_request_id", "")
            if existing:
                return existing
            candidate = self.headers.get("X-Request-ID", "").strip()
            if not _REQUEST_ID_PATTERN.fullmatch(candidate):
                candidate = secrets.token_hex(16)
            self._cached_request_id = candidate
            return candidate

        def _send_json(self, status: int, body: dict, extra_headers: dict | None = None) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Request-ID", self._request_id())
            self.send_header("Content-Length", str(len(raw)))
            for header, value in (extra_headers or {}).items():
                self.send_header(header, value)
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    return None
                return json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeError, json.JSONDecodeError):
                return None

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                self._send_json(200, {"service": "auth-service", "status": "ok"})
                return
            self._send_json(404, {"error": "Recurso no encontrado"})

        def do_POST(self):  # noqa: N802
            if self.path == "/auth/login":
                body = self._read_json()
                if not isinstance(body, dict):
                    self._send_json(400, {"error": "Solicitud inválida"})
                    return
                username = str(body.get("username", "")).strip()
                password = str(body.get("password", ""))
                client_ip = self.client_address[0]
                if _is_rate_limited(client_ip):
                    self._send_json(
                        429,
                        {"error": "Demasiados intentos fallidos. Intente más tarde."},
                        {"Retry-After": str(max(1, rate_window_seconds))},
                    )
                    return
                record = store.get(username)
                if not record or not verify_password(password, record["password_hash"]):
                    _record_failure(client_ip)
                    self._send_json(401, {"error": "Credenciales inválidas"})
                    return
                _clear_failures(client_ip)
                token = issue_token(record["id"], record["role"])
                self._send_json(200, {"access_token": token, "token_type": "bearer", "role": record["role"]})
                return

            if self.path == "/auth/verify":
                auth_header = self.headers.get("Authorization", "")
                if not auth_header.startswith("Bearer "):
                    self._send_json(401, {"error": "Token requerido"})
                    return
                claims = verify_token(auth_header[7:].strip())
                if not claims:
                    self._send_json(401, {"error": "Token inválido o expirado"})
                    return
                self._send_json(200, {"valid": True, "sub": claims["sub"], "role": claims["role"]})
                return

            self._send_json(404, {"error": "Recurso no encontrado"})

    return ThreadingHTTPServer((host, port), AuthHandler)


if __name__ == "__main__":
    srv = create_server(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8001")),
    )
    with suppress(KeyboardInterrupt):
        srv.serve_forever()
    srv.server_close()
