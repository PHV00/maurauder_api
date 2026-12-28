"""Transporte serial limitado a consultas e amostras diagnósticas fixas."""
from __future__ import annotations

import re
import time
from uuid import uuid4
from typing import Any

from ..core.config import BAUD_RATE
from ..schemas.telemetry import RadioModule
from .native import SETTINGS

FIELDS = {
    "firmware": "firmware",
    "version": "version",
    "hardware": "hardware",
    "esp-idf": "esp_idf",
    "app partition": "app_partition",
    "fcc id": "fcc_id",
}

# Dados fictícios, com identificação explícita de simulação.
DEMO_INFO = """#info
Firmware: Marauder (simulado)
Version: demo
Hardware: ESP32 (simulado)
App partition: app0
ESP-IDF: simulado
"""


# A consulta de ajuda nunca aceita um comando fornecido pelo cliente.
HELP_MAX_BYTES = 65536
HELP_TIMEOUT = 10.0
HELP_QUIET = 1.2
DEMO_HELP = """[SIMULAÇÃO: exemplo fictício, não é a lista real do firmware]
help - Mostrar ajuda
info - Mostrar informações do dispositivo
"""


def clean_help_output(raw: str) -> str:
    """Texto simples para exibição, removendo escapes e endereços incidentais."""
    raw = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)", "", raw)
    raw = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", raw)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    raw = "".join(c for c in raw if c in "\n\t" or c.isprintable())
    raw = re.sub(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])", "[MAC omitido]", raw)
    # Linhas de configuração que eventualmente apareçam junto à ajuda.
    raw = re.sub(r"(?im)^(\s*(?:password|passphrase|psk|token|ssid|station mac|bssid)\s*[:=]).*$", r"\1 [omitido]", raw)
    return raw.strip()


class DeviceError(RuntimeError):
    """Erro de conexão ou de protocolo, seguro para exibir na interface."""


def parse_info(raw: str) -> dict[str, str]:
    """Extrai uma lista permitida de campos; não guarda MACs nem logs brutos."""
    result: dict[str, str] = {}
    for line in raw.splitlines():
        key, sep, value = line.strip().partition(":")
        mapped = FIELDS.get(key.lower())
        if sep and mapped and value.strip():
            # Remove caracteres de controle, limita valores inesperados.
            result[mapped] = "".join(c for c in value.strip() if c.isprintable())[:180]
    return result


def list_serial_ports() -> dict[str, Any]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return {"serial_available": False, "ports": []}
    try:
        ports = [{"device": p.device, "description": p.description or "Porta serial"}
                 for p in list_ports.comports()]
    except OSError as exc:
        raise DeviceError("Não foi possível enumerar as portas seriais.") from exc
    return {"serial_available": True, "ports": sorted(ports, key=lambda p: p["device"])}


