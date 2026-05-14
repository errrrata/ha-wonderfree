"""Quectel EU cloud API client for Oukitel P2001."""
from __future__ import annotations

import base64
import hashlib
import json
import random
import string
import time
import uuid

import aiohttp
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from .const import DEFAULT_REGION, REGIONS

# Hard cap on every HTTP call. Without this, a stalled cloud response
# (TCP connected but never sends data) blocks integration setup forever.
_HTTP_TIMEOUT = aiohttp.ClientTimeout(total=15)


def _random_str(length: int = 16) -> str:
    return "".join(random.choices(string.ascii_letters + string.digits, k=length))


def _encrypt_password(password: str, random_str: str) -> str:
    full_md5 = hashlib.md5(random_str.encode()).hexdigest().upper()
    aes_key = full_md5[8:24]
    aes_iv = full_md5[16:24] + full_md5[8:16]
    cipher = AES.new(aes_key.encode(), AES.MODE_CBC, aes_iv.encode())
    ct = cipher.encrypt(pad(password.encode(), AES.block_size))
    return base64.b64encode(ct).decode()


def _sign(data: str) -> str:
    return hashlib.sha256(data.encode()).hexdigest()


def _headers(token: str | None = None) -> dict:
    h = {
        "X-Q-Language": "en",
        "quec-random-url": str(uuid.uuid4()),
        "app-info": "[Pixel 6][Google][oriole][33]",
    }
    if token:
        h["Authorization"] = token
    return h


class QuectelApiError(Exception):
    pass


class QuectelApi:
    def __init__(self, session: aiohttp.ClientSession, region: str = DEFAULT_REGION) -> None:
        self._session = session
        cfg = REGIONS[region]
        self._api_base    = cfg["api_base"]
        self.ws_url       = cfg["ws_url"]
        self._user_domain = cfg["user_domain"]
        self._app_secret  = cfg["app_secret"]
        self.token: str | None = None
        self.refresh_token: str | None = None
        self._token_expiry: int = 0
        self._email: str = ""
        self._password: str = ""

    async def login(self, email: str, password: str) -> None:
        rand = _random_str(16)
        enc_pwd = _encrypt_password(password, rand)
        signature = _sign(email + enc_pwd + rand + self._app_secret)

        async with self._session.post(
            f"{self._api_base}/v2/enduser/enduserapi/emailPwdLogin",
            data={"email": email, "pwd": enc_pwd, "random": rand,
                  "userDomain": self._user_domain, "signature": signature},
            headers=_headers(),
            timeout=_HTTP_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)

        if body.get("code") not in (0, 200):
            raise QuectelApiError(f"Login failed: {body.get('msg')} ({body.get('code')})")

        self.token = body["data"]["accessToken"]["token"]
        self.refresh_token = body["data"]["refreshToken"]["token"]
        self._token_expiry = body["data"]["accessToken"]["expirationTime"]
        self._email = email
        self._password = password

    async def _ensure_token(self) -> None:
        """Re-login if the token expires within the next 5 minutes."""
        if int(time.time()) >= self._token_expiry - 300:
            await self.login(self._email, self._password)

    async def get_device_list(self) -> list[dict]:
        async with self._session.get(
            f"{self._api_base}/v2/binding/enduserapi/userDeviceList",
            params={"currentPage": 1, "pageSize": 50},
            headers=_headers(self.token),
            timeout=_HTTP_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)
        return (body.get("data") or {}).get("list") or []

    async def get_property(self, pk: str, dk: str, code: str) -> str | None:
        await self._ensure_token()
        now_ms = int(time.time() * 1000)
        start_ms = now_ms - 86_400_000
        async with self._session.get(
            f"{self._api_base}/v2/quecdatastorage/enduserapi/getPropertyDataList",
            params={
                "pk": pk, "dk": dk,
                "attributeCode": code,
                "startTimestamp": start_ms,
                "endTimestamp": now_ms,
                "page": 1, "pageSize": 1,
            },
            headers=_headers(self.token),
            timeout=_HTTP_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)

        items = (body.get("data") or {}).get("list") or []
        return items[0]["propertyValue"] if items else None

    async def get_tsl(self, pk: str) -> dict:
        """Fetch TSL schema for a product key. Returns the 'data' dict."""
        await self._ensure_token()
        async with self._session.get(
            f"{self._api_base}/v2/binding/enduserapi/productTSL",
            params={"pk": pk},
            headers=_headers(self.token),
            timeout=_HTTP_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)
        return body.get("data") or {}

    async def set_property(self, pk: str, dk: str, code: str, value: str) -> None:
        await self._ensure_token()
        payload = {
            "data": json.dumps([{code: value}]),
            "deviceList": [{"productKey": pk, "deviceKey": dk,
                            "gatewayDeviceKey": "", "gatewayProductKey": ""}],
            "type": 2,
            "cacheTime": 86400,
            "isCache": 2,
            "isCover": 2,
            "dataFormat": 2,
        }
        async with self._session.post(
            f"{self._api_base}/v2/binding/enduserapi/batchControlDevice",
            json=payload,
            headers=_headers(self.token),
            timeout=_HTTP_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)

        if body.get("code") not in (0, 200):
            raise QuectelApiError(f"Control failed: {body.get('msg')} ({body.get('code')})")
