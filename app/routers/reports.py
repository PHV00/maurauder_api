"""Histórico SQLite e exportação dos dados agregados."""
import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ..core.dependencies import TelemetryDep
from ..core.security import require_local_client
from ..schemas.telemetry import Module, Source, Snapshot

router = APIRouter(prefix="/api", tags=["Histórico e relatórios"])
Limit = Annotated[int, Query(ge=1, le=1000)]


@router.get("/history", response_model=list[Snapshot], summary="Consultar histórico")
def history(telemetry: TelemetryDep, module: Module | None = None,
            source: Source | None = None, limit: Limit = 100):
    return telemetry.history.list(module, source, limit)


@router.delete("/history", dependencies=[Depends(require_local_client)], summary="Limpar histórico local")
def clear_history(telemetry: TelemetryDep):
    return {"deleted": telemetry.history.clear()}


@router.get("/reports/json", response_model=list[Snapshot], summary="Exportar JSON")
def export_json(telemetry: TelemetryDep, module: Module | None = None,
                source: Source | None = None, limit: Limit = 1000):
    rows = telemetry.history.list(module, source, limit)
    import json
    return Response(json.dumps([row.model_dump(mode="json") for row in rows], ensure_ascii=False, indent=2),
                    media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="marauder-report.json"'})


@router.get("/reports/csv", response_class=Response, summary="Exportar CSV",
            responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}})
def export_csv(telemetry: TelemetryDep, module: Module | None = None,
               source: Source | None = None, limit: Limit = 1000):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "timestamp", "module", "source", "quality", "duration_seconds",
                     "observations", "signal_samples", "rssi_mean", "rssi_min", "rssi_max",
                     "satellites", "gps_fix", "file_count", "total_bytes", "channels", "rssi_bands"])
    for row in telemetry.history.list(module, source, limit):
        m = row.metrics
        writer.writerow([row.id, row.timestamp, row.module, row.source, row.quality, row.duration_seconds,
                         m.observations, m.signal_samples, m.rssi_mean, m.rssi_min, m.rssi_max,
                         m.satellites, m.gps_fix, m.file_count, m.total_bytes,
                         " ".join(f"{k}:{v}" for k, v in sorted(m.channels.items())),
                         " ".join(f"{k}:{v}" for k, v in sorted(m.rssi_bands.items()))])
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="marauder-report.csv"'})
