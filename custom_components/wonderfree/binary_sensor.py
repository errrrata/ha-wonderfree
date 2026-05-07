"""Binary sensor entities for Oukitel P2001."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OukitelCoordinator
from .tsl import TslProperty


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OukitelCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list = [OukitelOnBattery(coordinator)]

    # Add read-only BOOL TSL properties as binary sensors (writable BOOL → switch instead).
    known_codes = {"ac_switch", "usb_switch", "dc_switch"}  # already handled as switches
    for prop in coordinator.tsl_properties:
        if prop.data_type == "BOOL" and not prop.is_writable and prop.code not in known_codes:
            entities.append(OukitelDynamicBinarySensor(coordinator, prop))

    async_add_entities(entities)


class OukitelOnBattery(CoordinatorEntity[OukitelCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "External Power"
    _attr_icon = "mdi:transmission-tower"
    _attr_device_class = BinarySensorDeviceClass.POWER

    def __init__(self, coordinator: OukitelCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_on_battery"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        raw = self.coordinator.data.get("total_input_power")
        if raw is None:
            return None
        try:
            return float(raw) != 0
        except (ValueError, TypeError):
            return None


class OukitelDynamicBinarySensor(CoordinatorEntity[OukitelCoordinator], BinarySensorEntity):
    """Auto-generated binary sensor for a read-only BOOL TSL property."""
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
