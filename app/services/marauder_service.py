"""Sessão e diagnóstico do dispositivo, independentes da camada HTTP."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from ..core.config import BAUD_RATE
from ..schemas.telemetry import RadioModule, Snapshot
from .metrics import parse_metrics, simulated_metrics
from .serial_service import DeviceError, DemoTransport, SerialTransport, list_serial_ports, parse_info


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

    def sample(self, module: RadioModule) -> Snapshot:
        """Medição agregada, sem selecionar dispositivos ou executar comandos livres."""
        with self._lock:
            if self._transport is None:
                raise DeviceError("Conecte o ESP32 ou inicie o modo simulação.")
            started = time.monotonic()
            if self._mode == "demo":
                metrics = simulated_metrics(module)
                quality = "simulated"
                source = "demo"
            else:
                try:
                    raw = self._transport.collect(module)
                    metrics = parse_metrics(module, raw)
                except DeviceError:
                    self.disconnect()
                    raise
                quality = "observed" if metrics.observations else "no_data"
                source = "serial"
            return Snapshot(
                module=module, source=source, timestamp=datetime.now(timezone.utc).isoformat(),
                quality=quality, duration_seconds=round(time.monotonic() - started, 2),
                metrics=metrics,
            )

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
