# Wonderfree — Home Assistant Integration

Home Assistant integration for devices managed by the **Wonderfree / Quectel EU IoT** platform (used by Oukitel power stations and other devices on the same cloud).

> Unofficial, and depends on the Wonderfree cloud: it can stop working if the maker changes its service.

Updates are pushed by the device over a WebSocket. See [How It Works](#how-it-works) for how current they are.

---

## Supported Devices

Any device bound to a Wonderfree account. Entities are created automatically from the device's TSL (Thing Specification Language) schema fetched from the cloud, so other devices on the platform may work too, but they have not been tried.

Tested on: **Oukitel P2001 Plus** (2200 Wh / 2400 W portable power station).

---

## Installation

Needs Home Assistant 2026.3 or newer.

### Marketplace (HACS before Home Assistant 2026.11)

1. Go to **Settings → Marketplace**, open the menu and choose **Custom repositories**
2. Add `https://github.com/errrrata/hacs-wonderfree`, type **Integration**
3. Install **Wonderfree**, and restart Home Assistant if it asks for it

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
| Remaining Discharge Time | min | Estimated by the device. Unknown while charging, and for 30 seconds after charging starts or stops, as the device is slow to send the new time. On mains power it counts only what the battery itself loses, so it can be days |
| Remaining Charge Time | min | Unknown when not charging, and for the first 30 seconds of charging |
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
| Keep USB On | Off by default. A P2001 Plus switches unused USB off after 30 minutes. This switches it on again, after a gap of a few seconds, or up to about 90 seconds without Live Updates. The station beeps when that happens. It does nothing when the battery is below 20 %. Turning USB Output off in Home Assistant also turns this off. USB that was switched off with the button or the app is switched on again |
| Live Updates | Off by default. Keeps the device reporting every few seconds, at the cost of more cloud requests and more recorded history |

### Selects
| Entity | Options |
|---|---|
| AC Output Voltage | 100 / 110 / 120 / 220 / 230 / 240 V |
| AC Output Frequency | 50 Hz / 60 Hz |

### Numbers
| Entity | Range | Notes |
|---|---|---|
| AC Charging Power Limit | 30–100 % | Highest AC charging power. On a P2001 Plus 80 % gave 640 W and 89 % gave 712 W, so 100 % should be 800 W |

---

## How It Works

The integration connects to the Quectel IoT cloud via WebSocket immediately after setup. Device property changes are pushed within 1–2 seconds of the device reporting. A P2001 Plus was seen to report for about 90 seconds after each wake-up and then go quiet until the watchdog woke it again, so values can be up to about 90 seconds old. Turn on Live Updates to avoid that.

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

- **AC Charging Power is 0 while plugged in**: A full battery is left to drop to about 95 % before the device charges it again.

## License and trademarks

[MIT](LICENSE). This is an unofficial project, not affiliated with or endorsed by Oukitel, Wonderfree or Quectel. Product and company names belong to their owners and are used only to say what this works with. The protocol was worked out by studying how the app talks to its cloud. No code from the app is included.
