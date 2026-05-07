# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Reverse-engineered integration library for the **Oukitel P2001 Plus portable power station** (2200 Wh, 2400 W). Provides a Python API client and comprehensive documentation for controlling the device via the Quectel EU IoT cloud platform. See README.md for the full API specification.

## Running the Test Client

```bash
pip install pycryptodome requests
python3 quectel_api.py <email> <password>
```

The script logs in, lists devices, fetches the TSL schema, and prints the latest device data.

## Platform Credentials (Extracted from Decompiled APK)

All credentials are embedded in `quectel_api.py` and sourced from `wonderfree_decoded/sources/com/quectel/...wf0.java`:

- **API Base:** `https://iot-api.quecteleu.com`
- **WebSocket:** `wss://iot-ws.quecteleu.com/ws/v1`
- **User Domain:** `E.SP.4294967410`
- **App Secret:** `3aRNUwWahjyANa7WfBK2wCCkxCexB6nXxKJwXxfePvzf`
- **Product Key:** `p11wN7`

## Authentication Flow

1. Encrypt password with AES-128-CBC (key/IV derived from MD5 of a random string; see `quectel_api.py`)
2. Sign login request with SHA-256 over `email + enc_pwd + random + DOMAIN_SECRET`
3. POST to `/v2/enduser/enduserapi/emailPwdLogin` — response has `accessToken` (2 h) and `refreshToken` (30 d)
4. All subsequent requests carry `Authorization: Bearer <token>`

## Repo Structure

```
custom_components/wonderfree/ — HA integration (source of truth)
deploy.sh                     — rsync to local HA instance
hacs.json                     — HACS metadata
README.md                     — User-facing docs
PROTOCOL.md                   — Full reverse-engineered API/WebSocket spec
quectel_api.py                — Standalone test client
wonderfree.apk                — Original APK (gitignored)
wonderfree_decoded/           — Decompiled APK (gitignored, 164 MB)
```

Deploy to local HA: `./deploy.sh` then restart HA (or reload the integration).

The deployed copy lives at `/data/homeassistant/homeassistant/custom_components/wonderfree/`.

### Integration layout

```
__init__.py      — Setup: login → TSL fetch → initial HTTP poll → start WebSocket
api.py           — HTTP client (login, get_tsl, get_property, set_property, token refresh)
coordinator.py   — DataUpdateCoordinator; WebSocket push primary, 60s HTTP poll fallback
ws_client.py     — WebSocket client: connect, login, subscribe, kv-format MATTR parsing, reconnect
tsl.py           — TSL parser: turns productTSL API response into TslProperty dataclasses
sensor.py        — Hardcoded P2001 sensors + dynamic sensors from TSL
switch.py        — Hardcoded P2001 switches + dynamic BOOL+rw from TSL
select.py        — Hardcoded P2001 selects + dynamic ENUM+rw from TSL
number.py        — Hardcoded P2001 numbers + dynamic INT+rw+range from TSL
binary_sensor.py — External power + dynamic BOOL+r from TSL
config_flow.py   — 2-step: credentials → device selection (step 2 if multiple devices)
const.py         — REGIONS dict (EU/US/CN with all credentials), DOMAIN, scan interval
```

## WebSocket Real-Time Protocol

Reversed from `yv6.java` in the decompiled APK. Uses the same `Bearer` JWT token as the HTTP API (not the `authKey` from `deviceInfo`).

1. Connect to `wss://iot-ws.quecteleu.com/ws/v1`
2. Send `{"cmd":"login","data":{"token":"Bearer eyJ..."}}`
3. Await `{"cmd":"login_resp","data":{"code":1}}` — code 1 = success; 4008 = retry; 4010 = token expired
4. Send subscribe:
   ```json
   {"cmd":"subscribe","data":[{"deviceKey":"...","productKey":"...","messageType":["ONLINE","STATUS","MATTR-REPORT","MEVENT-INFO","MEVENT-WARN","MEVENT-ERROR","RAW-UPLINK","LOCATION-INFO-KV","MSERV-OUTPUT","MATTR-READRESP"]}]}
   ```
5. Receive real-time property updates:
   ```json
   {"cmd":"message","data":{"type":"MATTR","deviceKey":"...","productKey":"...","data":{"dps":[{"code":"battery_percentage","dataType":"int","id":1,"value":85}]}}}
   ```

Server sends `{"data":"pong"}` keepalives — ignore. Reconnect with linear backoff (3 s base, 60 s cap). Connection timeout 5 s.

## Device Data Model

The device exposes ~43 scalar properties (battery %, temperatures, power levels, switch states) plus 4 struct properties (`ac_data`, `dc_data`, `typec_data`, `usb_data`). Property definitions are retrieved at runtime from the TSL schema endpoint:

```
GET /v2/binding/enduserapi/productTSL?pk=p11wN7
```

Control commands are sent as JSON payloads to:
```
POST /v2/binding/enduserapi/batchControlDevice
```

Property code `high_frequency_reporting = 2` (WiFi mode) makes the device push updates frequently.

## Decompiled Sources

When searching the APK sources for cryptographic constants, API URLs, or protocol details, grep within `wonderfree_decoded/sources/com/quectel/` — this is the main app namespace. Key files:

- `wf0.java` — URL constants and app credentials
- `yv6.java` — WebSocket handler (all message types, reconnect logic)
- `tv0.java` — HTTP endpoint paths
- `com/quectel/app/websocket/websocket/cmd/` — WS command/response models
- `com/quectel/sdk/iot/channel/kit/model/` — data point models

The wider `wonderfree_decoded/sources/` tree contains AndroidX, OkHttp3, React Native, and Matter/CHIP libraries — not app logic.
