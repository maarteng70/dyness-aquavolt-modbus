# Release notes — Dyness Aquavolt Modbus

Newest release first.

---

## v2027.01.2 — Fix startup hang

*Prepared release — tag `v2027.01.2` (or `v2027.01.2-pr.1` pre-release).*

### Fixed
- **Integration no longer blocks Home Assistant startup.** The select platform
  added its entities with `update_before_add=True`; on a `CoordinatorEntity`
  that runs `async_update()`, which triggers a full Modbus refresh before
  platform setup has finished. When the inverter was slow or offline, setup hit
  Home Assistant's 60 s timeout and the config entry was cancelled. Select
  entities are now added without an update-before-add refresh.
- **First refresh is limited to 30 seconds and failures are retried.** A
  timed-out or failed first poll raises `ConfigEntryNotReady` instead of hanging
  or marking the entry as permanently failed, so Home Assistant retries the
  setup in the background.

### Testing
- 160 tests pass (was 157). 3 new tests cover the startup timeout, propagation
  of `ConfigEntryNotReady` and the ban on `update_before_add=True` in entity
  platforms.

---

## v2027.01.1 — Rated power limits

*Prepared release — tag `v2027.01.1` (or `v2027.01.1-pr.1` pre-release).*

### Fixed
- **`EMS Power Set` max and TOU power ranges follow `rated_power`** (register 1)
  instead of the incorrect fixed 980 W. `number.*_ems_power_set` defaults to
  **0..800 W** and all four `number.*_tou_power_1..4` slots default to
  **-800..+800 W**. Once register 1 reports a sensible rated power between
  **800 and 3601 W** inclusive, all five ranges update at the same moment:
  EMS Power Set becomes `0..rated_power` and TOU power becomes
  `-rated_power..+rated_power`. Missing or out-of-range values keep the
  defaults. `rated_power` is model dependent (800, 820 and 830 W observed on
  tested units).
- The `rated_power` source is always read as a coordinator dependency when a
  dynamic limit uses it, even if its sensor is disabled.

### Testing
- 157 tests pass (was 146). 11 new tests in `tests/test_rated_power.py` pin the
  default EMS and TOU ranges, the 800..3601 W validity boundaries, the signed
  TOU minimum, invalid-value fallback and static limits on other numbers.

---

## v2026.12.3 — Serial RS485 support

*Prepared release — tag `v2026.12.3` (or `v2026.12.3-pr.1` pre-release).*

### Added
- **Serial RS485 (Modbus RTU) support** — the setup flow now starts with a
  choice: **Modbus TCP** (unchanged: host / port / unit id) or **Serial RS485**
  to talk to a USB-to-RS485 adapter on the Home Assistant host. Serial fields:
  device (`/dev/ttyUSB0`, `/dev/serial/by-id/...` or `COM3`), baud rate, data
  bits, parity, stop bits and unit id. The Aquavolt defaults are **19200 8N1**
  (19200 baud, 8 data bits, no parity, 1 stop bit).
- The connection test reads register 170 over the serial link before the entry
  is created; a second entry for the same device + unit id is rejected.
- The options flow's *Connection settings* now offers **both** link types — pick
  *Modbus TCP* or *Serial RS485* — so an existing entry can be switched between
  them without removing and re-adding it; the stale keys of the other type are
  dropped. The choices carry their own labels, the serial form pre-selects the
  19200 8N1 defaults, and options-flow errors use the same messages as the
  config flow.

### Changed
- Existing entries have no `connection_type` key and keep working as Modbus
  TCP — no migration needed.
- Connection diagnostics now include `connection_type`; for a serial link the
  `host` / `port` diagnostic fields carry the device path and baud rate.

### Testing
- 146 tests pass (was 134). 12 new tests in `tests/test_serial.py` pin the
  19200 8N1 defaults, the legacy-entry-is-TCP rule, serial parameter building,
  the form dropdown options/defaults, the menu labels and translations,
  options-flow error labels and the serial connection probe.

---

## v2026.12.2 — Energy counters

*Prepared release — tag `v2026.12.2` (or `v2026.12.2-pr.1` pre-release).*

