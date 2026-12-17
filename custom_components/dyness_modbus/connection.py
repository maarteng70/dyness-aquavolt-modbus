"""Build Modbus link parameters from a config entry's data.

Two connection types are supported:

* ``tcp``    - Modbus TCP through an Ethernet/WiFi gateway (default). Entries
               created before serial support was added have no
               ``connection_type`` key and are treated as ``tcp``.
* ``serial`` - Modbus RTU over RS485 through a local serial port (USB adapter).
               The Aquavolt defaults are 19200 baud, 8 data bits, no parity,
               1 stop bit (19200 8N1).
"""

from collections.abc import Mapping
from typing import Any

from modbus_connection import ModbusSerialParams, ModbusTcpParams

from .const import (
    CONF_BAUDRATE,
    CONF_BYTESIZE,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE,
    CONF_HOST,
    CONF_PARITY,
    CONF_PORT,
    CONF_STOPBITS,
    CONF_UNIT_ID,
    CONNECTION_SERIAL,
    CONNECTION_TCP,
    DEFAULT_BAUDRATE,
    DEFAULT_BYTESIZE,
    DEFAULT_PARITY,
    DEFAULT_STOPBITS,
    DEFAULT_UNIT_ID,
)


def is_serial(data: Mapping[str, Any]) -> bool:
    """Return True when the entry describes a serial (RTU/RS485) link."""
    return data.get(CONF_CONNECTION_TYPE, CONNECTION_TCP) == CONNECTION_SERIAL


def serial_params(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return the ModbusSerialParams keyword arguments for an entry."""
    return {
        "device": str(data[CONF_DEVICE]),
        "baudrate": int(data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)),
        "bytesize": int(data.get(CONF_BYTESIZE, DEFAULT_BYTESIZE)),
        "parity": str(data.get(CONF_PARITY, DEFAULT_PARITY)),
        "stopbits": int(data.get(CONF_STOPBITS, DEFAULT_STOPBITS)),
    }


def build_params(data: Mapping[str, Any]) -> ModbusSerialParams | ModbusTcpParams:
    """Return the modbus_connection params object for an entry."""
    if is_serial(data):
        return ModbusSerialParams(**serial_params(data))
    if data.get(CONF_HOST) is None or data.get(CONF_PORT) is None:
        raise ValueError(
            "Config entry is missing required connection data (host/port). "
            "Please reconfigure the Dyness integration."
        )
    return ModbusTcpParams(host=data[CONF_HOST], port=int(data[CONF_PORT]))


def connection_info(data: Mapping[str, Any]) -> tuple[str, int, str]:
    """Return (endpoint, port-or-baud, connection_type) for logs/diagnostics.

    For TCP this is (host, port, "tcp"); for serial (device, baudrate, "serial").
    """
    if is_serial(data):
        return (
            str(data.get(CONF_DEVICE, "")),
            int(data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)),
            CONNECTION_SERIAL,
        )
    return (str(data.get(CONF_HOST, "")), int(data.get(CONF_PORT, 0)), CONNECTION_TCP)


def unit_id(data: Mapping[str, Any]) -> int:
    """Return the Modbus unit id of an entry."""
    return int(data.get(CONF_UNIT_ID, DEFAULT_UNIT_ID) or DEFAULT_UNIT_ID)
