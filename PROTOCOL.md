# Oukitel P2001 Plus — Home Assistant Integration

Reverse-engineered integration for the Oukitel P2001 Plus portable power station,
using the Quectel/Acceleronix EU IoT cloud platform (Wonderfree app, EU region).

---

## Contents

- [Device Info](#device-info)
- [Platform: Quectel EU IoT Cloud](#platform-quectel-eu-iot-cloud)
- [Authentication Protocol](#authentication-protocol)
- [API Endpoints](#api-endpoints)
- [Device TSL (Data Points)](#device-tsl-data-points)
- [Control API](#control-api)
- [Token Management](#token-management)
- [High-Frequency Reporting](#high-frequency-reporting)
- [Home Assistant Integration](#home-assistant-integration)
- [Known Issues & Limitations](#known-issues--limitations)
- [Test Client](#test-client)

---

## Device Info

| Field | Value |
|---|---|
| Product Name | P2001-PLUS-TT |
| Platform | Quectel/Acceleronix EU IoT |
| App | Wonderfree (EU) — `com.quectel.commonappeu` |
| APK | `wonderfree.apk` (decompiled to `wonderfree_decoded/`) |
| productKey (pk) | `p11wN7` |
| deviceKey (dk) | `a8dd9fd7306b` |
| Protocol | MQTT over Quectel cloud |
| Capacity | 2200 Wh |
| Max AC Output | 2400 W |
| Max AC Input | 1800 W |

---

## Platform: Quectel EU IoT Cloud

This device uses the **Quectel/Acceleronix** IoT platform, **not Tuya**.

| Resource | Value |
|---|---|
| API Base | `https://iot-api.quecteleu.com` |
| WebSocket | `wss://iot-ws.quecteleu.com/ws/v1` |
| WebSocket (alt) | `wss://iot-south.quecteleu.com:8443/ws/v2` |
| WebSocket (CN)  | `wss://iot-ws.quectel.com/ws/v1` |
| WebSocket (US)  | `wss://ws.quectelus.com/ws/v1` |
| App Key (userDomain) | `E.SP.4294967410` |
| App Secret | `3aRNUwWahjyANa7WfBK2wCCkxCexB6nXxKJwXxfePvzf` |

These constants were extracted from `wf0.java` in the decompiled APK.

---

## Authentication Protocol

Reverse-engineered from `b94.java`, `m42.java`, `bua0isc9Oj.java`, `iw4.java`, `cc4.java`.

### Password Encryption

The password is AES-128-CBC encrypted before transmission:

```
random     = 16-char random alphanumeric string
full_md5   = MD5(random).upper()            # 32 hex chars
aes_key    = full_md5[8:24]                 # chars 8–23 (16 bytes)
aes_iv     = full_md5[16:24] + full_md5[8:16]  # halves swapped
enc_pwd    = base64(AES_CBC_PKCS5(password, aes_key, aes_iv))
```

### Request Signature

```
signature = SHA256(email + enc_pwd + random + DOMAIN_SECRET)
```

### Login Request

```
POST https://iot-api.quecteleu.com/v2/enduser/enduserapi/emailPwdLogin
Content-Type: application/x-www-form-urlencoded

email      = <email>
pwd        = <enc_pwd>
random     = <random>
userDomain = E.SP.4294967410
signature  = <sha256_signature>
```

### Login Response

```json
{
  "code": 200,
  "data": {
    "accessToken":  { "token": "Bearer eyJ...", "expirationTime": <unix_ms> },
    "refreshToken": { "token": "Bearer eyJ...", "expirationTime": <unix_ms> }
  }
}
```

- **Access token** expires in **2 hours**
- **Refresh token** expires in **30 days**
- Re-login with original credentials is used for token renewal (simpler than the refresh flow)

### Request Headers (all authenticated calls)

Reverse-engineered from `j66.java` (OkHttp interceptor):

```
Authorization:    Bearer eyJ...
X-Q-Language:     en
quec-random-url:  <random UUID per request>
app-info:         [Pixel 6][Google][oriole][33]
```

---

## API Endpoints

All endpoints are under `https://iot-api.quecteleu.com`.

### User

| Method | Path | Description |
|---|---|---|
| POST | `/v2/enduser/enduserapi/emailPwdLogin` | Email + password login |
| GET | `/v2/enduser/enduserapi/userInfo` | Current user info |

### Device

| Method | Path | Params | Description |
|---|---|---|---|
| GET | `/v2/binding/enduserapi/userDeviceList` | `currentPage`, `pageSize` | List bound devices |
| GET | `/v2/binding/enduserapi/deviceInfo` | `pk`, `dk` | Full device info (includes `authKey`) |
| GET | `/v2/binding/enduserapi/productTSL` | `pk` | TSL schema (data point definitions) |
| POST | `/v2/binding/enduserapi/regenerateAuthKey` | `pk`, `dk` | Get fresh WebSocket auth key |
| POST | `/v2/binding/enduserapi/batchControlDevice` | JSON body | Send commands to device |

### Data Storage

| Method | Path | Params | Description |
|---|---|---|---|
| GET | `/v2/quecdatastorage/enduserapi/getPropertyDataList` | `pk`, `dk`, `attributeCode`, `startTimestamp`, `endTimestamp`, `page`, `pageSize` | Historical property values |

**Important:** Parameter names are `startTimestamp`/`endTimestamp` (milliseconds), **not** `startTime`.

---

## Device TSL (Data Points)

Fetched from `/v2/binding/enduserapi/productTSL?pk=p11wN7`.

### Scalar Properties

| id | code | type | unit | name | R/W |
|---|---|---|---|---|---|
| 1 | `battery_percentage` | INT | % | Battery Capacity | R |
| 2 | `remain_time` | INT | min | Remaining Available Time | R |
| 3 | `remain_charging_time` | INT | min | Remaining Charging Time | R |
| 4 | `total_input_power` | INT | W | Total Input Power | R |
| 5 | `total_output_power` | INT | W | Total Output Power | R |
| 11 | `ac_input` | INT | W | AC Charging Input Power | R |
| 12 | `dc_input` | INT | W | DC Charging Input Power | R |
| 14 | `temp` | INT | ℃ | Device Temperature | R |
| 20 | `ac_charging_limit` | INT | % | AC Charging Power Upper Limit | R/W |
| 27 | `Frequency_Switchover` | ENUM | — | Output Frequency Setting | R/W |
| 28 | `ACvoltage_Switchover` | ENUM | — | Output Voltage Setting | R/W |
| 31 | `AC_Version` | INT | — | Inverter Firmware Version | R |
| 34 | `BMS_Version` | INT | — | BMS Firmware Version | R |
| 43 | `ac_switch` | BOOL | — | AC Output Switch | R/W |
| 44 | `usb_switch` | BOOL | — | USB Output Switch | R/W |
| 46 | `dc_switch` | BOOL | — | DC Output Switch | R/W |
| 100 | `high_frequency_reporting` | ENUM | — | Cloud reporting frequency | R/W |

### ENUM Values

**`Frequency_Switchover`**
| Value | Label |
|---|---|
| `0` | 50 Hz |
| `1` | 60 Hz |

**`ACvoltage_Switchover`**
| Value | Label |
|---|---|
| `100` | 100 V |
| `110` | 110 V |
| `120` | 120 V |
| `220` | 220 V |
| `230` | 230 V |
| `240` | 240 V |

**`high_frequency_reporting`**
| Value | Label |
|---|---|
| `0` | Disabled |
| `1` | LAN high frequency |
| `2` | WiFi high frequency |
| `3` | LAN + WiFi high frequency |

### STRUCT Properties

STRUCT properties return a JSON object string. Sub-fields are stored as `struct_code.sub_code`.

**`ac_data`** — AC output info
| sub-code | unit | name |
|---|---|---|
| `ac_switch` | — | AC Switch |
| `ac1_output` | W | AC1 Output Power |
| `ac1_output_voltage` | V | AC1 Output Voltage |

**`dc_data`** — DC (12V car) output info
| sub-code | unit | name |
|---|---|---|
| `dc_switch` | — | DC Switch |
| `car1_output` | W | CAR1 Output Power |
| `car1_output_voltage` | V | CAR1 Output Voltage |
| `car1_output_current` | A | CAR1 Output Current |

**`typec_data`** — USB-C output info
| sub-code | unit | name |
|---|---|---|
| `Typec1_output` | W | USB-C 1 Output Power |
| `Typec2_output` | W | USB-C 2 Output Power |
| `Typec3_output` | W | USB-C 3 Output Power |
| `Typec4_output` | W | USB-C 4 Output Power |

**`usb_data`** — USB-A output info
| sub-code | unit | name |
|---|---|---|
| `usb_switch` | — | USB Switch |
| `USB_QC1_output` | W | USB-A 1 Output Power |
| `USB_QC2_output` | W | USB-A 2 Output Power |

### Notes on Power Properties

- `total_input_power` — power flowing from battery to inverter when discharging; total AC wall input when charging
- `total_output_power` — total power delivered to all connected loads
- `ac_input` — specifically the AC-to-battery **charging** power; 0 when not charging
- `dc_input` — specifically the DC/solar-to-battery **charging** power; 0 when not charging
- `ac_data.ac1_output` — power on the AC output socket(s)
- `remain_time` — estimated discharge time at current load; only meaningful when discharging
- `remain_charging_time` — estimated time to full charge; only meaningful when `ac_input > 0` or `dc_input > 0`
- `ac_charging_limit` — the battery will not AC-charge when `battery_percentage >= ac_charging_limit`; set to 100 to allow charging to full

---

## Control API

Send commands via `POST /v2/binding/enduserapi/batchControlDevice`.

Request body (JSON):
```json
{
  "data": "[{\"property_code\": \"value\"}]",
  "deviceList": [
    {
      "productKey": "p11wN7",
      "deviceKey": "a8dd9fd7306b",
      "gatewayDeviceKey": "",
      "gatewayProductKey": ""
    }
  ],
  "type": 2,
  "cacheTime": 86400,
  "isCache": 2,
  "isCover": 2,
  "dataFormat": 2
}
```

The `data` field is a **JSON-encoded string** containing an array of `{code: value}` objects.

**Examples:**
```json
// Turn on AC output
"data": "[{\"ac_switch\": \"true\"}]"

// Set AC charging limit to 100%
"data": "[{\"ac_charging_limit\": \"100\"}]"

// Set output frequency to 50 Hz
"data": "[{\"Frequency_Switchover\": \"0\"}]"
```

Success response:
```json
{
  "code": 200,
  "data": {
    "successList": [{ "ticket": "...", "data": { ... } }],
    "failureList": []
  }
}
```

---

## Token Management

- Access token: **2-hour** expiry (JWT, RS256)
- Refresh token: **30-day** expiry
- The integration re-authenticates with original credentials 5 minutes before expiry
- Token expiry is read from `expirationTime` (Unix timestamp in seconds) in the login response

---

## High-Frequency Reporting

By default the device reports property updates every ~60 seconds.

Setting `high_frequency_reporting` to `2` (WiFi) causes the device to push updates more frequently via the cloud MQTT channel. The integration enables this automatically on startup.

```json
"data": "[{\"high_frequency_reporting\": \"2\"}]"
```

---

## Home Assistant Integration

Installed at: `/data/homeassistant/homeassistant/custom_components/oukitel_p2001/`

### Setup

1. Copy the `oukitel_p2001` directory to your HA `custom_components/` folder
2. Restart Home Assistant
3. Go to **Settings → Devices & Services → Add Integration**
4. Search for **Oukitel P2001**
5. Enter your Wonderfree account email and password

The integration auto-discovers the first device on the account.

### Entities

#### Sensors

| Entity | Property | Unit | Notes |
|---|---|---|---|
| Battery | `battery_percentage` | % | |
| Remaining Discharge Time | `remain_time` | min | |
| Remaining Charge Time | `remain_charging_time` | min | Unavailable when not charging |
| Total Input Power | `total_input_power` | W | Battery→inverter or wall→device |
| AC Charging Power | `ac_input` | W | 0 when not charging from AC |
| DC Charging Power | `dc_input` | W | 0 when not charging from DC/solar |
| Total Output Power | `total_output_power` | W | Sum of all outputs |
| AC Output Power | `ac_data.ac1_output` | W | AC socket output |
| DC Output Power | `dc_data.car1_output` | W | 12V car socket |
| USB-C 1–4 Power | `typec_data.TypecN_output` | W | Per USB-C port |
| USB-A 1–2 Power | `usb_data.USB_QCN_output` | W | Per USB-A port |
| Temperature | `temp` | °C | |
| Inverter Firmware | `AC_Version` | — | Disabled by default |
| BMS Firmware | `BMS_Version` | — | Disabled by default |

#### Binary Sensors

| Entity | Property | Notes |
|---|---|---|
| External Power | `total_input_power != 0` | Detected when powered from AC, solar, or any external source; Not detected when running on battery alone |

#### Switches

| Entity | Property | Notes |
|---|---|---|
| AC Output | `ac_switch` | Toggle AC output sockets |
| USB Output | `usb_switch` | Toggle USB output ports |
| DC Output | `dc_switch` | Toggle 12V DC output |

#### Selects

| Entity | Property | Options |
|---|---|---|
| AC Output Voltage | `ACvoltage_Switchover` | 100/110/120/220/230/240 V |
| AC Output Frequency | `Frequency_Switchover` | 50 Hz / 60 Hz |

#### Numbers

| Entity | Property | Range | Notes |
|---|---|---|---|
| AC Charging Limit | `ac_charging_limit` | 30–100 % | Max SOC for AC charging |

### Architecture

```
__init__.py       — Entry setup, login, coordinator init
api.py            — HTTP client (login, get_property, set_property, token refresh)
coordinator.py    — DataUpdateCoordinator, 15s poll, high-freq enable, STRUCT parsing
sensor.py         — All read-only sensor entities
switch.py         — AC/USB/DC output switches (optimistic state)
select.py         — Voltage and frequency selects (optimistic state)
number.py         — AC charging limit slider (optimistic state)
config_flow.py    — UI config flow (email + password)
const.py          — Constants, property code lists
```

### Real-Time Updates (WebSocket)

The integration connects to `wss://iot-ws.quecteleu.com/ws/v1` on startup and receives property changes the instant the device reports them. The HTTP polling interval is 60 seconds and acts only as a fallback in case the WebSocket connection is unavailable.

**WebSocket protocol** (reversed from `yv6.java` in the APK):

1. Connect to `wss://iot-ws.quecteleu.com/ws/v1`
2. Send `{"cmd":"login","data":{"token":"<Bearer JWT>"}}`
3. Receive `{"cmd":"login_resp","data":{"code":1}}` (code 1 = success; 4008 = retry; 4010 = token expired)
4. Send subscribe:
   ```json
   {"cmd":"subscribe","data":[{"deviceKey":"...","productKey":"...","messageType":["ONLINE","STATUS","RAW-UPLINK","MATTR-REPORT","MEVENT-INFO","MEVENT-WARN","MEVENT-ERROR","LOCATION-INFO-KV","MSERV-OUTPUT","MATTR-READRESP"]}]}
   ```
5. Receive `MATTR-REPORT` messages:
   ```json
   {"cmd":"message","data":{"type":"MATTR","deviceKey":"...","productKey":"...","data":{"dps":[{"code":"battery_percentage","dataType":"int","id":1,"value":85}]}}}
   ```

Server sends `{"data":"pong"}` keepalives — ignore them. Connection timeout is 5 s, reconnect delay is 3 s (linear backoff to 60 s cap).

### Optimistic State

Controls (switches, selects, number) update the UI immediately on change without waiting for the device to confirm. If the device reports a different value on the next poll, that takes precedence.

---

## Known Issues & Limitations

- **`ac_input = 0` while connected to AC wall**: When `battery_percentage >= ac_charging_limit`, the device stops AC charging and reports `ac_input = 0`. Set `AC Charging Limit` to 100% to allow charging to full.
- **`ACvoltage_Switchover` shows unknown**: This property is only reported to the cloud when its value changes. It uses optimistic state so it reflects what you set, but won't show the current value from the device on first load.
- **Data timestamps are ~2 hours behind local time**: The Quectel cloud stores timestamps in a different timezone. This does not affect functionality.
- **WebSocket token auth**: The WebSocket login uses the same `Bearer` JWT from the HTTP login — not the `authKey` from `deviceInfo`. The `authKey` appears to be for a different auth mechanism not used by this integration.
- **Single device per account**: The config flow picks the first device. Multi-device support would require adding a device selection step.

---

## Test Client

`quectel_api.py` — standalone test script:

```bash
python3 quectel_api.py <email> <password>
```

Logs in, prints tokens, lists devices, fetches TSL and latest data for the first device.

Requires: `pip install pycryptodome requests`
