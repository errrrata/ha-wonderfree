"""Oukitel P2001 Plus integration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CLOUD_ERRORS, QuectelApi
from .const import CONF_EMAIL, CONF_PASSWORD, CONF_REGION, DEFAULT_REGION, DOMAIN
from .coordinator import OukitelCoordinator
from .tsl import parse_tsl

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["binary_sensor", "sensor", "switch", "select", "number"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    pk = entry.data["pk"]
    dk = entry.data["dk"]
    if entry.unique_id is None:
        # Versions before 1.1.4 did not save it
        hass.config_entries.async_update_entry(entry, unique_id=f"{pk}_{dk}")

    api = QuectelApi(async_get_clientsession(hass), region=entry.data.get(CONF_REGION, DEFAULT_REGION))
    try:
        await api.login(entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
        # Entities are created from the TSL, for any device model
        tsl_properties = parse_tsl(await api.get_tsl(pk))
    except CLOUD_ERRORS as err:
        # Home Assistant tries again later
        raise ConfigEntryNotReady(f"Cannot connect to the Wonderfree cloud: {err!r}") from err
    _LOGGER.debug("Logged in, device has %d properties", len(tsl_properties))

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
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator: OukitelCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.stop_websocket()
    return unload_ok
