# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Home Assistant integration for devices managed by the **Wonderfree / Quectel EU IoT** platform (Oukitel power stations and others). Entities are created dynamically from the device's TSL schema, so any Quectel-platform device is supported without code changes. See `PROTOCOL.md` for the full reverse-engineered API and WebSocket specification.

## Running the Test Client

```bash
pip install pycryptodome requests
python3 quectel_api.py <email> <password>
```

Logs in, lists devices, fetches the TSL schema, and prints the latest device data.

## Repo Structure

```
custom_components/wonderfree/ — HA integration (source of truth)
deploy.sh                     — rsync to local HA instance
hacs.json                     — HACS metadata
README.md                     — User-facing docs
PROTOCOL.md                   — Full reverse-engineered API/WebSocket spec
quectel_api.py                — Standalone test client
```

Deploy to local HA: `./deploy.sh` then restart HA. Reloading the integration does not load changed code.

Tests: `tests/run.sh [Home Assistant image]`, against a stand-in for the cloud. They do not cover the real cloud.

## Integration Layout

```
__init__.py      — Setup: login → TSL fetch → initial HTTP poll → start WebSocket
api.py           — HTTP client (login, get_tsl, get_current_values, set_property, token refresh)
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

## Authentication Flow

1. Encrypt password with AES-128-CBC (key/IV derived from MD5 of a random string; see `quectel_api.py`)
2. Sign login request with SHA-256 over `email + enc_pwd + random + app_secret`
3. POST to `/v2/enduser/enduserapi/emailPwdLogin` — response has `accessToken` (2 h) and `refreshToken` (30 d)
4. All subsequent requests carry `Authorization: Bearer <token>`

Region-specific credentials (API base, WebSocket URL, user domain, app secret) are in `const.py` `REGIONS` dict.

## WebSocket Real-Time Protocol

1. Connect to the region's `ws_url` (e.g. `wss://iot-ws.quecteleu.com/ws/v1`)
2. Send `{"cmd":"login","data":{"token":"Bearer eyJ..."}}`
3. Await `{"cmd":"login_resp","data":{"code":1}}` — code 1 = success; 4008 = retry; 4010 = token expired
4. Send subscribe:
   ```json
   {"cmd":"subscribe","data":[{"deviceKey":"...","productKey":"...","messageType":["ONLINE","STATUS","MATTR-REPORT","MEVENT-INFO","MEVENT-WARN","MEVENT-ERROR","RAW-UPLINK","LOCATION-INFO-KV","MSERV-OUTPUT","MATTR-READRESP"]}]}
   ```
5. Receive real-time property updates in **kv format**:
   ```json
   {"cmd":"message","data":{"type":"MATTR","deviceKey":"...","productKey":"...","data":{"kv":{"battery_percentage":"96"},"packetId":123}}}
   ```
   Struct properties are inline dicts: `{"kv":{"ac_data":{"ac1_output":"320"}}}`

Server sends `{"data":"pong"}` keepalives — ignore. Reconnect with exponential backoff (3 s base, 60 s cap).

## Device Data Model

Properties are fetched at runtime from the TSL schema endpoint (`GET /v2/binding/enduserapi/productTSL?pk=<pk>`). Control commands go to `POST /v2/binding/enduserapi/batchControlDevice`.

Setting `high_frequency_reporting = 2` (WiFi mode) makes the device push updates frequently. The integration does NOT force this on startup — a silence watchdog in `coordinator.py` only sets it when no WebSocket data has been received for 60 s, and escalates to a forced WS reconnect if nudging doesn't restore data flow. Active devices are left in their natural reporting mode.
