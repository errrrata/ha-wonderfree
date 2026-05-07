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
    session = aiohttp.ClientSession()
    region = entry.data.get(CONF_REGION, DEFAULT_REGION)
    api = QuectelApi(session, region=region)

    try:
        await api.login(entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
    except QuectelApiError as err:
        await session.close()
        _LOGGER.error("Failed to authenticate: %s", err)
        return False

    pk = entry.data["pk"]
    dk = entry.data["dk"]

    # Fetch TSL so entities can be created dynamically for any device model.
    tsl_properties = []
    try:
        tsl_data = await api.get_tsl(pk)
        tsl_properties = parse_tsl(tsl_data)
        _LOGGER.debug("TSL loaded: %d properties for pk=%s", len(tsl_properties), pk)
    except Exception as err:
        _LOGGER.warning("Could not fetch TSL for pk=%s, falling back to static config: %s", pk, err)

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

    await coordinator.async_config_entry_first_refresh()
    coordinator.start_websocket()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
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
