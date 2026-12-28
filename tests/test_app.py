import unittest
from fastapi.testclient import TestClient
from app.main import create_app
from app.serial_service import DeviceService, DeviceError, parse_info

HEADERS = {"X-Local-Client": "marauder-diagnostics"}


class ParserTests(unittest.TestCase):
    def test_parses_response_without_private_network_fields(self):
        sample = "#info\r\nFirmware: Marauder\r\nVersion: v1.22.0\r\nHardware: Marauder v7\r\nESP-IDF: v5.5.1\r\nStation MAC: xx:xx:xx\r\n"
        result = parse_info(sample)
        self.assertEqual(result["version"], "v1.22.0")
        self.assertEqual(result["hardware"], "Marauder v7")
        self.assertNotIn("station_mac", result)

    def test_partial_info(self):
        self.assertEqual(parse_info("random line\nVersion: test"), {"version": "test"})

    def test_no_connection(self):
        with self.assertRaises(DeviceError):
            DeviceService().refresh()


class APITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app(testing=True))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def test_demo_lifecycle(self):
        self.assertFalse(self.client.get("/api/status").json()["connected"])
        r = self.client.post("/api/connect",json={"mode":"demo"},headers=HEADERS)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["mode"],"demo")
        self.assertEqual(r.json()["device"]["version"],"demo")
        self.assertEqual(self.client.get("/api/info").json()["device"]["version"],"demo")
        self.assertEqual(self.client.post("/api/info/refresh",headers=HEADERS).status_code,200)
        self.assertEqual(self.client.post("/api/connect",json={"mode":"demo"},headers=HEADERS).status_code,409)
        self.assertFalse(self.client.post("/api/disconnect",headers=HEADERS).json()["connected"])
        self.assertEqual(self.client.get("/api/info").json()["device"],{})

    def test_rejects_remote_origin_and_invalid_host(self):
        headers = {**HEADERS, "Origin":"https://example.com"}
        self.assertEqual(self.client.post("/api/connect",json={"mode":"demo"},headers=headers).status_code,403)
        self.assertEqual(self.client.get("/api/status",headers={"Host":"attacker.example"}).status_code,400)
        self.assertEqual(self.client.get("/api/status",headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)

    def test_mutations_require_local_header(self):
        self.assertEqual(self.client.post("/api/connect",json={"mode":"demo"}).status_code,403)

    def test_invalid_port_and_no_command_passthrough(self):
        self.assertEqual(self.client.post("/api/connect",json={"mode":"serial"},headers=HEADERS).status_code,409)
        self.assertEqual(self.client.post("/api/connect",json={"mode":"demo","command":"arbitrary"},headers=HEADERS).status_code,422)
        self.assertEqual(self.client.post("/api/command",json={"command":"info"},headers=HEADERS).status_code,404)

    def test_dashboard(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.assertIn("Marauder Diagnostics",self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)

if __name__ == "__main__":
    unittest.main()
