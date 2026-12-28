"""Native v1.22.0 formats, safety, and demo API. Fixtures are synthetic."""
import itertools
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.metrics import parse_metrics
from app.services.native import channel_field, inventory_fields, inventory_sample_fields, packet_fields, protocol_fields, settings_fields
from app.services.serial_service import SerialTransport, DeviceError

HEADERS = {"X-Local-Client": "marauder-diagnostics"}
AUTH = {"authorized": True}
PACKETS = {**AUTH, "selected_authorized": True}
SETTINGS = "#settings\nSettings\n---\nName: SavePCAP\nType: bool\nValue: false\n\nName: ClientPW\nType: string\nValue: private\n\nName: EnableLED\nType: bool\nValue: true\n"
LIST = "#list -a\n[0][CH:6] private -48 (selected)\n[1][CH:11] name -80\n1 selected\n"
COUNTERS = "#packetcount\nStartingPacket Count Scan. Stop with stopscan\nprivate: 32\nprivate: 40\nAA:BB:CC:DD:EE:FF: 2\n"


class NativeParserTests(unittest.TestCase):
    def test_protocol_matches_both_transaction_and_command(self):
        raw = ('@MARAUDER:{"protocol":1,"tx":"old","command":"protocolinfo","status":"success"}\n'
               '@MARAUDER:{"protocol":1,"tx":"abc","command":"backupstatus","status":"success"}\n'
               '@MARAUDER:{"protocol":1,"tx":"abc","command":"protocolinfo","status":"success","capabilities":["sd-stream","private",{}]}\n')
        fields = protocol_fields(raw, "abc")
        self.assertEqual(fields["capabilities"], ["sd-stream"])
        self.assertTrue(fields["transaction_matched"])
        self.assertEqual(protocol_fields(raw, "absent"), {})
        self.assertEqual(protocol_fields('@MARAUDER:{"protocol":true,"tx":"x","command":"protocolinfo","status":"success"}', "x"), {})
        self.assertEqual(protocol_fields("@MARAUDER:{invalid", "x"), {})

    def test_settings_only_recognized_booleans(self):
        values = settings_fields(SETTINGS)
        self.assertIs(values["SavePCAP"], False)
        self.assertIs(values["EnableLED"], True)
        self.assertIsNone(values["ChanHop"])
        self.assertNotIn("ClientPW", values)

    def test_native_channel(self):
        self.assertEqual(channel_field("#channel\n6\n>"), 6)
        for bad in ("", "15", "6\n11", "Ch: 6"):
            self.assertIsNone(channel_field(bad))

    def test_inventory_empty_vs_partial(self):
        self.assertEqual(inventory_fields(LIST, False), {"access_points": 2, "channels": {6: 1, 11: 1}, "rssi_mean": -64.0})
        self.assertEqual(inventory_fields("0 selected\n", False)["access_points"], 0)
        for raw, partial in ((LIST, True), (LIST.replace("1 selected", ""), False), (LIST.replace("[1]", "[2]"), False), ("unknown", False)):
            self.assertEqual(inventory_fields(raw, partial), {})

    def test_inventory_sample_deduplicates_only_within_window(self):
        raw = "-65 Ch: 1 AA:BB:CC:DD:EE:FF ESSID: private\n-50 Ch: 6 AA:BB:CC:DD:EE:FF ESSID: private\n-80 Ch: 11 11:22:33:44:55:66 ESSID: other"
        self.assertEqual(inventory_sample_fields(raw), {"access_points":2,"channels":{6:1,11:1},"rssi_mean":-65.0})
        self.assertEqual(inventory_sample_fields("unexpected"), {})

    def test_packets_not_summed_and_incomplete_line_ignored(self):
        self.assertEqual(packet_fields(COUNTERS+"incomplete: 999"), {"counter_reports":3,"highest_counter":40})
        self.assertEqual(packet_fields("private: 42\n"), {})

    def test_actual_radio_prefixes(self):
        wifi = parse_metrics("wifi", "-62 Ch: 6 AA:BB:CC:DD:EE:FF ESSID: private\n-70 Ch: 11 11:22:33:44:55:66 ESSID: x\n-40 Ch: 9 invalid ESSID: x")
        self.assertEqual(wifi.channels, {6:1,11:1})
        self.assertEqual(wifi.observations, 2)
        ble = parse_metrics("ble", "-49 Device: private\n-60 Device: x\n-80 Device: y\n-81 Device: z\n")
        self.assertEqual(ble.rssi_bands, {"forte":2,"moderado":1,"fraco":1})
        self.assertNotIn("private", ble.model_dump_json())

    def test_native_transport_fixed_commands_and_guard(self):
        serial = SerialTransport.__new__(SerialTransport)
        serial._serial = Mock()
        serial._serial.read.side_effect = itertools.chain([b"#channel\n6\n"], itertools.repeat(b""))
        with patch("app.services.serial_service.time.monotonic", side_effect=itertools.count(0,0.4)):
            self.assertEqual(serial.query_channel(), ("#channel\n6\n", False))
        serial._serial.write.assert_called_once_with(b"channel\n")
        with self.assertRaises(DeviceError):
            serial.change_setting("ForceProbe", True)
        with self.assertRaises(DeviceError):
            serial.change_setting("x\nother", False)
        self.assertEqual(serial._serial.write.call_count, 1)

    def test_native_protocol_transaction_generated_internally(self):
        serial = SerialTransport.__new__(SerialTransport)
        with patch.object(serial, "_query_native", return_value=("response", False)) as query:
            raw, incomplete, transaction = serial.query_protocol()
            self.assertEqual(len(transaction), 32)
            self.assertEqual(raw, "response")
            self.assertFalse(incomplete)
            query.assert_called_once_with(("protocolinfo --machine "+transaction+"\n").encode())

    def test_packet_capture_stop_even_when_failure(self):
        serial = SerialTransport.__new__(SerialTransport)
        serial._serial = Mock()
        serial._serial.read.side_effect = OSError("failure")
        with patch("app.services.serial_service.time.sleep"), self.assertRaises(DeviceError):
            serial.collect_packets()
        self.assertEqual([c.args[0] for c in serial._serial.write.call_args_list], [b"packetcount\n", b"stopscan\n"])