### Fixed
- **32-bit energy counters decode the low word first**, matching protocol v1.15
  (`184 E-Total_L` / `185 E-Total_H`). `Total Import`
  (`utility_from_grid_total`, 189/190) and `Total Export`
  (`utility_to_grid_total`, 184/185) showed values in the hundreds of millions of
  kWh; the test unit now reads **156.1 kWh** and **75.1 kWh**, exactly what the
  vendor EMS reports. `Load Energy Total`, `Battery Charge/Discharge Energy
  Total`, `Hours Total` and every other `uint32`/`int32` register are fixed by
  the same change.
- `modbus_read.py` uses the same word order, so manual reads agree with the
  integration.

### Testing
- 134 tests pass. `tests/test_decoding.py` pins register 184 = 75.1 kWh and
  register 189 = 156.1 kWh to dump `modbus_dump_20261209_225309`.

### Breaking
- **Home Assistant statistics hold the old bogus values.** After upgrading,
  delete the stale statistics for `sensor.*_utility_to_grid_total`,
  `sensor.*_utility_from_grid_total`, `sensor.*_load_energy_total`,
  `sensor.*_battery_charge_energy_total`,
  `sensor.*_battery_discharge_energy_total` and `sensor.*_pv_energy_total`
  (Developer Tools → Statistics), or accept a one-time reset spike in the Energy
  dashboard.

---

## v2026.12.1 — renamed 255 stop to Ems force wait

*Prepared release — tag `v2026.12.1` (or `v2026.12.1-pr.1` pre-release).*

### Added
- **Read-only interlock** — `switch.<prefix>_read_only_mode`. While it is on,
  every Modbus write is refused: numbers, selects, switches and buttons raise a
  `HomeAssistantError` that names the entity, and `async_write_value` refuses as
  a second line of defence before anything reaches the gateway. Reads keep
  working, so all sensors stay live.
  The switch holds local state (no register), so it stays available when the
  inverter is offline and can **always** be switched off again — it cannot lock
  the integration out. Default off, restored across restarts.
- **`warning_code` (register 174) is enabled by default**, decoding all 94
  labels of protocol table 8-24. `164 EmsForceToWait` (EMS shutdown fault) is
  what the test unit reported on 2026-12-03; EMS power mode `255` now carries
  the same wording instead of the bare "Stopped".
  `tests/test_warning_codes.py` pins the map to the protocol table.
- **Grid SOC limits** — `number.<prefix>_grid_charge_soc_limit` (25362
  `BattSOCMaxCharge`, 90 %) and `number.<prefix>_grid_discharge_soc_limit`
  (25356 `BattSOCUnderMin`, 20 %). The battery side of HBC's
  `input_number.house_battery_strategy_charge_target_soc` / `_sell_target_soc`,
  which the companion package now writes straight through.
- **Off-grid SOC limits** — `number.<prefix>_offgrid_charge_soc_limit` (25363,
  95 %) and `number.<prefix>_offgrid_discharge_soc_limit` (25358, 6 %). No HBC
  counterpart: integration-only, `enabled_by_default: false`.
  `tests/test_soc_limits.py` pins all four to the 2026-12-03 dump.

### Fixed
- **Registers the firmware does not implement are no longer created as
  entities.** `sensor.*_battery_total_current` (2025) and
  `sensor.*_cycle_times` (2026) are gone, and the `25xxx` configuration block
  (`router_ssid_RO`, `router_password_RO`, `router_encryption_RO`,
  `manufacturer_RO`, `port_number_1`, `modbus_address`, `modbus_baud_rate`) is
  removed — that removal was announced in 11.10 but was **not** part of that
  build.
  All of them time out on Aquavolt firmware `17.0.269-10.238` (2025 is absent
  from every dump), which produced “Failed to read register 25100/25127/25132”
  on every poll. Their definitions are kept **commented out** in `dyness.yaml`
  as documentation and indexed in the `MISSING` block, so a disabled entity can
  no longer be switched back on and start failing again.
- **Unknown firmware-version modes are logged once**, not on every poll, and the
  message now says that `sensor.py` and `dyness.yaml` come from different
  releases.
