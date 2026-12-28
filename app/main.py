from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .serial_service import DeviceError, DeviceService, list_serial_ports

STATIC_DIR = Path(__file__).parent / "static"


class ConnectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["serial", "demo"] = "serial"
    port: str | None = Field(default=None, max_length=128)


def create_app(service: DeviceService | None = None, *, testing: bool = False) -> FastAPI:
    device = service or DeviceService()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            device.disconnect()

    app = FastAPI(
        title="Marauder Diagnostics",
        description="API local de diagnóstico serial. Não executa comandos arbitrários.",
        version="0.1.0",
        lifespan=lifespan,
    )
    allowed_hosts = ["localhost", "127.0.0.1"] + (["testserver"] if testing else [])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
        # Sem CORS. Bloqueia pedidos de origens remotas/páginas de terceiros.
        if origin and origin != expected:
            return JSONResponse(status_code=403, content={"detail": "Origem não autorizada."})
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(status_code=403, content={"detail": "Origem não autorizada."})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DeviceError)
    async def device_error(_: Request, exc: DeviceError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    def require_local_client(header: str | None) -> None:
        if header != "marauder-diagnostics":
            raise HTTPException(status_code=403, detail="Cabeçalho X-Local-Client obrigatório.")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/ports")
    def ports():
        return list_serial_ports()

    @app.get("/api/status")
    def status():
        return device.status()

    @app.get("/api/info")
    def info():
        return device.cached_info()

    @app.post("/api/connect")
    def connect(body: ConnectBody, x_local_client: str | None = Header(default=None)):
        require_local_client(x_local_client)
        return device.connect(body.mode, body.port)

    @app.post("/api/disconnect")
    def disconnect(x_local_client: str | None = Header(default=None)):
        require_local_client(x_local_client)
        return device.disconnect()

    @app.post("/api/info/refresh")
    def refresh(x_local_client: str | None = Header(default=None)):
        require_local_client(x_local_client)
        return device.refresh()

    return app


app = create_app()
