# ESPHome Piazzetta P158 MicroNova

ESPHome firmware and interface hardware to connect a **Piazzetta P158 T** pellet stove
(MicroNova controller board **L023_7**, firmware **FWAD00**) to **Home Assistant** through its
service serial port, with an ESP32 and three optocouplers.

What you get in Home Assistant:

- live values: room and fumes temperature, actual power, auger on time, fumes extractor
  speed, room fan level, stove state, phase timer, active alarm, display text;
- controls: on/off, power (P1–P4), room setpoint (7–30 °C);
- all 6 chrono programs (enable, start, stop, temperature, power, weekdays);
- energy saving, natural (night) mode, external thermostat settings;
- counters (total hours, hours per power, ignitions), last 5 alarms, stove clock with sync
  from Home Assistant, read-only factory parameters.

> **Status:** reading is verified on a real stove. Writes are queued, range-checked and read
> back. **On/off is experimental** until tested on the stove (see [On/off](#onoff)).

> **Disclaimer:** this is an unofficial project, not affiliated with Piazzetta or MicroNova.
> You are connecting to the electronics of a combustion appliance: work with the stove
> unplugged, keep the isolation described below, and use it at your own risk. Modifying the
> appliance may void its warranty.

## Contents

| Path | What it is |
|---|---|
| `pellet-stove.yaml` | Main ESPHome configuration (generated) |
| `secrets.yaml.example` | Template for the secrets the configuration needs |
| `tools/generate_config.py` | Generator of `pellet-stove.yaml` |
| `tools/register-scanner.yaml` | Read-only firmware that dumps all registers (for other boards) |
| `docs/register-map.md` | Verified register map of the L023 board |
| `hardware/micronova-interface.kicad_sch` | KiCad 8 schematic of the interface |
| `docs/images/interface-schematic.png` | Interface schematic (image) |

## Compatibility

Tested on a Piazzetta P158 T (P80 type, 8.6 kW), board **L023_7**, firmware **FWAD00**. Other
MicroNova stoves use the same bus but often a **different register map**: check yours with the
register scanner before using the main firmware (see [Other stoves](#other-stoves-register-scanner)).

## Hardware

### Parts

| Qty | Part | Notes |
|---|---|---|
| 1 | ESP32 board | Tested with a "MINI D1 ESP32" (D1 mini form factor); any ESP32 works |
| 3 | PC817 optocoupler | C rank (CTR 200–400 %) recommended |
| 3 | 510 Ω resistor | LED series resistors |
| 1 | 4-pin 2.54 mm housing (Molex KK 254 / KF2510) with crimp contacts, or a male DB9 | Connection to the stove |
| 1 | USB power supply for the ESP32 | Keeps the ESP32 isolated from the stove (alternative: [power from the stove](#powering-the-esp32-from-the-stove-optional)) |

### The stove serial port (CN13)

On the L023 board the serial port is the 4-pin connector **CN13 "SERIALE"** (2.54 mm pitch). It
goes to a female **DB9** on the back of the stove. Measured on a P158 T, relative to pin 1:

| CN13 pin | Signal | DB9 pin (back of the stove) | Measured |
|---|---|---|---|
| 1 | GND (stove) | 7 | 0 V |
| 2 | +20 V | 8 | +20.2 V (not used) |
| 3 | DATA (single wire) | 3 | +4.5 V when idle |
| 4 | +5 V | not wired | +4.7 V |

The interface needs **+5 V from pin 4**, which is not wired to the DB9. Either connect directly
to CN13, or add a crimp contact in the empty position 4 of the original CN13 plug and route it
to a free DB9 pin (for example pin 9).

### Interface circuit

Three PC817 keep the ESP32 and the stove **galvanically isolated**. The single DATA wire is
split into transmit and receive, and receiving is disabled while the ESP32 transmits, so the
ESP does not hear its own echo.

![Interface schematic](docs/images/interface-schematic.png)

PC817 pinout: **1** anode, **2** cathode, **3** emitter, **4** collector (pin 1 is marked by a dot
on the package).

- **U1 (RX enable):** LED anode to 3V3_ESP, cathode through 510 Ω to EN_RX. Collector to
  5V_STOVE, emitter to the U2 LED anode. EN_RX LOW lights the LED, so 5 V reaches U2 and
  receiving is enabled. EN_RX HIGH (while transmitting) disables it.
- **U2 (receive):** LED cathode through 510 Ω to DATA. When the stove pulls DATA low, the LED
  lights and the transistor pulls RX low. Collector to RX, emitter to GND_ESP. No external
  pull-up is needed: the firmware enables the ESP32 internal pull-up on the RX pin
  (`pullup: true`). An external 10 kΩ to 3V3_ESP can be added for long wires.
- **U3 (transmit):** LED anode to 3V3_ESP, cathode through 510 Ω to TX. When TX is low, the
  transistor pulls DATA to GND_STOVE. Collector to DATA, emitter to GND_STOVE.

**Never connect GND_ESP to GND_STOVE.** The ESP32 is powered by its own USB supply and the
optocouplers are the only link between the two sides. This is also what makes it safe to plug a
computer into the ESP32 USB port while the interface is connected to the stove.

The KiCad 8 schematic is in `hardware/micronova-interface.kicad_sch`.

### Powering the ESP32 from the stove (optional)

Instead of a USB supply, the ESP32 can take its power from the **+20 V on CN13 pin 2** (DB9 pin 8)
through a small step-down (buck) converter. This removes the external power supply, but it has a
cost: the ESP32 ground must be joined to the stove ground, so **the galvanic isolation is lost**.
The optocouplers keep working as level shifters.

What you need:

| Part | Notes |
|---|---|
| Buck converter module, e.g. MP1584EN (or a small LM2596) | Input 20 V, output **set to 5.0 V** |
| PTC resettable fuse, 150–200 mA | In series with the +20 V input |
| Electrolytic capacitor, 100 µF / 16 V | On the 5 V output, close to the ESP32 |
| 2 jumpers or a 2-pole switch (recommended) | To choose between USB and stove power |

How to wire it:

1. **Adjust the converter first**, powered from a bench supply or from the stove, with nothing
   connected to its output: turn the trimmer until the output reads 5.0 V.
2. CN13 pin 2 (+20 V) → PTC fuse → converter IN+; CN13 pin 1 (GND) → converter IN−.
3. Converter OUT+ → ESP32 **5V / VIN** pin (on the MINI D1 ESP32: VCC), **never the 3V3 pin**.
   Converter OUT− → ESP32 GND. Add the 100 µF capacitor between 5V and GND.
4. Now GND_ESP and GND_STOVE are the same net. Put one jumper in the converter output (5 V) and
   one in the ground link, so the board can go back to USB power by opening them.

Rules once the ESP32 is powered by the stove:

- **Never plug USB into the ESP32** while the jumpers are closed: the computer ground would be
  tied to the stove electronics, and two 5 V sources would fight. Open both jumpers first, or
  update over the air only.
- The ESP32 draws about 80–250 mA at 5 V (Wi-Fi peaks), which is roughly 30–80 mA from the 20 V
  line. The capacity of that line is not documented: keep the fuse, and do not power anything
  else from it.
- Recheck the 5 V output after a few days: cheap converter trimmers can drift.

### Wiring to the ESP32

| Function | ESP32 GPIO | MINI D1 ESP32 / D1 mini label | Interface net |
|---|---|---|---|
| RX (from stove) | **GPIO23** | D7 | U2 collector (internal pull-up) |
| TX (to stove) | **GPIO19** | D6 | U3 LED cathode via 510 Ω |
| EN_RX | **GPIO18** | D5 | U1 LED cathode via 510 Ω |
| 3.3 V | 3V3 | 3V3 | U1, U3 LED anodes |
| GND | GND | GND | U2 emitter |

On a "MINI D1 ESP32" the inner pin rows match the D1 mini layout, so the same interface also
fits an ESP8266 D1 mini (ESP8266 GPIO13/12/14). If you use other pins, change `rx_pin`, `tx_pin`
and `en_rx_pin` in the `substitutions:` of the YAML.

### Bench test before connecting the stove

1. Power the ESP32 from USB. Temporarily feed 5V_STOVE from a 5 V source, link GND_STOVE to that
   source's ground, and put a 4.7 kΩ pull-up between DATA and 5V_STOVE (it simulates the stove).
2. Flash a test firmware that sends `0x55 0xAA` every 2 s with `uart.debug` enabled and EN_RX
   held LOW. Bridged like this, the TX optocoupler drives DATA and the RX optocoupler reads it
   back: the log must show `>>> 55:AA` and `<<< 55:AA`.
3. Remove **all** bench links, check there is no continuity between GND_ESP and GND_STOVE, and
   only then connect to CN13: pin 1 GND_STOVE, pin 3 DATA, pin 4 5V_STOVE (pin 2 not connected).

## Software

### Requirements

- ESPHome **2026.4 or newer** (the Home Assistant ESPHome add-on or the ESPHome CLI);
- Home Assistant with the ESPHome integration.

### Create the project

1. Copy `pellet-stove.yaml` into your ESPHome configuration folder (for the Home Assistant
   add-on: `/config/esphome/`; with the CLI: any folder).
2. Create `secrets.yaml` in the same folder from `secrets.yaml.example`:

   ```yaml
   wifi_ssid: "your-ssid"
   wifi_password: "your-wifi-password"
   api_encryption_key: "base64 key of 32 bytes"
   fallback_ap_password: "at least 8 characters"
   ```

   Generate the API key with `openssl rand -base64 32`, or let the ESPHome dashboard create
   a new device and copy the key it shows. The key is exactly 44 characters, ending with `=`.
   Keep `secrets.yaml` out of git (it is in `.gitignore`).
3. Optional: change `name`, `friendly_name` or the pins in `substitutions:`. If you keep this
   file unchanged and want your own name, use a small wrapper instead:

   ```yaml
   # my-stove.yaml
   packages:
     stove: !include pellet-stove.yaml
   substitutions:
     name: my-stove
     friendly_name: My stove
   ```

### Flash the ESP32

- **First time, over USB:** in the ESPHome dashboard choose *Install → Plug into this computer*
  (or *Manual download → Factory format* and flash it with [web.esphome.io](https://web.esphome.io)).
  With the CLI: `esphome run pellet-stove.yaml` and pick the serial port.
- **Afterwards, over the air:** *Install → Wirelessly*, or `esphome run pellet-stove.yaml`.
- The ESP32 shows up in Home Assistant as a new ESPHome device. Accept it and enter the API
  key from `secrets.yaml`.
- If Wi-Fi fails, the ESP32 opens the access point "Pellet stove Fallback" (password
  `fallback_ap_password`) to configure it.

The stove must be **powered** (it does not need to be burning): the interface takes its 5 V
from the stove. If every request times out, check that first.

## Entities

### Main

| Entity | Type | Notes |
|---|---|---|
| Stove | switch | On/off, experimental. State follows the stove state |
| Power | number 1–4 | Power setting |
| Setpoint | number 7–30 °C | Room temperature setpoint |
| State | text | Off, Check, Ignition phase I, Ignition phase II, Running, Cleaning, Shutdown… |
| Room temperature, Fumes temperature | sensor °C | |
| Actual power | sensor | Power the stove is running at |
| Auger on time | sensor s | Auger load time per cycle |
| Fumes extractor speed | sensor rpm | Measured (target as a diagnostic entity) |
| Room fan level | sensor | Hot-air fan, modulated by the stove (not settable) |
| Phase timer | sensor min | Countdown of the ignition and shutdown phases |
| Running, Alarm, Setpoint reached | binary sensors | |
| Alarm text | text | e.g. "E9 ignition failed" |
| Display text | text | Scrolling line of the stove display, raw |
| Working hours total, Ignitions | sensors | |

### Settings (configuration entities)

| Entity | Notes |
|---|---|
| Chrono 1–6: enabled, start, stop, temperature, power, Mon…Sun | Times in 10-minute steps or OFF |
| Energy saving stop / start | OFF, +1…+3 / OFF, −1…−3 °C |
| Natural mode, natural mode manual on, natural mode start / stop | MAN / AUTO, times |
| External thermostat mode / contact | MODULATE / STOP, N-O / N-C |
| On/off method | See [On/off](#onoff) |
| Clock auto sync | Corrects the stove clock if it drifts by more than 2 min (default off) |
| Sync stove clock | Button: writes the Home Assistant time to the stove |

### Diagnostics

Stove clock, last command, N.PEL contact (read only), board code, alarm memory 1–5, working
hours P1–P4, state and alarm codes, factory parameters (auger, extractor and room-fan settings
per power, fumes thresholds, cleaning timing; read only), link status and errors, a
"Refresh settings" button, and a register reader (disabled by default) to read any RAM or EEPROM
address.

## Safety and behaviour

- Every write is queued, range-checked, sent only after the register has been read at least
  once, and **read back** immediately, so Home Assistant always shows what the stove holds.
- **Turn on** is accepted only when the stove is Off and no alarm is active. **Turn off** is
  accepted only while the stove is on. There is no alarm reset: alarms are acknowledged on the
  stove, as the manual describes.
- Energy saving, external thermostat STOP and natural mode exclude each other, as in the stove
  menu; conflicting writes are refused and reported in "Last command".
- N.PEL and all factory parameters are read only. The IR-remote register (RAM 0x58) is never
  written.
- After a reboot of the ESP32 no command is sent: switches do not restore a state.
- The display language is kept by the control panel and is not reachable from the bus.

### On/off

Two methods can be selected with **On/off method**:

| Method | Turn on | Turn off | Notes |
|---|---|---|---|
| E8 command register (default) | RAM 0xE8 = 0x55 | RAM 0xE8 = 0xAA | What the official MicroNova Wi-Fi module does |
| 21 state register | RAM 0x21 = 0x01 | RAM 0x21 = 0x06 | Community method; reported to misbehave on some stoves in alarm |

Neither method has been tested on a P158 T yet. Test with someone in front of the stove and watch
"State" and "Last command": a command that has no effect within 120 s is reported as
"no response from stove".

## Protocol

- Single-wire bus, **1200 baud, 8 data bits, no parity, 2 stop bits**, idle high (≈4.5 V on
  the stove side). The interface is not inverting: TX low pulls DATA low, DATA low pulls RX low.
- Read: `[code, address]` → reply `[checksum, value]`, code `0x00` RAM, `0x20` EEPROM.
- Write: `[code | 0x80, address, value, checksum]` → reply of 2 bytes.
- Checksum: `(code + address + value) & 0xFF`.
- The board ignores a request that follows its reply too closely: the firmware waits 30 ms
  between frames and retries a frame up to twice.

The verified addresses are in [`docs/register-map.md`](docs/register-map.md).

## Other stoves: register scanner

`tools/register-scanner.yaml` is a read-only firmware that reads RAM and EEPROM (2 × 256
addresses) about every 30 s and publishes them to Home Assistant as hex text sensors. The
"Scan EEPROM only" switch makes a pass take about 18 s, for menu tests.

To map a register: change one setting on the stove display, wait for a pass, see which byte
changed, put the setting back. Compare with the factory parameter list from the technical menu
and with the stove's "STATO STUFA" values.

## Regenerating the configuration

`pellet-stove.yaml` is generated, because the chrono entities are repetitive. Edit
`tools/generate_config.py` and run:

```sh
python3 tools/generate_config.py
```

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Every request: `Timeout ... available: 0` | Stove not powered, 5V_STOVE (CN13 pin 4) not connected, missing 3V3_ESP to the optocouplers, or DATA on the wrong pin |
| Every second address times out | Requests too close together: keep the 30 ms frame gap |
| Extractor shows 250 rpm when stopped | Old formula: raw 0 must read as 0 rpm |
| Entities missing in Home Assistant after enabling encryption | Re-enter the 44-character API key in the integration |
| Stove does not start after changing installer settings | N.PEL or external thermostat contact set to N-C with open terminals (or the opposite): restore the original N-O / N-C |

## References

- [ESPHome MicroNova component](https://esphome.io/components/micronova/)
- [philibertc/micronova_controller](https://github.com/philibertc/micronova_controller): optocoupler interface this circuit is based on
- [ridiculouslab: MicroNova protocol](https://www.ridiculouslab.com/arguments/iot/stufa/micronova_en.php)
- [Isno: MicroNova registers (Extraflame)](https://www.isno.fr/it/progetti/protocole-micronova-registres-extraflame) and the [OpenXtraflame](https://github.com/Isno-Open/OpenXtraflame) register tables
- Piazzetta / Superior "Istruzioni sul funzionamento, firmware FWAD00" (menus, messages, E codes)
