"""Inicie sempre localmente: python run.py."""
import uvicorn

from app.core.config import LOCAL_HOST, get_http_port

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=LOCAL_HOST, port=get_http_port(), log_level="info")
