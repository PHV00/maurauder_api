"""Compatibilidade com os imports da versão 0.1."""
from .services.marauder_service import DeviceService
from .services.serial_service import (
    BAUD_RATE, DEMO_INFO, FIELDS, DemoTransport, DeviceError, SerialTransport,
    list_serial_ports, parse_info,
)

__all__ = [
    "BAUD_RATE", "DEMO_INFO", "FIELDS", "DemoTransport", "DeviceError",
    "DeviceService", "SerialTransport", "list_serial_ports", "parse_info",
]