class SerialTransport:
    """Um dispositivo por vez; consultas e observações diagnósticas limitadas."""

    def __init__(self, port: str):
        try:
            import serial
        except ImportError as exc:
            raise DeviceError("PySerial não está instalado. Execute pip install -r requirements.txt.") from exc
        try:
            self._serial = serial.Serial(
                port=None,
                baudrate=BAUD_RATE,
                timeout=0.12,
                write_timeout=1,
                rtscts=False,
                dsrdtr=False,
            )
            self._serial.dtr = False
            self._serial.rts = False
            self._serial.port = port
            self._serial.open()
        except (serial.SerialException, OSError, ValueError) as exc:
            raise DeviceError(f"Não foi possível abrir {port}. Feche outros monitores seriais e confira o cabo.") from exc
        time.sleep(1.2)

    def query_info(self) -> str:
        """Consulta fixa, sem entrada externa; limita tempo e volume da resposta."""
        try:
            self._serial.reset_input_buffer()
            self._serial.write(b"info\n")
            self._serial.flush()
            buffer = bytearray()
            deadline = time.monotonic() + 3.0
            last_data: float | None = None
            while time.monotonic() < deadline and len(buffer) < 8192:
                chunk = self._serial.read(min(512, 8192 - len(buffer)))
                if chunk:
                    buffer.extend(chunk)
                    last_data = time.monotonic()
                elif last_data is not None and time.monotonic() - last_data >= 0.45:
                    text = buffer.decode("utf-8", errors="replace")
                    if {"firmware", "version", "hardware"}.issubset(parse_info(text)):
                        break
            return buffer.decode("utf-8", errors="replace")
        except (OSError, ValueError) as exc:
            raise DeviceError("Falha na comunicação serial. Reconecte o dispositivo.") from exc

    def query_help(self) -> tuple[str, bool]:
        """Obtém somente a ajuda nativa, com limite de tempo, bytes e silêncio."""
        try:
            self._serial.reset_input_buffer()
            self._serial.write(b"help\n")
            self._serial.flush()
            buffer = bytearray()
            deadline = time.monotonic() + HELP_TIMEOUT
            last_data: float | None = None
            while time.monotonic() < deadline and len(buffer) < HELP_MAX_BYTES:
                chunk = self._serial.read(min(512, HELP_MAX_BYTES - len(buffer)))
                if chunk:
                    buffer.extend(chunk)
                    last_data = time.monotonic()
                elif last_data is not None and time.monotonic() - last_data >= HELP_QUIET:
                    return buffer.decode("utf-8", errors="replace"), False
            return buffer.decode("utf-8", errors="replace"), bool(buffer)
        except (OSError, ValueError) as exc:
            raise DeviceError("Falha ao consultar help pela serial. Reconecte o dispositivo.") from exc

    def _query_native(self, command: bytes) -> tuple[str, bool]:
        """Only called by fixed internal methods. Bounded reads, no raw HTTP access."""
        try:
            self._serial.reset_input_buffer()
            self._serial.write(command)
            self._serial.flush()
            buffer = bytearray()
            deadline = time.monotonic() + 5.0
            last_data = None
            while time.monotonic() < deadline and len(buffer) < 65536:
                chunk = self._serial.read(min(512, 65536 - len(buffer)))
                if chunk:
                    buffer.extend(chunk)
                    last_data = time.monotonic()
                elif last_data is not None and time.monotonic() - last_data >= 0.8:
                    return buffer.decode("utf-8", errors="replace"), False
            return buffer.decode("utf-8", errors="replace"), True
        except (OSError, ValueError) as exc:
            raise DeviceError("Falha na consulta nativa do firmware.") from exc

    def query_protocol(self) -> tuple[str, bool, str]:
        transaction = uuid4().hex
        raw, incomplete = self._query_native(("protocolinfo --machine " + transaction + "\n").encode("ascii"))
        return raw, incomplete, transaction

    def query_settings(self) -> tuple[str, bool]:
        return self._query_native(b"settings\n")

    def change_setting(self, name: str, enabled: bool) -> None:
        if name not in SETTINGS or type(enabled) is not bool or (enabled and name in {"ForcePMKID", "ForceProbe", "SavePCAP", "EPDeauth"}):
            raise DeviceError("Alteração não permitida.")
        self._query_native(("settings -s " + name + (" enable" if enabled else " disable") + "\n").encode("ascii"))

    def query_channel(self) -> tuple[str, bool]:
        return self._query_native(b"channel\n")

    def query_inventory(self) -> tuple[str, bool]:
        return self._query_native(b"list -a\n")

    def collect_packets(self) -> str:
        return self._collect_command(b"packetcount\n", 5.0)

    def collect(self, module: RadioModule) -> str:
        """Janela curta e limitada; encerra a observação mesmo em caso de falha."""
        commands = {
            "wifi": b"sniffbeacon\n",
            "ble": b"sniffbt\n",
            "deauth": b"sniffdeauth\n",
            "gps": b"gpsdata\n",
        }
        return self._collect_command(commands[module], 7.0 if module == "gps" else 5.0)

    def _collect_command(self, command: bytes, duration: float) -> str:
        buffer = bytearray()
        started = False
        try:
            self._serial.reset_input_buffer()
            started = True
            self._serial.write(command)
            self._serial.flush()
            deadline = time.monotonic() + duration
            while time.monotonic() < deadline and len(buffer) < 65536:
                buffer.extend(self._serial.read(min(512, 65536 - len(buffer))))
        except (OSError, ValueError) as exc:
            raise DeviceError("Falha durante a amostra serial.") from exc
        finally:
            if started:
                try:
                    self._serial.write(b"stopscan\n")
                    self._serial.flush()
                    # A saída de encerramento pode conter identificadores; descartar.
                    time.sleep(0.3)
                    self._serial.reset_input_buffer()
                except (OSError, ValueError) as exc:
                    raise DeviceError("Não foi possível encerrar a amostra. Feche e reinicie o ESP32.") from exc
        # Verifica se a CLI voltou ao estado de consulta; não mantém observação contínua.
        if not {"firmware", "version", "hardware"}.issubset(parse_info(self.query_info())):
            raise DeviceError("CLI não confirmou o retorno ao estado de diagnóstico. Reinicie o ESP32.")
        return buffer.decode("utf-8", errors="replace")

    def close(self) -> None:
        self._serial.close()


class DemoTransport:
    def query_info(self) -> str:
        return DEMO_INFO

    def query_help(self) -> tuple[str, bool]:
        return DEMO_HELP, False

    def close(self) -> None:
        pass

