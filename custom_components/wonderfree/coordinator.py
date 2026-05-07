"""Data update coordinator for Oukitel P2001."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import QuectelApi, QuectelApiError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN, PROPERTY_CODES, STRUCT_CODES
from .tsl import TslProperty
from .ws_client import OukitelWebSocket

_LOGGER = logging.getLogger(__name__)


class OukitelCoordinator(DataUpdateCoordinator[dict[str, str | None]]):
    def __init__(
        self,
        hass: HomeAssistant,
        api: QuectelApi,
        pk: str,
        dk: str,
        device_name: str,
        product_name: str = "",
        serial_number: str = "",
        tsl_properties: list[TslProperty] | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.api = api
        self.pk = pk
        self.dk = dk
        self.device_name = device_name
        self.product_name = product_name
        self.serial_number = serial_number
        self.tsl_properties: list[TslProperty] = tsl_properties or []
        self._high_freq_enabled = False
        self._ws: OukitelWebSocket | None = None

        # Single DeviceInfo instance shared by all entities for this device.
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{pk}_{dk}")},
            name=device_name,
            model=product_name or None,
            serial_number=serial_number or None,
        )

        # Derive poll codes and struct codes from TSL when available.
        if self.tsl_properties:
            self._poll_codes  = [p.code for p in self.tsl_properties if p.is_readable]
            self._struct_codes = {p.code for p in self.tsl_properties if p.data_type == "STRUCT"}
        else:
            self._poll_codes  = PROPERTY_CODES + STRUCT_CODES
            self._struct_codes = set(STRUCT_CODES)

    # ------------------------------------------------------------------
    # WebSocket lifecycle
    # ------------------------------------------------------------------

    def start_websocket(self) -> None:
        self._ws = OukitelWebSocket(
            session=self.api._session,
            ws_url=self.api.ws_url,
            get_token=lambda: self.api.token,
            pk=self.pk,
            dk=self.dk,
            on_data=self._handle_ws_data,
            on_online=self._handle_ws_online,
        )
        self.hass.async_create_task(self._ws.start())

    async def stop_websocket(self) -> None:
        if self._ws:
            await self._ws.stop()
            self._ws = None

    # ------------------------------------------------------------------
    # WebSocket callbacks
    # ------------------------------------------------------------------

    @callback
    def _handle_ws_data(self, properties: dict[str, str | None]) -> None:
        current = dict(self.data or {})
        current.update(properties)
        self.async_set_updated_data(current)

    @callback
    def _handle_ws_online(self, online: bool) -> None:
        _LOGGER.debug("Device online via WebSocket: %s", online)

    # ------------------------------------------------------------------
    # Periodic HTTP fallback poll
    # ------------------------------------------------------------------

    async def _enable_high_freq(self) -> None:
        try:
            await self.api.set_property(self.pk, self.dk, "high_frequency_reporting", "2")
            self._high_freq_enabled = True
            _LOGGER.debug("High-frequency reporting enabled")
        except Exception as err:
            _LOGGER.warning("Could not enable high-frequency reporting: %s", err)

    async def _async_update_data(self) -> dict[str, str | None]:
        if not self._high_freq_enabled:
            await self._enable_high_freq()

        try:
            results = await asyncio.gather(
                *[self.api.get_property(self.pk, self.dk, code) for code in self._poll_codes],
                return_exceptions=True,
            )
        except QuectelApiError as err:
            raise UpdateFailed(f"API error: {err}") from err

        data: dict[str, str | None] = dict(self.data or {})
        for code, result in zip(self._poll_codes, results):
            if isinstance(result, Exception):
                _LOGGER.warning("Failed to fetch %s: %s", code, result)
                data.setdefault(code, None)
                continue

            data[code] = result

            if code in self._struct_codes and result:
                try:
                    sub = json.loads(result)
                    for k, v in sub.items():
                        data[f"{code}.{k}"] = str(v)
                except (json.JSONDecodeError, AttributeError):
                    pass

        return data
