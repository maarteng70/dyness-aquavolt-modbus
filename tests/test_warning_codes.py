"""Tests for the warning code sensor (register 174, protocol table 8-24).

The state map in registers/dyness.yaml must stay identical to the protocol
table, so a code can never drift or silently lose its label.

Pinned to the live device dump mydevice/modbus_dump_20261203_213636.txt:
register 174 = 0x00A4 = 164 = EmsForceToWait (EMS shutdown fault).
"""

import re
from pathlib import Path

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
YAML_PATH = PROJECT_ROOT / "custom_components" / "dyness_modbus" / "registers" / "dyness.yaml"
PROTOCOL = PROJECT_ROOT / "dyness_hybrid_modbus_protocol_v1.15.md"


def _definition() -> dict:
    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))
    return data["SENSOR_DEFINITIONS"]["warning_code"]


def _protocol_table() -> dict[int, str]:
    md = PROTOCOL.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(md) if l.startswith("### Table 8-24 Warning Code"))
    end = next(
        (i for i, l in enumerate(md[start + 1:], start + 1) if l.startswith("### ")),
        len(md),
    )
    rows: dict[int, str] = {}
    for line in md[start:end]:
        m = re.match(r"\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|", line)
        if not m or "Identifier" in m.group(2):
            continue
        code, ident, meaning = int(m.group(1)), m.group(2), m.group(3)
        rows[code] = ident if not meaning or meaning == ident else f"{ident} - {meaning}"
    return rows


def test_warning_code_is_enabled_by_default():
    """The user asked for this diagnostic to be on by default."""
    assert _definition()["enabled_by_default"] is True


def test_warning_code_reads_register_174():
    definition = _definition()
    assert definition["register"] == 174
    assert definition["data_type"] == "uint16"
    assert definition["category"] == "diagnostic"


def test_ems_force_to_wait_is_mapped():
    """164 is what the live device reported on 2026-12-03."""
    assert _definition()["states"][164] == "EmsForceToWait - EMS shutdown fault"


def test_ems_cluster_is_mapped():
    states = _definition()["states"]
    assert states[0] == "No warning"
    assert "EMSCommLoss" in states[136]
    assert "Force2WaitCommand" in states[140]
    assert "Force2StopCommand" in states[141]
    assert "Force2OffGridCommand" in states[142]
    assert "EmsStopMode" in states[165]


def test_state_map_matches_protocol_table():
    """Every protocol code is present verbatim; nothing invented, nothing lost."""
    states = {int(k): v for k, v in _definition()["states"].items()}
    table = _protocol_table()

    missing = sorted(set(table) - set(states))
    extra = sorted(set(states) - set(table))
    assert not missing, f"codes in protocol but not in YAML: {missing}"
    assert not extra, f"codes in YAML but not in protocol: {extra}"

    drifted = {c: (states[c], table[c]) for c in table if states[c] != table[c]}
    assert not drifted, f"labels drifted from protocol: {drifted}"


@pytest.mark.parametrize("code,label", [
    (1, "BatteryHardwareOverCurrent"),
    (105, "Backup Overload"),
    (136, "EMSCommLoss"),
    (164, "EmsForceToWait"),
    (179, "Bat1OCHW"),
])
def test_known_codes_resolve(code, label):
    assert label in _definition()["states"][code]