# Wonderfree — Home Assistant Integration

Home Assistant integration for devices managed by the **Wonderfree / Quectel EU IoT** platform (used by Oukitel power stations and other devices on the same cloud).

Updates are pushed by the device over a WebSocket. See [How It Works](#how-it-works) for how current they are.

---

## Supported Devices

Any device bound to a Wonderfree account. Entities are created automatically from the device's TSL (Thing Specification Language) schema fetched from the cloud, so any Quectel-platform device should work without code changes.

Tested on: **Oukitel P2001 Plus** (2200 Wh / 2400 W portable power station).

---

## Installation

### HACS (recommended)

1. In HACS, go to **Integrations → Custom repositories**
2. Add this repository URL, category **Integration**
3. Install **Wonderfree**
4. Restart Home Assistant

### Manual

Copy `custom_components/wonderfree/` into your HA `config/custom_components/` directory and restart.

---

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Wonderfree**
3. Select your region (EU / US / CN), enter your Wonderfree app email and password
4. If your account has multiple devices, select which one to add

Repeat step 1–4 to add additional devices.

---

## Entities

Entities are generated automatically from the device's TSL. For the Oukitel P2001 Plus:

### Sensors
| Entity | Unit | Notes |
|---|---|---|
| Battery | % | |
| Total Input Power | W | |
| AC Charging Power | W | 0 when not charging from AC |
| DC Charging Power | W | 0 when not charging from solar/DC |
| Total Output Power | W | |
| AC Output Power | W | AC socket |
| DC Output Power | W | 12 V car socket |
| USB-C 1–4 Power | W | Per port |
| USB-A 1–2 Power | W | Per port |
| Remaining Discharge Time | min | |
| Remaining Charge Time | min | Unavailable when not charging |
| Temperature | °C | |
| Inverter Firmware | — | Disabled by default |
| BMS Firmware | — | Disabled by default |

### Binary Sensors
| Entity | Notes |
|---|---|
| External Power | On when any input power is detected |

### Switches
| Entity | Notes |
|---|---|
| AC Output | Toggle AC sockets |
| USB Output | Toggle USB ports |
| DC Output | Toggle 12 V car socket |

### Selects
| Entity | Options |
|---|---|
| AC Output Voltage | 100 / 110 / 120 / 220 / 230 / 240 V |
| AC Output Frequency | 50 Hz / 60 Hz |
| Fast Reporting | Off / LAN / WiFi / LAN + WiFi. The watchdog below also changes it |

### Numbers
| Entity | Range | Notes |
|---|---|---|
| AC Charging Limit | 30–100 % | Max SOC for AC charging |

---

## How It Works

The integration connects to the Quectel IoT cloud via WebSocket immediately after setup. Device property changes are pushed within 1–2 seconds of the device reporting. A P2001 Plus was seen to report for about 90 seconds after each wake-up and then go quiet until the watchdog woke it again, so values can be up to about 90 seconds old.

When nothing was pushed for 60 seconds, all current values are read over HTTP. Entities become unavailable when that fails, until the cloud can be reached again.

### Silence watchdog

The device only pushes data while it's actively reporting; when idle (battery full, no load) it can fall silent for long stretches, and the WebSocket can also enter a "dead but undetected" state where the TCP connection stays alive but no application data flows. A watchdog inside the coordinator handles both cases:

1. After 60 seconds of WebSocket silence, the integration sets `high_frequency_reporting = 3` (LAN + WiFi) on the device to wake it back into actively pushing updates. The previous value is remembered first.
2. If silence persists through a second nudge, the integration forces a WebSocket reconnect.
3. As soon as MATTR data resumes and stays stable for 2 minutes, the integration restores `high_frequency_reporting` to whatever value you (or the device) had configured before the nudge.

This means the integration self-heals without user intervention even after cloud-side or device-side glitches.

See [PROTOCOL.md](PROTOCOL.md) for full reverse-engineering documentation of the Quectel EU IoT API and WebSocket protocol.

---

## Known Issues

- **`ac_input = 0` while plugged in**: When `battery_percentage >= AC Charging Limit`, the device stops charging and reports `ac_input = 0`. Set the AC Charging Limit to 100% to allow charging to full.
