"""Composição da aquisição, histórico e publicação de estado."""
from datetime import datetime, timezone

from ..schemas.telemetry import Metrics, RadioModule, Snapshot, SDInventoryRequest, TelemetryState
from .history_service import HistoryService
from .marauder_service import DeviceService


class TelemetryService:
    def __init__(self, device: DeviceService, history: HistoryService):
        self.device = device
        self.history = history

    def sample(self, module: RadioModule) -> Snapshot:
        return self.history.add(self.device.sample(module))

    def inventory(self, body: SDInventoryRequest) -> Snapshot:
        return self.history.add(Snapshot(
            module="sd", source="local_sd", timestamp=datetime.now(timezone.utc).isoformat(),
            quality="local_inventory", duration_seconds=0,
            metrics=Metrics(file_count=body.file_count, total_bytes=body.total_bytes),
        ))

    def state(self) -> TelemetryState:
        status = self.device.status()
        latest = {}
        # Não misturar uma sessão simulada com a fonte serial. Inventário é independente.
        mode = status["mode"]
        if mode:
            for module in ("wifi", "ble", "deauth", "gps"):
                matches = self.history.list(module=module, source=mode, limit=1)
                if matches:
                    latest[module] = matches[0]
        matches = self.history.list(module="sd", source="local_sd", limit=1)
        if matches:
            latest["sd"] = matches[0]
        return TelemetryState(connected=status["connected"], mode=mode, latest=latest)
