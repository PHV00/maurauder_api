"""Configurações centralizadas. O servidor deve permanecer local."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = BASE_DIR / "app" / "static"
API_TITLE = "Marauder Diagnostics"
API_VERSION = "0.4.0"
LOCAL_HOST = "127.0.0.1"
LOCAL_CLIENT = "marauder-diagnostics"
BAUD_RATE = 115200


def get_http_port() -> int:
    """Lê a porta HTTP de .env ou da variável de ambiente (prioritária)."""
    load_dotenv(BASE_DIR / ".env", override=False)
    port = int(os.getenv("MARAUDER_API_PORT", "8000"))
    if not 1 <= port <= 65535:
        raise ValueError("MARAUDER_API_PORT deve estar entre 1 e 65535.")
    return port
