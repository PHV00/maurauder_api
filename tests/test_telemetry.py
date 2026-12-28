"""Testes dos novos contratos, persistência e privacidade sem ESP32 físico."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.services.metrics import parse_metrics
from app.services.serial_service import SerialTransport

HEADERS = {"X-Local-Client": "marauder-diagnostics"}
BODY = {"authorized": True}
ROUTES = {
    "wifi": "/api/wifi/sample",
    "ble": "/api/ble/sample",
    "deauth": "/api/wifi/deauth/sample",
    "gps": "/api/peripherals/gps/sample",
}


class MetricsTests(unittest.TestCase):
    def test_wifi_aggregates_only(self):
        m = parse_metrics("wifi", "RSSI: -57 Ch: 3 BSSID: AA:AA:AA:AA:AA:AA ESSID: private\nRSSI: -91 Ch: 3 BSSID: BB:BB:BB:BB:BB:BB\nRSSI: -50 Ch: 11 BSSID: CC:CC:CC:CC:CC:CC\nother text")
        self.assertEqual(m.observations, 3)
        self.assertEqual(m.channels, {3: 2, 11: 1})
        self.assertAlmostEqual(m.rssi_mean, -66.0)
        self.assertNotIn("private", m.model_dump_json())
        self.assertNotIn("AA:", m.model_dump_json())

    def test_ble_and_deauth(self):
        self.assertEqual(parse_metrics("ble", "RSSI: -70 Device: example\n").observations, 1)
        self.assertEqual(parse_metrics("deauth", "Starting Deauth Scan\nDeauth: example\n").observations, 1)
        self.assertEqual(parse_metrics("wifi", "RSSI: -999 Ch: 1\n").observations, 0)

    def test_gps_does_not_store_coordinates(self):
        m = parse_metrics("gps", "Satellites: 5\nFix: valid\nLatitude: 12.345\nLongitude: 67.891")
        self.assertEqual(m.satellites, 5)
        self.assertTrue(m.gps_fix)
        self.assertNotIn("12.345", m.model_dump_json())
        self.assertEqual(parse_metrics("gps", "nothing").observations, 0)

    def test_capture_fixed_stop_even_when_read_fails(self):
        t = SerialTransport.__new__(SerialTransport)
        t._serial = Mock()
        t._serial.read.side_effect = OSError("test")
        from app.services.serial_service import DeviceError
        with patch("app.services.serial_service.time.sleep"), self.assertRaises(DeviceError):
            t.collect("wifi")
        self.assertEqual([c.args[0] for c in t._serial.write.call_args_list], [b"sniffbeacon\n", b"stopscan\n"])


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.client = TestClient(self.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def connect(self):
        self.assertEqual(self.client.post("/api/connect", json={"mode": "demo"}, headers=HEADERS).status_code, 200)

    def test_all_routes_and_source_labels(self):
        self.connect()
        for kind, path in ROUTES.items():
            r = self.client.post(path, json=BODY, headers=HEADERS)
            self.assertEqual(r.status_code, 200, r.text)
            snapshot = r.json()
            self.assertEqual(snapshot["source"], "demo")
            self.assertEqual(snapshot["quality"], "simulated")
            self.assertEqual(snapshot["module"], kind)
            self.assertIsNotNone(snapshot["id"])
        state = self.client.get("/api/telemetry").json()
        self.assertEqual(set(state["latest"]), set(ROUTES))
        self.assertEqual(self.client.get("/api/wifi/channels").json()["module"], "wifi")
        self.assertEqual(self.client.get("/api/telemetry/rssi").json()["ble"]["module"], "ble")
        self.assertEqual(len(self.client.get("/api/history?source=demo").json()), 4)
        self.assertEqual(self.client.get("/api/history?source=serial").json(), [])

    def test_requests_require_authorization_and_local_header(self):
        for path in ROUTES.values():
            self.assertEqual(self.client.post(path, json=BODY).status_code, 403)
            self.assertEqual(self.client.post(path, json={"authorized": False}, headers=HEADERS).status_code, 422)
            self.assertEqual(self.client.post(path, json={"authorized": True,"command":"arbitrary"}, headers=HEADERS).status_code, 422)
            self.assertEqual(self.client.post(path, json=BODY, headers=HEADERS).status_code, 409)

    def test_history_and_exports(self):
        self.connect()
        self.client.post(ROUTES["wifi"], json=BODY, headers=HEADERS)
        self.client.post(ROUTES["ble"], json=BODY, headers=HEADERS)
        res = self.client.get("/api/reports/json?module=wifi")
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment", res.headers["content-disposition"])
        self.assertEqual(len(res.json()), 1)
        res = self.client.get("/api/reports/csv?module=ble&source=demo")
        self.assertEqual(res.status_code, 200)
        self.assertIn(",ble,demo,simulated,", res.text)
        self.assertNotIn(",wifi,", res.text)
        self.assertEqual(self.client.delete("/api/history").status_code, 403)
        self.assertEqual(self.client.delete("/api/history", headers=HEADERS).json()["deleted"], 2)
        self.assertEqual(self.client.get("/api/history").json(), [])

    def test_sd_local_aggregate_only(self):
        self.assertEqual(self.client.post("/api/peripherals/sd/inventory", json={"file_count":2,"total_bytes":20}, headers=HEADERS).status_code, 200)
        snap = self.client.get("/api/telemetry").json()["latest"]["sd"]
        self.assertEqual(snap["source"], "local_sd")
        self.assertEqual(snap["metrics"]["file_count"], 2)
        self.assertEqual(self.client.post("/api/peripherals/sd/inventory", json={"file_count":2,"total_bytes":20,"path":"private"}, headers=HEADERS).status_code, 422)

    def test_websocket_same_origin_read_only(self):
        self.connect()
        with self.client.websocket_connect("/api/telemetry/ws", headers={"Origin":"http://testserver"}) as ws:
            self.assertEqual(ws.receive_json()["mode"], "demo")
            ws.send_json({"command":"anything"})
            with self.assertRaises(WebSocketDisconnect) as cm:
                ws.receive_json()
            self.assertEqual(cm.exception.code, 1008)
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("/api/telemetry/ws", headers={"Origin":"https://example.com"}):
                pass

    def test_openapi_new_routes(self):
        spec=self.client.get("/openapi.json").json()
        for path in (*ROUTES.values(), "/api/telemetry", "/api/history", "/api/reports/json",
                     "/api/reports/csv", "/api/peripherals/status", "/api/peripherals/sd/inventory",
                     "/api/wifi/channels", "/api/telemetry/rssi"):
            self.assertIn(path,spec["paths"])

    @patch("app.services.marauder_service.SerialTransport")
    @patch("app.services.marauder_service.list_serial_ports")
    def test_serial_mode_mock_no_identifiers_and_no_data(self, ports, transport):
        ports.return_value={"serial_available": True,"ports":[{"device":"COM9"}]}
        transport.return_value.query_info.return_value="Firmware: Marauder\nVersion: v1.22.0\nHardware: Marauder v7"
        transport.return_value.collect.return_value="RSSI: -60 Ch: 6 BSSID: AA:BB:CC:DD:EE:FF ESSID: private"
        self.assertEqual(self.client.post("/api/connect",json={"mode":"serial","port":"COM9"},headers=HEADERS).status_code,200)
        r=self.client.post(ROUTES["wifi"],json=BODY,headers=HEADERS)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["source"],"serial")
        self.assertEqual(r.json()["metrics"]["channels"],{"6":1})
        self.assertNotIn("private",self.client.get("/api/reports/json").text)
        self.assertNotIn("AA:BB",self.client.get("/api/reports/json").text)
        transport.return_value.collect.return_value="Unrecognized firmware output"
        r=self.client.post(ROUTES["ble"],json=BODY,headers=HEADERS)
        self.assertEqual(r.json()["quality"],"no_data")
        self.assertNotIn("Unrecognized",r.text)

    def test_history_persists_on_disk(self):
        with tempfile.TemporaryDirectory(dir=".") as folder:
            path=Path(folder)/"test.sqlite3"
            with TestClient(create_app(testing=True, history_path=path)) as c:
                c.post("/api/connect",json={"mode":"demo"},headers=HEADERS)
                c.post(ROUTES["wifi"],json=BODY,headers=HEADERS)
            with TestClient(create_app(testing=True, history_path=path)) as c:
                self.assertEqual(len(c.get("/api/history").json()),1)
