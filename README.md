# Dyness Aquavolt Battery - Home Assistant Integration

 This software is pre-release stuff. 

This is a custom HACS-compatible/Marketplace integration for Dyness Aquavolt battery systems, using **Modbus TCP** via an RS485-to-WiFi gateway or direct Ethernet.  The integration provides sensors, switches and number controls to monitor and manage the battery directly from Home Assistant.

The difference with the Dyness open-api/MQTT integration is that this is near-realtime, local and you have control. 

### Requirements

- A configured **Modbus RTU to Modbus TCP bridge** connected to the inverter's EMS RS485 port, eg, a ew41 device
  - connect that bridge, it needs power and pin 5,6 from the rs485 interface.  (todo: ground?)
  - The IP address, port of the Modbus TCP (usually port 502) and Unit ID (also called Slave ID, default 1).
- Home Assistant Core 2025.9 or later
- HACS installed in Home Assistant , Or marketplace since HA 2026.11

### Features

- Fully local, no cloud required
- 3 Configurable scan intervals via the integration options UI
- Fully asynchronous operation for optimal performance and responsiveness
- Sensors for battery voltage, current, SOC, power, energy, and fault/alarm status
- **AC Port** measurement point (inverter AC output) monitoring
- Utility P1 measure point (grid supply side) monitoring (when running a power mode that collects it) 
- Diagnostic entities for communication health, firmware version, and BMS status
- Switch for backup function control
- Read-only mode switch - blocks every Modbus write (numbers, selects,
  switches, buttons) while on; sensors keep updating. Local state, so it can
  always be switched off again, even while it is blocking
- Adjustable charge/discharge current and charge-to-SOC limits
- EMS power mode control
- UI-based configuration (Config Flow)
- Smart contiguous block polling groups adjacent registers into single Modbus requests where possible, with automatic fallback to per-entity reads on failure

### bugs (really: feature of the battery)

- Writing battery mode "Stop" will cause the battery to go into EmsForceToWait fault mode. Use Standby, not stop. 
   If it does not return to normal: unplug AC plug. turn green light battery off by holding the button for 5 seconds. Wait at least 5 minutes. Turn battery back on by pressing the button 5 seconds. 
- Exit mode/ems_power_mode_effective_time has no effect at all. it does not work. 
- When using TOU blocks, they should be sequential, or the battery goes into "auto"(undefined) mode after a block

### Installation

1. Add this repository to HACS **Integrations → Custom repositories** Or add it to marketplace 
2. Install the "Dyness Aquavolt Modbus" integration https://github.com/maarteng70/dyness-aquavolt-modbus
3. Restart/reload Home Assistant
4. Add the integration via **Settings → Devices & Services**
    note: if you add this to a Area "m1"(create this yourself) the sensor names will 
           have the m1 prefix what later is helpful in HBC integration.
5. Choose the connection type:
   - **Modbus TCP**: IP address of your Modbus TCP gateway device, Port (default 502), Unit ID / Slave ID (default 1).
   - **Serial RS485** (Modbus RTU via a USB-to-RS485 adapter on the Home Assistant host):
     Serial device (e.g. `/dev/ttyUSB0`, `/dev/serial/by-id/...` or `COM3`),
     Baud rate (default **19200**), Data bits (**8**), Parity (**N**), Stop bits (**1**), Unit ID (default 1).
     The Aquavolt serial defaults are 19200 8N1.

optionally: 
6. - (todo: ) put a dialog.yaml from (todo) to monitor the battery.
7. You might want to continue with https://homebatterycontrol.com/ 
    - Pid control of self use to prevent the fluctuations.
    - you WILL need a P1 meter reader integration in homeassistant. I could not find a integration for the standard p1 meter 
       they deliverd with the dyness battery.    
    - I have a package file (TOdo:release)
 8. - integrate HBC into a addon like day ahead optimizer (todo: release example).

### Configuration

#### Polling Intervals

The integration uses intelligent polling with configurable intervals per entity type.

**Configurable via Options UI:**
- **High priority** (default: 5 seconds) - Fast-changing sensors : power
- **medium priority**, voltage, current, SOC and state entities
- **Low priority** (default: 60 seconds) - Slower-changing sensors such as totals, diagnostics, firmware and device information

### Modbus Registers Used

Register definitions live in `custom_components/dyness_modbus/registers/dyness.yaml`.

Key register groups:
- **100-200**: PV, AC Port, Battery running data, Energy counters
- **213-214**: Battery SOC, Operate Mode
- **262-278**: Utility measure point (grid supply side)
- **2000-2026**: BMS information
- **25200-25522**: Operation mode and system settings (RW)
- **25350-25363**: Battery parameters (RW)
- **27500-27548**: EMS manage data (RW)

### Power Ratio Handling

The Dyness inverter reports power registers (120, 125, 130, 133, 135, 137, etc.) as 4-byte values where:
- The **first 2 bytes** (first register) are ignored
- The **second 2 bytes** (second register) contain the signed power value

These registers use the custom `power_ratio` data type. Actual power = register value × Power Ratio coefficient (register 43). With ratio 1, the raw int16 value is returned directly.

### Phase Naming

AC Port and Utility phases are named **Phase 1, Phase 2, Phase 3** (not R, S, T).


### Entity Naming Convention

This integration intentionally avoids the word "grid" for the inverter AC connection point, using **AC Port** instead:

| Entity | Register | Purpose |
|--------|----------|---------|
| `sensor.dyness_aquavolt_ac_port_voltage_r` | 117 | AC Port Voltage (R phase) |
| `sensor.dyness_aquavolt_ac_port_current_r` | 118 | AC Port Current (R phase) |
| `sensor.dyness_aquavolt_ac_port_frequency_r` | 119 | AC Port Frequency (R phase) |
| `sensor.dyness_aquavolt_ac_port_power_r` | 120 | AC Port Power (R phase) |
| `sensor.dyness_aquavolt_ac_port_power_total` | 133 | Total AC Active Power |
| `sensor.dyness_aquavolt_ac_port_mode` | 132 | AC Port / Grid Mode |

The **Utility P1** measure point (registers 266-278) remains named "Utility P1" as it is the utility/smart-meter supply side, distinct from the inverter's AC Port.

### Notes

- Register addresses are based on the Dyness Hybrid Inverter Modbus Protocol V1.15
  A scanned in version of that pdf  is added here: dyness_hybrid_modbus_protocol_v1.15.md
- All register addresses are decimal
- Scaling: real value = raw value / Mult (e.g., voltage with Mult 10 means raw 2305 = 230.5 V)
- `battery_total_voltage` (reg 2024) is marked **experimental** — it reports Volts only, not kWh capacity. The `stored_energy` calculated sensor using it is approximate.
- `battery_cycle_count_calc` now uses only discharge energy (no capacity reference).
- **Not implemented on Aquavolt firmware `17.0.269-10.238`**: registers `2025`,
  `2026`, `25000`, `25024`, `25064`, `25100`, `25127`, `25128`, `25132` time out
  or are absent. Their definitions are kept **commented out** in `dyness.yaml`
- The integration supports Modbus TCP via RS485-to-TCP gateway you need to get such a device seperate, ew41 or lilygo comes to mind. 

