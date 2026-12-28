"""Estado atual da sessão serial."""
from fastapi import APIRouter

from ..core.dependencies import DeviceDep
from ..schemas.device import DeviceStatus

router = APIRouter(prefix="/api", tags=["Dispositivo"])


@router.get("/status", response_model=DeviceStatus, summary="Consultar estado")
def status(device: DeviceDep):
    return device.status()
