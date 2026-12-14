"""orders-service: Microservicio de órdenes con verificación JWT, control de propiedad (BOLA) y SQL parametrizado."""

from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_PAGE_SIZE = 50
ALLOWED_INTERNAL_HOSTS = frozenset({"127.0.0.1", "localhost", "auth-service", "catalog-service"})
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OrderRepository:
    def __init__(self, db_path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def create(self, owner_id: str, product_id: str, quantity: int, unit_price: float) -> dict:
        total = round(quantity * unit_price, 2)
        cursor = self._conn.execute(
            "INSERT INTO orders (owner_id, product_id, quantity, unit_price, total, status) VALUES (?, ?, ?, ?, ?, ?)",
            (owner_id, product_id, quantity, unit_price, total, "confirmed"),
        )
        self._conn.commit()
        return self.get_by_id(int(cursor.lastrowid))  # type: ignore[return-value]

    def get_by_id(self, order_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row) if row is not None else None

    def list_for_user(self, owner_id: str, *, is_admin: bool, limit: int) -> list[dict]:
        safe_limit = max(1, min(limit, MAX_PAGE_SIZE))
        if is_admin:
            rows = self._conn.execute("SELECT * FROM orders ORDER BY id ASC LIMIT ?", (safe_limit,)).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM orders WHERE owner_id = ? ORDER BY id ASC LIMIT ?",
                (owner_id, safe_limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def search_by_status(self, status: str) -> list[dict]:
        # Corrección Escenario E10: consulta SQL parametrizada (?) y límite acotado
        rows = self._conn.execute(
            "SELECT * FROM orders WHERE status = ? ORDER BY id ASC LIMIT ?",
            (status, MAX_PAGE_SIZE),
        ).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        self._conn.close()


def _validate_internal_base(base_url: str) -> str | None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in ALLOWED_INTERNAL_HOSTS:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def verify_user(auth_service_url: str, auth_header: str) -> dict | None:
    base = _validate_internal_base(auth_service_url)
    if not base or not auth_header.startswith("Bearer "):
        return None
    req = urllib.request.Request(
        f"{base}/auth/verify",
        method="POST",
        headers={"Authorization": auth_header},
    )
    try:
        with _DIRECT_OPENER.open(req, timeout=3) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def fetch_product(catalog_service_url: str, product_id: str) -> dict | None:
    base = _validate_internal_base(catalog_service_url)
    safe_id = urllib.parse.quote(product_id, safe="")
    if not base or not safe_id:
        return None
    req = urllib.request.Request(f"{base}/products/{safe_id}", method="GET")
    try:
        with _DIRECT_OPENER.open(req, timeout=3) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def can_access_order(order: dict, claims: dict) -> bool:
    return claims.get("role") == "admin" or order.get("owner_id") == claims.get("sub")


def create_server(
    host: str = "127.0.0.1",
    port: int = 8003,
    *,
    auth_service_url: str | None = None,
    catalog_service_url: str | None = None,
    repository: OrderRepository | None = None,
) -> ThreadingHTTPServer:
    auth_url = auth_service_url or os.environ.get("AUTH_SERVICE_URL", "http://auth-service:8001")
    catalog_url = catalog_service_url or os.environ.get("CATALOG_SERVICE_URL", "http://catalog-service:8002")
    repo = repository if repository is not None else OrderRepository()

    class OrdersHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _send_json(self, status: int, body: dict) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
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

        def _authenticate(self) -> dict | None:
            claims = verify_user(auth_url, self.headers.get("Authorization", ""))
            if not claims or not claims.get("valid"):
                self._send_json(401, {"error": "Autenticación requerida"})
                return None
            return claims

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(200, {"service": "orders-service", "status": "ok"})
                return

            if parsed.path == "/orders":
                claims = self._authenticate()
                if not claims:
                    return
                query = urllib.parse.parse_qs(parsed.query)
                try:
                    req_limit = int(query.get("limit", ["20"])[0])
                except ValueError:
                    req_limit = 20
                safe_limit = max(1, min(req_limit, MAX_PAGE_SIZE))
                items = repo.list_for_user(
                    str(claims["sub"]),
                    is_admin=claims.get("role") == "admin",
                    limit=safe_limit,
                )
                self._send_json(200, {"items": items, "limit": safe_limit})
                return

            if parsed.path.startswith("/orders/"):
                claims = self._authenticate()
                if not claims:
                    return
                raw_id = parsed.path[len("/orders/"):]
                if not raw_id.isdigit():
                    self._send_json(400, {"error": "Identificador de orden inválido"})
                    return
                order = repo.get_by_id(int(raw_id))
                if not order:
                    self._send_json(404, {"error": "Orden no encontrada"})
                    return
                if not can_access_order(order, claims):
                    self._send_json(403, {"error": "Acceso denegado a recurso de otro usuario"})
                    return
                self._send_json(200, order)
                return

            self._send_json(404, {"error": "Recurso no encontrado"})

        def do_POST(self):  # noqa: N802
            if self.path != "/orders":
                self._send_json(404, {"error": "Recurso no encontrado"})
                return
            claims = self._authenticate()
            if not claims:
                return
            body = self._read_json()
            if not isinstance(body, dict):
                self._send_json(400, {"error": "Solicitud inválida"})
                return
            product_id = str(body.get("product_id", "")).strip()
            quantity = body.get("quantity")
            if not product_id or not isinstance(quantity, int) or quantity < 1 or quantity > 100:
                self._send_json(400, {"error": "product_id y quantity (1..100) son obligatorios"})
                return
            product = fetch_product(catalog_url, product_id)
            if not product:
                self._send_json(404, {"error": "Producto no disponible en catalog-service"})
                return
            created = repo.create(
                owner_id=str(claims["sub"]),
                product_id=product_id,
                quantity=quantity,
                unit_price=float(product["price"]),
            )
            self._send_json(201, created)

    return ThreadingHTTPServer((host, port), OrdersHandler)


if __name__ == "__main__":
    srv = create_server(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8003")),
    )
    srv.serve_forever()
