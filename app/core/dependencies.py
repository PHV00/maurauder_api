"""Injeção da sessão serial, única por instância da aplicação."""
from typing import Annotated

from fastapi import Depends, Request

from ..services.marauder_service import DeviceService
from ..services.telemetry_service import TelemetryService


def get_device(request: Request) -> DeviceService:
    return request.app.state.device


DeviceDep = Annotated[DeviceService, Depends(get_device)]


def get_telemetry(request: Request) -> TelemetryService:
    return request.app.state.telemetry


TelemetryDep = Annotated[TelemetryService, Depends(get_telemetry)]
