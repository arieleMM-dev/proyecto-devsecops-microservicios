"""Pruebas funcionales extremo a extremo del flujo de negocio (Etapa TEST)."""

from __future__ import annotations

import unittest

from helpers import MicroservicesCluster, http_json


class FunctionalFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = MicroservicesCluster()
        cls.cluster.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.stop()

    def test_end_to_end_admin_creates_product_and_customer_orders_it(self) -> None:
        admin_token = self.cluster.login("admin", self.cluster.admin_pwd)
        status, product = http_json(
            f"{self.cluster.catalog_url}/products",
            method="POST",
            body={"name": "SSD NVMe 1TB", "price": 99.5, "stock": 15},
            token=admin_token,
        )
        self.assertEqual(status, 201)

        alice_token = self.cluster.login("alice", self.cluster.user_pwd)
        status, order = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": product["id"], "quantity": 3},
            token=alice_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(order["total"], 298.5)

        status, fetched = http_json(f"{self.cluster.orders_url}/orders/{order['id']}", token=alice_token)
        self.assertEqual(status, 200)
        self.assertEqual(fetched["id"], order["id"])


if __name__ == "__main__":
    unittest.main()
