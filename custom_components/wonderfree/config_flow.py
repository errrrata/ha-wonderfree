"""Config flow for Oukitel P2001."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.core import HomeAssistant

from .api import QuectelApi, QuectelApiError
from .const import CONF_EMAIL, CONF_PASSWORD, CONF_REGION, DEFAULT_REGION, DOMAIN, REGIONS

_LOGGER = logging.getLogger(__name__)

REGION_OPTIONS = {key: cfg["label"] for key, cfg in REGIONS.items()}

STEP_CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_REGION, default=DEFAULT_REGION): vol.In(REGION_OPTIONS),
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


class OukitelConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._region: str = DEFAULT_REGION
        self._email: str = ""
        self._password: str = ""
        self._devices: list[dict] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            self._region = user_input[CONF_REGION]
            self._email = user_input[CONF_EMAIL]
            self._password = user_input[CONF_PASSWORD]

            session = aiohttp.ClientSession()
            try:
                api = QuectelApi(session, region=self._region)
                await api.login(self._email, self._password)
                self._devices = await api.get_device_list()
            except QuectelApiError as err:
                _LOGGER.warning("Config flow error: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during config flow")
                errors["base"] = "unknown"
            else:
                if not self._devices:
                    errors["base"] = "no_devices"
                elif len(self._devices) == 1:
                    return await self._create_entry(self._devices[0])
                else:
                    return await self.async_step_pick_device()
            finally:
                await session.close()

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_CREDENTIALS_SCHEMA,
            errors=errors,
        )

    async def async_step_pick_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            chosen_dk = user_input["device"]
            device = next((d for d in self._devices if _dk(d) == chosen_dk), None)
            if device:
                return await self._create_entry(device)

        device_options = {
            _dk(d): f"{d.get('deviceName') or d.get('name') or _dk(d)}  [{_pk(d)} / {_dk(d)}]"
            for d in self._devices
        }
        return self.async_show_form(
            step_id="pick_device",
            data_schema=vol.Schema({vol.Required("device"): vol.In(device_options)}),
        )

    async def _create_entry(self, device: dict) -> ConfigFlowResult:
        pk = _pk(device)
        dk = _dk(device)
        name = device.get("deviceName") or device.get("name") or "Quectel Device"

        await self.async_set_unique_id(f"{pk}_{dk}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name,
            data={
                CONF_REGION: self._region,
                CONF_EMAIL: self._email,
                CONF_PASSWORD: self._password,
                "pk": pk,
                "dk": dk,
                "device_name": name,
                "product_name": device.get("productName") or "",
                "sn": device.get("sn") or "",
            },
        )


def _pk(device: dict) -> str:
    return device.get("productKey") or device.get("pk") or ""

def _dk(device: dict) -> str:
    return device.get("deviceKey") or device.get("dk") or ""
