# Wonderfree — Protocol Reference

Reverse-engineered specification for the Quectel/Acceleronix EU IoT platform used by the Wonderfree app (Oukitel power stations and other devices).

---

## Contents

- [Device Info](#device-info)
- [Platform & Regions](#platform--regions)
- [Authentication Protocol](#authentication-protocol)
- [API Endpoints](#api-endpoints)
- [Device TSL (Data Points)](#device-tsl-data-points)
- [Control API](#control-api)
- [WebSocket Real-Time Protocol](#websocket-real-time-protocol)
- [Token Management](#token-management)
- [High-Frequency Reporting](#high-frequency-reporting)
- [Known Issues & Limitations](#known-issues--limitations)

---

## Device Info

Tested device:

| Field | Value |
|---|---|
| Product Name | P2001-PLUS-TT |
| Platform | Quectel/Acceleronix EU IoT |
| App | Wonderfree (EU) — `com.quectel.commonappeu` |
| productKey (pk) | `p11wN7` |
| Protocol | MQTT over Quectel cloud |
| Capacity | 2200 Wh |
| Max AC Output | 2400 W |
| Max AC Input | 1800 W |

---

## Platform & Regions

This device uses the **Quectel/Acceleronix** IoT platform, **not Tuya**.

Three regions exist, each with distinct endpoints and credentials (extracted from `wf0.java` in the APK):

| Region | API Base | WebSocket |
|---|---|---|
| EU | `https://iot-api.quecteleu.com` | `wss://iot-ws.quecteleu.com/ws/v1` |
| US | `https://iot-api.quectelus.com` | `wss://ws.quectelus.com/ws/v1` |
| CN | `https://iot-gateway.quectel.com` | `wss://iot-ws.quectel.com/ws/v1` |

Each region also has an alternate WebSocket endpoint (`wss://iot-south.<region>:8443/ws/v2`) for MQTT-over-WebSocket.

Region credentials (user domain and app secret) are in `const.py` `REGIONS` dict.

---

## Authentication Protocol

Reverse-engineered from `b94.java`, `m42.java`, `iw4.java`, `cc4.java`.

### Password Encryption

The password is AES-128-CBC encrypted before transmission:

```
random     = 16-char random alphanumeric string
full_md5   = MD5(random).upper()                    # 32 hex chars
aes_key    = full_md5[8:24]                         # chars 8–23 (16 bytes)
aes_iv     = full_md5[16:24] + full_md5[8:16]       # halves swapped
enc_pwd    = base64(AES_CBC_PKCS5(password, aes_key, aes_iv))
```

### Request Signature

```
signature = SHA256(email + enc_pwd + random + app_secret)
```

### Login Request

```
POST <api_base>/v2/enduser/enduserapi/emailPwdLogin
Content-Type: application/x-www-form-urlencoded

email      = <email>
pwd        = <enc_pwd>
random     = <random>
userDomain = <user_domain from const.py REGIONS>
signature  = <sha256_signature>
```

### Login Response

```json
{
  "code": 200,
  "data": {
    "accessToken":  { "token": "Bearer eyJ...", "expirationTime": <unix_seconds> },
    "refreshToken": { "token": "Bearer eyJ...", "expirationTime": <unix_seconds> }
  }
}
```

- **Access token** expires in **2 hours**
- **Refresh token** expires in **30 days**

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

All endpoints are under the region's `api_base`.

### User

| Method | Path | Description |
|---|---|---|
| POST | `/v2/enduser/enduserapi/emailPwdLogin` | Email + password login |
| GET | `/v2/enduser/enduserapi/userInfo` | Current user info |

### Device

| Method | Path | Params | Description |
|---|---|---|---|
| GET | `/v2/binding/enduserapi/userDeviceList` | `currentPage`, `pageSize` | List bound devices |
| GET | `/v2/binding/enduserapi/deviceInfo` | `pk`, `dk` | Full device info |
| GET | `/v2/binding/enduserapi/getDeviceBusinessAttributes` | `pk`, `dk` | **All current values**, in `data.customizeTslInfo[]` as `resourceCode`, `dataType` and `resourceValce` (sic; a JSON string for STRUCT). Code 5041 means no data |
| GET | `/v2/binding/enduserapi/productTSL` | `pk` | TSL schema (property definitions) |
| POST | `/v2/binding/enduserapi/batchControlDevice` | JSON body | Send commands to device |

### Data Storage

| Method | Path | Params | Description |
|---|---|---|---|
| GET | `/v2/quecdatastorage/enduserapi/getPropertyDataList` | `pk`, `dk`, `attributeCode`, `startTimestamp`, `endTimestamp`, `page`, `pageSize` | Historical property values |

**Note:** Parameter names are `startTimestamp`/`endTimestamp` (milliseconds), **not** `startTime`.

---

## Device TSL (Data Points)

Fetched from `/v2/binding/enduserapi/productTSL?pk=<pk>`.

### Scalar Properties (P2001 Plus)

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

STRUCT properties are pushed as inline dicts in WebSocket messages and as JSON strings in the data storage API. Sub-fields are stored as `struct_code.sub_code`.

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

- `total_input_power` — power taken from the wall, for charging and for the output; 0 when unplugged (checked 2026-12-24 by unplugging a P2001 Plus)
- `total_output_power` — total power delivered to all connected loads
- `ac_input` — AC-to-battery charging power; 0 when not charging from AC
- `dc_input` — DC/solar-to-battery charging power; 0 when not charging
- `remain_time` — estimated discharge time at current load; only meaningful when discharging
- `remain_charging_time` — estimated time to full; only meaningful when `ac_input > 0` or `dc_input > 0`
- `ac_charging_limit` — highest AC charging power in percent, not a battery level: 80 gave 640 W and 89 gave 712 W
- `remain_time` and `remain_charging_time` carry the same number: time to full when charging, else time to empty. After charging starts or stops the right number usually follows within 20 seconds

---

## Control API

Send commands via `POST /v2/binding/enduserapi/batchControlDevice`.

Request body (JSON):
```json
{
  "data": "[{\"property_code\": \"value\"}]",
  "deviceList": [
    {
      "productKey": "<pk>",
      "deviceKey": "<dk>",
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
"data": "[{\"ac_switch\": \"true\"}]"
"data": "[{\"ac_charging_limit\": \"100\"}]"
"data": "[{\"Frequency_Switchover\": \"0\"}]"
```

---

## WebSocket Real-Time Protocol

Reversed from `yv6.java` in the APK. Uses the same `Bearer` JWT as the HTTP API.

1. Connect to the region's `ws_url`
2. Send `{"cmd":"login","data":{"token":"Bearer eyJ..."}}`
3. Await `{"cmd":"login_resp","data":{"code":1}}` — code 1 = success; 4008 = retry; 4010 = token expired
4. Send subscribe:
   ```json
   {"cmd":"subscribe","data":[{"deviceKey":"<dk>","productKey":"<pk>","messageType":["ONLINE","STATUS","RAW-UPLINK","MATTR-REPORT","MEVENT-INFO","MEVENT-WARN","MEVENT-ERROR","LOCATION-INFO-KV","MSERV-OUTPUT","MATTR-READRESP"]}]}
   ```
5. Receive real-time property updates in **kv format**:
   ```json
   {"cmd":"message","data":{"type":"MATTR","deviceKey":"<dk>","productKey":"<pk>","data":{"kv":{"battery_percentage":"96"},"packetId":123}}}
   ```
   Struct properties arrive as inline dicts:
   ```json
   {"cmd":"message","data":{"type":"MATTR","data":{"kv":{"ac_data":{"ac1_output":"320"}}}}}
   ```

Server sends `{"data":"pong"}` keepalives — ignore. Reconnect with **exponential backoff** (3 s base, doubles each attempt, 60 s cap).

### MQTT Topic Format

Reversed from `ve2.java`. Device ID = `"qd" + productKey + deviceKey`.

| Topic | Direction | Purpose |
|---|---|---|
| `q/1/d/qd{pk}{dk}/bus_` | Publish | Send commands |
| `q/2/d/qd{pk}{dk}/inf_` | Subscribe | Telemetry |
| `q/2/d/qd{pk}{dk}/ack_` | Subscribe | Command acknowledgment |
| `q/2/d/qd{pk}{dk}/onl_` | Subscribe | Online/offline status |
| `q/1/u/{userId}/inf_` | Subscribe | User-level events |

---

## Token Management

- Access token: **2-hour** expiry (JWT, RS256)
- Refresh token: **30-day** expiry
- The integration re-authenticates with original credentials 5 minutes before expiry
- Token expiry is read from `expirationTime` (Unix seconds) in the login response

---

## High-Frequency Reporting

By default the device reports property updates every ~60 seconds, and may stop reporting at all when idle. Setting `high_frequency_reporting` to `2` (WiFi) causes the device to push updates continuously every few seconds.

```json
"data": "[{\"high_frequency_reporting\": \"2\"}]"
```

The device appears to time out of this mode about 90 seconds after the command, even while data flows, so this command needs to be re-sent periodically when no other state changes are triggering pushes. The integration handles this automatically via a silence watchdog (see `coordinator.py`). The Live Updates switch re-sends it every 60 seconds.

---

## Known Issues & Limitations

- **`ac_input = 0` while plugged in**: a full battery is left to drop to about 95 % before the device charges it again.
- **History can be empty**: `getPropertyDataList` often returns nothing, and never returned `ACvoltage_Switchover`. Use `getDeviceBusinessAttributes` for current values.
- **Data timestamps ~2 hours behind local time**: The Quectel cloud stores timestamps in a non-local timezone. Does not affect functionality.
