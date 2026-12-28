"""Ponto de entrada FastAPI: composição da aplicação e ciclo de vida."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .core.config import API_TITLE, API_VERSION, STATIC_DIR
from .core.security import install_security
from .routers import device, diagnostics, serial
from .services.marauder_service import DeviceService
from .services.serial_service import DeviceError


def create_app(service: DeviceService | None = None, *, testing: bool = False) -> FastAPI:
    session = service if service is not None else DeviceService()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            session.disconnect()

    app = FastAPI(
        title=API_TITLE,
        description="API local de diagnóstico serial. Não executa comandos arbitrários.",
        version=API_VERSION,
        lifespan=lifespan,
    )
    app.state.device = session
    install_security(app, testing=testing)

    @app.exception_handler(DeviceError)
    async def device_error(_: Request, exc: DeviceError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    app.include_router(serial.router)
    app.include_router(device.router)
    app.include_router(diagnostics.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
