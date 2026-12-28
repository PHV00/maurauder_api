"""Diagnóstico BLE agregado."""
from fastapi import APIRouter, Depends

from ..core.dependencies import TelemetryDep
from ..core.security import require_local_client
from ..schemas.telemetry import SampleRequest, Snapshot

router = APIRouter(prefix="/api/ble", tags=["Bluetooth LE"])


@router.post("/sample", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Amostra de anúncios Bluetooth")
def sample_ble(body: SampleRequest, telemetry: TelemetryDep):
    return telemetry.sample("ble")


@router.post("/aggregate/sample", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Amostra BLE com distribuição agregada de RSSI")
def aggregate_ble(body: SampleRequest, telemetry: TelemetryDep):
    return telemetry.sample("ble")
