"""Injeção da sessão serial, única por instância da aplicação."""
from typing import Annotated

from fastapi import Depends, Request

from ..services.marauder_service import DeviceService


def get_device(request: Request) -> DeviceService:
    return request.app.state.device


DeviceDep = Annotated[DeviceService, Depends(get_device)]
