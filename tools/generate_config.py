#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate pellet-stove.yaml (ESPHome) for the Piazzetta P158 T / MicroNova L023 board.

pellet-stove.yaml contains about 100 near-identical entities (6 chrono programs with
start, stop, temperature, power, enable and 7 weekday switches, plus selects and
switches with the same write logic). They are written here once, in loops, and this
script writes the complete YAML.

You only need it to change the configuration (entities, registers, behaviour): edit
this file, then run it. It overwrites pellet-stove.yaml in the repository root.
Running it without changes rewrites the same file.

    python3 tools/generate_config.py
"""

import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pellet-stove.yaml")

TIME_OPTIONS = ["OFF"] + [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 10)]
DAYS = [("mon", "Mon"), ("tue", "Tue"), ("wed", "Wed"), ("thu", "Thu"),
        ("fri", "Fri"), ("sat", "Sat"), ("sun", "Sun")]
CRONO_BASES = [0x50, 0x58, 0x60, 0x68, 0x70, 0x96]
TIME_OPTS_FLOW = "[" + ", ".join(f'"{o}"' for o in TIME_OPTIONS) + "]"

L = []


def a(s=""):
    L.append(s)


def block(text, indent=0):
    pad = " " * indent
    for line in text.strip("\n").split("\n"):
        L.append((pad + line) if line.strip() else "")


# ---------------------------------------------------------------- header
block(r'''
# ESPHome Piazzetta P158 MicroNova
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Piazzetta P158 T pellet stove (MicroNova board L023_7, firmware FWAD00) on an ESP32
# with the 3x PC817 optocoupler interface on the stove serial port (CN13).
#
# GENERATED FILE - edit tools/generate_config.py and run it again.
#
# Serial: single-wire MicroNova bus, 1200 baud 8N2.
#   Read  : [code, addr]             -> reply [checksum, value]
#   Write : [code|0x80, addr, value, checksum] -> reply [checksum, value]
#   code 0x00 = RAM, 0x20 = EEPROM; checksum = (code + addr + value) & 0xFF
#
# Register map verified on a Piazzetta P158 T in December 2026 (see docs/register-map.md).
# All writes go through a queue, are range-checked and are read back right after.
# On/off is EXPERIMENTAL until tested with someone in front of the stove.

substitutions:
  name: pellet-stove
  friendly_name: Pellet stove
  # ESP32 pins (see README: wiring)
  rx_pin: GPIO23
  tx_pin: GPIO19
  en_rx_pin: GPIO18
  # Milliseconds between two polls of the live RAM values
  fast_period_ms: "5000"
  # Milliseconds of pause between two full EEPROM sweeps (settings, counters, chrono)
  sweep_pause_ms: "30000"

esphome:
  name: ${name}
  friendly_name: ${friendly_name}
  min_version: 2026.4.0
  name_add_mac_suffix: false

esp32:
  variant: esp32
  framework:
    type: esp-idf

logger:
  level: INFO

api:
  encryption:
    key: !secret api_encryption_key

ota:
  - platform: esphome

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  ap:
    ssid: "${friendly_name} Fallback"
    password: !secret fallback_ap_password

captive_portal:

time:
  - platform: homeassistant
    id: ha_time

# EN_RX is HIGH while transmitting (disables the receive optocoupler: no echo)
uart:
  id: stove_uart
  tx_pin: ${tx_pin}
  rx_pin:
    number: ${rx_pin}
    mode:
      input: true
      pullup: true
  baud_rate: 1200
  data_bits: 8
  stop_bits: 2
  parity: NONE

output:
  - platform: gpio
    id: en_rx
    pin: ${en_rx_pin}

globals:
  # Register caches (value + valid flag)
  - id: ram
    type: std::vector<uint8_t>
    initial_value: 'std::vector<uint8_t>(256, 0)'
  - id: ram_ok
    type: std::vector<uint8_t>
    initial_value: 'std::vector<uint8_t>(256, 0)'
  - id: eep
    type: std::vector<uint8_t>
    initial_value: 'std::vector<uint8_t>(256, 0)'
  - id: eep_ok
    type: std::vector<uint8_t>
    initial_value: 'std::vector<uint8_t>(256, 0)'
  # Write queue: (code << 16) | (addr << 8) | value, code 0x80 = RAM, 0xA0 = EEPROM
  - id: write_queue
    type: std::vector<uint32_t>
  # Priority read queue: (code << 8) | addr
  - id: read_queue
    type: std::vector<uint16_t>
  - id: last_ok_ms
    type: uint32_t
    initial_value: '0'
  - id: link_errors
    type: uint32_t
    initial_value: '0'
  - id: force_sweep
    type: bool
    initial_value: 'false'
  # Pending on/off command: 0 = none, 1 = on, 2 = off
  - id: cmd_pending
    type: int
    initial_value: '0'
  - id: cmd_ms
    type: uint32_t
    initial_value: '0'
  - id: last_clock_sync_ms
    type: uint32_t
    initial_value: '0'
''')

# ---------------------------------------------------------------- scripts
a()
a("script:")

# --- publish RAM-derived entities
block(r'''
  # Publish everything that comes from the fast RAM poll
  - id: publish_ram
    mode: queued
    then:
      - lambda: |-
          auto &r = id(ram);
          auto &ok = id(ram_ok);
          auto val = [&](uint8_t a) -> float { return ok[a] ? (float) r[a] : NAN; };
          auto rpm = [&](uint8_t a) -> float {
            if (!ok[a]) return NAN;
            return r[a] == 0 ? 0.0f : r[a] * 10.0f + 250.0f;
          };

          id(room_temperature).publish_state(val(0x01) * 0.5f);
          id(fumes_temperature).publish_state(val(0x3E));
          id(power_actual).publish_state(val(0x34));
          id(auger_on_time).publish_state(val(0x0D) * 0.1f);
          id(extractor_speed).publish_state(rpm(0x37));
          id(extractor_target).publish_state(rpm(0x36));
          id(room_fan_level).publish_state(val(0x0A));
          id(phase_timer).publish_state(val(0x32));
          id(command_register).publish_state(val(0xE8));

          if (ok[0x21]) {
            const uint8_t s = r[0x21];
            static const char *const NAMES[] = {
              "Off", "Check", "Ignition phase I", "Ignition phase II", "Running",
              "Cleaning", "Shutdown", "Standby", "Alarm 8", "Alarm 9"};
            id(stove_state_code).publish_state(s);
            if (s < 10) {
              id(stove_state).publish_state(NAMES[s]);
            } else {
              char buf[16];
              snprintf(buf, sizeof(buf), "Unknown %u", s);
              id(stove_state).publish_state(buf);
            }
            const bool on = (s >= 1 && s <= 5) || s == 7;
            id(stove_switch).publish_state(on);
            id(stove_running).publish_state(s == 4);

            // On/off command follow-up
            if (id(cmd_pending) != 0) {
              const uint32_t age = millis() - id(cmd_ms);
              if (id(cmd_pending) == 1 && s != 0) {
                id(last_command).publish_state("Turn on: accepted");
                id(cmd_pending) = 0;
              } else if (id(cmd_pending) == 2 && (s == 6 || s == 0)) {
                id(last_command).publish_state("Turn off: accepted");
                id(cmd_pending) = 0;
              } else if (age > 120000) {
                id(last_command).publish_state(id(cmd_pending) == 1 ? "Turn on: no response from stove"
                                                                     : "Turn off: no response from stove");
                ESP_LOGW("stove", "On/off command not executed within 120 s");
                id(cmd_pending) = 0;
              }
            }
          }

          if (ok[0x33]) {
            const uint8_t al = r[0x33];
            id(alarm_code).publish_state(al);
            id(alarm_active).publish_state(al != 0);
            id(alarm_text).publish_state(id(alarm_name)(al));
          }
          if (ok[0x20]) id(setpoint_reached).publish_state((r[0x20] & 0x08) != 0);

          // Display text buffer (scrolling line), digits are stored as raw 0-9
          std::string txt;
          bool txt_ok = true;
          for (uint8_t a = 0xDA; a <= 0xE7; a++) {
            if (!ok[a]) { txt_ok = false; break; }
            const uint8_t c = r[a];
            if (c <= 9) txt += (char) ('0' + c);
            else if (c >= 0x20 && c < 0x7F) txt += (char) c;
            else txt += ' ';
          }
          if (txt_ok) {
            while (!txt.empty() && txt.back() == ' ') txt.pop_back();
            id(display_text).publish_state(txt);
          }

          // Debug register reader
          {
            const std::string bank = id(debug_bank).current_option();
            const bool is_ram = bank == "RAM";
            const uint8_t da = (uint8_t) id(debug_address).state;
            auto &dv = is_ram ? id(ram) : id(eep);
            auto &dk = is_ram ? id(ram_ok) : id(eep_ok);
            id(debug_value).publish_state(dk[da] ? (float) dv[da] : NAN);
          }
''')

# --- publish EEPROM-derived entities (generated, unrolled)
pub = []
pub.append(r'''
          auto &e = id(eep);
          auto &ok = id(eep_ok);
          auto val = [&](uint8_t a) -> float { return ok[a] ? (float) e[a] : NAN; };
          auto word = [&](uint8_t lsb) -> float {
            return (ok[lsb] && ok[lsb + 1]) ? (float) (e[lsb + 1] * 256 + e[lsb]) : NAN;
          };
          auto tstr = [&](uint8_t v) -> std::string {
            if (v >= 144) return "OFF";
            char b[6];
            snprintf(b, sizeof(b), "%02u:%02u", v / 6, (v % 6) * 10);
            return b;
          };

          // Main settings
          if (ok[0x7D]) id(setpoint).publish_state(e[0x7D]);
          if (ok[0x7F]) id(power_set).publish_state(e[0x7F]);

          // Energy saving, external thermostat, N.PEL
          static const char *const ES_STOP[] = {"OFF", "+1", "+2", "+3"};
          static const char *const ES_START[] = {"OFF", "-1", "-2", "-3"};
          if (ok[0x90] && e[0x90] <= 3) id(energy_stop).publish_state(ES_STOP[e[0x90]]);
          if (ok[0x91] && e[0x91] <= 3) id(energy_start).publish_state(ES_START[e[0x91]]);
          if (ok[0x48]) id(ext_thermostat_mode).publish_state(e[0x48] ? "STOP" : "MODULATE");
          if (ok[0x49]) id(ext_thermostat_contact).publish_state(e[0x49] ? "N-C" : "N-O");
          if (ok[0x43]) id(npel_contact).publish_state(e[0x43] ? "N-C" : "N-O");

          // Natural mode (night mode)
          if (ok[0x25]) id(natural_mode).publish_state(e[0x25] ? "AUTO" : "MAN");
          if (ok[0x28]) id(natural_manual_on).publish_state(e[0x28] != 0);
          if (ok[0x26]) id(natural_start).publish_state(tstr(e[0x26]));
          if (ok[0x27]) id(natural_stop).publish_state(tstr(e[0x27]));
          if (ok[0x4D]) id(natural_active).publish_state(e[0x4D] != 0);

          // Counters
          id(hours_total).publish_state(word(0xEA));
          id(ignitions).publish_state(word(0xEE));
          id(hours_p1).publish_state(word(0xD0));
          id(hours_p2).publish_state(word(0xD2));
          id(hours_p3).publish_state(word(0xD4));
          id(hours_p4).publish_state(word(0xD6));
          if (ok[0xE0]) id(alarm_memory_1).publish_state(id(alarm_name)(e[0xE0]));
          if (ok[0xE1]) id(alarm_memory_2).publish_state(id(alarm_name)(e[0xE1]));
          if (ok[0xE2]) id(alarm_memory_3).publish_state(id(alarm_name)(e[0xE2]));
          if (ok[0xE3]) id(alarm_memory_4).publish_state(id(alarm_name)(e[0xE3]));
          if (ok[0xE4]) id(alarm_memory_5).publish_state(id(alarm_name)(e[0xE4]));

          // Board identification (ASCII)
          if (ok[0xC0] && ok[0xC1] && ok[0xC2] && ok[0xC3]) {
            std::string b;
            for (uint8_t a = 0xC0; a <= 0xC3; a++) b += (char) e[a];
            id(board_code).publish_state(b);
          }

          // Factory parameters (read only)
          id(par_auger_ignition).publish_state(val(0x03) * 0.1f);
          id(par_auger_start).publish_state(val(0x04) * 0.1f);
          id(par_auger_p1).publish_state(val(0x05) * 0.1f);
          id(par_auger_p2).publish_state(val(0x06) * 0.1f);
          id(par_auger_p3).publish_state(val(0x07) * 0.1f);
          id(par_auger_p4).publish_state(val(0x08) * 0.1f);
          id(par_extractor_ignition).publish_state(val(0x0F) * 10.0f + 250.0f);
          id(par_extractor_start).publish_state(val(0x10) * 10.0f + 250.0f);
          id(par_extractor_p1).publish_state(val(0x11) * 10.0f + 250.0f);
          id(par_extractor_p2).publish_state(val(0x12) * 10.0f + 250.0f);
          id(par_extractor_p3).publish_state(val(0x13) * 10.0f + 250.0f);
          id(par_extractor_p4).publish_state(val(0x14) * 10.0f + 250.0f);
          id(par_extractor_final).publish_state(val(0x39) * 10.0f + 250.0f);
          id(par_extractor_cleaning).publish_state(val(0x3A) * 10.0f + 250.0f);
          id(par_air_p1).publish_state(val(0x16));
          id(par_air_p2).publish_state(val(0x17));
          id(par_air_p3).publish_state(val(0x18));
          id(par_air_p4).publish_state(val(0x19));
          id(par_fumes_min).publish_state(val(0x0C) + 30.0f);
          id(par_fumes_max).publish_state(val(0x0D) + 30.0f);
          id(par_fumes_fan).publish_state(val(0x0E) + 30.0f);
          id(par_fumes_hot).publish_state(val(0x1B) + 30.0f);
          id(par_cleaning_interval).publish_state(val(0x02));
          id(par_cleaning_duration).publish_state(val(0x0B));
          id(par_ignition_timeout).publish_state(val(0x00));

          // Stove clock (BCD: weekday 1 = Monday, hour, minute, day, month, year)
          bool clk = true;
          for (uint8_t a = 0xF8; a <= 0xFD; a++) clk &= ok[a] != 0;
          if (clk) {
            auto bcd = [&](uint8_t a) -> int { return (e[a] >> 4) * 10 + (e[a] & 0x0F); };
            static const char *const WD[] = {"?", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
            const int wd = bcd(0xF8);
            char buf[32];
            snprintf(buf, sizeof(buf), "%s %02d:%02d %02d/%02d/20%02d", (wd >= 1 && wd <= 7) ? WD[wd] : "?",
                     bcd(0xF9), bcd(0xFA), bcd(0xFB), bcd(0xFC), bcd(0xFD));
            id(stove_clock).publish_state(buf);

            // Automatic clock sync: at most once per hour, when off by more than 2 minutes
            auto now = id(ha_time).now();
            if (id(clock_auto_sync).state && now.is_valid() &&
                (id(last_clock_sync_ms) == 0 || millis() - id(last_clock_sync_ms) > 3600000)) {
              const int stove_min = bcd(0xF9) * 60 + bcd(0xFA);
              const int ha_min = now.hour * 60 + now.minute;
              const bool same_day = bcd(0xFB) == now.day_of_month && bcd(0xFC) == now.month;
              if (!same_day || abs(stove_min - ha_min) > 2) {
                ESP_LOGI("stove", "Stove clock off (%s), syncing", buf);
                id(sync_clock).execute();
              }
            }
          }
''')

for n, base in enumerate(CRONO_BASES, 1):
    pub.append(f'''
          // Chrono program {n} @ 0x{base:02X}
          if (ok[0x{base:02X}]) id(crono{n}_enable).publish_state(e[0x{base:02X}] != 0);
          if (ok[0x{base + 1:02X}]) id(crono{n}_start).publish_state(tstr(e[0x{base + 1:02X}]));
          if (ok[0x{base + 2:02X}]) id(crono{n}_stop).publish_state(tstr(e[0x{base + 2:02X}]));
          if (ok[0x{base + 3:02X}]) id(crono{n}_temperature).publish_state(e[0x{base + 3:02X}]);
          if (ok[0x{base + 4:02X}]) id(crono{n}_power).publish_state(e[0x{base + 4:02X}]);
          if (ok[0x{base + 7:02X}]) {{''')
    for i, (d, _) in enumerate(DAYS):
        pub.append(f"            id(crono{n}_{d}).publish_state((e[0x{base + 7:02X}] >> {i}) & 1);")
    pub.append("          }")

pub.append(r'''
          // Debug register reader
          {
            const std::string bank = id(debug_bank).current_option();
            const bool is_ram = bank == "RAM";
            const uint8_t da = (uint8_t) id(debug_address).state;
            auto &dv = is_ram ? id(ram) : id(eep);
            auto &dk = is_ram ? id(ram_ok) : id(eep_ok);
            id(debug_value).publish_state(dk[da] ? (float) dv[da] : NAN);
          }
''')

a("  # Publish everything that comes from the EEPROM sweep")
a("  - id: publish_eep")
a("    mode: queued")
a("    then:")
a("      - lambda: |-")
for chunk in pub:
    for line in chunk.strip("\n").split("\n"):
        L.append(line)

block(r'''
  # Write the Home Assistant time to the stove clock (EEPROM 0xF8-0xFD, BCD)
  - id: sync_clock
    then:
      - lambda: |-
          auto now = id(ha_time).now();
          if (!now.is_valid()) {
            ESP_LOGW("stove", "Clock sync skipped: Home Assistant time not available");
            return;
          }
          auto bcd = [](int v) -> uint32_t { return (uint32_t) (((v / 10) << 4) | (v % 10)); };
          const int wd = (now.day_of_week + 5) % 7 + 1;  // ESPTime 1 = Sunday -> stove 1 = Monday
          const int vals[6] = {wd, now.hour, now.minute, now.day_of_month, now.month, now.year % 100};
          for (int i = 0; i < 6; i++) {
            const uint8_t addr = 0xF8 + i;
            const uint32_t v = bcd(vals[i]);
            id(write_queue).push_back((0xA0u << 16) | ((uint32_t) addr << 8) | v);
            id(eep)[addr] = (uint8_t) v;
          }
          id(last_clock_sync_ms) = millis();
          id(last_command).publish_state("Clock sync queued");
''', 0)

# ---------------------------------------------------------------- bus engine
block(r'''
interval:
  # MicroNova bus engine: one frame at a time, non-blocking.
  # Priority: writes > read-backs > fast RAM poll (every fast_period_ms) > EEPROM sweep.
  - interval: 10ms
    then:
      - lambda: |-
          static const uint8_t FAST[] = {
            0x01, 0x0A, 0x0D, 0x20, 0x21, 0x32, 0x33, 0x34, 0x36, 0x37, 0x3E, 0xE8,
            0xDA, 0xDB, 0xDC, 0xDD, 0xDE, 0xDF, 0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7};
          static const size_t N_FAST = sizeof(FAST);
          static const uint32_t REPLY_TIMEOUT_MS = 150;
          static const uint32_t FRAME_GAP_MS = 30;
          static const uint32_t FAST_PERIOD_MS = ${fast_period_ms};
          static const uint32_t SWEEP_PAUSE_MS = ${sweep_pause_ms};

          static bool waiting = false, retry = false, is_write = false;
          static int source = 0;  // 0 = poll, 1 = read-back / priority read, 2 = write
          static uint8_t code = 0, addr = 0, value = 0, tries = 0;
          static uint32_t sent_ms = 0, next_send_ms = 0, fast_start_ms = 0, sweep_next_ms = 0;
          static size_t fast_i = N_FAST;
          static int sweep_i = 256;
          static bool fast_published = true, sweep_published = true;

          const uint32_t now = millis();

          // 1) Reply handling
          if (waiting) {
            bool done = false;
            if (id(stove_uart).available() >= 2) {
              uint8_t cks, val;
              id(stove_uart).read_byte(&cks);
              id(stove_uart).read_byte(&val);
              if (is_write) {
                done = true;
                const uint8_t rcode = code & 0x7F;  // 0x80 -> 0x00, 0xA0 -> 0x20
                id(read_queue).push_back(((uint16_t) rcode << 8) | addr);
              } else if ((uint8_t) (code + addr + val) == cks) {
                done = true;
                if (code == 0x00) { id(ram)[addr] = val; id(ram_ok)[addr] = 1; }
                else { id(eep)[addr] = val; id(eep_ok)[addr] = 1; }
                if (source == 1) {
                  if (code == 0x00) id(publish_ram).execute();
                  else id(publish_eep).execute();
                }
              } else {
                id(link_errors)++;
                ESP_LOGD("stove", "Bad checksum %02X:%02X (cks %02X val %02X)", code, addr, cks, val);
              }
              if (done) id(last_ok_ms) = now;
            } else if (now - sent_ms > REPLY_TIMEOUT_MS) {
              id(link_errors)++;
            } else {
              return;  // still waiting
            }
            waiting = false;
            next_send_ms = now + FRAME_GAP_MS;
            if (!done && tries < 2) {
              retry = true;
            } else {
              retry = false;
              if (!done && is_write) ESP_LOGW("stove", "Write %02X:%02X=%02X not acknowledged", code, addr, value);
              if (!done && is_write) id(read_queue).push_back(((uint16_t) (code & 0x7F) << 8) | addr);
            }
            return;
          }

          // 2) Publish completed cycles
          if (fast_i >= N_FAST && !fast_published) { fast_published = true; id(publish_ram).execute(); }
          if (sweep_i >= 256 && !sweep_published) {
            sweep_published = true;
            sweep_next_ms = now + SWEEP_PAUSE_MS;
            id(publish_eep).execute();
          }
          if (id(force_sweep)) { id(force_sweep) = false; sweep_next_ms = now; }

          if ((int32_t) (now - next_send_ms) < 0) return;

          // 3) Pick the next frame
          if (retry) {
            tries++;
          } else {
            tries = 0;
            if (!id(write_queue).empty()) {
              const uint32_t w = id(write_queue).front();
              id(write_queue).erase(id(write_queue).begin());
              code = (w >> 16) & 0xFF; addr = (w >> 8) & 0xFF; value = w & 0xFF;
              is_write = true; source = 2;
            } else if (!id(read_queue).empty()) {
              const uint16_t q = id(read_queue).front();
              id(read_queue).erase(id(read_queue).begin());
              code = q >> 8; addr = q & 0xFF; is_write = false; source = 1;
            } else if (fast_i < N_FAST) {
              code = 0x00; addr = FAST[fast_i++]; is_write = false; source = 0;
            } else if (now - fast_start_ms >= FAST_PERIOD_MS) {
              fast_start_ms = now; fast_i = 0; fast_published = false;
              code = 0x00; addr = FAST[fast_i++]; is_write = false; source = 0;
            } else if (sweep_i < 256) {
              code = 0x20; addr = (uint8_t) sweep_i++; is_write = false; source = 0;
            } else if ((int32_t) (now - sweep_next_ms) >= 0) {
              sweep_i = 0; sweep_published = false;
              code = 0x20; addr = (uint8_t) sweep_i++; is_write = false; source = 0;
            } else {
              return;  // idle
            }
          }
          retry = false;

          // 4) Send
          uint8_t frame[4];
          size_t len;
          if (is_write) {
            frame[0] = code; frame[1] = addr; frame[2] = value;
            frame[3] = (uint8_t) (code + addr + value);
            len = 4;
            ESP_LOGI("stove", "Write %02X:%02X = %02X", code, addr, value);
          } else {
            frame[0] = code; frame[1] = addr;
            len = 2;
          }
          uint8_t b;
          while (id(stove_uart).available()) id(stove_uart).read_byte(&b);
          id(en_rx).turn_on();
          id(stove_uart).write_array(frame, len);
          id(stove_uart).flush();
          id(en_rx).turn_off();
          sent_ms = millis();
          waiting = true;

  # Link health
  - interval: 10s
    then:
      - lambda: |-
          id(link_errors_sensor).publish_state(id(link_errors));
          id(stove_link).publish_state(id(last_ok_ms) != 0 && millis() - id(last_ok_ms) < 30000);
''')

# ---------------------------------------------------------------- helper (alarm names) as a global lambda
# Implemented as a std::function global so that both publish scripts can share it.
idx = L.index("globals:")
L.insert(idx + 1, "  # Alarm code -> text (codes seen on this stove; others shown in hex)")
L.insert(idx + 2, "  - id: alarm_name")
L.insert(idx + 3, "    type: std::function<std::string(uint8_t)>")
L.insert(idx + 4, "    initial_value: |-")
L.insert(idx + 5, "      [](uint8_t c) -> std::string {")
L.insert(idx + 6, "        if (c == 0x00) return \"None\";")
L.insert(idx + 7, "        if (c == 0x04) return \"E9 ignition failed\";")
L.insert(idx + 8, "        if (c == 0x08) return \"E7 fumes below minimum (flame out)\";")
L.insert(idx + 9, "        char b[12]; snprintf(b, sizeof(b), \"Code 0x%02X\", c); return std::string(b);")
L.insert(idx + 10, "      }")

# ---------------------------------------------------------------- write helpers
def eep_write(addr_expr, value_expr, indent=10):
    pad = " " * indent
    return (f"{pad}id(write_queue).push_back((0xA0u << 16) | ((uint32_t) ({addr_expr}) << 8) | (uint32_t) ({value_expr}));\n"
            f"{pad}id(eep)[{addr_expr}] = (uint8_t) ({value_expr});\n"
            f"{pad}id(publish_eep).execute();")


GUARD_EEP = '''          if (!id(eep_ok)[{a}]) {{ ESP_LOGW("stove", "0x{a:02X} not read yet, write refused"); id(publish_eep).execute(); return; }}'''


def guard(addr):
    return GUARD_EEP.format(a=addr)


ES_ON = "(id(eep)[0x90] != 0 || id(eep)[0x91] != 0)"
TEXT_STOP = "(id(eep)[0x48] == 1)"
NATURAL_ON = "(id(eep)[0x25] == 1 || id(eep)[0x28] == 1)"


def refuse(cond, msg):
    return (f'          if ({cond}) {{\n'
            f'            ESP_LOGW("stove", "{msg}");\n'
            f'            id(last_command).publish_state("Refused: {msg}");\n'
            f'            id(publish_eep).execute();\n'
            f'            return;\n'
            f'          }}')


# ---------------------------------------------------------------- sensors
def sensor(id_, name, unit=None, dev_class=None, state_class="measurement", acc=0, cat=None, icon=None, disabled=False):
    a("  - platform: template")
    a(f"    id: {id_}")
    a(f'    name: "{name}"')
    if unit: a(f'    unit_of_measurement: "{unit}"')
    if dev_class: a(f"    device_class: {dev_class}")
    if state_class: a(f"    state_class: {state_class}")
    a(f"    accuracy_decimals: {acc}")
    if icon: a(f'    icon: "{icon}"')
    if cat: a(f"    entity_category: {cat}")
    if disabled: a("    disabled_by_default: true")
    a("    update_interval: never")


a()
a("sensor:")
sensor("room_temperature", "Room temperature", "°C", "temperature", acc=1)
sensor("fumes_temperature", "Fumes temperature", "°C", "temperature")
sensor("power_actual", "Actual power", icon="mdi:fire")
sensor("auger_on_time", "Auger on time", "s", "duration", acc=1, icon="mdi:screw-lag")
sensor("extractor_speed", "Fumes extractor speed", "rpm", icon="mdi:fan")
sensor("extractor_target", "Fumes extractor target", "rpm", icon="mdi:fan", cat="diagnostic")
sensor("room_fan_level", "Room fan level", icon="mdi:fan")
sensor("phase_timer", "Phase timer", "min", "duration", icon="mdi:timer-sand")
sensor("stove_state_code", "State code", state_class=None, cat="diagnostic", icon="mdi:numeric")
sensor("alarm_code", "Alarm code", state_class=None, cat="diagnostic", icon="mdi:alert")
sensor("command_register", "Command register E8", state_class=None, cat="diagnostic", icon="mdi:numeric", disabled=True)
sensor("hours_total", "Working hours total", "h", "duration", "total_increasing", icon="mdi:counter")
sensor("ignitions", "Ignitions", None, None, "total_increasing", icon="mdi:counter")
for p in range(1, 5):
    sensor(f"hours_p{p}", f"Working hours P{p}", "h", "duration", "total_increasing", cat="diagnostic", icon="mdi:counter")
# Factory parameters
for pid, name, unit, acc in [
    ("par_auger_ignition", "Param auger ignition", "s", 1), ("par_auger_start", "Param auger start", "s", 1),
    ("par_auger_p1", "Param auger P1", "s", 1), ("par_auger_p2", "Param auger P2", "s", 1),
    ("par_auger_p3", "Param auger P3", "s", 1), ("par_auger_p4", "Param auger P4", "s", 1),
    ("par_extractor_ignition", "Param extractor ignition", "rpm", 0), ("par_extractor_start", "Param extractor start", "rpm", 0),
    ("par_extractor_p1", "Param extractor P1", "rpm", 0), ("par_extractor_p2", "Param extractor P2", "rpm", 0),
    ("par_extractor_p3", "Param extractor P3", "rpm", 0), ("par_extractor_p4", "Param extractor P4", "rpm", 0),
    ("par_extractor_final", "Param extractor final", "rpm", 0), ("par_extractor_cleaning", "Param extractor cleaning", "rpm", 0),
    ("par_air_p1", "Param room fan P1", None, 0), ("par_air_p2", "Param room fan P2", None, 0),
    ("par_air_p3", "Param room fan P3", None, 0), ("par_air_p4", "Param room fan P4", None, 0),
    ("par_fumes_min", "Param fumes minimum", "°C", 0), ("par_fumes_max", "Param fumes maximum", "°C", 0),
    ("par_fumes_fan", "Param fumes room fan threshold", "°C", 0), ("par_fumes_hot", "Param fumes hot threshold", "°C", 0),
    ("par_cleaning_interval", "Param cleaning interval", "min", 0), ("par_cleaning_duration", "Param cleaning duration", "s", 0),
    ("par_ignition_timeout", "Param ignition timeout", "min", 0)]:
    sensor(pid, name, unit, None, None, acc=acc, cat="diagnostic", icon="mdi:cog-outline")
sensor("link_errors_sensor", "Link errors", None, None, "total_increasing", cat="diagnostic", icon="mdi:alert-circle-outline")
sensor("debug_value", "Debug register value", state_class=None, cat="diagnostic", icon="mdi:bug", disabled=True)

# ---------------------------------------------------------------- binary sensors
a()
a("binary_sensor:")
for bid, name, dc, cat in [("stove_running", "Running", "running", None),
                           ("alarm_active", "Alarm", "problem", None),
                           ("setpoint_reached", "Setpoint reached", None, None),
                           ("natural_active", "Natural mode active", None, None),
                           ("stove_link", "Stove link", "connectivity", "diagnostic")]:
    a("  - platform: template")
    a(f"    id: {bid}")
    a(f'    name: "{name}"')
    if dc: a(f"    device_class: {dc}")
    if cat: a(f"    entity_category: {cat}")

# ---------------------------------------------------------------- text sensors
a()
a("text_sensor:")
for tid, name, cat, icon in [("stove_state", "State", None, "mdi:fireplace"),
                             ("alarm_text", "Alarm text", None, "mdi:alert"),
                             ("display_text", "Display text", None, "mdi:message-text-outline"),
                             ("stove_clock", "Stove clock", "diagnostic", "mdi:clock-outline"),
                             ("last_command", "Last command", "diagnostic", "mdi:console"),
                             ("npel_contact", "N.PEL contact", "diagnostic", "mdi:electric-switch"),
                             ("board_code", "Board code", "diagnostic", "mdi:chip"),
                             ("alarm_memory_1", "Alarm memory 1", "diagnostic", "mdi:history"),
                             ("alarm_memory_2", "Alarm memory 2", "diagnostic", "mdi:history"),
                             ("alarm_memory_3", "Alarm memory 3", "diagnostic", "mdi:history"),
                             ("alarm_memory_4", "Alarm memory 4", "diagnostic", "mdi:history"),
                             ("alarm_memory_5", "Alarm memory 5", "diagnostic", "mdi:history")]:
    a("  - platform: template")
    a(f"    id: {tid}")
    a(f'    name: "{name}"')
    a(f'    icon: "{icon}"')
    if cat: a(f"    entity_category: {cat}")
    a("    update_interval: never")

# ---------------------------------------------------------------- numbers
a()
a("number:")


def number(id_, name, mn, mx, addr, unit=None, icon=None, cat=None, extra_guard=""):
    a("  - platform: template")
    a(f"    id: {id_}")
    a(f'    name: "{name}"')
    a(f"    min_value: {mn}")
    a(f"    max_value: {mx}")
    a("    step: 1")
    a("    mode: box")
    if unit: a(f'    unit_of_measurement: "{unit}"')
    if icon: a(f'    icon: "{icon}"')
    if cat: a(f"    entity_category: {cat}")
    a("    optimistic: false")
    a("    set_action:")
    a("      - lambda: |-")
    a(guard(addr))
    if extra_guard: a(extra_guard)
    a(f"          const int v = (int) lroundf(x);")
    a(f"          if (v < {mn} || v > {mx}) return;")
    a(eep_write(f"0x{addr:02X}", "v"))


number("setpoint", "Setpoint", 7, 30, 0x7D, "°C", "mdi:thermostat")
number("power_set", "Power", 1, 4, 0x7F, None, "mdi:fire")
for n, base in enumerate(CRONO_BASES, 1):
    number(f"crono{n}_temperature", f"Chrono {n} temperature", 7, 30, base + 3, "°C", "mdi:thermostat", "config")
    number(f"crono{n}_power", f"Chrono {n} power", 1, 4, base + 4, None, "mdi:fire", "config")

# Debug reader address (no write to the stove)
block(r'''
  - platform: template
    id: debug_address
    name: "Debug register address"
    min_value: 0
    max_value: 255
    step: 1
    mode: box
    entity_category: diagnostic
    disabled_by_default: true
    optimistic: true
    restore_value: true
    initial_value: 0
    on_value:
      - lambda: |-
          const std::string bank = id(debug_bank).current_option();
          const bool is_ram = bank == "RAM";
          id(read_queue).push_back(((uint16_t) (is_ram ? 0x00 : 0x20) << 8) | (uint8_t) x);
''')

# ---------------------------------------------------------------- selects
a()
a("select:")


def select_time(id_, name, addr, icon, cat="config"):
    a("  - platform: template")
    a(f"    id: {id_}")
    a(f'    name: "{name}"')
    a(f'    icon: "{icon}"')
    a(f"    entity_category: {cat}")
    a("    optimistic: false")
    a(f"    options: {TIME_OPTS_FLOW}")
    a("    set_action:")
    a("      - lambda: |-")
    a(guard(addr))
    a("          const std::string s = x;")
    a("          int v = 144;")
    a("          if (s != \"OFF\") v = atoi(s.substr(0, 2).c_str()) * 6 + atoi(s.substr(3, 2).c_str()) / 10;")
    a("          if (v < 0 || v > 144) return;")
    a(eep_write(f"0x{addr:02X}", "v"))


def select_map(id_, name, addr, options, icon, cat="config", extra="", disabled=False):
    a("  - platform: template")
    a(f"    id: {id_}")
    a(f'    name: "{name}"')
    a(f'    icon: "{icon}"')
    a(f"    entity_category: {cat}")
    if disabled: a("    disabled_by_default: true")
    a("    optimistic: false")
    a("    options: [" + ", ".join(f'"{o}"' for o in options) + "]")
    a("    set_action:")
    a("      - lambda: |-")
    a(guard(addr))
    a("          const std::string s = x;")
    a("          int v = -1;")
    for i, o in enumerate(options):
        a(f'          if (s == "{o}") v = {i};')
    a("          if (v < 0) return;")
    if extra: a(extra)
    a(eep_write(f"0x{addr:02X}", "v"))


for n, base in enumerate(CRONO_BASES, 1):
    select_time(f"crono{n}_start", f"Chrono {n} start", base + 1, "mdi:clock-start")
    select_time(f"crono{n}_stop", f"Chrono {n} stop", base + 2, "mdi:clock-end")

select_map("energy_stop", "Energy saving stop", 0x90, ["OFF", "+1", "+2", "+3"], "mdi:leaf",
           extra=refuse(f"v != 0 && ({TEXT_STOP} || {NATURAL_ON})",
                        "energy saving not allowed with external thermostat STOP or natural mode"))
select_map("energy_start", "Energy saving start", 0x91, ["OFF", "-1", "-2", "-3"], "mdi:leaf",
           extra=refuse(f"v != 0 && ({TEXT_STOP} || {NATURAL_ON})",
                        "energy saving not allowed with external thermostat STOP or natural mode"))
select_map("ext_thermostat_mode", "External thermostat mode", 0x48, ["MODULATE", "STOP"], "mdi:thermostat-box",
           extra=refuse(f"v == 1 && {ES_ON}", "external thermostat STOP not allowed with energy saving"))
select_map("ext_thermostat_contact", "External thermostat contact", 0x49, ["N-O", "N-C"], "mdi:electric-switch")
select_map("natural_mode", "Natural mode", 0x25, ["MAN", "AUTO"], "mdi:weather-night",
           extra=refuse(f"v == 1 && {ES_ON}", "natural mode not allowed with energy saving"))
select_time("natural_start", "Natural mode start", 0x26, "mdi:clock-start")
select_time("natural_stop", "Natural mode stop", 0x27, "mdi:clock-end")

block(r'''
  # How the on/off command is sent (see notes at the top of the file)
  - platform: template
    id: onoff_method
    name: "On/off method"
    icon: "mdi:power-settings"
    entity_category: config
    optimistic: true
    restore_value: true
    options: ["E8 command register", "21 state register"]
    initial_option: "E8 command register"
  - platform: template
    id: debug_bank
    name: "Debug register bank"
    icon: "mdi:bug"
    entity_category: diagnostic
    disabled_by_default: true
    optimistic: true
    restore_value: true
    options: ["RAM", "EEPROM"]
    initial_option: "EEPROM"
''')

# ---------------------------------------------------------------- switches
a()
a("switch:")

# Main on/off
block(r'''
  # Main on/off (EXPERIMENTAL). State follows the stove state register.
  - platform: template
    id: stove_switch
    name: "Stove"
    icon: "mdi:fireplace"
    optimistic: false
    restore_mode: DISABLED
    turn_on_action:
      - lambda: |-
          if (!id(ram_ok)[0x21] || !id(ram_ok)[0x33] || !id(stove_link).state) {
            id(last_command).publish_state("Refused: stove state unknown");
            id(publish_ram).execute();
            return;
          }
          const uint8_t s = id(ram)[0x21];
          if (s != 0) {
            id(last_command).publish_state("Refused: turn on only from Off");
            id(publish_ram).execute();
            return;
          }
          if (id(ram)[0x33] != 0) {
            id(last_command).publish_state("Refused: alarm active");
            id(publish_ram).execute();
            return;
          }
          const std::string method = id(onoff_method).current_option();
          const bool use_e8 = method != "21 state register";
          const uint8_t addr = use_e8 ? 0xE8 : 0x21;
          const uint8_t val = use_e8 ? 0x55 : 0x01;
          id(write_queue).push_back((0x80u << 16) | ((uint32_t) addr << 8) | val);
          id(cmd_pending) = 1;
          id(cmd_ms) = millis();
          id(last_command).publish_state(use_e8 ? "Turn on sent (E8=55)" : "Turn on sent (21=01)");
          id(publish_ram).execute();
    turn_off_action:
      - lambda: |-
          if (!id(ram_ok)[0x21] || !id(stove_link).state) {
            id(last_command).publish_state("Refused: stove state unknown");
            id(publish_ram).execute();
            return;
          }
          const uint8_t s = id(ram)[0x21];
          if (!((s >= 1 && s <= 5) || s == 7)) {
            id(last_command).publish_state("Refused: stove is not running");
            id(publish_ram).execute();
            return;
          }
          const std::string method = id(onoff_method).current_option();
          const bool use_e8 = method != "21 state register";
          const uint8_t addr = use_e8 ? 0xE8 : 0x21;
          const uint8_t val = use_e8 ? 0xAA : 0x06;
          id(write_queue).push_back((0x80u << 16) | ((uint32_t) addr << 8) | val);
          id(cmd_pending) = 2;
          id(cmd_ms) = millis();
          id(last_command).publish_state(use_e8 ? "Turn off sent (E8=AA)" : "Turn off sent (21=06)");
          id(publish_ram).execute();
  - platform: template
    id: clock_auto_sync
    name: "Clock auto sync"
    icon: "mdi:clock-check-outline"
    entity_category: config
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
''')


def switch_eep(id_, name, addr, icon, on_expr, off_expr, cat="config", on_guard="", off_guard=""):
    a("  - platform: template")
    a(f"    id: {id_}")
    a(f'    name: "{name}"')
    a(f'    icon: "{icon}"')
    a(f"    entity_category: {cat}")
    a("    optimistic: false")
    a("    restore_mode: DISABLED")
    for action, expr, g in (("turn_on_action", on_expr, on_guard), ("turn_off_action", off_expr, off_guard)):
        a(f"    {action}:")
        a("      - lambda: |-")
        a(guard(addr))
        if g: a(g)
        a(f"          const uint8_t v = {expr};")
        a(eep_write(f"0x{addr:02X}", "v"))


switch_eep("natural_manual_on", "Natural mode manual on", 0x28, "mdi:weather-night", "1", "0",
           on_guard=refuse(ES_ON, "natural mode not allowed with energy saving"))
for n, base in enumerate(CRONO_BASES, 1):
    switch_eep(f"crono{n}_enable", f"Chrono {n} enabled", base, "mdi:calendar-clock", "1", "0")
    da = base + 7
    for i, (d, dn) in enumerate(DAYS):
        switch_eep(f"crono{n}_{d}", f"Chrono {n} {dn}", da, "mdi:calendar",
                   f"(uint8_t) (id(eep)[0x{da:02X}] | (1 << {i}))",
                   f"(uint8_t) (id(eep)[0x{da:02X}] & ~(1 << {i}))")

# ---------------------------------------------------------------- buttons
block(r'''

button:
  - platform: template
    id: sync_clock_button
    name: "Sync stove clock"
    icon: "mdi:clock-edit-outline"
    entity_category: config
    on_press:
      - script.execute: sync_clock
  - platform: template
    id: refresh_button
    name: "Refresh settings"
    icon: "mdi:refresh"
    entity_category: diagnostic
    on_press:
      - lambda: 'id(force_sweep) = true;'
''')

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(L) + "\n")
print(f"Wrote {os.path.normpath(OUT)} ({len(L)} lines)")
