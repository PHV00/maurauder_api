"""Contratos de resposta e campos permitidos no diagnóstico."""
from pydantic import BaseModel
from typing_extensions import TypedDict

from .connection import Mode


class DeviceStatus(BaseModel):
    connected: bool
    mode: Mode | None
    port: str | None
    baud_rate: int
    last_refresh: str | None


class DeviceInfo(TypedDict, total=False):
    firmware: str
    version: str
    hardware: str
    esp_idf: str
    app_partition: str
    fcc_id: str


class DiagnosticResponse(DeviceStatus):
    device: DeviceInfo


class FirmwareHelp(BaseModel):
    """Resposta textual da consulta fixa help; não é uma interface de comandos."""
    source: Mode
    output: str
    truncated: bool
