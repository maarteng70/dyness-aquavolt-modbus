"""Tests for the four SOC limit numbers (25356, 25358, 25362, 25363).

Pinned to the live dump mydevice/modbus_dump_20261203_214959.txt, where the app
sliders were 20-90 % (grid) and 6-95 % (off-grid):

  25356 BattSOCUnderMin          = 20
  25358 BattOfflineSOCUnderMin   = 6
  25362 BattSOCMaxCharge         = 90
  25363 BattOfflineSOCMaxCharge  = 95
"""

import re
from pathlib import Path

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
YAML_PATH = PROJECT_ROOT / "custom_components" / "dyness_modbus" / "registers" / "dyness.yaml"
DUMP = PROJECT_ROOT / "mydevice" / "modbus_dump_20261203_214959.txt"

LIMITS = {
    "grid_charge_soc_limit": 25362,
    "grid_discharge_soc_limit": 25356,
    "offgrid_charge_soc_limit": 25363,
    "offgrid_discharge_soc_limit": 25358,
}


def _numbers() -> dict:
    return yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))["NUMBER_DEFINITIONS"]


def _dump_values() -> dict[int, int]:
    out: dict[int, int] = {}
    for line in DUMP.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(\d+)\s*\|.*Raw:\s*([0-9A-Fa-f]{4}).*Decoded:\s*(-?\d+)", line)
        if m:
            out[int(m.group(1))] = int(m.group(3))
    return out


@pytest.mark.parametrize("key,register", sorted(LIMITS.items(), key=lambda kv: kv[1]))
def test_soc_limit_definition(key, register):
    d = _numbers()[key]
    assert d["register"] == register
    assert d["data_type"] == "uint16"
    assert (d["min"], d["max"], d["step"]) == (0, 100, 1)
    assert d["unit"] == "%"
    assert "SOC limit" in d["description"]
    # The grid pair is the HBC-facing pair and is on; the off-grid pair has no
    # HBC counterpart and stays integration-only, disabled by default.
    expected_enabled = register in (25356, 25362)
    assert d.get("enabled_by_default", True) is expected_enabled, (
        f"{key}: expected enabled_by_default={expected_enabled}"
    )


@pytest.mark.parametrize("key,register", sorted(LIMITS.items(), key=lambda kv: kv[1]))
def test_soc_limit_matches_device_dump(key, register):
    """The slider positions on 2026-12-03 are what we must decode."""
    expected = {25356: 20, 25358: 6, 25362: 90, 25363: 95}[register]
    assert _dump_values()[register] == expected


def test_grid_pair_is_the_hbc_strategy_pair():
    """HBC keeps these two in strategy helpers; this is the battery side."""
    values = _dump_values()
    assert values[25362] == 90   # charge target
    assert values[25356] == 20   # sell target


def test_no_stale_charge_to_soc_definition():
    assert "charge_to_soc" not in _numbers()
