"""Number entities for Oukitel P2001."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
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
    entities: list = [OukitelChargingLimit(coordinator)]

    # Add generic number sliders for writable INT/FLOAT TSL properties with a defined range,
    # excluding the one already hardcoded above and any BOOL properties (those become switches).
    known_codes = {"ac_charging_limit"}
    for prop in coordinator.tsl_properties:
        if (prop.data_type in ("INT", "FLOAT")
                and prop.is_writable
                and prop.min_val is not None
                and prop.max_val is not None
                and prop.code not in known_codes):
            entities.append(OukitelDynamicNumber(coordinator, prop))

    async_add_entities(entities)


class OukitelChargingLimit(CoordinatorEntity[OukitelCoordinator], NumberEntity):
    _attr_has_entity_name = True
    # Percentage of the highest charging power, not a battery level
    _attr_name = "AC Charging Power Limit"
    _attr_icon = "mdi:speedometer"
    _attr_native_min_value = 30
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: OukitelCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_ac_charging_limit"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float | None:
        raw = self.coordinator.data.get("ac_charging_limit")
        if raw is None:
            return None
        try:
            return float(raw)
        except (ValueError, TypeError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        str_value = str(int(value))
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk, "ac_charging_limit", str_value,
        )
        _push(self.coordinator, "ac_charging_limit", str_value)


class OukitelDynamicNumber(CoordinatorEntity[OukitelCoordinator], NumberEntity):
    """Auto-generated number slider for a writable INT/FLOAT TSL property with a range."""
    _attr_has_entity_name = True
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: OukitelCoordinator, prop: TslProperty) -> None:
        super().__init__(coordinator)
        self._code = prop.code
        self._is_int = prop.data_type == "INT"
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{prop.code}"
        self._attr_name = prop.name
        self._attr_native_min_value = prop.min_val
        self._attr_native_max_value = prop.max_val
        self._attr_native_step = prop.step or (1 if self._is_int else 0.1)
        self._attr_native_unit_of_measurement = prop.unit
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float | None:
        raw = self.coordinator.data.get(self._code)
        if raw is None:
            return None
        try:
            return float(raw)
        except (ValueError, TypeError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        str_value = str(int(value)) if self._is_int else str(value)
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk, self._code, str_value
        )
        _push(self.coordinator, self._code, str_value)


def _push(coordinator: OukitelCoordinator, code: str, value: str) -> None:
    updated = dict(coordinator.data or {})
    updated[code] = value
    coordinator.async_set_updated_data(updated)
