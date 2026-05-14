"""WebSocket client for Quectel EU IoT real-time push."""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable

import aiohttp

_LOGGER = logging.getLogger(__name__)

_RECONNECT_BASE = 3   # seconds (doubles each attempt, matching app behaviour)
_RECONNECT_MAX  = 60  # seconds cap

_SUBSCRIBE_TYPES = [
    "ONLINE", "STATUS", "RAW-UPLINK",
    "MATTR-REPORT", "MEVENT-INFO", "MEVENT-WARN",
    "MEVENT-ERROR", "LOCATION-INFO-KV",
    "MSERV-OUTPUT", "MATTR-READRESP",
]


class OukitelWebSocket:
    """Persistent WebSocket connection to the Quectel cloud, with auto-reconnect."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        ws_url: str,
        get_token: Callable[[], str | None],
        pk: str,
        dk: str,
        on_data: Callable[[dict[str, str | None]], None],
        on_online: Callable[[bool], None],
    ) -> None:
        self._session = session
        self._ws_url = ws_url
        self._get_token = get_token   # callable so we always get the freshest token
        self._pk = pk
        self._dk = dk
        self._on_data = on_data
        self._on_online = on_online
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.ensure_future(self._run())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def force_reconnect(self) -> None:
        """Cancel the current connection and let _run reconnect immediately.

        Used when the WebSocket appears alive (TCP up, heartbeats responding)
        but no application data is flowing — likely a dead connection that
        aiohttp can't detect.
        """
        if not self._running or not self._task:
            return
        _LOGGER.info("WebSocket: forcing reconnect")
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = asyncio.ensure_future(self._run())

    # ------------------------------------------------------------------
    # Internal loop
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        attempt = 0
        while self._running:
            try:
                await self._connect_and_listen()
                attempt = 0
            except asyncio.CancelledError:
                return
            except Exception as err:
                _LOGGER.warning("WebSocket error (will reconnect): %s", err)

            if not self._running:
                break
            delay = min(_RECONNECT_BASE * (2 ** attempt), _RECONNECT_MAX)
            _LOGGER.debug("WebSocket reconnecting in %ds", delay)
            await asyncio.sleep(delay)
            attempt += 1

    async def _connect_and_listen(self) -> None:
        token = self._get_token()
        if not token:
            raise RuntimeError("No token available for WebSocket login")

        async with self._session.ws_connect(self._ws_url, heartbeat=30) as ws:
            _LOGGER.debug("WebSocket connected to %s", self._ws_url)

            # Login
            await ws.send_str(json.dumps({"cmd": "login", "data": {"token": token}}))

            # Await login_resp (first message)
            raw = await asyncio.wait_for(ws.receive(), timeout=15)
            if raw.type != aiohttp.WSMsgType.TEXT:
                raise RuntimeError(f"Unexpected WS frame type on login: {raw.type}")
            resp = json.loads(raw.data)
            if resp.get("cmd") == "login_resp":
                code = (resp.get("data") or {}).get("code")
                if code != 1:
                    raise RuntimeError(f"WebSocket login rejected: code={code}")
            _LOGGER.debug("WebSocket authenticated")

            # Subscribe to device messages
            await ws.send_str(json.dumps({
                "cmd": "subscribe",
                "data": [{
                    "deviceKey": self._dk,
                    "productKey": self._pk,
                    "messageType": _SUBSCRIBE_TYPES,
                }],
            }))
            _LOGGER.debug("WebSocket subscribed to %s / %s", self._pk, self._dk)

            # Message loop
            async for msg in ws:
                if not self._running:
                    break
                if msg.type == aiohttp.WSMsgType.TEXT:
                    self._dispatch(msg.data)
                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    _LOGGER.debug("WebSocket closed: %s", msg.type)
                    break

    # ------------------------------------------------------------------
    # Message parsing
    # ------------------------------------------------------------------

    def _dispatch(self, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return

        # Server keepalive
        if msg.get("data") == "pong":
            return

        cmd = msg.get("cmd")
        data = msg.get("data") or {}

        if cmd == "error":
            code = data.get("code") if isinstance(data, dict) else None
            if code == 4010:
                _LOGGER.warning("WebSocket: server says token invalid (4010)")
            else:
                _LOGGER.warning("WebSocket server error: %s", data)
            return

        if cmd == "subscribe_resp":
            for item in (data if isinstance(data, list) else []):
                if item.get("code") == 4011:
                    _LOGGER.warning("WebSocket: device unbound from account")
            return

        if cmd != "message":
            return

        msg_type = data.get("type") if isinstance(data, dict) else None

        if msg_type == "MATTR":
            self._handle_mattr(data)
        elif msg_type == "ONLINE":
            self._on_online(True)
        elif msg_type == "STATUS":
            self._handle_status(data)

    def _handle_mattr(self, data: dict) -> None:
        """Parse MATTR-REPORT and call on_data with {code: str_value} dict.

        Real message format: {"data": {"kv": {"prop_code": value, ...}, "packetId": N}, "type": "MATTR", ...}
        Struct values are inline dicts: {"ac_data": {"ac1_output": "322"}}
        """
        kv = (data.get("data") or {}).get("kv") or {}
        if not kv:
            return

        properties: dict[str, str | None] = {}
        for code, value in kv.items():
            if isinstance(value, dict):
                # Struct: store JSON string + expand each sub-key
                properties[code] = json.dumps(value)
                for sub_code, sub_val in value.items():
                    properties[f"{code}.{sub_code}"] = str(sub_val) if sub_val is not None else None
            else:
                properties[code] = str(value) if value is not None else None

        _LOGGER.debug("WebSocket MATTR: %d properties updated: %s", len(properties), list(properties.keys()))
        self._on_data(properties)

    def _handle_status(self, data: dict) -> None:
        """Parse STATUS message (device module-level stats: signal, voltage, etc.)."""
        kv = (data.get("data") or {}).get("kv") or {}
        properties: dict[str, str | None] = {
            f"_status_{key}": str(v)
            for key in ("battery", "signal_strength", "voltage", "memory_free", "ssid")
            if (v := kv.get(key)) is not None
        }
        if properties:
            self._on_data(properties)
