"""
Quectel/Acceleronix IoT platform client — EU region (Wonderfree app).

Reverse-engineered from com.quectel.commonappeu APK.

Usage:
    python3 quectel_api.py <email> <password>
"""

import sys
import hashlib
import base64
import random
import string
import uuid
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

# EU region endpoints
API_BASE      = "https://iot-api.quecteleu.com"
WS_URL        = "wss://iot-ws.quecteleu.com/ws/v1"
USER_DOMAIN   = "E.SP.4294967410"   # appKey ID for EU Wonderfree
DOMAIN_SECRET = "3aRNUwWahjyANa7WfBK2wCCkxCexB6nXxKJwXxfePvzf"


def _generate_random(length=16) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choice(chars) for _ in range(length))


def _encrypt_password(password: str, random_str: str) -> str:
    """
    AES-128-CBC encrypt the password.
    Key/IV derived from MD5(random_str):
      full_md5  = MD5(random_str).upper()
      aes_key   = full_md5[8:24]          (16 chars → 16 bytes)
      aes_iv    = full_md5[16:24] + full_md5[8:16]   (swap halves)
    Returns Base64-encoded ciphertext.
    """
    full_md5 = hashlib.md5(random_str.encode()).hexdigest().upper()
    aes_key  = full_md5[8:24]   # chars 8-23 (16 chars)
    half1    = full_md5[8:16]   # chars 8-15
    half2    = full_md5[16:24]  # chars 16-23
    aes_iv   = half2 + half1    # swapped

    cipher = AES.new(aes_key.encode("utf-8"), AES.MODE_CBC, aes_iv.encode("utf-8"))
    ct     = cipher.encrypt(pad(password.encode("utf-8"), AES.block_size))
    return base64.b64encode(ct).decode("utf-8")


def _sign(data: str) -> str:
    """SHA-256 hex (lowercase)."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _default_headers(token: str | None = None) -> dict:
    h = {
        "X-Q-Language":    "en",
        "quec-random-url": str(uuid.uuid4()),
        "app-info":        "[Pixel 6][Google][oriole][33]",
    }
    if token:
        h["Authorization"] = token
    return h


def login_email(email: str, password: str) -> dict:
    """
    Authenticate with email+password.
    Returns the full login response dict on success.
    Raises on network or API error.
    """
    rand      = _generate_random(16)
    enc_pwd   = _encrypt_password(password, rand)
    signature = _sign(email + enc_pwd + rand + DOMAIN_SECRET)

    url = f"{API_BASE}/v2/enduser/enduserapi/emailPwdLogin"
    data = {
        "email":      email,
        "pwd":        enc_pwd,
        "random":     rand,
        "userDomain": USER_DOMAIN,
        "signature":  signature,
    }
    resp = requests.post(url, data=data, headers=_default_headers(), timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_device_list(token: str, page: int = 1, page_size: int = 20) -> dict:
    """List devices bound to the account. Returns full API response."""
    url = f"{API_BASE}/v2/binding/enduserapi/userDeviceList"
    params = {"currentPage": page, "pageSize": page_size}
    resp = requests.get(url, params=params, headers=_default_headers(token), timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_device_info(token: str, pk: str, dk: str) -> dict:
    """Get full device info for a specific device (pk=productKey, dk=deviceKey)."""
    url = f"{API_BASE}/v2/binding/enduserapi/deviceInfo"
    params = {"pk": pk, "dk": dk}
    resp = requests.get(url, params=params, headers=_default_headers(token), timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_device_properties(token: str, pk: str, dk: str) -> dict:
    """Get latest device property (TSL data points)."""
    url = f"{API_BASE}/v2/binding/enduserapi/productTSL"
    params = {"pk": pk}
    resp = requests.get(url, params=params, headers=_default_headers(token), timeout=15)
    resp.raise_for_status()
    return resp.json()


def regenerate_auth_key(token: str, pk: str, dk: str) -> str | None:
    """Get a fresh authKey for WebSocket device subscriptions. Returns authKey string."""
    url = f"{API_BASE}/v2/binding/enduserapi/regenerateAuthKey"
    params = {"pk": pk, "dk": dk}
    resp = requests.post(url, params=params, headers=_default_headers(token), timeout=15)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") == 0:
        return (body.get("data") or {}).get("authKey")
    return None


def get_latest_data(token: str, pk: str, dk: str) -> dict:
    """Get latest device data history (last readings)."""
    url = f"{API_BASE}/v2/quecdatastorage/enduserapi/getPropertyDataList"
    params = {"pk": pk, "dk": dk, "pageSize": 1, "currentPage": 1}
    resp = requests.get(url, params=params, headers=_default_headers(token), timeout=15)
    resp.raise_for_status()
    return resp.json()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <email> <password>")
        sys.exit(1)

    email, password = sys.argv[1], sys.argv[2]

    print(f"[*] Logging in as {email} ...")
    login_resp = login_email(email, password)
    print(f"[*] Login response code: {login_resp.get('code')} / {login_resp.get('msg')}")

    if login_resp.get("code") not in (0, 200):
        print("[!] Login failed:", login_resp)
        sys.exit(1)

    token = login_resp["data"]["accessToken"]["token"]
    refresh_token = login_resp["data"]["refreshToken"]["token"]
    print(f"[+] Access token: {token[:40]}...")
    print(f"[+] Refresh token: {refresh_token[:40]}...")

    print("\n[*] Fetching device list ...")
    dev_resp = get_device_list(token)
    print(f"[*] Device list code: {dev_resp.get('code')}")

    devices = (dev_resp.get("data") or {}).get("list") or []
    if not devices:
        # Try alternative field names
        devices = (dev_resp.get("data") or {}).get("data") or []

    print(f"[+] Found {len(devices)} device(s):")
    for d in devices:
        pk = d.get("productKey", d.get("pk", "?"))
        dk = d.get("deviceKey", d.get("dk", "?"))
        name = d.get("deviceName", d.get("name", "?"))
        status = d.get("onlineStatus", d.get("status", "?"))
        print(f"    pk={pk}  dk={dk}  name={name!r}  online={status}")
        if "p2001" in name.lower() or "oukitel" in name.lower():
            print(f"    *** MATCH: This looks like the P2001! ***")
            print(f"    Full device info: {d}")

    if devices:
        # Try to get latest data for the first device
        first = devices[0]
        pk = first.get("productKey", first.get("pk"))
        dk = first.get("deviceKey", first.get("dk"))
        if pk and dk:
            print(f"\n[*] Getting latest data for {pk}/{dk} ...")
            try:
                data_resp = get_latest_data(token, pk, dk)
                print(f"    Latest data: {data_resp}")
            except Exception as e:
                print(f"    Error: {e}")

            print(f"\n[*] Getting product TSL (data point definitions) for pk={pk} ...")
            try:
                tsl_resp = get_device_properties(token, pk, dk)
                print(f"    TSL response code: {tsl_resp.get('code')}")
                tsl_data = (tsl_resp.get("data") or {})
                print(f"    TSL data (truncated): {str(tsl_data)[:500]}")
            except Exception as e:
                print(f"    Error: {e}")
