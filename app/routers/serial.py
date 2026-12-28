"""Rotas de descoberta de portas e gerenciamento da sessão."""
from fastapi import APIRouter, Depends

from ..core.dependencies import DeviceDep
from ..core.security import require_local_client
from ..schemas.connection import ConnectBody, PortList
from ..schemas.device import DeviceStatus, DiagnosticResponse
from ..services.serial_service import list_serial_ports

router = APIRouter(prefix="/api", tags=["Conexão serial"])


@router.get("/ports", response_model=PortList, summary="Listar portas seriais")
def ports():
    return list_serial_ports()


@router.post("/connect", response_model=DiagnosticResponse,
             dependencies=[Depends(require_local_client)], summary="Conectar")
def connect(body: ConnectBody, device: DeviceDep):
    return device.connect(body.mode, body.port)


@router.post("/disconnect", response_model=DeviceStatus,
             dependencies=[Depends(require_local_client)], summary="Desconectar")
def disconnect(device: DeviceDep):
    return device.disconnect()
