"""Análise agregada de Wi-Fi e alerta de atividade de desautenticação."""
from fastapi import APIRouter, Depends

from ..core.dependencies import TelemetryDep
from ..core.security import require_local_client
from ..schemas.telemetry import SampleRequest, Snapshot

router = APIRouter(prefix="/api/wifi", tags=["Wi-Fi"])


@router.post("/sample", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Amostra passiva de anúncios Wi-Fi")
def sample_wifi(body: SampleRequest, telemetry: TelemetryDep):
    return telemetry.sample("wifi")


@router.post("/deauth/sample", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Observar atividade de desautenticação (recepção)")
def sample_deauth(body: SampleRequest, telemetry: TelemetryDep):
    return telemetry.sample("deauth")


@router.get("/channels", response_model=Snapshot | None, summary="Última distribuição por canal")
def channels(telemetry: TelemetryDep):
    return telemetry.state().latest.get("wifi")
