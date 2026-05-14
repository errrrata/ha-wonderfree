"""Oukitel P2001 Plus integration."""
from __future__ import annotations

import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import QuectelApi, QuectelApiError
from .const import CONF_EMAIL, CONF_PASSWORD, CONF_REGION, DEFAULT_REGION, DOMAIN
from .coordinator import OukitelCoordinator
from .tsl import parse_tsl

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["binary_sensor", "sensor", "switch", "select", "number"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    _LOGGER.info("wonderfree: setup starting for entry %s", entry.entry_id)
    session = aiohttp.ClientSession()
    region = entry.data.get(CONF_REGION, DEFAULT_REGION)
    api = QuectelApi(session, region=region)

    try:
        _LOGGER.info("wonderfree: logging in (region=%s, email=%s...)", region, entry.data[CONF_EMAIL][:3])
        await api.login(entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
        _LOGGER.info("wonderfree: login OK, token=%s...", (api.token or "")[:25])
    except QuectelApiError as err:
        await session.close()
        _LOGGER.error("wonderfree: authentication failed: %s", err)
        return False
    except Exception:
        await session.close()
        _LOGGER.exception("wonderfree: login raised unexpected exception")
        return False

    pk = entry.data["pk"]
    dk = entry.data["dk"]

    # Fetch TSL so entities can be created dynamically for any device model.
    tsl_properties = []
    try:
        _LOGGER.info("wonderfree: fetching TSL for pk=%s", pk)
        tsl_data = await api.get_tsl(pk)
        tsl_properties = parse_tsl(tsl_data)
        _LOGGER.info("wonderfree: TSL loaded: %d properties", len(tsl_properties))
    except Exception:
        _LOGGER.exception("wonderfree: TSL fetch failed (continuing with empty TSL)")

    coordinator = OukitelCoordinator(
        hass,
        api,
        pk=pk,
        dk=dk,
        device_name=entry.data.get("device_name", "Quectel Device"),
        product_name=entry.data.get("product_name", ""),
        serial_number=entry.data.get("sn", ""),
        tsl_properties=tsl_properties,
    )

    try:
        _LOGGER.info("wonderfree: initial HTTP poll (%d codes)", len(coordinator._poll_codes))
        await coordinator.async_config_entry_first_refresh()
        _LOGGER.info("wonderfree: initial poll done, %d data points", len(coordinator.data or {}))
    except Exception:
        _LOGGER.exception("wonderfree: initial poll failed (will rely on WebSocket push)")

    coordinator.start_websocket()
    _LOGGER.info("wonderfree: WebSocket task scheduled")
    # A silence watchdog inside the coordinator will nudge the device into
    # high-frequency reporting only if no MATTR push arrives in the first minute.

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _LOGGER.info("wonderfree: setup complete")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator: OukitelCoordinator = hass.data[DOMAIN].get(entry.entry_id)
    if coordinator:
        await coordinator.stop_websocket()

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if coordinator:
            await coordinator.api._session.close()
    return unload_ok
