# Piazzetta P158 T – MicroNova L023_7 register map

Verified on a Piazzetta P158 T (board L023_7, firmware FWAD00) in December 2026 with the
read-only register scanner (`tools/register-scanner.yaml`), against the stove display
(STATO STUFA menu, settings menus) and the factory parameter sheet.

Bus: single wire, 1200 baud 8N2. Read `[code, addr]` → `[checksum, value]`.
Write `[code|0x80, addr, value, checksum]`. Codes: `0x00` RAM, `0x20` EEPROM bank 0
(`0x21` bank 1 is unused on this board: all `FF`). Checksum = `(code + addr + value) & 0xFF`.
The board ignores a request sent immediately after its reply: keep ≥ 25 ms between frames.

## RAM (live values)

| Addr | Meaning | Conversion | Verified |
|---|---|---|---|
| 0x01 | Room temperature | ÷ 2 °C | yes |
| 0x02 | Fumes temperature − 30 (clamped at 0) | + 30 °C | yes |
| 0x0A | Room (hot air) fan level | raw, = param 23P–26P + 3 while running, 0 when stopped | yes |
| 0x0D | Auger on time | ÷ 10 s | yes (P1 2.7, P2 3.5, P3 5.3) |
| 0x1F | bit 4 cleared while setpoint reached | flag | probable |
| 0x20 | bit 3 set while setpoint reached ("OK" on display) | flag | yes |
| 0x21 | Stove state | 0 Off, 1 Check, 2 Ignition I, 3 Ignition II, 4 Running, 6 Shutdown | yes (5 not seen) |
| 0x32 | Phase timer (countdown) | minutes | yes |
| 0x33 | Active alarm code | same coding as alarm memory | 0 only seen |
| 0x34 | Actual power level | raw 1–4 | yes |
| 0x36 | Fumes extractor target | × 10 + 250 rpm (0 = stopped) | yes |
| 0x37 | Fumes extractor measured | × 10 + 250 rpm (0 = stopped) | yes |
| 0x3E | Fumes temperature | °C | yes |
| 0x48 | Follows the extractor (125/151/170) | – | yes |
| 0xDA–0xE7 | Display text buffer (scrolling), digits stored as raw 0–9 | ASCII | yes |
| 0xE8 | Command register (official Wi-Fi module: 0x55 on, 0xAA off); idle value 0x80 here | – | write untested |

Power level is mirrored in 0x04, 0x06, 0x0E, 0x58, 0x87. 0x58 is reported as the IR
remote emulation register: never write it.

## EEPROM bank 0 (settings, counters)

| Addr | Meaning | Values | Verified |
|---|---|---|---|
| 0x00–0x47 | Factory parameters: parameter nP at address n − 1 | see below | yes |
| 0x25 | Natural mode (night mode) | 0 MAN, 1 AUTO | yes |
| 0x26 / 0x27 | Natural mode START / STOP | × 10 min, 144 = OFF | yes |
| 0x28 | Natural mode manual ON | 0/1 | yes |
| 0x43 | N.PEL contact | 0 N-O, 1 N-C | yes |
| 0x48 | External thermostat mode | 0 MODULATE, 1 STOP | yes |
| 0x49 | External thermostat contact | 0 N-O, 1 N-C | yes |
| 0x4D | Natural mode active (status) | 0/1 | yes |
| 0x50 + 8·(n−1) | Chrono program n = 1…5 | see chrono layout | yes |
| 0x96 | Chrono program 6 | see chrono layout | yes |
| 0x7D | Room setpoint | 7–30 °C | yes |
| 0x7F | Power setting | 1–4 (no P5 on this model) | yes |
| 0x90 | Energy saving STOP | 0 OFF, 1–3 = +1…+3 °C | yes |
| 0x91 | Energy saving START | 0 OFF, 1–3 = −1…−3 °C | yes |
| 0xC0–0xC3 | Board code "L023" | ASCII | yes |
| 0xD0–0xD7 | Working hours P1…P4 (LSB, MSB) | h | yes (P1 counts while running at P1) |
| 0xE0–0xE4 | Alarm memory 1–5 | 0x04 = E9, 0x08 = E7 | yes |
| 0xEA–0xEB | Working hours total (LSB, MSB); display shows last 4 digits | h | yes |
| 0xEE–0xEF | Ignitions (LSB, MSB) | count | yes |
| 0xF8–0xFD | Clock, BCD: weekday (1 = Mon), hour, minute, day, month, year | BCD | yes |

Energy saving is not available with external thermostat STOP or natural mode (and vice versa).

### Chrono program layout (8 bytes)

| Offset | Field | Coding |
|---|---|---|
| +0 | Enabled | 0/1 |
| +1 | START | × 10 min, 144 = OFF |
| +2 | STOP | × 10 min, 144 = OFF |
| +3 | Temperature | °C |
| +4 | Power | 1–4 |
| +5, +6 | unknown | do not write |
| +7 | Days | bit 0 = Mon … bit 6 = Sun |

### Factory parameters (read only, never write)

| Param | Addr | Meaning | Conversion |
|---|---|---|---|
| 1P | 0x00 | Ignition time-out | min |
| 2P | 0x01 | Start minutes | min |
| 3P | 0x02 | Cleaning interval | min |
| 4P–10P | 0x03–0x09 | Auger: ignition, start, P1–P5 | ÷ 10 s |
| 11P | 0x0A | Alarm delay | s |
| 12P | 0x0B | Cleaning duration | s |
| 13P–15P | 0x0C–0x0E | Fumes min / max / room fan threshold | + 30 °C |
| 16P–22P | 0x0F–0x15 | Extractor: ignition, start, P1–P5 | × 10 + 250 rpm |
| 23P–27P | 0x16–0x1A | Room fan P1–P5 | raw |
| 28P | 0x1B | Hot temperature threshold | + 30 °C |
| 29P | 0x1C | Auger load | × 4 s |
| 30P | 0x1D | Reserve off delay | min |
| 31P | 0x1E | Max threshold v | + 30 °C |
| 32P / 33P | 0x1F / 0x20 | Preload / auger pause | s |
| 34P | 0x21 | Extractor preload | × 10 + 250 rpm |
| 35P | 0x22 | Fumes check wait | min |
| 58P / 59P | 0x39 / 0x3A | Extractor final / cleaning | × 10 + 250 rpm |
| 66P | 0x41 | Preheat | s |

## Not on the board

The display language is kept by the control panel: changing it changes nothing in RAM or
EEPROM. Display mode and display eco were not tested (probably the same). This model has no
buzzer menu. Partial hours: address unknown until the next service reset.

---

Register names and the initial layout come from the MicroNova work of
[Isno-Open/OpenXtraflame](https://github.com/Isno-Open/OpenXtraflame) (MIT) and
[ridiculouslab](https://www.ridiculouslab.com/arguments/iot/stufa/micronova_en.php); the
"Verified" columns say what was checked on the stove.
