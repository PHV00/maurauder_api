"""Diagnóstico opcional de GPS e inventário local de cartão SD."""
from fastapi import APIRouter, Depends

from ..core.dependencies import DeviceDep, TelemetryDep
from ..core.security import require_local_client
from ..schemas.telemetry import SampleRequest, SDInventoryRequest, Snapshot

router = APIRouter(prefix="/api/peripherals", tags=["GPS e MicroSD"])


@router.get("/status", summary="Consultar disponibilidade e limitações de periféricos")
def status(device: DeviceDep):
    state = device.status()
    demo = state["mode"] == "demo"
    return {
        "gps": "simulated" if demo else "not_verified",
        "sd_on_device": "not_verified",
        "sd_local_inventory": True,
        "note": "O perfil de firmware não comprova a instalação física de GPS ou SD.",
    }


@router.post("/gps/sample", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Consultar estado do GPS (periférico adicional necessário)")
def sample_gps(body: SampleRequest, telemetry: TelemetryDep):
    return telemetry.sample("gps")


@router.post("/sd/inventory", response_model=Snapshot, dependencies=[Depends(require_local_client)],
             summary="Registrar contagem e tamanho de arquivos selecionados no PC")
def inventory(body: SDInventoryRequest, telemetry: TelemetryDep):
    return telemetry.inventory(body)
