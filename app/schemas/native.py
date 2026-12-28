"""Contratos dos diagnósticos nativos, sem conteúdo bruto de rádio."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .connection import Mode
from .telemetry import SampleRequest

SettingName = Literal["ForcePMKID", "ForceProbe", "SavePCAP", "EnableLED", "EPDeauth", "ChanHop", "Censor"]
Quality = Literal["observed", "no_data", "simulated"]


class NativeResult(BaseModel):
    source: Mode
    quality: Quality
    timestamp: str
    incomplete: bool = False


class ProtocolResult(NativeResult):
    protocol: int | None = None
    transaction_matched: bool = False
    status: Literal["success", "error"] | None = None
    capabilities: list[str] = Field(default_factory=list)
    latency_ms: int = Field(ge=0)


class SettingsResult(NativeResult):
    settings: dict[SettingName, bool | None]
    confirmed: bool | None = None


class SettingChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: SettingName
    enabled: bool = Field(strict=True)

    @model_validator(mode="after")
    def safe_changes(self):
        if self.enabled and self.name in {"ForcePMKID", "ForceProbe", "SavePCAP", "EPDeauth"}:
            raise ValueError("Esta configuração só pode ser desativada pela API.")
        return self


class ChannelResult(NativeResult):
    channel: int | None = Field(default=None, ge=1, le=14)


class InventoryResult(NativeResult):
    basis: Literal["retained", "sample"] = "retained"
    access_points: int | None = Field(default=None, ge=0)
    channels: dict[int, int] = Field(default_factory=dict)
    rssi_mean: float | None = None


class PacketRequest(SampleRequest):
    selected_authorized: Literal[True] = Field(description="Confirma que as seleções já existentes no firmware são exclusivamente de redes/dispositivos próprios ou autorizados.")


class PacketResult(NativeResult):
    counter_reports: int | None = Field(default=None, ge=0)
    highest_counter: int | None = Field(default=None, ge=0)
    duration_seconds: float