- **`EMS Power Set` is now 0…980 W** (`uint16`, step 1) instead of −980…980 W
  (`int16`). Register 27512 is U16 `[0–60000]` in protocol V1.15: direction
  comes from `EMS Power Mode` (Charge-BAT / Discharge-BAT), never from the sign,
  so negative values were never valid and were sent as two's complement. The
  control script caps every write at the inverter's rated power (register 1,
  read at runtime), with 799 W as the fallback when that sensor is unavailable.

### Breaking
- Removed entities — delete the now-unavailable entries:
  `sensor.*_battery_total_current`, `sensor.*_cycle_times`,
  `sensor.*_router_ssid_ro`, `sensor.*_router_password_ro`,
  `sensor.*_router_encryption_ro`, `sensor.*_manufacturer_ro`,
  `number.*_port_number_1`, `number.*_modbus_address`,
  `number.*_modbus_baud_rate`.

### Docs
- Companion Home Battery Control package (`other-batteries/Dyness-Aquavolt/` in
  the HBC repository): charge, discharge and idle now drive **`Operation Mode`
  (25243) = `battery_priority`** together with `EMS Power Mode` —
  `charge_bat` / `discharge_bat` / `conserve` — instead of `battery_standby`
  for idle. The setpoint is clamped by `rated_power` (register 1) at runtime.

### Testing
- 132 tests pass (was 81). 31 new tests cover the read-only interlock (it
  refuses writes, it can always be switched off, every write path checks it),
  10 pin the register 174 warning map to protocol table 8-24, 10 pin the four
  SOC limits to the 2026-12-03 dump, and the commented-out registers are
  enforced (not defined, still documented, no orphan translations).

---

## v2026.11.10 — TOU settings and power cap

*Prepared release — tag `v2026.11.10` (or `v2026.11.10-pr.1` pre-release).*

### Fixed
- **Version reporting**: `manifest.json` had been stuck at `2026.11.6`, so HACS
  never offered 11.7–11.9. Bumped, and `rell.bat` now refuses to run when the
  manifest version does not match its `VERSION`.
- **Firmware version** now matches the official Dyness app:
  `DSP1.DSP2.DSP-SVN-ARM.ARM-SVN` → devices report `17.0.269-10.238`. The format
  added in 11.8 printed `V17.0.10.13402` / `17.0.10-13402.238`.
- **Duplicate unique_id** on the Modbus connection binary sensor (defined both in
  the YAML and in Python).
- **Duplicate `ems_power_set`** entity (registered as both sensor and number).

### Added — TOU (time of use) 
- **Slots 1–4**, registers 27515–27530: start time, end time (HHMM), battery
  power in W (negative = charge, positive = discharge) and the weekday bitmask
  (`0xFF` high byte = enabled, bits 0–6 = Sunday…Saturday).
- **TOU schedule sensors** (`sensor.*_tou_schedule_1..4`) showing e.g.
  `19:20-03:04` with `start`, `end`, `days`, `enabled`, `power_w` attributes.
- **Force-charge SoC start/stop** (27531 / 27532).
- **Clear all economic mode** button (27533).
- **EMS power mode effective time** (27547) and **exit mode set** select (27548).
- **EMS modes 16 / 17** (Charge Only Self-use, Self-use) from protocol V1.15.
- **DSP SVN / ARM SVN** version sensors (registers 18 / 20).

### Added - general
- **Device name at setup**: the name becomes the entity-id prefix, so choosing
  `M1` yields `sensor.m1_battery_power`.
- **`rated_power`** (register 1) enabled by default.
- **`ENTITY_MAP.md`**, generated from the register definitions and including the
  vendor app labels as `app=...`.

### Changed
- **Breaking:** energy entities renamed from `*_to_grid_*` / `*_from_grid_*` to
  `utility_to_grid_*` / `utility_from_grid_*`. Re-point automations and the
  Energy dashboard.
- `EMS Power Set` is now −980…980 W (step 50, `int16`), capped at the inverter
  rated power (Power Level Setting) instead of ±2500.
- `TOU power` is signed watts, not a percentage. Verified against the app:
  register 27521 = −123 W is shown as “123 W, Charge”.
- Config entry title defaults to `Dyness Aquavolt` and is editable at setup.

