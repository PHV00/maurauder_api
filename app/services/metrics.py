"""Extrai somente dados numéricos de observações, descartando texto/identificadores."""
import re
from collections import Counter
from statistics import mean

from ..schemas.telemetry import Metrics, RadioModule

RSSI = re.compile(r"^\s*(?:>\s*)?(?:(?:BLE|BT|Beacon|Deauth)\s*[:|-]\s*)?RSSI\s*[:=]\s*(-?\d{1,3})(?!\d)", re.I)
# Exact upstream v1.22.0 serial prefixes, not device names or arbitrary strings.
NATIVE_WIFI = re.compile(r"^\s*(-?\d{1,3}) Ch: (\d{1,2}) (?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2} ESSID:")
NATIVE_BLE = re.compile(r"^\s*(-?\d{1,3}) Device: ")
CHANNEL = re.compile(r"\b(?:ch|channel)\s*[:=]\s*(\d{1,2})(?!\d)", re.I)
# Apenas indicadores reconhecíveis; nunca tratar silêncio como ausência de eventos.
DEAUTH = re.compile(r"^\s*(?:>\s*)?deauth(?:entication)?\s*[:|-]\s*.+", re.I)
SATELLITES = re.compile(r"^\s*(?:>\s*)?(?:satellites|sats)\s*[:=]\s*(\d{1,3})\s*$", re.I)
FIX = re.compile(r"^\s*(?:>\s*)?(?:gps\s+)?fix\s*[:=]\s*(yes|no|true|false|valid|invalid|1|0)\s*$", re.I)


def parse_metrics(module: RadioModule, raw: str) -> Metrics:
    result = Metrics()
    signals = []
    channels: Counter[int] = Counter()
    for line in raw.splitlines():
        # Uma linha longa não deve ser reinterpretada como registros independentes.
        if len(line) > 1024:
            continue
        if module == "gps":
            sat = SATELLITES.match(line)
            fix = FIX.match(line)
            if sat and 0 <= int(sat[1]) <= 100:
                result.satellites = int(sat[1])
            if fix:
                result.gps_fix = fix[1].lower() in {"yes", "true", "valid", "1"}
            continue
        native = NATIVE_WIFI.match(line) if module == "wifi" else NATIVE_BLE.match(line) if module == "ble" else None
        match = native or RSSI.match(line)
        deauth = module == "deauth" and DEAUTH.match(line)
        if not match and not deauth:
            continue
        if match:
            value = int(match[1])
            if not -127 <= value <= 0:
                continue
            signals.append(value)
        result.observations += 1
        if module == "wifi" and match:
            # O canal deve estar junto do RSSI, antes de campos de identificação.
            if native:
                channel = int(native[2])
            else:
                tail = line[match.end():].split("BSSID:", 1)[0].split("ESSID:", 1)[0]
                ch = CHANNEL.search(tail)
                channel = int(ch[1]) if ch else 0
            if 1 <= channel <= 14:
                channels[channel] += 1
    result.channels = dict(sorted(channels.items()))
    if signals:
        result.signal_samples = len(signals)
        result.rssi_mean = round(mean(signals), 1)
        result.rssi_min, result.rssi_max = min(signals), max(signals)
        if module == "ble":
            result.rssi_bands = dict(Counter("forte" if v >= -60 else "moderado" if v >= -80 else "fraco" for v in signals))
    if module == "gps":
        result.observations = int(result.satellites is not None or result.gps_fix is not None)
    return result


def simulated_metrics(module: RadioModule) -> Metrics:
    # Dados sintéticos e identificados; jamais confundidos com medições reais.
    return {
        "wifi": Metrics(observations=36, signal_samples=36, rssi_mean=-63.5,
                        rssi_min=-91, rssi_max=-38, channels={1: 8, 3: 2, 6: 15, 11: 11}),
        "ble": Metrics(observations=24, signal_samples=24, rssi_mean=-71.2,
                       rssi_min=-96, rssi_max=-49, rssi_bands={"forte": 5, "moderado": 13, "fraco": 6}),
        "deauth": Metrics(observations=3, signal_samples=3, rssi_mean=-72,
                          rssi_min=-80, rssi_max=-65),
        "gps": Metrics(observations=1, satellites=7, gps_fix=True),
    }[module]
