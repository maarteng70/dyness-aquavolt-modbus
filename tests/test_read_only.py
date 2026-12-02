"""Tests for the read-only interlock and the commented-out dead registers.

Two guarantees must hold:

1. While read-only mode is on, no Modbus write can reach the device.
2. Read-only mode itself can ALWAYS be switched off - including while it is
   active - because the switch is local state, not a Modbus write. Otherwise
   the integration could lock itself out.

The guard lives in helpers/readonly.py (no Home Assistant imports) so it can be
tested here without Home Assistant installed.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = PROJECT_ROOT / "custom_components" / "dyness_modbus"
YAML_PATH = SOURCE_DIR / "registers" / "dyness.yaml"

sys.path.insert(0, str(PROJECT_ROOT))


def _load_readonly_guard():
    """Import helpers/readonly.py directly.

    Importing ``custom_components.dyness_modbus`` would execute the package
    ``__init__``, which needs Home Assistant (not installed here).
    """
    spec = importlib.util.spec_from_file_location(
        "dyness_readonly_guard", SOURCE_DIR / "helpers" / "readonly.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ReadOnlyGuard


ReadOnlyGuard = _load_readonly_guard()


def _source(name: str) -> str:
    return (SOURCE_DIR / name).read_text(encoding="utf-8")


def _class_body(source: str, name: str) -> str:
    """Return the body of ``class <name>`` up to the next top-level class."""
    match = re.search(rf"^class {re.escape(name)}\b.*?(?=^class |\Z)", source, re.S | re.M)
    assert match, f"class {name} not found"
    return match.group(0)


def _function_body(source: str, func: str) -> str:
    """Return the text of ``async def <func>`` up to the next def at same indent."""
    match = re.search(rf"^(\s*)async def {re.escape(func)}\(.*?(?=^\1(?:async )?def |\Z)", source, re.S | re.M)
    assert match, f"{func} not found"
    return match.group(0)


# --------------------------------------------------------------------------
# 1. the guard refuses writes
# --------------------------------------------------------------------------
def test_guard_defaults_to_disabled():
    assert ReadOnlyGuard().enabled is False


def test_guard_refuses_when_enabled():
    guard = ReadOnlyGuard()
    assert guard.refuse("number 'ems_power_set'") is None

    guard.set(True)
    message = guard.refuse("number 'ems_power_set'")
    assert message is not None
    assert "Read-only mode is on" in message
    assert "ems_power_set" in message, "the message must say what was refused"


def test_guard_can_always_be_disabled_while_enabled():
    """The core lock-out protection: enabling must not prevent disabling."""
    guard = ReadOnlyGuard()
    guard.set(True)
    assert guard.enabled is True

    guard.set(False)
    assert guard.enabled is False
    assert guard.refuse("anything") is None


def test_guard_set_is_idempotent():
    guard = ReadOnlyGuard()
    guard.set(True)
    guard.set(True)
    assert guard.enabled is True
    guard.set(False)
    guard.set(False)
    assert guard.enabled is False


def test_coordinator_check_precedes_the_modbus_client():
    """The guard must run first, or a blocked write would still reach the device."""
    body = _function_body(_source("coordinator.py"), "async_write_value")
    guard_at = body.index("read_only_guard.refuse")
    client_at = body.index('self.client is None')
    assert guard_at < client_at, "read-only check must happen before any Modbus access"


# --------------------------------------------------------------------------
# 2. read-only mode can always be turned off again
# --------------------------------------------------------------------------
def test_read_only_switch_is_local_so_turning_it_off_never_writes():
    """The switch must only toggle local state, never call the Modbus layer."""
    body = _class_body(_source("switch.py"), "DynessReadOnlySwitch")

    assert "set_read_only(False)" in body
    assert "async_write_value" not in body, (
        "turning read-only off must not depend on a Modbus write, "
        "otherwise the integration cannot be unlocked while read-only is active"
    )


def test_read_only_switch_stays_available_when_device_is_offline():
    """It must remain controllable even if polling fails."""
    body = _class_body(_source("switch.py"), "DynessReadOnlySwitch")
    assert re.search(r"def available\(self\).*?return True", body, re.S), (
        "the read-only switch must be available even when the inverter is offline"
    )


def test_read_only_switch_does_not_declare_a_register():
    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))
    definition = data["SWITCH_DEFINITIONS"]["read_only_mode"]
    assert definition["local"] is True
    assert "register" not in definition
    assert definition.get("enabled_by_default", True) is True


def test_local_switch_is_not_polled():
    source = _source("coordinator.py")
    assert 'if "register" in definition' in source


def test_every_write_path_uses_the_guard():
    """Numbers, selects, switches and buttons must all check the guard."""
    for module in ("number.py", "select.py", "switch.py", "button.py"):
        source = _source(module)
        assert "read_only_guard.refuse" in source or "read_only_guard" in source, (
            f"{module} bypasses the read-only guard"
        )
        assert "HomeAssistantError" in source, f"{module} raises no user-visible error"


def test_coordinator_guards_in_async_write_value():
    """Belt and braces: the coordinator refuses writes even if an entity forgets."""
    body = _function_body(_source("coordinator.py"), "async_write_value")
    assert "read_only_guard.refuse" in body
    assert "return False" in body


# --------------------------------------------------------------------------
# 3. dead registers stay as commented-out documentation
# --------------------------------------------------------------------------
DEAD = {
    "battery_total_current": 2025,
    "cycle_times": 2026,
    "router_ssid_RO": 25000,
    "router_password_RO": 25024,
    "router_encryption_RO": 25064,
    "port_number_1": 25100,
    "modbus_address": 25127,
    "manufacturer_RO": 25128,
    "modbus_baud_rate": 25132,
}


@pytest.mark.parametrize("key,register", sorted(DEAD.items(), key=lambda kv: kv[1]))
def test_dead_register_is_not_defined(key, register):
    """The entity must not exist, so it can never be polled again."""
    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))
    for section in data.values():
        if isinstance(section, dict):
            assert key not in section, f"{key} is still an active definition"


@pytest.mark.parametrize("key,register", sorted(DEAD.items(), key=lambda kv: kv[1]))
def test_dead_register_stays_documented(key, register):
    """...but the definition must remain in the file as a comment."""
    text = YAML_PATH.read_text(encoding="utf-8")
    assert re.search(rf"^\s*#\s*{re.escape(key)}:", text, re.M), f"{key} lost its documentation"
    assert re.search(rf"^\s*#\s*register:\s*{register}\b", text, re.M), (
        f"register {register} is no longer documented under {key}"
    )


def test_dead_register_translations_removed():
    """No entity is created, so no translation may remain (orphan check)."""
    en = json.loads((SOURCE_DIR / "translations" / "en.json").read_text(encoding="utf-8"))
    for section in ("sensor", "number"):
        for key in DEAD:
            assert key not in en["entity"].get(section, {}), f"orphan translation {section}.{key}"


def test_only_local_or_computed_definitions_lack_a_register():
    """Guard against a future definition silently becoming unpollable."""
    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))
    computed_sections = {
        "VERSION_SENSOR_DEFINITIONS",
        "EFFICIENCY_SENSOR_DEFINITIONS",
        "STORED_ENERGY_SENSOR_DEFINITIONS",
        "CYCLE_SENSOR_DEFINITIONS",
        "SOLAR_POWER_SENSOR_DEFINITIONS",
        "TOU_SENSOR_DEFINITIONS",
    }
    offenders = []
    for section, definitions in data.items():
        if not isinstance(definitions, dict):
            continue
        for key, definition in definitions.items():
            if not isinstance(definition, dict):
                continue
            if "register" in definition:
                continue
            if definition.get("local") or section in computed_sections:
                continue
            offenders.append(f"{section}.{key}")

    assert not offenders, f"definitions without register: {offenders}"