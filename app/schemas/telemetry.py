"""Contratos de amostragem; apenas métricas agregadas, sem identificadores de rádio."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Module = Literal["wifi", "ble", "deauth", "gps", "sd"]
RadioModule = Literal["wifi", "ble", "deauth", "gps"]
Source = Literal["demo", "serial", "local_sd"]


class SampleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    authorized: Literal[True] = Field(description="Confirma ambiente próprio/autorizado e periférico instalado quando aplicável.")


class SDInventoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_count: int = Field(ge=0, le=1_000_000)
    total_bytes: int = Field(ge=0, le=2**53 - 1)


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observations: int = Field(default=0, ge=0)
    signal_samples: int = Field(default=0, ge=0)
    rssi_mean: float | None = None
    rssi_min: int | None = None
    rssi_max: int | None = None
    rssi_bands: dict[Literal["forte", "moderado", "fraco"], int] = Field(default_factory=dict)
    channels: dict[int, int] = Field(default_factory=dict)
    satellites: int | None = None
    gps_fix: bool | None = None
    file_count: int | None = None
    total_bytes: int | None = None


class Snapshot(BaseModel):
    id: int | None = None
    module: Module
    source: Source
    timestamp: str
    quality: Literal["observed", "no_data", "simulated", "local_inventory"]
    duration_seconds: float
    metrics: Metrics


class TelemetryState(BaseModel):
    connected: bool
    mode: Literal["serial", "demo"] | None
    latest: dict[Module, Snapshot]


class SignalState(BaseModel):
    wifi: Snapshot | None
    ble: Snapshot | None
