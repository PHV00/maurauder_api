"""Transporte serial limitado a diagnóstico: comando fixo info, sem passthrough."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

BAUD_RATE = 115200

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
    """Um dispositivo por vez; apenas leitura de informações do firmware."""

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

    def close(self) -> None:
        self._serial.close()


class DemoTransport:
    def query_info(self) -> str:
        return DEMO_INFO

    def close(self) -> None:
        pass


class DeviceService:
    """Mantém a sessão em memória e serializa chamadas concorrentes."""

    def __init__(self):
        self._lock = threading.RLock()
        self._transport: SerialTransport | DemoTransport | None = None
        self._port: str | None = None
        self._mode: str | None = None
        self._info: dict[str, str] = {}
        self._updated_at: str | None = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "connected": self._transport is not None,
                "mode": self._mode,
                "port": self._port,
                "baud_rate": BAUD_RATE,
                "last_refresh": self._updated_at,
            }

    def cached_info(self) -> dict[str, Any]:
        with self._lock:
            return {**self.status(), "device": dict(self._info)}

    def connect(self, mode: str, port: str | None = None) -> dict[str, Any]:
        with self._lock:
            if self._transport is not None:
                raise DeviceError("Desconecte a sessão atual antes de abrir outra.")
            if mode == "demo":
                self._transport = DemoTransport()
                self._port = None
            elif mode == "serial":
                if not port:
                    raise DeviceError("Selecione uma porta serial.")
                if port not in {p["device"] for p in list_serial_ports()["ports"]}:
                    raise DeviceError("Porta não encontrada. Atualize a lista de portas.")
                self._transport = SerialTransport(port)
                self._port = port
            else:
                raise DeviceError("Modo inválido.")
            self._mode = mode
            try:
                return self.refresh()
            except Exception:
                self.disconnect()
                raise

    def refresh(self) -> dict[str, Any]:
        with self._lock:
            if self._transport is None:
                raise DeviceError("Nenhum dispositivo conectado.")
            try:
                raw = self._transport.query_info()
            except DeviceError:
                self.disconnect()
                raise
            parsed = parse_info(raw)
            if not {"firmware", "version", "hardware"}.issubset(parsed):
                raise DeviceError(
                    "Resposta de info incompleta. Confira 115200 baud, reinicie com EN "
                    "e certifique-se de que a CLI está funcionando."
                )
            self._info = parsed
            self._updated_at = datetime.now(timezone.utc).isoformat()
            return self.cached_info()

    def disconnect(self) -> dict[str, Any]:
        with self._lock:
            transport, self._transport = self._transport, None
            self._port = self._mode = self._updated_at = None
            self._info = {}
            if transport:
                try:
                    transport.close()
                except OSError:
                    pass
            return self.status()
