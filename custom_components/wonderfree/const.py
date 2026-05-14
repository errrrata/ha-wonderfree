DOMAIN = "wonderfree"

CONF_EMAIL   = "email"
CONF_PASSWORD = "password"
CONF_REGION  = "region"

# All three regions extracted from wf0.java (T2wg3R9zLj method, indices 0/1/2).
# All three regions from wf0.java T2wg3R9zLj(int) (indices 0/1/2).
# ws_url      = primary WebSocket (JSON protocol, /ws/v1)
# ws_url_v2   = secondary WebSocket (MQTT-over-WS, /ws/v2, port 8443) — reserved for future use
REGIONS: dict[str, dict[str, str]] = {
    "EU": {
        "label":       "EU (Europe)",
        "api_base":    "https://iot-api.quecteleu.com",
        "ws_url":      "wss://iot-ws.quecteleu.com/ws/v1",
        "ws_url_v2":   "wss://iot-south.quecteleu.com:8443/ws/v2",
        "user_domain": "E.SP.4294967410",
        "app_secret":  "3aRNUwWahjyANa7WfBK2wCCkxCexB6nXxKJwXxfePvzf",
    },
    "US": {
        "label":       "US (Americas)",
        "api_base":    "https://iot-api.quectelus.com",
        "ws_url":      "wss://ws.quectelus.com/ws/v1",
        "ws_url_v2":   "wss://iot-south.landecia.com:8443/ws/v2",
        "user_domain": "U.SP.8589934603",
        "app_secret":  "pUTp5goB1bLinprRQMmK3EPiiuPiGrJtKUNptWRXVmP",
    },
    "CN": {
        "label":       "CN (China)",
        "api_base":    "https://iot-gateway.quectel.com",
        "ws_url":      "wss://iot-ws.quectel.com/ws/v1",
        "ws_url_v2":   "wss://iot-south.quectelcn.com:8443/ws/v2",
        "user_domain": "C.DM.5903.1",
        "app_secret":  "EufftRJSuWuVY7c6txzGifV9bJcfXHAFa7hXY5doXSn7",
    },
}

# MQTT topic format (from ve2.java) — device_id = "qd" + productKey + deviceKey
# Publish: q/1/d/{device_id}/bus_
# Subscribe: q/2/d/{device_id}/inf_   (telemetry)
#            q/2/d/{device_id}/ack_   (command ack)
#            q/2/d/{device_id}/onl_   (online/offline)
#            q/1/u/{userId}/inf_      (user-level events)

DEFAULT_REGION = "EU"

# HTTP polling is a fallback only — WebSocket push handles real-time updates.
DEFAULT_SCAN_INTERVAL = 60  # seconds

# Scalar properties fetched individually
PROPERTY_CODES = [
    "battery_percentage",
    "total_input_power",
    "total_output_power",
    "remain_time",
    "remain_charging_time",
    "temp",
    "ac_input",
    "dc_input",
    "ac_switch",
    "usb_switch",
    "dc_switch",
    "ac_charging_limit",
    "Frequency_Switchover",
    "ACvoltage_Switchover",
    "AC_Version",
    "BMS_Version",
]

# STRUCT properties — value is a JSON object; sub-keys are stored as "struct.subkey"
STRUCT_CODES = [
    "ac_data",
    "dc_data",
    "typec_data",
    "usb_data",
]

# ----------------------------------------------------------------------
# Wire-format constants for property codes/values used by integration logic
# (i.e. values we send to or expect from the cloud as strings).
# ----------------------------------------------------------------------

# BOOL property wire format (as sent in batchControlDevice payload).
BOOL_TRUE  = "true"
BOOL_FALSE = "false"

# TSL property code referenced by the silence-watchdog logic.
PROP_HIGH_FREQUENCY_REPORTING = "high_frequency_reporting"

# high_frequency_reporting ENUM values (from TSL spec).
HFR_DISABLED  = "0"
HFR_LAN       = "1"
HFR_WIFI      = "2"
HFR_LAN_WIFI  = "3"

# The mode the silence watchdog uses to nudge a silent device back to life.
# Mode 3 (LAN + WiFi) is more "complete" than WiFi-only — covers any wake-up
# path the firmware might prefer, at no real extra cost to us.
HFR_NUDGE_MODE = HFR_LAN_WIFI
