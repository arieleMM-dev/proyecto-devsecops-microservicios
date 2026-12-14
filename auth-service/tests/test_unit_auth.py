"""Pruebas unitarias de auth-service (Etapa DEV)."""

from __future__ import annotations

import importlib.util
import os
import secrets
import unittest
from pathlib import Path
from unittest.mock import patch

_APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
_SPEC = importlib.util.spec_from_file_location("auth_service_app", _APP_PATH)
assert _SPEC and _SPEC.loader
auth_app = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(auth_app)


class AuthUnitTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = patch.dict(os.environ, {"JWT_SECRET": secrets.token_hex(24)})
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()

    def test_password_hashing_and_verification(self) -> None:
        sample = secrets.token_urlsafe(12)
        hashed = auth_app.hash_password(sample)
        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))
        self.assertTrue(auth_app.verify_password(sample, hashed))
        self.assertFalse(auth_app.verify_password(sample + "x", hashed))

    def test_jwt_issue_verify_and_tamper_rejection(self) -> None:
        token = auth_app.issue_token("usr-alice", "customer", ttl_seconds=300)
        claims = auth_app.verify_token(token)
        self.assertIsNotNone(claims)
        assert claims is not None
        self.assertEqual(claims["sub"], "usr-alice")
        self.assertEqual(claims["role"], "customer")

        head, body, sig = token.split(".")
        tampered = f"{head}.{body}.{sig[:-2]}AA"
        self.assertIsNone(auth_app.verify_token(tampered))


if __name__ == "__main__":
    unittest.main()
