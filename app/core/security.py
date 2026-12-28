"""Restringe o acesso à API local e protege chamadas de efeitos colaterais."""
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import LOCAL_CLIENT


def require_local_client(x_local_client: str | None = Header(
    default=None,
    description=f"Identificador do cliente local: {LOCAL_CLIENT}",
)) -> None:
    if x_local_client != LOCAL_CLIENT:
        raise HTTPException(status_code=403, detail="Cabeçalho X-Local-Client obrigatório.")


def install_security(app: FastAPI, *, testing: bool = False) -> None:
    allowed_hosts = ["localhost", "127.0.0.1"] + (["testserver"] if testing else [])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if (origin and origin != expected) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(status_code=403, content={"detail": "Origem não autorizada."})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response
