"""
Main integration setup for Dyness Aquavolt Modbus component.

Handles setting up and unloading config entries, initializing
the data coordinator, and forwarding setup to sensor and other platforms.
"""

import asyncio
import logging

from homeassistant.components.modbus import async_get_unit
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .connection import build_params, unit_id
from .const import DOMAIN
from .coordinator import DynessCoordinator

_LOGGER = logging.getLogger(__name__)

# A full first poll is normally a few seconds. If the inverter is unreachable,
# give up well before Home Assistant's setup timeout and let it retry.
FIRST_REFRESH_TIMEOUT = 30

PLATFORMS = [
    "sensor",
    "switch",
    "select",
    "button",
    "number",
    "binary_sensor",
]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """General setup of the integration."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a config entry."""
    try:
        unit = async_get_unit(
            hass,
            entry,
            build_params(entry.data),
            unit_id(entry.data),
        )
        coordinator = DynessCoordinator(hass, entry, unit)
        hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

        await coordinator.async_load_registers(None)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        try:
            async with asyncio.timeout(FIRST_REFRESH_TIMEOUT):
                await coordinator.async_config_entry_first_refresh()
        except TimeoutError as err:
            raise ConfigEntryNotReady(
                f"Timed out after {FIRST_REFRESH_TIMEOUT} s reading the inverter; retrying"
            ) from err

        return True
    except ConfigEntryNotReady:
        raise
    except Exception as err:
        _LOGGER.error("Error setting up entry %s: %s", entry.entry_id, err)
        return False


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and its associated platforms."""
    try:
        unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

        if unload_ok:
            hass.data[DOMAIN].pop(entry.entry_id, None)

        return unload_ok
    except Exception as err:
        _LOGGER.error("Error unloading entry %s: %s", entry.entry_id, err)
        return False
