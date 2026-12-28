"""Consultas de informações do firmware."""
from fastapi import APIRouter, Depends

from ..core.dependencies import DeviceDep
from ..core.security import require_local_client
from ..schemas.device import DiagnosticResponse, FirmwareHelp

router = APIRouter(prefix="/api", tags=["Diagnóstico"])


@router.get("/info", response_model=DiagnosticResponse, summary="Ler último diagnóstico")
def info(device: DeviceDep):
    return device.cached_info()


@router.post("/info/refresh", response_model=DiagnosticResponse,
             dependencies=[Depends(require_local_client)], summary="Atualizar diagnóstico")
def refresh(device: DeviceDep):
    return device.refresh()


@router.post("/help", response_model=FirmwareHelp,
             dependencies=[Depends(require_local_client)],
             summary="Consultar ajuda nativa do firmware",
             description="Envia exclusivamente 'help' pela serial e retorna o texto recebido. Não aceita comandos livres.")
def help_firmware(device: DeviceDep):
    return device.query_help()
