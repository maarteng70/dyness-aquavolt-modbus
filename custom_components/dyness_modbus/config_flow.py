"""Config flow for Dyness Aquavolt Modbus integration.

Two connection types are offered on the first screen:

* **Modbus TCP** - host / port / unit id (Ethernet or WiFi-to-RS485 gateway).
  This is the default and matches config entries created before serial
  support existed (those have no ``connection_type`` key).
* **Serial RS485** - Modbus RTU through a local serial port (USB-to-RS485
  adapter). The Aquavolt defaults are 19200 baud, 8 data bits, no parity,
  1 stop bit (19200 8N1); the port path, line settings and unit id can be set.
"""
import asyncio
import logging
import socket

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_NAME, CONF_PORT
from modbus_connection import ModbusSerialParams, ModbusTcpParams

from .const import (
    BAUDRATES,
    BYTESIZES,
    CONF_BAUDRATE,
    CONF_BYTESIZE,
    CONF_CONNECTION_TYPE,
    CONF_PARITY,
    CONF_STOPBITS,
    CONNECTION_SERIAL,
    CONNECTION_TCP,
    DEFAULT_BAUDRATE,
    DEFAULT_BYTESIZE,
    DEFAULT_PARITY,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVALS,
    DEFAULT_SERIAL_DEVICE,
    DEFAULT_STOPBITS,
    DEFAULT_UNIT_ID,
    DOMAIN,
    PARITIES,
    STOPBITS,
    SUPPORTED_VERSIONS,
)
_LOGGER = logging.getLogger(__name__)

CONF_UNIT_ID = "unit_id"

SCHEMA_HOST_BASE = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
        vol.Optional(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): vol.Coerce(int),
    }
)

SCHEMA_SERIAL_BASE = vol.Schema(
    {
        vol.Required(CONF_DEVICE, default=DEFAULT_SERIAL_DEVICE): str,
        # Plain vol.In (not vol.All(Coerce, In)): the frontend reads options and
        # default only from a plain In validator, so 19200 / 8 / N / 1 are
        # pre-selected in the dropdowns.
        vol.Optional(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): vol.In(BAUDRATES),
        vol.Optional(CONF_BYTESIZE, default=DEFAULT_BYTESIZE): vol.In(BYTESIZES),
        vol.Optional(CONF_PARITY, default=DEFAULT_PARITY): vol.In(PARITIES),
        vol.Optional(CONF_STOPBITS, default=DEFAULT_STOPBITS): vol.In(STOPBITS),
        vol.Optional(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): vol.Coerce(int),
    }
)

# Labels for the options-flow connection chooser. Passed inline as a mapping
# (supported by HA's menu step and rendered directly by the frontend) so the
# two choices never show up blank if the options translations are stale. The
# same labels live in translations/en.json under options.step.connection.
OPTIONS_CONNECTION_MENU = {
    "connection_tcp": "Modbus TCP (Ethernet / Wi-Fi gateway)",
    "connection_serial": "Serial RS485 (USB-to-RS485 adapter)",
}

# Pre-selected values for the first time the serial form is shown (19200 8N1).
SERIAL_DEFAULTS = {
    CONF_DEVICE: DEFAULT_SERIAL_DEVICE,
    CONF_BAUDRATE: DEFAULT_BAUDRATE,
    CONF_BYTESIZE: DEFAULT_BYTESIZE,
    CONF_PARITY: DEFAULT_PARITY,
    CONF_STOPBITS: DEFAULT_STOPBITS,
    CONF_UNIT_ID: DEFAULT_UNIT_ID,
}

DEFAULT_NAME = "Dyness Aquavolt"

# The device name becomes the entity-id prefix (e.g. "M1" ->
# sensor.m1_battery_power), so it is only asked for on first setup.
SCHEMA_USER = SCHEMA_HOST_BASE.extend(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
    }
)

SCHEMA_SERIAL = SCHEMA_SERIAL_BASE.extend(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
    }
)

SCHEMA_POLLING = vol.Schema(
    {
        vol.Required("high"): vol.All(vol.Coerce(int), vol.Clamp(min=1, max=3600)),
        vol.Required("medium"): vol.All(vol.Coerce(int), vol.Clamp(min=1, max=3600)),
        vol.Required("low"): vol.All(vol.Coerce(int), vol.Clamp(min=1, max=3600)),
    }
)


def _entry_title(user_input: dict) -> str:
    title = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip()
    return title or DEFAULT_NAME


class DynessConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the configuration flow for the Dyness Aquavolt Modbus integration."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Pick the connection type: Modbus TCP or serial RS485."""
        return self.async_show_menu(
            step_id="user",
            menu_options=[CONNECTION_TCP, CONNECTION_SERIAL],
        )

    async def async_step_tcp(self, user_input=None):
        """Modbus TCP: host, port and unit id (the original setup)."""
        errors = {}

        if user_input is not None:
            host = user_input.get(CONF_HOST)
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            unit_id = int(user_input.get(CONF_UNIT_ID, DEFAULT_UNIT_ID))

            if not (1 <= port <= 65535):
                errors["base"] = "invalid_port"
            elif not (1 <= unit_id <= 255):
                errors["base"] = "invalid_unit_id"

            if errors:
                return self.async_show_form(
                    step_id=CONNECTION_TCP,
                    data_schema=self.add_suggested_values_to_schema(
                        SCHEMA_USER, user_input
                    ),
                    errors=errors,
                )

            try:
                socket.gethostbyname(host)
            except (socket.gaierror, TypeError):
                errors["base"] = "invalid_host"
            else:
                duplicate = False
                for entry in self._async_current_entries():
                    data = entry.data or {}
                    if (
                        data.get(CONF_CONNECTION_TYPE, CONNECTION_TCP) == CONNECTION_TCP
                        and data.get(CONF_HOST) == host
                        and data.get(CONF_PORT) == port
                        and data.get(CONF_UNIT_ID) == unit_id
                    ):
                        duplicate = True
                        break
                if duplicate:
                    return self.async_abort(reason="already_configured")

                errors["base"] = await async_test_modbus_connection(
                    self.hass, host, port, unit_id
                )

                if not errors["base"]:
                    data = {
                        CONF_CONNECTION_TYPE: CONNECTION_TCP,
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_UNIT_ID: unit_id,
                    }
                    return self.async_create_entry(title=_entry_title(user_input), data=data)

        return self.async_show_form(
            step_id=CONNECTION_TCP,
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA_USER, user_input or {}
            ),
            errors=errors,
            description_placeholders={},
        )

    async def async_step_serial(self, user_input=None):
        """Serial RS485 (Modbus RTU): port, 19200 8N1 defaults and unit id."""
        errors = {}

        if user_input is not None:
            device = str(user_input.get(CONF_DEVICE, "")).strip()
            baudrate = int(user_input.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
            bytesize = int(user_input.get(CONF_BYTESIZE, DEFAULT_BYTESIZE))
            parity = user_input.get(CONF_PARITY, DEFAULT_PARITY)
            stopbits = int(user_input.get(CONF_STOPBITS, DEFAULT_STOPBITS))
            unit_id = int(user_input.get(CONF_UNIT_ID, DEFAULT_UNIT_ID))

            if not device:
                errors["base"] = "invalid_device"
            elif baudrate not in BAUDRATES:
                errors["base"] = "invalid_baudrate"
            elif bytesize not in BYTESIZES or parity not in PARITIES or stopbits not in STOPBITS:
                errors["base"] = "invalid_serial_settings"
            elif not (1 <= unit_id <= 255):
                errors["base"] = "invalid_unit_id"

            if errors:
                return self.async_show_form(
                    step_id=CONNECTION_SERIAL,
                    data_schema=self.add_suggested_values_to_schema(
                        SCHEMA_SERIAL, user_input
                    ),
                    errors=errors,
                )

            for entry in self._async_current_entries():
                data = entry.data or {}
                if (
                    data.get(CONF_CONNECTION_TYPE) == CONNECTION_SERIAL
                    and data.get(CONF_DEVICE) == device
                    and data.get(CONF_UNIT_ID) == unit_id
                ):
                    return self.async_abort(reason="already_configured")

            from .connection import serial_params

            params_data = {
                CONF_DEVICE: device,
                CONF_BAUDRATE: baudrate,
                CONF_BYTESIZE: bytesize,
                CONF_PARITY: parity,
                CONF_STOPBITS: stopbits,
            }
            errors["base"] = await async_test_modbus_connection(
                self.hass, unit_id=unit_id,
                params=ModbusSerialParams(**serial_params(params_data)),
            )

            if not errors["base"]:
                data = {
                    CONF_CONNECTION_TYPE: CONNECTION_SERIAL,
                    **params_data,
                    CONF_UNIT_ID: unit_id,
                }
                return self.async_create_entry(title=_entry_title(user_input), data=data)

        return self.async_show_form(
            step_id=CONNECTION_SERIAL,
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA_SERIAL, user_input or SERIAL_DEFAULTS
            ),
            errors=errors,
        )

    async def async_step_reauth(self, data=None):
        """Re-authentication step."""
        errors = {}
        if data is not None:
            entry = (
                self._async_current_entries()[0]
                if self._async_current_entries()
                else None
            )
            if entry:
                try:
                    new_data = dict(entry.data)
                    await self.hass.config_entries.async_update_entry(
                        entry, data=new_data
                    )
                    return self.async_create_entry(
                        title=entry.title or DOMAIN, data={}
                    )
                except Exception as exc:
                    _LOGGER.error("Failed to update config entry during reauth: %s", exc)
                    errors["base"] = "unknown"

        return self.async_show_form(
            step_id="reauth",
            data_schema=vol.Schema({}),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return DynessOptionsFlow(config_entry)


class DynessOptionsFlow(config_entries.OptionsFlow):
    """Handle Dyness Aquavolt Modbus options flow."""

    def __init__(self, config_entry):
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        """Manage the options flow by delegating to a menu step."""
        return await self.async_step_menu()

    async def async_step_menu(self, user_input=None):
        """Show the options menu."""
        return self.async_show_menu(
            step_id="menu",
            menu_options=["connection", "polling"],
        )

    async def async_step_polling(self, user_input=None):
        """Configure polling scan intervals."""
        errors = {}
        config = self._config_entry
        legacy_options = config.options or {}
        normalized_options = dict(legacy_options)
        if "high" not in normalized_options and "medium" in normalized_options:
            normalized_options["high"] = normalized_options["medium"]
        if "low" not in normalized_options and "very_low" in normalized_options:
            normalized_options["low"] = normalized_options["very_low"]

        defaults = {
            key: normalized_options.get(
                key, config.data.get(key, DEFAULT_SCAN_INTERVALS[key])
            )
            for key in ("high", "medium", "low")
        }

        lowest = min((user_input or defaults).values())

        if user_input is not None:
            coordinator = self.hass.data.get(DOMAIN, {}).get(config.entry_id)
            if coordinator:
                coordinator._update_scan_intervals(user_input)

            self.hass.config_entries.async_update_entry(
                config,
                options={
                    **{
                        key: value
                        for key, value in config.options.items()
                        if key not in {"medium", "very_low"}
                    },
                    **user_input,
                },
            )
            return await self.async_step_menu()

        return self.async_show_form(
            step_id="polling",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA_POLLING, defaults
            ),
            errors=errors,
            description_placeholders={"lowest": str(lowest)},
            last_step=True,
        )

    async def async_step_connection(self, user_input=None):
        """Choose which connection type to configure: TCP or serial RS485.

        The mapping carries its own labels so the choices can never render
        blank if the options translations are stale.
        """
        return self.async_show_menu(
            step_id="connection",
            menu_options=OPTIONS_CONNECTION_MENU,
        )

    async def async_step_connection_tcp(self, user_input=None):
        """Configure host, port and unit id."""
        errors = {}
        config = self._config_entry
        is_tcp_entry = (config.data or {}).get(CONF_CONNECTION_TYPE, CONNECTION_TCP) == CONNECTION_TCP
        defaults = {
            CONF_HOST: config.data.get(CONF_HOST, ""),
            CONF_PORT: config.data.get(CONF_PORT, DEFAULT_PORT),
            CONF_UNIT_ID: config.options.get(
                CONF_UNIT_ID, config.data.get(CONF_UNIT_ID, DEFAULT_UNIT_ID)
            ),
        }

        if user_input is not None:
            host = user_input.get(CONF_HOST)
            port = user_input.get(CONF_PORT)
            unit_id = user_input.get(CONF_UNIT_ID)

            if not (1 <= int(port) <= 65535):
                errors["base"] = "invalid_port"
            elif not (1 <= int(unit_id) <= 255):
                errors["base"] = "invalid_unit_id"

            if not errors:
                error = await async_test_modbus_connection(
                    self.hass, host, int(port), int(unit_id)
                )
                if error:
                    errors["base"] = error
                else:
                    # Drop the keys of the other connection type so the entry
                    # cleanly describes exactly one link.
                    new_data = {
                        key: value
                        for key, value in config.data.items()
                        if key not in (CONF_DEVICE, CONF_BAUDRATE, CONF_BYTESIZE,
                                       CONF_PARITY, CONF_STOPBITS)
                    }
                    new_data[CONF_CONNECTION_TYPE] = CONNECTION_TCP
                    new_data[CONF_HOST] = host
                    new_data[CONF_PORT] = int(port)
                    new_data[CONF_UNIT_ID] = int(unit_id)
                    self.hass.config_entries.async_update_entry(
                        config, data=new_data
                    )
                    self.hass.config_entries.async_schedule_reload(config.entry_id)
                    return await self.async_step_menu()

        return self.async_show_form(
            step_id="connection_tcp",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA_HOST_BASE, defaults
            ),
            errors=errors,
            last_step=True,
        )

    async def async_step_connection_serial(self, user_input=None):
        """Configure serial device, line settings and unit id."""
        errors = {}
        config = self._config_entry
        defaults = {
            CONF_DEVICE: config.data.get(CONF_DEVICE, DEFAULT_SERIAL_DEVICE),
            CONF_BAUDRATE: config.data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE),
            CONF_BYTESIZE: config.data.get(CONF_BYTESIZE, DEFAULT_BYTESIZE),
            CONF_PARITY: config.data.get(CONF_PARITY, DEFAULT_PARITY),
            CONF_STOPBITS: config.data.get(CONF_STOPBITS, DEFAULT_STOPBITS),
            CONF_UNIT_ID: config.data.get(CONF_UNIT_ID, DEFAULT_UNIT_ID),
        }

        if user_input is not None:
            device = str(user_input.get(CONF_DEVICE, "")).strip()
            baudrate = int(user_input.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
            bytesize = int(user_input.get(CONF_BYTESIZE, DEFAULT_BYTESIZE))
            parity = user_input.get(CONF_PARITY, DEFAULT_PARITY)
            stopbits = int(user_input.get(CONF_STOPBITS, DEFAULT_STOPBITS))
            unit_id = int(user_input.get(CONF_UNIT_ID, DEFAULT_UNIT_ID))

            if not device:
                errors["base"] = "invalid_device"
            elif baudrate not in BAUDRATES:
                errors["base"] = "invalid_baudrate"
            elif bytesize not in BYTESIZES or parity not in PARITIES or stopbits not in STOPBITS:
                errors["base"] = "invalid_serial_settings"
            elif not (1 <= unit_id <= 255):
                errors["base"] = "invalid_unit_id"

            if not errors:
                from .connection import serial_params

                params = ModbusSerialParams(**serial_params({
                    CONF_DEVICE: device,
                    CONF_BAUDRATE: baudrate,
                    CONF_BYTESIZE: bytesize,
                    CONF_PARITY: parity,
                    CONF_STOPBITS: stopbits,
                }))
                error = await async_test_modbus_connection(
                    self.hass, unit_id=unit_id, params=params
                )
                if error:
                    errors["base"] = error
                else:
                    # Switching TCP -> serial: drop the TCP keys so the entry
                    # cleanly describes exactly one link.
                    new_data = {
                        key: value
                        for key, value in config.data.items()
                        if key not in (CONF_HOST, CONF_PORT)
                    }
                    new_data.update(
                        {
                            CONF_CONNECTION_TYPE: CONNECTION_SERIAL,
                            CONF_DEVICE: device,
                            CONF_BAUDRATE: baudrate,
                            CONF_BYTESIZE: bytesize,
                            CONF_PARITY: parity,
                            CONF_STOPBITS: stopbits,
                            CONF_UNIT_ID: unit_id,
                        }
                    )
                    self.hass.config_entries.async_update_entry(
                        config, data=new_data
                    )
                    self.hass.config_entries.async_schedule_reload(config.entry_id)
                    return await self.async_step_menu()

        return self.async_show_form(
            step_id="connection_serial",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA_SERIAL_BASE, defaults
            ),
            errors=errors,
            last_step=True,
        )


async def async_test_modbus_connection(
    hass, host=None, port=None, unit_id: int = 1, params=None
):
    """Test Modbus connection.

    With no ``params`` this is the classic TCP test (host + port); pass a
    ``ModbusSerialParams`` for a serial (RTU/RS485) link.
    """
    if params is None:
        _LOGGER.debug("Testing Modbus TCP connection to %s:%d with unit %d", host, port, unit_id)
        params = ModbusTcpParams(host=host, port=int(port))
    else:
        _LOGGER.debug("Testing Modbus serial connection %s with unit %d", params, unit_id)

    try:
        async with async_get_temporary_unit(
            hass,
            params,
            int(unit_id),
        ) as unit:
            result = await unit.read_holding_registers(address=170, count=1)
            if not result:
                _LOGGER.debug("No response when reading register for unit_id test")
                return "unit_id_no_response"
            _LOGGER.debug("Unit ID %d test succeeded", unit_id)
            return None
    except asyncio.TimeoutError:
        _LOGGER.debug("Timeout testing unit_id %d", unit_id)
        return "unit_id_no_response"
    except Exception as exc:
        _LOGGER.debug("Exception during Modbus connection test: %s", exc)
        return "cannot_connect"
