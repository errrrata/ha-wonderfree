"""Data update coordinator for Oukitel P2001."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CLOUD_ERRORS, QuectelApi
from .const import (
    BOOL_TRUE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HFR_NUDGE_MODE,
    PROP_HIGH_FREQUENCY_REPORTING,
)
from .tsl import TslProperty
from .ws_client import OukitelWebSocket

_LOGGER = logging.getLogger(__name__)

# How long the WebSocket can stay quiet (no MATTR pushes) before we treat it
# as suspicious and start escalating: nudge the device first, then force a
# reconnect if data still doesn't flow. Active devices push every few seconds
# so 60s of total silence is a strong signal something is wrong.
_SILENCE_WATCHDOG_SECONDS = 60
# After this many consecutive silent windows (nudges that didn't help) we
# assume the WebSocket itself is dead-but-undetected and force a reconnect.
_NUDGES_BEFORE_RECONNECT = 2
# After the device starts pushing data again following a nudge, wait this
# long before politely restoring the user's preferred high_frequency_reporting
# mode (i.e. undoing our nudge). Long enough to confirm data flow is stable;
# short enough to be a good citizen if the device is naturally active.
_RESTORE_USER_MODE_AFTER_SECONDS = 120
# The remaining time follows up to about 20 seconds after charging starts or stops
_REMAINING_TIME_SETTLES_SECONDS = 30
# A P2001 Plus switched its unused USB output off after 30 minutes. An output
# that is kept on is switched on again when it is off, and before that time.
_KEEP_ON_RETRY_SECONDS = 60
_KEEP_ON_RENEW_SECONDS = 20 * 60
_KEEP_ON_MIN_BATTERY = 20  # percent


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
        self._ws: OukitelWebSocket | None = None
        self._last_ws_data_at: float = 0.0      # monotonic timestamp of last MATTR
        self._data_resumed_at: float = 0.0      # data resumed after most recent nudge
        self._user_desired_hfr: str | None = None  # last non-nudge value we observed
        self._nudge_in_effect: bool = False     # we issued a nudge and haven't restored yet
        self._watchdog_task: asyncio.Task | None = None
        self.live_updates: bool = False         # keep the device reporting all the time
        self._kept_on: dict[str, float] = {}    # output -> monotonic time of the last command
        self.charging: bool | None = None
        self.remaining_time_settled: bool = False
        self._cancel_settling: CALLBACK_TYPE | None = None

        # Single DeviceInfo instance shared by all entities for this device.
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{pk}_{dk}")},
            name=device_name,
            model=product_name or None,
            serial_number=serial_number or None,
        )

    # ------------------------------------------------------------------
    # WebSocket lifecycle
    # ------------------------------------------------------------------

    def start_websocket(self) -> None:
        self._ws = OukitelWebSocket(
            session=self.api._session,
            ws_url=self.api.ws_url,
            get_token=self.api.get_valid_token,
            pk=self.pk,
            dk=self.dk,
            on_data=self._handle_ws_data,
            on_online=self._handle_ws_online,
        )
        self.hass.async_create_task(self._ws.start())
        # A background task, as Home Assistant waits for normal ones when it starts
        self._watchdog_task = self.hass.async_create_background_task(
            self._silence_watchdog(), "wonderfree silence watchdog"
        )

    async def stop_websocket(self) -> None:
        if self._watchdog_task:
            self._watchdog_task.cancel()
            self._watchdog_task = None
        if self._cancel_settling:
            self._cancel_settling()
            self._cancel_settling = None
        if self._ws:
            await self._ws.stop()
            self._ws = None

    # ------------------------------------------------------------------
    # WebSocket callbacks
    # ------------------------------------------------------------------

    @callback
    def _handle_ws_data(self, properties: dict[str, str | None]) -> None:
        now = time.monotonic()
        # First data after a nudge marks the start of "data has resumed".
        if self._nudge_in_effect and not self._data_resumed_at:
            self._data_resumed_at = now
        self._last_ws_data_at = now

        # If the device just told us its high_frequency_reporting value and it
        # ISN'T the value we forced via a nudge, that's the user/device's
        # natural preference — remember it so we can restore later.
        new_hfr = properties.get(PROP_HIGH_FREQUENCY_REPORTING)
        if new_hfr is not None and new_hfr != HFR_NUDGE_MODE:
            self._user_desired_hfr = new_hfr

        current = dict(self.data or {})
        current.update(properties)
        self._track_charging(current)
        self._keep_outputs_on(current)
        self.async_set_updated_data(current)

    def is_kept_on(self, code: str) -> bool:
        return code in self._kept_on

    @callback
    def set_keep_on(self, code: str, enabled: bool) -> None:
        if enabled:
            self._kept_on[code] = float("-inf")
            self._keep_outputs_on(self.data)
        else:
            self._kept_on.pop(code, None)
        self.async_update_listeners()

    @callback
    def _keep_outputs_on(self, data: dict[str, str | None]) -> None:
        if float(data.get("battery_percentage") or 0) < _KEEP_ON_MIN_BATTERY:
            return
        now = time.monotonic()
        for code, commanded_at in self._kept_on.items():
            is_on = str(data.get(code)).lower() == BOOL_TRUE
            if now - commanded_at >= (_KEEP_ON_RENEW_SECONDS if is_on else _KEEP_ON_RETRY_SECONDS):
                self._kept_on[code] = now
                self.hass.async_create_background_task(
                    self._switch_on(code, was_on=is_on), f"wonderfree keep {code} on")

    async def _switch_on(self, code: str, *, was_on: bool) -> None:
        if not was_on:
            _LOGGER.info("%s is off, switching it on again", code)
        try:
            await self.api.set_property(self.pk, self.dk, code, BOOL_TRUE)
        except CLOUD_ERRORS as err:
            _LOGGER.warning("Cannot keep %s on: %r", code, err)

    @callback
    def _track_charging(self, data: dict[str, str | None]) -> None:
        charging = any(float(data.get(source) or 0) for source in ("ac_input", "dc_input"))
        if charging == self.charging:
            return
        self.charging = charging
        self.remaining_time_settled = False
        if self._cancel_settling:
            self._cancel_settling()
        self._cancel_settling = async_call_later(
            self.hass, _REMAINING_TIME_SETTLES_SECONDS, self._remaining_time_has_settled)

    @callback
    def _remaining_time_has_settled(self, _now: datetime) -> None:
        self._cancel_settling = None
        self.remaining_time_settled = True
        self.async_update_listeners()

    @callback
    def _handle_ws_online(self, online: bool) -> None:
        _LOGGER.debug("Device online via WebSocket: %s", online)

    # ------------------------------------------------------------------
    # Silence watchdog — adaptive high-frequency reporting + reconnect
    # ------------------------------------------------------------------
    # Active devices push MATTR every few seconds. When data stops flowing
    # for longer than _SILENCE_WATCHDOG_SECONDS, escalate:
    #   1. First silent window  → nudge device into high-frequency reporting
    #   2. Second silent window → nudge again (maybe earlier nudge was lost)
    #   3. Third silent window  → force WebSocket reconnect (TCP looks alive
    #      but no application data is flowing — a dead connection that
    #      aiohttp's heartbeat can't detect)
    # Once data has been flowing again for _RESTORE_USER_MODE_AFTER_SECONDS
    # we politely restore the user's preferred high_frequency_reporting value
    # so we're not silently overriding their choice.

    async def _silence_watchdog(self) -> None:
        consecutive_silent_windows = 0
        # Track the start time so the first window's "data age" makes sense
        # even before any MATTR has ever arrived.
        started_at = time.monotonic()
        try:
            while self._ws is not None:
                await asyncio.sleep(_SILENCE_WATCHDOG_SECONDS)
                if self._ws is None:
                    return
                reference = self._last_ws_data_at or started_at
                idle = time.monotonic() - reference

                if idle < _SILENCE_WATCHDOG_SECONDS:
                    # Data is flowing.
                    if consecutive_silent_windows:
                        _LOGGER.debug("Silence watchdog: data resumed after %d silent window(s)",
                                      consecutive_silent_windows)
                        consecutive_silent_windows = 0
                    if self.live_updates:
                        # The device stops fast reporting after about 90 seconds
                        await self._send_nudge()
                        continue
                    # Politely restore the user's preferred mode if our nudge
                    # is still in effect and data has been stable long enough.
                    if (self._nudge_in_effect
                            and self._data_resumed_at
                            and time.monotonic() - self._data_resumed_at
                                >= _RESTORE_USER_MODE_AFTER_SECONDS):
                        await self._restore_user_hfr_mode()
                    continue

                # No data this window — escalate.
                consecutive_silent_windows += 1
                if consecutive_silent_windows <= _NUDGES_BEFORE_RECONNECT:
                    await self._nudge_high_freq(idle, consecutive_silent_windows)
                else:
                    _LOGGER.warning(
                        "No WebSocket data in %.0fs and %d nudges had no effect — forcing reconnect",
                        idle, consecutive_silent_windows - 1,
                    )
                    if self._ws:
                        try:
                            await self._ws.force_reconnect()
                        except Exception as err:
                            _LOGGER.warning("Force-reconnect failed: %s", err)
                    consecutive_silent_windows = 0
                    started_at = time.monotonic()  # restart the silence window
        except asyncio.CancelledError:
            return

    async def set_live_updates(self, enabled: bool) -> None:
        self.live_updates = enabled
        if enabled:
            await self._send_nudge()

    async def _nudge_high_freq(self, idle: float, window: int) -> None:
        """Set high_frequency_reporting to wake the device into actively pushing.

        Snapshots the device's current value first so we can restore it later.
        """
        # Snapshot user-desired mode the first time we nudge in this episode.
        if not self._nudge_in_effect:
            current = (self.data or {}).get(PROP_HIGH_FREQUENCY_REPORTING)
            if current is not None and current != HFR_NUDGE_MODE:
                self._user_desired_hfr = current

        _LOGGER.info(
            "No WebSocket data in %.0fs — nudging device into high-frequency reporting (window %d)",
            idle, window,
        )
        await self._send_nudge()

    async def _send_nudge(self) -> None:
        try:
            await self.api.set_property(self.pk, self.dk, PROP_HIGH_FREQUENCY_REPORTING, HFR_NUDGE_MODE)
            self._nudge_in_effect = True
            self._data_resumed_at = 0.0
        except Exception as err:
            _LOGGER.warning("Nudge failed: %s", err)

    async def _restore_user_hfr_mode(self) -> None:
        """Undo a previous nudge by restoring the user's preferred mode."""
        target = self._user_desired_hfr
        if not target or target == HFR_NUDGE_MODE:
            # Nothing concrete to restore to — just mark the nudge as done so
            # we don't keep checking. Device will time itself out naturally.
            self._nudge_in_effect = False
            self._data_resumed_at = 0.0
            return
        try:
            await self.api.set_property(self.pk, self.dk, PROP_HIGH_FREQUENCY_REPORTING, target)
            _LOGGER.info("Restored high_frequency_reporting to user mode %s", target)
        except Exception as err:
            _LOGGER.warning("Restore to user mode failed: %s", err)
        finally:
            self._nudge_in_effect = False
            self._data_resumed_at = 0.0

    # ------------------------------------------------------------------
    # Periodic HTTP fallback poll
    # ------------------------------------------------------------------

    async def _async_update_data(self) -> dict[str, str | None]:
        try:
            values = await self.api.get_current_values(self.pk, self.dk)
        except CLOUD_ERRORS as err:
            raise UpdateFailed(f"Cannot read values from the cloud: {err!r}") from err

        _LOGGER.debug("Cloud returned %d values, without one: %s",
                      len(values), [code for code, value in values.items() if value is None])
        # Keep what we know when the cloud has no value
        data = {**(self.data or {}), **{code: value for code, value in values.items() if value is not None}}
        self._track_charging(data)
        self._keep_outputs_on(data)
        return data
