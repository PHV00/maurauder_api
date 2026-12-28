"""Consultas de informações do firmware."""
from fastapi import APIRouter, Depends

from ..core.dependencies import DeviceDep
from ..core.security import require_local_client
from ..schemas.device import DiagnosticResponse

router = APIRouter(prefix="/api", tags=["Diagnóstico"])


@router.get("/info", response_model=DiagnosticResponse, summary="Ler último diagnóstico")
def info(device: DeviceDep):
    return device.cached_info()


@router.post("/info/refresh", response_model=DiagnosticResponse,
             dependencies=[Depends(require_local_client)], summary="Atualizar diagnóstico")
def refresh(device: DeviceDep):
    return device.refresh()
