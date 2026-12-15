"""Pruebas de endpoints API, entradas y contrato OpenAPI (Etapa TEST)."""

from __future__ import annotations

import json
import unittest

from helpers import ROOT, MicroservicesCluster, http_json, http_request


class ApiEndpointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = MicroservicesCluster()
        cls.cluster.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.stop()

    def test_openapi_contract_has_schemas_security_and_error_responses(self) -> None:
        spec = json.loads((ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
        required_paths = {
            "/health",
            "/auth/login",
            "/auth/verify",
            "/products",
            "/products/{id}",
            "/orders",
            "/orders/{id}",
        }
        self.assertTrue(required_paths.issubset(spec["paths"]))
        self.assertEqual(spec["components"]["securitySchemes"]["bearerAuth"]["scheme"], "bearer")
        for schema_name in ("Product", "ProductInput", "Order", "OrderInput", "Error", "TokenResponse"):
            self.assertIn(schema_name, spec["components"]["schemas"])

        protected_operations = (
            ("/auth/verify", "post"),
            ("/products", "post"),
            ("/orders", "get"),
            ("/orders", "post"),
            ("/orders/{id}", "get"),
        )
        for path, method in protected_operations:
            operation = spec["paths"][path][method]
            self.assertIn({"bearerAuth": []}, operation["security"])
            self.assertIn("401", operation["responses"])
        self.assertIn("429", spec["paths"]["/auth/login"]["post"]["responses"])
        self.assertIn("409", spec["paths"]["/orders"]["post"]["responses"])

    def test_health_headers_and_catalog_pagination_contract(self) -> None:
        status, health, headers = http_request(
            f"{self.cluster.catalog_url}/health",
            request_id="health-request-001",
        )
        self.assertEqual(status, 200)
        self.assertEqual(health["service"], "catalog-service")
        self.assertEqual(headers.get("x-request-id"), "health-request-001")
        self.assertEqual(headers.get("cache-control"), "no-store")

        status, catalog = http_json(f"{self.cluster.catalog_url}/products?limit=5000")
        self.assertEqual(status, 200)
        self.assertLessEqual(catalog["limit"], 50)
        required_product_fields = {"id", "name", "price", "stock"}
        for item in catalog["items"]:
            self.assertTrue(required_product_fields.issubset(item))

    def test_order_input_validation_stock_and_missing_product(self) -> None:
        token = self.cluster.login("alice", self.cluster.user_pwd)

        for invalid_quantity in (True, 0, 999, 1.5):
            status, _ = http_json(
                f"{self.cluster.orders_url}/orders",
                method="POST",
                body={"product_id": "prod-1", "quantity": invalid_quantity},
                token=token,
            )
            self.assertEqual(status, 400)

        status, _ = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-inexistente", "quantity": 1},
            token=token,
        )
        self.assertEqual(status, 404)

        status, _ = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-3", "quantity": 13},
            token=token,
        )
        self.assertEqual(status, 409)

        status, _ = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body="texto-no-objeto",  # type: ignore[arg-type]
            token=token,
        )
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()