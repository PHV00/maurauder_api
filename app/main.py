"""Ponto de entrada FastAPI: composição da aplicação e ciclo de vida."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .core.config import API_TITLE, API_VERSION, STATIC_DIR, BASE_DIR
from .core.security import install_security
from .routers import device, diagnostics, serial, wifi, bluetooth, peripherals, telemetry, reports, native
from .services.marauder_service import DeviceService
from .services.serial_service import DeviceError
from .services.history_service import HistoryService
from .services.telemetry_service import TelemetryService


def create_app(service: DeviceService | None = None, *, testing: bool = False, history_path: str | Path | None = None) -> FastAPI:
    session = service if service is not None else DeviceService()

    history = HistoryService(history_path if history_path is not None else (":memory:" if testing else BASE_DIR / "data" / "diagnostics.sqlite3"))
    telemetry_service = TelemetryService(session, history)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        history.open()
        try:
            yield
        finally:
            try:
                session.disconnect()
            finally:
                history.close()

    app = FastAPI(
        title=API_TITLE,
        description="API local de diagnóstico serial e telemetria agregada, sem comandos arbitrários.",
        version=API_VERSION,
        lifespan=lifespan,
    )
    app.state.device = session
    app.state.telemetry = telemetry_service
    app.state.allowed_hosts = {"localhost", "127.0.0.1"} | ({"testserver"} if testing else set())
    install_security(app, testing=testing)

    @app.exception_handler(DeviceError)
    async def device_error(_: Request, exc: DeviceError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    app.include_router(serial.router)
    app.include_router(device.router)
    app.include_router(diagnostics.router)
    for feature in (wifi, bluetooth, peripherals, telemetry, reports, native):
        app.include_router(feature.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
