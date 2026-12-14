"""Pruebas de integración entre los 3 microservicios (Etapa DEV)."""

from __future__ import annotations

import unittest

from helpers import MicroservicesCluster, http_json


class MicroservicesIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = MicroservicesCluster()
        cls.cluster.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.stop()

    def test_all_three_services_report_healthy_and_communicate(self) -> None:
        for url, expected_name in (
            (self.cluster.auth_url, "auth-service"),
            (self.cluster.catalog_url, "catalog-service"),
            (self.cluster.orders_url, "orders-service"),
        ):
            status, data = http_json(f"{url}/health")
            self.assertEqual(status, 200)
            self.assertEqual(data["service"], expected_name)

        token = self.cluster.login("alice", self.cluster.user_pwd)
        status, order = http_json(
            f"{self.cluster.orders_url}/orders",
            method="POST",
            body={"product_id": "prod-1", "quantity": 2},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(order["product_id"], "prod-1")
        self.assertEqual(order["total"], 150.0)


if __name__ == "__main__":
    unittest.main()