class NativeApiTests(unittest.TestCase):
    def test_new_demo_routes_settings_and_guards(self):
        routes = {
            "/api/protocol/diagnose": None, "/api/settings/read": None,
            "/api/settings/change": {"name":"EnableLED","enabled":False},
            "/api/wifi/channel/read": None, "/api/wifi/inventory": AUTH, "/api/wifi/inventory/sample": AUTH,
            "/api/wifi/packets/sample": PACKETS, "/api/ble/aggregate/sample": AUTH,
        }
        with TestClient(create_app(testing=True)) as c:
            spec = c.get("/openapi.json").json()
            for path, body in routes.items():
                self.assertIn(path, spec["paths"])
                self.assertEqual(c.post(path, json=body).status_code, 403)
                self.assertEqual(c.post(path, json=body, headers=HEADERS).status_code, 409)
            c.post("/api/connect", json={"mode":"demo"}, headers=HEADERS)
            for path, body in routes.items():
                r = c.post(path, json=body, headers=HEADERS)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.json()["source"], "demo")
                self.assertEqual(r.json()["quality"], "simulated")
            r = c.post("/api/settings/read", headers=HEADERS).json()
            self.assertIs(r["settings"]["EnableLED"], False)
            for bad in [{"name":"ForceProbe","enabled":True}, {"name":"SavePCAP","enabled":True}, {"name":"unknown","enabled":False}, {"name":"EnableLED","enabled":"false"}, {"name":"Censor","enabled":True,"command":"bad"}]:
                self.assertEqual(c.post("/api/settings/change",json=bad,headers=HEADERS).status_code, 422)
            self.assertEqual(c.post("/api/wifi/packets/sample",json=AUTH,headers=HEADERS).status_code,422)
            self.assertEqual(c.post("/api/wifi/inventory",json={"authorized":False},headers=HEADERS).status_code,422)
            self.assertEqual(len(c.get("/api/history").json()),1)  # BLE only
            self.assertIn("rssi_bands", c.get("/api/reports/csv").text)

    @patch("app.services.marauder_service.SerialTransport")
    @patch("app.services.marauder_service.list_serial_ports")
    def test_serial_readback_protocol_and_packet_preflight(self, ports, transport):
        ports.return_value={"serial_available":True,"ports":[{"device":"COM4"}]}
        t = transport.return_value
        t.query_info.return_value="Firmware: Marauder\nVersion: v1.22.0\nHardware: Marauder v7"
        t.query_protocol.return_value=('@MARAUDER:{"protocol":1,"tx":"abc","command":"protocolinfo","status":"success","capabilities":["sd-stream"]}\n',False,"abc")
        t.query_settings.return_value=(SETTINGS,False)
        t.query_inventory.return_value=(LIST,False)
        t.query_channel.return_value=("#channel\n6\n",False)
        t.collect_packets.return_value=COUNTERS
        t.collect.return_value="-49 Device: private\n-81 Device: secret\n"
        with TestClient(create_app(testing=True)) as c:
            c.post("/api/connect",json={"mode":"serial","port":"COM4"},headers=HEADERS)
            def post(path,body=None):
                r = c.post(path,json=body,headers=HEADERS)
                self.assertEqual(r.status_code,200,r.text)
                self.assertNotIn("private", r.text)
                self.assertNotIn("AA:BB", r.text)
                return r.json()
            self.assertTrue(post("/api/protocol/diagnose")["transaction_matched"])
            self.assertEqual(post("/api/wifi/channel/read")["channel"],6)
            self.assertEqual(post("/api/wifi/inventory",AUTH)["access_points"],2)
            t.collect.return_value="-50 Ch: 6 AA:BB:CC:DD:EE:FF ESSID: private\n"
            sample = post("/api/wifi/inventory/sample",AUTH)
            self.assertEqual(sample["basis"],"sample")
            self.assertEqual(sample["access_points"],1)
            t.collect.return_value="-49 Device: private\n-81 Device: secret\n"
            self.assertEqual(post("/api/wifi/packets/sample",PACKETS)["highest_counter"],40)
            self.assertEqual(post("/api/ble/aggregate/sample",AUTH)["metrics"]["rssi_bands"],{"forte":1,"fraco":1})
            self.assertFalse(post("/api/settings/change",{"name":"EnableLED","enabled":False})["confirmed"])
            t.change_setting.assert_called_once_with("EnableLED",False)
            t.query_settings.return_value=(SETTINGS.replace("Value: false","Value: true"),False)
            self.assertEqual(c.post("/api/wifi/packets/sample",json=PACKETS,headers=HEADERS).status_code,409)
            t.collect_packets.assert_called_once_with()
            t.query_inventory.return_value=(LIST,True)
            self.assertEqual(post("/api/wifi/inventory",AUTH)["quality"],"no_data")
            t.query_channel.return_value=("unexpected",False)
            self.assertIsNone(post("/api/wifi/channel/read")["channel"])
            t.query_protocol.return_value=("unexpected",False,"abc")
            self.assertFalse(post("/api/protocol/diagnose")["transaction_matched"])
