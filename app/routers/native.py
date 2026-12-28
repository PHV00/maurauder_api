"""Endpoints específicos da CLI v1.22.0; sem execução arbitrária."""
from fastapi import APIRouter, Depends

from ..core.dependencies import DeviceDep
from ..core.security import require_local_client
from ..schemas.native import (ChannelResult, InventoryResult, PacketResult, PacketRequest,
                              ProtocolResult, SettingChange, SettingsResult)
from ..schemas.telemetry import SampleRequest

router = APIRouter(prefix="/api", dependencies=[Depends(require_local_client)])


@router.post("/protocol/diagnose", response_model=ProtocolResult, tags=["Protocolo serial"],
             summary="Validar resposta machine-mode e a transação")
def protocol(device: DeviceDep):
    return device.protocol()


@router.post("/settings/read", response_model=SettingsResult, tags=["Configurações"],
             summary="Ler estados booleanos permitidos")
def read_settings(device: DeviceDep):
    return device.settings()


@router.post("/settings/change", response_model=SettingsResult, tags=["Configurações"],
             summary="Alterar opção permitida e confirmar por releitura")
def change_settings(body: SettingChange, device: DeviceDep):
    return device.set_setting(body)


@router.post("/wifi/channel/read", response_model=ChannelResult, tags=["Wi-Fi"],
             summary="Consultar canal configurado no firmware")
def read_channel(device: DeviceDep):
    return device.channel()


@router.post("/wifi/inventory", response_model=InventoryResult, tags=["Wi-Fi"],
             summary="Inventário agregado dos APs retidos",
             description="Leia somente a lista existente em ambiente próprio/autorizado. Não inicia varredura, não lista estações e não retorna identificadores.")
def inventory(body: SampleRequest, device: DeviceDep):
    return device.network_inventory()


@router.post("/wifi/inventory/sample", response_model=InventoryResult, tags=["Wi-Fi"],
             summary="Amostra de inventário Wi-Fi agregado",
             description="Observa anúncios em uma janela de 5 segundos; deduplica somente nesta janela, retorna contagens, descarta identificadores e não modifica seleções. Exige SavePCAP desativado.")
def sample_inventory(body: SampleRequest, device: DeviceDep):
    return device.inventory_sample()


@router.post("/wifi/packets/sample", response_model=PacketResult, tags=["Wi-Fi"],
             summary="Consultar contadores nativos por 5 segundos",
             description="Requer que as seleções existentes no firmware sejam exclusivamente de redes/dispositivos próprios e que SavePCAP esteja desativado. Não modifica seleções nem soma contadores cumulativos.")
def packet_count(body: PacketRequest, device: DeviceDep):
    return device.packets()
