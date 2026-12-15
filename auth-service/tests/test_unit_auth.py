"""Pruebas unitarias y de seguridad de auth-service (Etapa DEV)."""

from __future__ import annotations

import hashlib
import http.client
import importlib.util
import json
import os
import secrets
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

_APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
_SPEC = importlib.util.spec_from_file_location("auth_service_app", _APP_PATH)
assert _SPEC and _SPEC.loader
auth_app = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(auth_app)


def _post_json(port: int, path: str, body: dict, request_id: str | None = None) -> tuple[int, dict, dict]:
    headers = {"Content-Type": "application/json"}
    if request_id:
        headers["X-Request-ID"] = request_id
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("POST", path, body=json.dumps(body), headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        return response.status, payload, response_headers
    finally:
        conn.close()


class AuthUnitTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = patch.dict(
            os.environ,
            {
                "JWT_SECRET": secrets.token_hex(24),
                "PBKDF2_ITERATIONS": "120000",
            },
        )
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()

    def test_password_hashing_and_verification(self) -> None:
        sample = secrets.token_urlsafe(12)
        hashed = auth_app.hash_password(sample)
        self.assertTrue(hashed.startswith("pbkdf2_sha256$120000$"))
        self.assertTrue(auth_app.verify_password(sample, hashed))
        self.assertFalse(auth_app.verify_password(sample + "x", hashed))

    def test_password_verification_supports_legacy_costless_format(self) -> None:
        sample = secrets.token_urlsafe(12)
        salt = b"0123456789abcdef"
        digest = hashlib.pbkdf2_hmac("sha256", sample.encode("utf-8"), salt, 120_000).hex()
        legacy_hash = f"pbkdf2_sha256${salt.hex()}${digest}"
        self.assertTrue(auth_app.verify_password(sample, legacy_hash))
        self.assertFalse(auth_app.verify_password(secrets.token_urlsafe(12), legacy_hash))

    def test_pbkdf2_cost_is_bounded(self) -> None:
        with patch.dict(os.environ, {"PBKDF2_ITERATIONS": "1"}):
            self.assertEqual(auth_app.get_pbkdf2_iterations(), auth_app.PBKDF2_MIN_ITERATIONS)
        with patch.dict(os.environ, {"PBKDF2_ITERATIONS": "99999999"}):
            self.assertEqual(auth_app.get_pbkdf2_iterations(), auth_app.PBKDF2_MAX_ITERATIONS)
        with patch.dict(os.environ, {"PBKDF2_ITERATIONS": "no-numerico"}):
            self.assertEqual(auth_app.get_pbkdf2_iterations(), auth_app.PBKDF2_DEFAULT_ITERATIONS)

    def test_jwt_issue_verify_and_tamper_rejection(self) -> None:
        token = auth_app.issue_token("usr-alice", "customer", ttl_seconds=300)
        claims = auth_app.verify_token(token)
        self.assertIsNotNone(claims)
        assert claims is not None
        self.assertEqual(claims["sub"], "usr-alice")
        self.assertEqual(claims["role"], "customer")
        self.assertEqual(claims["iss"], auth_app.JWT_ISSUER)
        self.assertEqual(claims["aud"], auth_app.JWT_AUDIENCE)

        head, body, sig = token.split(".")
        # Alterar un byte real de la firma evita un falso positivo si ya terminaba en "AA".
        sig_bytes = bytearray(auth_app._b64url_decode(sig))
        sig_bytes[0] ^= 0x01
        tampered_sig = auth_app._b64url_encode(bytes(sig_bytes))
        tampered = f"{head}.{body}.{tampered_sig}"
        self.assertIsNone(auth_app.verify_token(tampered))

    def test_expired_jwt_is_rejected(self) -> None:
        with patch.object(auth_app.time, "time", return_value=1_000_000):
            token = auth_app.issue_token("usr-alice", "customer", ttl_seconds=60)
        with patch.object(auth_app.time, "time", return_value=1_000_061):
            self.assertIsNone(auth_app.verify_token(token))

    def test_short_jwt_secret_fails_closed(self) -> None:
        with patch.dict(os.environ, {"JWT_SECRET": "corta"}):
            with self.assertRaises(RuntimeError):
                auth_app.issue_token("usr-alice", "customer")

    def test_login_rate_limit_and_request_id(self) -> None:
        password = secrets.token_urlsafe(12)
        bad_password = secrets.token_urlsafe(12)
        users = {
            "alice": {
                "id": "usr-alice",
                "role": "customer",
                "password_hash": auth_app.hash_password(password),
            }
        }
        server = auth_app.create_server(
            "127.0.0.1",
            0,
            users,
            max_failed_attempts=3,
            rate_window_seconds=60,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            for _ in range(2):
                status, _, _ = _post_json(
                    port,
                    "/auth/login",
                    {"username": "alice", "password": bad_password},
                )
                self.assertEqual(status, 401)

            status, _, response_headers = _post_json(
                port,
                "/auth/login",
                {"username": "alice", "password": password},
                request_id="auth-test-request-001",
            )
            self.assertEqual(status, 200)
            self.assertEqual(response_headers.get("x-request-id"), "auth-test-request-001")
            self.assertEqual(response_headers.get("cache-control"), "no-store")

            # El login correcto limpia los fallos previos; tras tres nuevos fallos se bloquea.
            for expected in (401, 401, 401, 429):
                status, _, response_headers = _post_json(
                    port,
                    "/auth/login",
                    {"username": "alice", "password": bad_password},
                )
                self.assertEqual(status, expected)
                if expected == 429:
                    self.assertEqual(response_headers.get("retry-after"), "60")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()