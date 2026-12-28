"""Consulta fixa da ajuda do firmware, sem ESP32 físico."""
import itertools
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.serial_service import SerialTransport, clean_help_output

HEADERS = {"X-Local-Client": "marauder-diagnostics"}


class FirmwareHelpTests(unittest.TestCase):
    def test_demo_requires_connection_header_and_marks_simulation(self):
        with TestClient(create_app(testing=True)) as client:
            self.assertEqual(client.post("/api/help").status_code, 403)
            self.assertEqual(client.post("/api/help", headers=HEADERS).status_code, 409)
            self.assertEqual(client.post("/api/connect", json={"mode":"demo"}, headers=HEADERS).status_code, 200)
            result = client.post("/api/help", headers=HEADERS)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["source"], "demo")
            self.assertIn("SIMULAÇÃO", result.json()["output"])
            self.assertFalse(result.json()["truncated"])
            self.assertEqual(client.get("/api/history").json(), [])
            self.assertIn("/api/help",client.get("/openapi.json").json()["paths"])

    @patch("app.services.marauder_service.SerialTransport")
    @patch("app.services.marauder_service.list_serial_ports")
    def test_serial_returns_actual_received_text_without_recording_history(self, ports, transport):
        ports.return_value={"serial_available":True,"ports":[{"device":"COM4"}]}
        transport.return_value.query_info.return_value="Firmware: Marauder\nVersion: v1.22.0\nHardware: Marauder v7"
        transport.return_value.query_help.return_value=("\x1b[32m#help\x1b[0m\r\nHelp contents\ninfo - device info", False)
        with TestClient(create_app(testing=True)) as client:
            client.post("/api/connect",json={"mode":"serial","port":"COM4"},headers=HEADERS)
            result=client.post("/api/help",headers=HEADERS)
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(result.json(),{"source":"serial","output":"#help\nHelp contents\ninfo - device info","truncated":False})
            transport.return_value.query_help.assert_called_once_with()
            self.assertEqual(client.get("/api/history").json(),[])
            transport.return_value.query_help.return_value=("#help\n", False)
            self.assertEqual(client.post("/api/help",headers=HEADERS).status_code,409)
            self.assertTrue(client.get("/api/status").json()["connected"])

    def test_transport_only_sends_fixed_help_command(self):
        transport=SerialTransport.__new__(SerialTransport)
        transport._serial=Mock()
        transport._serial.read.side_effect=itertools.chain([b"#help\n",b"Help contents\n"],itertools.repeat(b""))
        with patch("app.services.serial_service.time.monotonic",side_effect=itertools.count(0,0.4)):
            output,truncated=transport.query_help()
        self.assertEqual(output,"#help\nHelp contents\n")
        self.assertFalse(truncated)
        transport._serial.write.assert_called_once_with(b"help\n")

    def test_transport_marks_possible_truncation_at_byte_limit(self):
        transport=SerialTransport.__new__(SerialTransport)
        transport._serial=Mock()
        transport._serial.read.return_value=b"example"
        with patch("app.services.serial_service.HELP_MAX_BYTES",7):
            output,truncated=transport.query_help()
        self.assertEqual(output,"example")
        self.assertTrue(truncated)

    def test_clean_help_removes_incidental_identifiers_and_escapes(self):
        text=clean_help_output("\x1b[31mhelp\x1b[0m\r\nStation MAC: AA:BB:CC:DD:EE:FF\nPassword: private\n<text>")
        self.assertNotIn("\x1b",text)
        self.assertNotIn("AA:BB",text)
        self.assertNotIn("private",text)
        self.assertIn("<text>",text)
