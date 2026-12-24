"""Switch entities for Oukitel P2001."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BOOL_FALSE, BOOL_TRUE, DOMAIN, PROP_HIGH_FREQUENCY_REPORTING
from .coordinator import OukitelCoordinator
from .tsl import TslProperty


@dataclass(frozen=True)
class OukitelSwitchDescription(SwitchEntityDescription):
    property_code: str = ""


SWITCHES: tuple[OukitelSwitchDescription, ...] = (
    OukitelSwitchDescription(
        key="ac_switch",
        property_code="ac_switch",
        name="AC Output",
        icon="mdi:power-socket-eu",
    ),
    OukitelSwitchDescription(
        key="usb_switch",
        property_code="usb_switch",
        name="USB Output",
        icon="mdi:usb",
    ),
    OukitelSwitchDescription(
        key="dc_switch",
        property_code="dc_switch",
        name="DC Output",
        icon="mdi:car-electric",
    ),
)


# Outputs that can be kept on. Only USB was seen to switch itself off.
KEEP_ON_SWITCHES: tuple[OukitelSwitchDescription, ...] = (
    OukitelSwitchDescription(
        key="keep_usb_on",
        property_code="usb_switch",
        name="Keep USB On",
        icon="mdi:usb",
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OukitelCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list = [OukitelSwitch(coordinator, desc) for desc in SWITCHES]
    entities += [KeepOnSwitch(coordinator, desc) for desc in KEEP_ON_SWITCHES]
    if any(prop.code == PROP_HIGH_FREQUENCY_REPORTING for prop in coordinator.tsl_properties):
        entities.append(LiveUpdatesSwitch(coordinator))

    known = {desc.property_code for desc in SWITCHES}
    for prop in coordinator.tsl_properties:
        if prop.data_type == "BOOL" and prop.is_writable and prop.code not in known:
            entities.append(OukitelDynamicSwitch(coordinator, prop))

    async_add_entities(entities)


class OukitelSwitch(CoordinatorEntity[OukitelCoordinator], SwitchEntity):
    entity_description: OukitelSwitchDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OukitelCoordinator,
        description: OukitelSwitchDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        raw = self.coordinator.data.get(self.entity_description.property_code)
        if raw is None:
            return None
        return str(raw).lower() in ("true", "1", "on")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk,
            self.entity_description.property_code, BOOL_TRUE,
        )
        _push(self.coordinator, self.entity_description.property_code, BOOL_TRUE)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk,
            self.entity_description.property_code, BOOL_FALSE,
        )
        self.coordinator.set_keep_on(self.entity_description.property_code, False)
        _push(self.coordinator, self.entity_description.property_code, BOOL_FALSE)


class LiveUpdatesSwitch(CoordinatorEntity[OukitelCoordinator], SwitchEntity, RestoreEntity):
    """Keeps the device reporting all the time. A setting of this integration."""
    _attr_has_entity_name = True
    _attr_name = "Live Updates"
    _attr_icon = "mdi:update"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: OukitelCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_live_updates"
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_ON:
            await self.coordinator.set_live_updates(True)

    @property
    def is_on(self) -> bool:
        return self.coordinator.live_updates

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.set_live_updates(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.set_live_updates(False)
        self.async_write_ha_state()


class KeepOnSwitch(CoordinatorEntity[OukitelCoordinator], SwitchEntity, RestoreEntity):
    """Switches an output on again when the device turned it off. A setting of this integration."""
    entity_description: OukitelSwitchDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: OukitelCoordinator, description: OukitelSwitchDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{description.key}"
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_ON:
            self.coordinator.set_keep_on(self.entity_description.property_code, True)

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_kept_on(self.entity_description.property_code)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.set_keep_on(self.entity_description.property_code, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.set_keep_on(self.entity_description.property_code, False)


class OukitelDynamicSwitch(CoordinatorEntity[OukitelCoordinator], SwitchEntity):
    """Auto-generated switch for a writable BOOL TSL property."""
    _attr_has_entity_name = True

    def __init__(self, coordinator: OukitelCoordinator, prop: TslProperty) -> None:
        super().__init__(coordinator)
        self._code = prop.code
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{prop.code}"
        self._attr_name = prop.name
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        raw = self.coordinator.data.get(self._code)
        if raw is None:
            return None
        return str(raw).lower() in ("true", "1", "on")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk, self._code, BOOL_TRUE
        )
        _push(self.coordinator, self._code, BOOL_TRUE)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk, self._code, BOOL_FALSE
        )
        _push(self.coordinator, self._code, BOOL_FALSE)


def _push(coordinator: OukitelCoordinator, code: str, value: str) -> None:
    updated = dict(coordinator.data or {})
    updated[code] = value
    coordinator.async_set_updated_data(updated)
