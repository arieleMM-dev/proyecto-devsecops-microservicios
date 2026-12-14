"""Pruebas de endpoints API, validación de entradas y contrato OpenAPI (Etapa TEST)."""

from __future__ import annotations

import json
import unittest

from helpers import ROOT, MicroservicesCluster, http_json


class ApiEndpointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = MicroservicesCluster()
        cls.cluster.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.stop()

    def test_openapi_contract_and_endpoint_validation(self) -> None:
        spec = json.loads((ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
        for required_path in ("/health", "/auth/login", "/auth/verify", "/products", "/orders", "/orders/{id}"):
            self.assertIn(required_path, spec["paths"])

        # Límite de paginación acotado (API4:2023)
        status, catalog = http_json(f"{self.cluster.catalog_url}/products?limit=5000")
        self.assertEqual(status, 200)
        self.assertLessEqual(catalog["limit"], 50)

        # Producto inexistente devuelve 404
        alice_token = self.cluster.login("alice", self.cluster.user_pwd)
        status, _ = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-inexistente", "quantity": 1},
            token=alice_token,
        )
        self.assertEqual(status, 404)

        # Cantidad fuera de rango devuelve 400
        status, _ = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-1", "quantity": 999},
            token=alice_token,
        )
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
