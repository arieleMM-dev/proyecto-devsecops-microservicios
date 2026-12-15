"""Utilidades compartidas para levantar los 3 microservicios en pruebas reales."""

from __future__ import annotations

import importlib.util
import json
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_request(
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    token: str | None = None,
    request_id: str | None = None,
) -> tuple[int, dict, dict[str, str]]:
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if request_id:
        headers["X-Request-ID"] = request_id
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _DIRECT_OPENER.open(req, timeout=5) as resp:
            response_headers = {key.lower(): value for key, value in resp.headers.items()}
            return resp.status, json.loads(resp.read().decode("utf-8")), response_headers
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        response_headers = {key.lower(): value for key, value in exc.headers.items()}
        exc.close()
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = {"raw": payload}
        return exc.code, parsed, response_headers


def http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    status, payload, _ = http_request(url, method=method, body=body, token=token)
    return status, payload


class MicroservicesCluster:
    """Levanta auth-service (Python), catalog-service (Node.js) y orders-service (Python) en localhost."""

    def __init__(self) -> None:
        self.jwt_secret = secrets.token_hex(24)
        self.admin_pwd = secrets.token_urlsafe(12)
        self.user_pwd = secrets.token_urlsafe(12)
        self._prev_env: dict[str, str | None] = {}
        self.auth_url = ""
        self.catalog_url = ""
        self.orders_url = ""
        self._auth_srv = None
        self._orders_srv = None
        self._catalog_proc = None

    def start(self) -> None:
        for key, val in (
            ("JWT_SECRET", self.jwt_secret),
            ("SEED_ADMIN_PASSWORD", self.admin_pwd),
            ("SEED_USER_PASSWORD", self.user_pwd),
        ):
            self._prev_env[key] = os.environ.get(key)
            os.environ[key] = val

        auth_mod = _load_module("cluster_auth_app", ROOT / "auth-service" / "app.py")
        orders_mod = _load_module("cluster_orders_app", ROOT / "orders-service" / "app.py")

        self._auth_srv = auth_mod.create_server("127.0.0.1", 0)
        auth_port = self._auth_srv.server_address[1]
        self.auth_url = f"http://127.0.0.1:{auth_port}"
        threading.Thread(target=self._auth_srv.serve_forever, daemon=True).start()

        catalog_port = _free_port()
        self.catalog_url = f"http://127.0.0.1:{catalog_port}"
        node_env = {
            **os.environ,
            "HOST": "127.0.0.1",
            "PORT": str(catalog_port),
            "AUTH_SERVICE_URL": self.auth_url,
        }
        self._catalog_proc = subprocess.Popen(
            ["node", str(ROOT / "catalog-service" / "server.js")],
            env=node_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 8.0
        while time.time() < deadline:
            try:
                status, _ = http_json(f"{self.catalog_url}/health")
                if status == 200:
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        else:
            self.stop()
            raise RuntimeError("catalog-service no respondió a tiempo en /health.")

        self._orders_srv = orders_mod.create_server(
            "127.0.0.1",
            0,
            auth_service_url=self.auth_url,
            catalog_service_url=self.catalog_url,
        )
        orders_port = self._orders_srv.server_address[1]
        self.orders_url = f"http://127.0.0.1:{orders_port}"
        threading.Thread(target=self._orders_srv.serve_forever, daemon=True).start()

    def login(self, username: str, password: str) -> str:
        status, data = http_json(
            f"{self.auth_url}/auth/login",
            method="POST",
            body={"username": username, "password": password},
        )
        if status != 200:
            raise AssertionError(f"Login falló ({status}): {data}")
        return str(data["access_token"])

    def stop(self) -> None:
        if self._orders_srv is not None:
            self._orders_srv.shutdown()
            self._orders_srv.server_close()
            repository = getattr(self._orders_srv, "repository", None)
            if repository is not None:
                repository.close()
        if self._auth_srv is not None:
            self._auth_srv.shutdown()
            self._auth_srv.server_close()
        if self._catalog_proc is not None:
            self._catalog_proc.terminate()
            try:
                self._catalog_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._catalog_proc.kill()
        for key, prev in self._prev_env.items():
            if prev is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = prev