### Docs
- Added a Home Battery Control package: `other-batteries/Dyness-Aquavolt/`
  (`marstek_m1_*` contract, helpers capped at 980 W).

### Testing
- 81 tests pass, including TOU decoding pinned to two real device dumps.

---

## v2026.11.9 — Documentation update

*Tag `V2026.11.9` (note the stray capital `V`).*

- Refreshed `README.md`, `SETUP_GUIDE.md` and `RELEASE_NOTES.md`.
- No code change.
- **Manifest was not bumped** (still `2026.11.6`), so HACS did not offer this
  update.

---

## v2026.11.8 — Modbus connection sensor

- Added the `modbus_connection` diagnostic binary sensor, exposing connection
  health (`ok` / `degraded` / `offline`, last successful read, block timeouts).
- Introduced a `dsp_arm_bms_modbus` version mode
  (`dsp1.dsp2.arm-bms.modbus`). This was **wrong** and is superseded by
  2026.11.10 — it printed `17.0.10-13402.238` instead of `17.0.269-10.238`.
- Fixed a misplaced brace in `translations/en.json` that broke loading.
- **Manifest was not bumped** (still `2026.11.6`) — not visible in HACS.

---

## v2026.11.7 — Register descriptions and TOU registers

- Added a `description` field to every register definition.
- First TOU implementation: registers 27515–27533. The first read of these was
  based on the protocol table only and turned out to be wrong (see 2026.11.10):
  power is signed watts, `27531`/`27532` are force-charge SoC thresholds, and
  `27533` is “clear all economic mode”, not an exit-mode setting.
- Renamed `energy_to_grid_*` / `energy_from_grid_*` to `utility_to_grid_*` /
  `utility_from_grid_*`.
- Added brand icons, `run_tests.bat`, `tests/pytest.bat`; removed leftover
  kilo.ai scripts.
- **Manifest was not bumped** (still `2026.11.6`) — not visible in HACS.

---

## v2026.11.6 — Scan interval optimization

- Added a **medium** scan tier (30 s) between high (10 s) and low (60 s). Only
  five entities still poll at 10 s: AC active power, utility power phase 1, AC
  port backup power, battery power, battery mode.
- Repaired `translations/en.json`: removed a duplicated `entity` block and moved
  the `*_RO` keys from `entity.number` to `entity.sensor`, which fixed
  “unexpected end of data” during integration setup.
- Added the test suite (`pytest.ini`, `requirements_test.txt`, decoding / setup /
  config-flow / client / simulator / JSON-validation tests — 46 at the time).
- Removed leftover helper scripts from the repository root.

---

## v2026.11.5 — Power register decoding

- **Power registers changed from S32 to S16**: the inverter reports registers
  120, 125, 130, 133, 135, 137, 143, 268, 272, 276, 385 as 4-byte values where
  the first 2 bytes are ignored. Previous versions decoded them as `int32`,
  producing values such as `196608 W` instead of `3 W`.
- **Phase naming**: AC port and utility registers renamed from R/S/T to
  Phase 1/2/3.
- **EMS Power Mode select** (27511) with Charge-BAT (0x000B) and Discharge-BAT
  (0x000C) modes, and **EMS Power Set** number (27512).
- Read-only debug sensors (disabled by default): `ems_power_set_RO`,
  `ems_power_mode_RO`, `operation_mode_RO`, `feed_power_para_RO`,
  `batt_charge_curr_max_RO`, `batt_discharge_curr_max_RO`, and the experimental
  `router_*` / `manufacturer_RO`.
- Added temperature and bus sensors, `port_number_1` / `modbus_address` /
  `modbus_baud_rate`, and the safety-country state mapping (107 codes).
- Template sensors for Home Battery Control documented in the README.
- Removed `pymodbus` from `requirements.txt` (Home Assistant provides it).

---

## Earlier releases

| Tag | Manifest | Note |
|---|---|---|
| `v2026.11.2` | 2026.11.1 | initial public drop |
| `v2026.11.3` | 2026.11.1 | AC port backup power, `power_ratio` decoding, EMS modes |
| `v2026.11.4` | 2026.11.4 | Marstek component removed from the package |

`.2` and `.3` also shipped a manifest version that did not match their tag.
