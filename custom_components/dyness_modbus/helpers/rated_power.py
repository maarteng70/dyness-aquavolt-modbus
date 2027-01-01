"""Resolve dynamic number-entity ranges that follow rated power.

Register 1 (``rated_power``) is model dependent. EMS Power Set defaults to
0..800 W and the four TOU power slots default to -800..800 W. Once Modbus
reports a sensible rated power (800..3601 W inclusive) those ranges follow it:
EMS Power Set becomes 0..rated_power, TOU power becomes -rated_power..+rated_power.
Kept free of Home Assistant imports so it can be unit tested without Home
Assistant installed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DEFAULT_EMS_POWER_MAX = 800
DEFAULT_TOU_POWER_MAX = 800
RATED_POWER_MIN = 800
RATED_POWER_MAX = 3601


def is_sensible_rated_power(value: Any) -> bool:
    """Return True when value is a plausible rated power in W."""
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and RATED_POWER_MIN <= value <= RATED_POWER_MAX
    )


def _resolve_bound(
    definition: Mapping[str, Any],
    data: Mapping[str, Any] | None,
    bound: str,
) -> int | float:
    default = definition.get(bound, 0 if bound == "min" else 100)
    source_key = definition.get(f"{bound}_from")
    if not source_key or not isinstance(data, Mapping):
        return default

    value = data.get(source_key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default

    lower = definition.get("from_min")
    upper = definition.get("from_max")
    if lower is not None and value < lower:
        return default
    if upper is not None and value > upper:
        return default

    factor = definition.get(f"{bound}_from_factor", 1)
    return value * factor


def resolve_native_min(
    definition: Mapping[str, Any],
    data: Mapping[str, Any] | None,
) -> int | float:
    """Return the effective number-entity minimum for a register definition."""
    return _resolve_bound(definition, data, "min")


def resolve_native_max(
    definition: Mapping[str, Any],
    data: Mapping[str, Any] | None,
) -> int | float:
    """Return the effective number-entity maximum for a register definition."""
    return _resolve_bound(definition, data, "max")


def resolve_native_limits(
    definition: Mapping[str, Any],
    data: Mapping[str, Any] | None,
) -> tuple[int | float, int | float]:
    """Return (min, max) for a register definition."""
    return (
        resolve_native_min(definition, data),
        resolve_native_max(definition, data),
    )
