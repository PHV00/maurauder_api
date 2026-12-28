"""Sessão e diagnóstico do dispositivo, independentes da camada HTTP."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from ..core.config import BAUD_RATE
from ..schemas.telemetry import RadioModule, Snapshot
from ..schemas.device import FirmwareHelp
from ..schemas.native import ProtocolResult, SettingsResult, ChannelResult, InventoryResult, PacketResult, SettingChange
from .native import SETTINGS, protocol_fields, settings_fields, channel_field, inventory_fields, packet_fields, inventory_sample_fields
from .metrics import parse_metrics, simulated_metrics
from .serial_service import DeviceError, DemoTransport, SerialTransport, list_serial_ports, parse_info, clean_help_output


class DeviceService:
    """Mantém a sessão em memória e serializa chamadas concorrentes."""

    def __init__(self):
        self._lock = threading.RLock()
        self._transport: SerialTransport | DemoTransport | None = None
        self._port: str | None = None
        self._mode: str | None = None
        self._info: dict[str, str] = {}
        self._updated_at: str | None = None
        self._demo_settings = dict.fromkeys(SETTINGS, False)
        self._demo_settings['EnableLED'] = True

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
                self._demo_settings = dict.fromkeys(SETTINGS, False)
                self._demo_settings['EnableLED'] = True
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

    def query_help(self) -> FirmwareHelp:
        """Consulta de leitura, sem histórico e sem parâmetros de comando."""
        with self._lock:
            if self._transport is None:
                raise DeviceError("Conecte o ESP32 ou inicie o modo simulação.")
            try:
                raw, truncated = self._transport.query_help()
            except DeviceError:
                self.disconnect()
                raise
            output = clean_help_output(raw)
            meaningful = [line for line in output.splitlines()
                          if line.strip().casefold().strip("> #") not in {"", "help"}]
            if not meaningful:
                raise DeviceError("O firmware não retornou conteúdo de ajuda. Verifique a CLI e tente novamente.")
            return FirmwareHelp(source=self._mode, output=output, truncated=truncated)

    def _require_transport(self):
        if self._transport is None:
            raise DeviceError("Conecte o ESP32 ou inicie o modo simulação.")
        return self._transport

    def _native_base(self, recognized: bool, incomplete: bool = False):
        return dict(source=self._mode, quality="simulated" if self._mode == "demo" else
                    "observed" if recognized and not incomplete else "no_data",
                    timestamp=datetime.now(timezone.utc).isoformat(), incomplete=incomplete)

    def _native_call(self, method, *args):
        try:
            return method(*args)
        except DeviceError:
            self.disconnect()
            raise

    def protocol(self) -> ProtocolResult:
        with self._lock:
            transport = self._require_transport()
            start = time.monotonic()
            if self._mode == "demo":
                fields, incomplete = {"protocol": 1, "transaction_matched": True,
                                      "status": "success", "capabilities": []}, False
            else:
                raw, incomplete, tx = self._native_call(transport.query_protocol)
                fields = protocol_fields(raw, tx) if not incomplete else {}
            return ProtocolResult(**self._native_base(bool(fields), incomplete), **fields,
                                  latency_ms=round((time.monotonic()-start)*1000))

    def settings(self) -> SettingsResult:
        with self._lock:
            transport = self._require_transport()
            if self._mode == "demo":
                values, incomplete = dict(self._demo_settings), False
            else:
                raw, incomplete = self._native_call(transport.query_settings)
                values = settings_fields(raw) if not incomplete else dict.fromkeys(SETTINGS)
            return SettingsResult(**self._native_base(any(v is not None for v in values.values()), incomplete),
                                  settings=values)

    def set_setting(self, body: SettingChange) -> SettingsResult:
        with self._lock:
            transport = self._require_transport()
            if self._mode == "demo":
                self._demo_settings[body.name] = body.enabled
            else:
                self._native_call(transport.change_setting, body.name, body.enabled)
            result = self.settings()
            return result.model_copy(update={"confirmed": result.settings.get(body.name) is body.enabled})

    def channel(self) -> ChannelResult:
        with self._lock:
            transport = self._require_transport()
            if self._mode == "demo":
                channel, incomplete = 6, False
            else:
                raw, incomplete = self._native_call(transport.query_channel)
                channel = channel_field(raw) if not incomplete else None
            return ChannelResult(**self._native_base(channel is not None, incomplete), channel=channel)

    def network_inventory(self) -> InventoryResult:
        with self._lock:
            transport = self._require_transport()
            if self._mode == "demo":
                fields, incomplete = {"access_points": 5, "channels": {1: 1, 6: 3, 11: 1}, "rssi_mean": -64.2}, False
            else:
                raw, incomplete = self._native_call(transport.query_inventory)
                fields = inventory_fields(raw, incomplete)
            return InventoryResult(**self._native_base(bool(fields), incomplete), **fields)

    def inventory_sample(self) -> InventoryResult:
        with self._lock:
            transport = self._require_transport()
            if self._mode == "demo":
                fields = {"access_points": 4, "channels": {1: 1, 6: 2, 11: 1}, "rssi_mean": -66.2}
            else:
                if self.settings().settings.get("SavePCAP") is not False:
                    raise DeviceError("Desative SavePCAP no painel de configurações e confirme a leitura antes da coleta.")
                raw = self._native_call(transport.collect, "wifi")
                fields = inventory_sample_fields(raw)
            return InventoryResult(**self._native_base(bool(fields)), basis="sample", **fields)

    def packets(self) -> PacketResult:
        with self._lock:
            transport = self._require_transport()
            start = time.monotonic()
            if self._mode == "demo":
                fields = {"counter_reports": 5, "highest_counter": 42}
            else:
                # The actual firmware can save capture data. Fail closed if disabled
                # storage is not confirmed, rather than relying on a default.
                settings = self.settings()
                if settings.settings.get("SavePCAP") is not False:
                    raise DeviceError("Desative SavePCAP no painel de configurações e confirme a leitura antes da coleta.")
                raw = self._native_call(transport.collect_packets)
                fields = packet_fields(raw)
            return PacketResult(**self._native_base(bool(fields)), **fields,
                                duration_seconds=round(time.monotonic()-start, 2))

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
