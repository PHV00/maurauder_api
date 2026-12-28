"""Parsers baseados na CLI v1.22.0. Nunca retornam rótulos de rede ou logs."""
import json
import re
from collections import Counter
from statistics import mean

SETTINGS = ("ForcePMKID", "ForceProbe", "SavePCAP", "EnableLED", "EPDeauth", "ChanHop", "Censor")
CAPABILITIES = {"spiffs-backup", "spiffs-backup-status", "spiffs-restore", "sd-stream"}


def protocol_fields(raw: str, transaction: str) -> dict:
    for line in raw.splitlines():
        if not line.startswith("@MARAUDER:") or len(line) > 4096:
            continue
        try:
            value = json.loads(line.removeprefix("@MARAUDER:"))
        except (ValueError, RecursionError):
            continue
        if not isinstance(value, dict) or value.get("tx") != transaction or value.get("command") != "protocolinfo":
            continue
        version = value.get("protocol")
        status = value.get("status")
        if type(version) is not int or not 1 <= version <= 100 or status not in ("success", "error"):
            continue
        caps = value.get("capabilities")
        return {"protocol": version, "transaction_matched": True, "status": status,
                "capabilities": sorted({cap for cap in caps if isinstance(cap, str) and cap in CAPABILITIES}) if isinstance(caps, list) and status == "success" else []}
    return {}


def settings_fields(raw: str) -> dict:
    values = dict.fromkeys(SETTINGS)
    # The source prints Name, Type, Value on three consecutive lines.
    for match in re.finditer(r"(?im)^Name: ([A-Za-z]+)\s*\nType: bool\s*\nValue: (true|false|1|0)\s*$", raw):
        name = match[1]
        if name in values:
            values[name] = match[2].lower() in {"true", "1"}
    return values


def channel_field(raw: str) -> int | None:
    values = [int(line.strip()) for line in raw.splitlines() if re.fullmatch(r"\s*\d{1,2}\s*", line)]
    if len(values) == 1 and 1 <= values[0] <= 14:
        return values[0]
    return None


AP_ROW = re.compile(r"^\[(\d{1,6})\]\[CH:(\d{1,2})\] .{0,256}? (-?\d{1,3})( \(selected\))?$")


def inventory_fields(raw: str, incomplete: bool) -> dict:
    channels: Counter[int] = Counter()
    signals = []
    indices = set()
    selected = 0
    summary = None
    malformed = False
    for line in raw.splitlines():
        row = AP_ROW.fullmatch(line)
        if row:
            idx, channel, rssi = map(int, row.groups()[:3])
            if idx in indices or not 1 <= channel <= 14 or not -127 <= rssi <= 0:
                malformed = True
                continue
            indices.add(idx)
            channels[channel] += 1
            signals.append(rssi)
            selected += bool(row[4])
        elif line.startswith("[") and "[CH:" in line:
            malformed = True
        elif (match := re.fullmatch(r"(\d{1,6}) selected", line.strip())):
            summary = int(match[1])
    # Confirm completeness using native footer and contiguous row indices.
    if incomplete or malformed or summary is None or summary != selected or indices != set(range(len(indices))):
        return {}
    return {"access_points": len(indices), "channels": dict(sorted(channels.items())),
            "rssi_mean": round(mean(signals), 1) if signals else None}


def packet_fields(raw: str) -> dict:
    # Native output is label: cumulative counter, repeated over time.
    # Do not sum cumulative readings or correlate by label (which may collide).
    counts = []
    started = False
    for line in raw.splitlines(keepends=True):
        if not line.endswith(('\n', '\r')):
            continue
        line = line.rstrip('\r\n')
        if re.fullmatch(r"Starting ?Packet Count Scan\. Stop with stopscan", line.strip(), re.I):
            started = True
            continue
        if not started:
            continue
        match = re.fullmatch(r"[^\r\n]{1,128}: (\d{1,10})", line)
        if match and int(match[1]) <= 2**32 - 1:
            counts.append(int(match[1]))
    return {"counter_reports": len(counts), "highest_counter": max(counts)} if counts else {}


BEACON_ROW = re.compile(r"^\s*(-?\d{1,3}) Ch: (\d{1,2}) ((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}) ESSID:")


def inventory_sample_fields(raw: str) -> dict:
    """Deduplicate only within this window; discard all identifiers immediately."""
    latest = {}
    for line in raw.splitlines():
        row = BEACON_ROW.match(line)
        if row and -127 <= int(row[1]) <= 0 and 1 <= int(row[2]) <= 14:
            latest[row[3].lower()] = (int(row[2]), int(row[1]))
    if not latest:
        return {}
    channels = Counter(channel for channel, _ in latest.values())
    return {"access_points": len(latest), "channels": dict(sorted(channels.items())),
            "rssi_mean": round(mean(rssi for _, rssi in latest.values()), 1)}
