"""Tests for the serial RS485 (Modbus RTU) connection option.

The DUT defaults are 19200 baud, 8 data bits, no parity, 1 stop bit.
"""

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import importlib.machinery

import pytest
import voluptuous as vol

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _mock_module(name, **attrs):
    mod = ModuleType(name)
    mod.__spec__ = importlib.machinery.ModuleSpec(name, None)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


_mock_module("homeassistant")
_mock_module("homeassistant.components")
_mock_module(
    "homeassistant.components.modbus",
    async_get_unit=MagicMock(),
    async_get_temporary_unit=MagicMock(),
)
_mock_module(
    "homeassistant.config_entries",
    ConfigEntry=MagicMock(),
    ConfigFlow=MagicMock(),
    OptionsFlow=MagicMock(),
)
_mock_module("homeassistant.core", HomeAssistant=MagicMock())


class _FakeConfigEntryNotReady(Exception):
    """Stand-in for Home Assistant's ConfigEntryNotReady."""


_mock_module(
    "homeassistant.exceptions",
    ConfigEntryNotReady=_FakeConfigEntryNotReady,
    HomeAssistantError=type("HomeAssistantError", (Exception,), {}),
)
_mock_module(
    "homeassistant.const",
    CONF_HOST="host",
    CONF_NAME="name",
    CONF_PORT="port",
    CONF_UNIT_ID="unit_id",
    CONF_DEVICE="device",
)
_mock_module("modbus_connection", ModbusTcpParams=MagicMock(), ModbusSerialParams=MagicMock())
_mock_module("homeassistant.helpers.entity", Entity=MagicMock())
_mock_module("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=MagicMock())
_mock_module("homeassistant.helpers.translation", async_get_translations=AsyncMock(return_value={}))

from custom_components.dyness_modbus import connection  # noqa: E402
from custom_components.dyness_modbus import config_flow  # noqa: E402
from custom_components.dyness_modbus.const import (  # noqa: E402
    BAUDRATES,
    BYTESIZES,
    DEFAULT_BAUDRATE,
    DEFAULT_BYTESIZE,
    DEFAULT_PARITY,
    DEFAULT_STOPBITS,
    PARITIES,
    STOPBITS,
)


def test_serial_defaults_match_device():
    """Aquavolt RS485 defaults: 19200 8N1."""
    assert DEFAULT_BAUDRATE == 19200
    assert DEFAULT_BYTESIZE == 8
    assert DEFAULT_PARITY == "N"
    assert DEFAULT_STOPBITS == 1
    assert 19200 in BAUDRATES
    assert 8 in BYTESIZES and "N" in PARITIES and 1 in STOPBITS


def test_legacy_entry_is_tcp():
    """Entries without connection_type (pre-serial) must stay Modbus TCP."""
    connection.ModbusTcpParams.reset_mock()
    connection.ModbusSerialParams.reset_mock()
    data = {"host": "192.168.2.101", "port": 502, "unit_id": 1}
    assert connection.is_serial(data) is False
    connection.build_params(data)
    connection.ModbusTcpParams.assert_called_with(host="192.168.2.101", port=502)
    connection.ModbusSerialParams.assert_not_called()


def test_serial_entry_builds_serial_params():
    connection.ModbusTcpParams.reset_mock()
    connection.ModbusSerialParams.reset_mock()
    data = {
        "connection_type": "serial",
        "device": "/dev/ttyUSB0",
        "baudrate": 19200,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "unit_id": 1,
    }
    assert connection.is_serial(data) is True
    connection.build_params(data)
    connection.ModbusSerialParams.assert_called_with(
        device="/dev/ttyUSB0", baudrate=19200, bytesize=8, parity="N", stopbits=1
    )
    connection.ModbusTcpParams.assert_not_called()


def test_serial_entry_falls_back_to_defaults():
    """A serial entry with only a device still gets 19200 8N1."""
    connection.ModbusSerialParams.reset_mock()
    data = {"connection_type": "serial", "device": "/dev/ttyUSB0"}
    connection.build_params(data)
    connection.ModbusSerialParams.assert_called_with(
        device="/dev/ttyUSB0", baudrate=19200, bytesize=8, parity="N", stopbits=1
    )


def test_connection_info_serial_and_tcp():
    assert connection.connection_info(
        {"connection_type": "serial", "device": "/dev/ttyUSB0", "baudrate": 19200}
    ) == ("/dev/ttyUSB0", 19200, "serial")
    assert connection.connection_info({"host": "10.0.0.5", "port": 502}) == (
        "10.0.0.5",
        502,
        "tcp",
    )


def test_serial_schema_defaults():
    """The serial form pre-fills 19200 8N1 and unit id 1."""
    values = config_flow.SCHEMA_SERIAL({"device": "/dev/ttyUSB0"})
    assert values["baudrate"] == 19200
    assert values["bytesize"] == 8
    assert values["parity"] == "N"
    assert values["stopbits"] == 1
    assert values["unit_id"] == 1
    assert values["name"]


def test_serial_schema_rejects_bad_parity():
    with pytest.raises(vol.Invalid):
        config_flow.SCHEMA_SERIAL({"device": "/dev/ttyUSB0", "parity": "X"})


def test_serial_dropdowns_expose_options_and_default():
    """HA can only pre-select a dropdown when the validator is a plain vol.In.

    A vol.All(Coerce, In) wrapper hides the options/default from the frontend,
    which is why 8 / N / 1 showed up empty.
    """
    schema = config_flow.SCHEMA_SERIAL_BASE.schema
    expected = {
        "baudrate": (config_flow.BAUDRATES, 19200),
        "bytesize": (config_flow.BYTESIZES, 8),
        "parity": (config_flow.PARITIES, "N"),
        "stopbits": (config_flow.STOPBITS, 1),
    }
    for key, (values, default) in expected.items():
        marker = next(m for m in schema if m == key)
        validator = schema[marker]
        assert isinstance(validator, vol.In), f"{key} is wrapped: {type(validator)}"
        assert tuple(validator.container) == tuple(values), key
        resolved = marker.default() if callable(marker.default) else marker.default
        assert resolved == default, key
        assert config_flow.SERIAL_DEFAULTS[key] == default

    assert config_flow.SERIAL_DEFAULTS["device"] == "/dev/ttyUSB0"
    assert config_flow.SERIAL_DEFAULTS["unit_id"] == 1


def test_tcp_schema_unchanged():
    values = config_flow.SCHEMA_USER({"host": "192.168.2.101"})
    assert values["port"] == 502
    assert values["unit_id"] == 1


def test_menu_translations_match_flow_steps():
    """Both menu-choosers have labels for every option they show.

    The config-flow labels live in config.step.user.menu_options; the options
    flow labels live in options.step.connection.menu_options. If en.json is
    stale or a key is renamed, the popup shows raw option ids instead of labels.
    """
    import json

    en = Path(__file__).resolve().parents[1] / "custom_components" / "dyness_modbus" / "translations" / "en.json"
    t = json.loads(en.read_text(encoding="utf-8"))
    assert set(t["config"]["step"]["user"]["menu_options"]) == {"tcp", "serial"}
    opts = t["options"]["step"]
    assert set(opts["connection"]["menu_options"]) == {
        "connection_tcp",
        "connection_serial",
    }
    assert opts["connection"]["menu_options"] == config_flow.OPTIONS_CONNECTION_MENU
    assert opts["connection_tcp"]["title"]
    assert opts["connection_serial"]["title"]
    assert t["options"]["error"] == t["config"]["error"]


def test_options_connection_menu_has_inline_labels():
    """The TCP/serial chooser carries its own labels, independent of en.json."""
    labels = config_flow.OPTIONS_CONNECTION_MENU
    assert labels == {
        "connection_tcp": "Modbus TCP (Ethernet / Wi-Fi gateway)",
        "connection_serial": "Serial RS485 (USB-to-RS485 adapter)",
    }


async def test_async_test_modbus_connection_passes_serial_params():
    """The serial probe uses the supplied ModbusSerialParams, not TCP."""
    fake_unit = MagicMock()
    fake_unit.read_holding_registers = AsyncMock(return_value=[1])

    with patch(
        "custom_components.dyness_modbus.config_flow.async_get_temporary_unit"
    ) as mock_get_unit:
        mock_get_unit.return_value.__aenter__.return_value = fake_unit
        params = MagicMock(name="serial-params")

        result = await config_flow.async_test_modbus_connection(
            hass=MagicMock(), unit_id=3, params=params
        )

    assert result is None
    mock_get_unit.assert_called_with(ANY, params, 3)
