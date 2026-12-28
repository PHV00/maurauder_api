"""Contratos dos endpoints de conexão."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["serial", "demo"]


class ConnectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Mode = "serial"
    port: str | None = Field(default=None, max_length=128)


class SerialPort(BaseModel):
    device: str
    description: str


class PortList(BaseModel):
    serial_available: bool
    ports: list[SerialPort]
