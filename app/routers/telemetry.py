"""Estado e telemetria WebSocket somente leitura, sem comandos remotos."""
import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from ..core.dependencies import TelemetryDep
from ..schemas.telemetry import SignalState, TelemetryState

router = APIRouter(prefix="/api/telemetry", tags=["Telemetria"])


@router.get("", response_model=TelemetryState,
            summary="Estado atual e últimas amostras",
            description="WebSocket somente leitura em /api/telemetry/ws (fora do OpenAPI por definição).")
def state(telemetry: TelemetryDep):
    return telemetry.state()


@router.get("/rssi", response_model=SignalState, summary="Últimas amostras RSSI Wi-Fi e BLE")
def rssi(telemetry: TelemetryDep):
    latest = telemetry.state().latest
    return SignalState(wifi=latest.get("wifi"), ble=latest.get("ble"))


@router.websocket("/ws")
async def stream(websocket: WebSocket):
    # Browsers enviam Origin. Aceitar apenas a origem exata e host permitidos.
    host = websocket.headers.get("host", "")
    origin = websocket.headers.get("origin")
    expected_scheme = "https" if websocket.url.scheme == "wss" else "http"
    if (
        websocket.url.hostname not in websocket.app.state.allowed_hosts
        or origin != f"{expected_scheme}://{host}"
        or websocket.headers.get("sec-fetch-site") == "cross-site"
    ):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        while True:
            snapshot = await run_in_threadpool(websocket.app.state.telemetry.state)
            await websocket.send_json(snapshot.model_dump(mode="json"))
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=1.5)
                if message["type"] == "websocket.disconnect":
                    return
                # Não há mensagens de entrada no protocolo.
                await websocket.close(code=1008)
                return
            except asyncio.TimeoutError:
                pass
    except (WebSocketDisconnect, RuntimeError):
        return
