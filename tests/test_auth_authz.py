"""Pruebas de autenticación y autorización: JWT, alg:none, BFLA y BOLA/IDOR (Etapa TEST)."""

from __future__ import annotations

import base64
import json
import unittest

from helpers import MicroservicesCluster, http_json, http_request


class AuthAndAuthzTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = MicroservicesCluster()
        cls.cluster.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.stop()

    def test_rejects_unauthenticated_and_forged_alg_none_tokens(self) -> None:
        # Sin token -> 401
        status, _ = http_json(f"{self.cluster.orders_url}/orders")
        self.assertEqual(status, 401)

        # Token falsificado con alg=none -> 401
        header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(
            json.dumps({"sub": "usr-admin", "role": "admin", "exp": 9_999_999_999}).encode()
        ).rstrip(b"=").decode()
        forged = f"{header}.{payload}."
        status, _ = http_json(f"{self.cluster.orders_url}/orders", token=forged)
        self.assertEqual(status, 401)

    def test_bfla_customer_cannot_create_catalog_products(self) -> None:
        alice_token = self.cluster.login("alice", self.cluster.user_pwd)
        status, _ = http_json(
            f"{self.cluster.catalog_url}/products",
            method="POST",
            body={"name": "No autorizado", "price": 10.0, "stock": 1},
            token=alice_token,
        )
        self.assertEqual(status, 403)

    def test_bola_customer_cannot_read_another_users_order(self) -> None:
        alice_token = self.cluster.login("alice", self.cluster.user_pwd)
        bob_token = self.cluster.login("bob", self.cluster.user_pwd)

        status, order = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-2", "quantity": 1},
            token=alice_token,
        )
        self.assertEqual(status, 201)

        # Bob intenta acceder a la orden de Alice -> 403 Prohibido
        status, _ = http_json(f"{self.cluster.orders_url}/orders/{order['id']}", token=bob_token)
        self.assertEqual(status, 403)

        # Admin sí puede auditar la orden -> 200 OK
        admin_token = self.cluster.login("admin", self.cluster.admin_pwd)
        status, audited = http_json(f"{self.cluster.orders_url}/orders/{order['id']}", token=admin_token)
        self.assertEqual(status, 200)
        self.assertEqual(audited["id"], order["id"])

    def test_order_list_is_isolated_per_user_and_preserves_request_id(self) -> None:
        alice_token = self.cluster.login("alice", self.cluster.user_pwd)
        bob_token = self.cluster.login("bob", self.cluster.user_pwd)

        status, order, headers = http_request(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-2", "quantity": 1},
            token=alice_token,
            request_id="orders-isolation-001",
        )
        self.assertEqual(status, 201)
        self.assertEqual(headers.get("x-request-id"), "orders-isolation-001")

        status, bob_orders = http_json(f"{self.cluster.orders_url}/orders", token=bob_token)
        self.assertEqual(status, 200)
        self.assertNotIn(order["id"], {item["id"] for item in bob_orders["items"]})
        self.assertTrue(all(item["owner_id"] == "usr-bob" for item in bob_orders["items"]))


if __name__ == "__main__":
    unittest.main()
