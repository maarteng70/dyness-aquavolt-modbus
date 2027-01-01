"""Tests for dynamic number ranges that follow rated_power (register 1).

ems_power_set defaults to 0..800 W; the four tou_power_* slots default to
-800..+800 W. Once Modbus is running their limits follow register 1
(rated_power) when it is a sensible value between 800 and 3601 W inclusive:
ems_power_set becomes 0..rated_power and every tou_power_* slot becomes
-rated_power..+rated_power. Otherwise the defaults are kept.
"""

import importlib.util
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
YAML_PATH = (
    PROJECT_ROOT
    / "custom_components"
    / "dyness_modbus"
    / "registers"
    / "dyness.yaml"
)
HELPER_PATH = (
    PROJECT_ROOT
    / "custom_components"
    / "dyness_modbus"
    / "helpers"
    / "rated_power.py"
)
TOU_KEYS = ["tou_power_1", "tou_power_2", "tou_power_3", "tou_power_4"]


def _load_helper():
    """Import helpers/rated_power.py directly (no Home Assistant needed)."""
    spec = importlib.util.spec_from_file_location("rated_power_helper", HELPER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _definitions() -> dict:
    return yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))


def _number(key: str) -> dict:
    return _definitions()["NUMBER_DEFINITIONS"][key]


def _ems_definition() -> dict:
    return _number("ems_power_set")


def test_ems_power_set_defaults_to_800():
    helper = _load_helper()
    d = _ems_definition()
    assert d["register"] == 27512
    assert d["min"] == 0
    assert d["max"] == helper.DEFAULT_EMS_POWER_MAX == 800
    assert d["step"] == 1
    assert d["data_type"] == "uint16"


def test_ems_power_set_follows_rated_power_register_1():
    helper = _load_helper()
    d = _ems_definition()
    assert d["max_from"] == "rated_power"
    assert "min_from" not in d
    assert d["from_min"] == helper.RATED_POWER_MIN == 800
    assert d["from_max"] == helper.RATED_POWER_MAX == 3601
    rated = _definitions()["SENSOR_DEFINITIONS"]["rated_power"]
    assert rated["register"] == 1


def test_tou_power_slots_default_to_symmetric_800():
    helper = _load_helper()
    for key in TOU_KEYS:
        d = _number(key)
        assert d["min"] == -helper.DEFAULT_TOU_POWER_MAX == -800
        assert d["max"] == helper.DEFAULT_TOU_POWER_MAX == 800


def test_tou_power_slots_follow_rated_power_symmetrically():
    helper = _load_helper()
    for key in TOU_KEYS:
        d = _number(key)
        assert d["min_from"] == "rated_power"
        assert d["min_from_factor"] == -1
        assert d["max_from"] == "rated_power"
        assert d["from_min"] == helper.RATED_POWER_MIN == 800
        assert d["from_max"] == helper.RATED_POWER_MAX == 3601


def test_only_ems_and_tou_power_use_dynamic_range():
    numbers = _definitions()["NUMBER_DEFINITIONS"]
    dynamic = [
        key
        for key, d in numbers.items()
        if d.get("max_from") or d.get("min_from")
    ]
    assert dynamic == ["ems_power_set", *TOU_KEYS]


def test_defaults_before_modbus_data():
    helper = _load_helper()
    ems = _ems_definition()
    tou = _number("tou_power_1")
    assert helper.resolve_native_limits(ems, None) == (0, 800)
    assert helper.resolve_native_limits(ems, {}) == (0, 800)
    assert helper.resolve_native_limits(tou, None) == (-800, 800)
    assert helper.resolve_native_limits(tou, {}) == (-800, 800)


def test_ems_follows_sensible_rated_power():
    helper = _load_helper()
    d = _ems_definition()
    for watts in (800, 820, 830, 980, 3600, 3601):
        assert helper.resolve_native_limits(d, {"rated_power": watts}) == (
            0,
            watts,
        )


def test_tou_follows_sensible_rated_power():
    helper = _load_helper()
    for key in TOU_KEYS:
        d = _number(key)
        for watts in (800, 820, 830, 980, 3600, 3601):
            assert helper.resolve_native_limits(
                d, {"rated_power": watts}
            ) == (-watts, watts)


def test_keeps_defaults_for_unsensible_values():
    helper = _load_helper()
    ems = _ems_definition()
    tou = _number("tou_power_1")
    for value in (799, 0, -800, 3602, 65535, None, "830", True, False):
        assert helper.resolve_native_max(ems, {"rated_power": value}) == 800
        assert helper.resolve_native_limits(
            ems, {"rated_power": value}
        ) == (0, 800)
        assert helper.resolve_native_limits(
            tou, {"rated_power": value}
        ) == (-800, 800)


def test_numbers_without_dynamic_source_keep_static_limits():
    helper = _load_helper()
    d = {"min": -10, "max": 100}
    assert helper.resolve_native_limits(d, {"rated_power": 830}) == (-10, 100)


def test_sensible_rated_power_boundaries():
    helper = _load_helper()
    assert helper.is_sensible_rated_power(800) is True
    assert helper.is_sensible_rated_power(3601) is True
    assert helper.is_sensible_rated_power(799) is False
    assert helper.is_sensible_rated_power(3602) is False
    assert helper.is_sensible_rated_power(True) is False
    assert helper.is_sensible_rated_power("800") is False
    assert helper.is_sensible_rated_power(None) is False
