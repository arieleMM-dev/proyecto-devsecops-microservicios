"""Pruebas unitarias de orders-service (Etapa DEV)."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

_APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
_SPEC = importlib.util.spec_from_file_location("orders_service_app", _APP_PATH)
assert _SPEC and _SPEC.loader
orders_app = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(orders_app)


class OrdersUnitTest(unittest.TestCase):
    def test_repository_parameterized_queries_and_ownership_policy(self) -> None:
        repo = orders_app.OrderRepository(":memory:")
        try:
            order = repo.create("usr-alice", "prod-1", 2, 75.0)
            # Fallo intencional de prueba unitaria para validar Escenario E09
            self.assertEqual(order["total"], 999.0)
            self.assertEqual(order["owner_id"], "usr-alice")

            # Verificar política BOLA/IDOR
            self.assertTrue(orders_app.can_access_order(order, {"sub": "usr-alice", "role": "customer"}))
            self.assertTrue(orders_app.can_access_order(order, {"sub": "usr-admin", "role": "admin"}))
            self.assertFalse(orders_app.can_access_order(order, {"sub": "usr-bob", "role": "customer"}))

            # Verificar aislamiento en listados por usuario
            self.assertEqual(len(repo.list_for_user("usr-alice", is_admin=False, limit=10)), 1)
            self.assertEqual(len(repo.list_for_user("usr-bob", is_admin=False, limit=10)), 0)
            self.assertEqual(len(repo.list_for_user("usr-admin", is_admin=True, limit=10)), 1)
        finally:
            repo.close()


if __name__ == "__main__":
    unittest.main()
