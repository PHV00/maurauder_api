"""Testes de integração da arquitetura modular, sem hardware físico."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import get_http_port
from app.main import create_app
from app.services.marauder_service import DeviceService

HEADERS = {"X-Local-Client": "marauder-diagnostics"}


class ModularTests(unittest.TestCase):
    def test_openapi_contract(self):
        with TestClient(create_app(testing=True)) as client:
            spec = client.get("/openapi.json").json()
            self.assertEqual(spec["info"]["version"], "0.3.0")
            self.assertTrue({
                "/api/ports", "/api/status", "/api/connect",
                "/api/disconnect", "/api/info", "/api/info/refresh",
            }.issubset(spec["paths"]))
            self.assertEqual(spec["paths"]["/api/info"]["get"]["tags"], ["Diagnóstico"])
            self.assertIn("DiagnosticResponse", spec["components"]["schemas"])
            self.assertEqual(client.get("/docs").status_code, 200)

    def test_app_instances_are_isolated(self):
        with TestClient(create_app(testing=True)) as first, TestClient(create_app(testing=True)) as second:
            self.assertEqual(first.post("/api/connect", json={"mode": "demo"}, headers=HEADERS).status_code, 200)
            self.assertFalse(second.get("/api/status").json()["connected"])

    def test_lifespan_closes_session(self):
        service = DeviceService()
        with TestClient(create_app(service, testing=True)) as client:
            client.post("/api/connect", json={"mode": "demo"}, headers=HEADERS)
            self.assertTrue(service.status()["connected"])
        self.assertFalse(service.status()["connected"])

    @patch("app.services.marauder_service.SerialTransport")
    @patch("app.services.marauder_service.list_serial_ports")
    def test_serial_session_with_mock_transport(self, ports, transport):
        ports.return_value = {"serial_available": True, "ports": [{"device": "COM9"}]}
        transport.return_value.query_info.return_value = (
            "Firmware: Marauder\nVersion: v1.22.0\nHardware: Marauder v7\n"
            "Station MAC: 00:00:00:00:00:00\n"
        )
        with TestClient(create_app(testing=True)) as client:
            result = client.post("/api/connect", json={"mode": "serial", "port": "COM9"}, headers=HEADERS)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["device"]["firmware"], "Marauder")
            self.assertNotIn("station_mac", result.json()["device"])
            transport.assert_called_once_with("COM9")
            transport.return_value.query_info.assert_called_once()
            client.post("/api/disconnect", headers=HEADERS)
            transport.return_value.close.assert_called_once()

    @patch("app.core.config.load_dotenv")
    def test_configured_http_port(self, _):
        with patch.dict(os.environ, {"MARAUDER_API_PORT": "8081"}):
            self.assertEqual(get_http_port(), 8081)
        with patch.dict(os.environ, {"MARAUDER_API_PORT": "70000"}):
            with self.assertRaises(ValueError):
                get_http_port()

    def test_failed_connection_and_mutation_headers(self):
        with TestClient(create_app(testing=True)) as client:
            for route in ("/api/disconnect", "/api/info/refresh"):
                self.assertEqual(client.post(route).status_code, 403)
            self.assertEqual(client.post("/api/info/refresh", headers=HEADERS).status_code, 409)
            self.assertFalse(client.get("/api/status").json()["connected"])
