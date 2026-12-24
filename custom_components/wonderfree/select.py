"""Select entities for Oukitel P2001."""
from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PROP_HIGH_FREQUENCY_REPORTING
from .coordinator import OukitelCoordinator
from .tsl import TslProperty


@dataclass(frozen=True)
class OukitelSelectDescription(SelectEntityDescription):
    property_code: str = ""
    option_map: dict[str, str] = field(default_factory=dict)   # value → label
    reverse_map: dict[str, str] = field(default_factory=dict)  # label → value


SELECTS: tuple[OukitelSelectDescription, ...] = (
    OukitelSelectDescription(
        key="ACvoltage_Switchover",
        property_code="ACvoltage_Switchover",
        name="AC Output Voltage",
        icon="mdi:sine-wave",
        option_map={"100": "100 V", "110": "110 V", "120": "120 V",
                    "220": "220 V", "230": "230 V", "240": "240 V"},
        reverse_map={"100 V": "100", "110 V": "110", "120 V": "120",
                     "220 V": "220", "230 V": "230", "240 V": "240"},
    ),
    OukitelSelectDescription(
        key="Frequency_Switchover",
        property_code="Frequency_Switchover",
        name="AC Output Frequency",
        icon="mdi:sine-wave",
        option_map={"0": "50 Hz", "1": "60 Hz"},
        reverse_map={"50 Hz": "0", "60 Hz": "1"},
    ),
    OukitelSelectDescription(
        key=PROP_HIGH_FREQUENCY_REPORTING,
        property_code=PROP_HIGH_FREQUENCY_REPORTING,
        name="Fast Reporting",
        icon="mdi:update",
        entity_category=EntityCategory.CONFIG,
        option_map={"0": "Off", "1": "LAN", "2": "WiFi", "3": "LAN + WiFi"},
        reverse_map={"Off": "0", "LAN": "1", "WiFi": "2", "LAN + WiFi": "3"},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OukitelCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list = [OukitelSelect(coordinator, desc) for desc in SELECTS]

    known = {desc.property_code for desc in SELECTS}
    for prop in coordinator.tsl_properties:
        if prop.data_type == "ENUM" and prop.is_writable and prop.enum_specs and prop.code not in known:
            entities.append(OukitelDynamicSelect(coordinator, prop))

    async_add_entities(entities)


class OukitelSelect(CoordinatorEntity[OukitelCoordinator], SelectEntity):
    entity_description: OukitelSelectDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OukitelCoordinator,
        description: OukitelSelectDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{description.key}"
        self._attr_options = list(description.option_map.values())
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str | None:
        raw = self.coordinator.data.get(self.entity_description.property_code)
        if raw is None:
            return None
        return self.entity_description.option_map.get(str(raw))

    async def async_select_option(self, option: str) -> None:
        value = self.entity_description.reverse_map.get(option)
        if value is None:
            return
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk,
            self.entity_description.property_code, value,
        )
        _push(self.coordinator, self.entity_description.property_code, value)


class OukitelDynamicSelect(CoordinatorEntity[OukitelCoordinator], SelectEntity):
    """Auto-generated select for a writable ENUM TSL property."""
    _attr_has_entity_name = True

    def __init__(self, coordinator: OukitelCoordinator, prop: TslProperty) -> None:
        super().__init__(coordinator)
        self._code = prop.code
        self._option_map = {s["value"]: s["name"] for s in (prop.enum_specs or [])}
        self._reverse_map = {v: k for k, v in self._option_map.items()}
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{prop.code}"
        self._attr_name = prop.name
        self._attr_options = list(self._option_map.values())
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str | None:
        raw = self.coordinator.data.get(self._code)
        if raw is None:
            return None
        return self._option_map.get(str(raw))

    async def async_select_option(self, option: str) -> None:
        value = self._reverse_map.get(option)
        if value is None:
            return
        await self.coordinator.api.set_property(
            self.coordinator.pk, self.coordinator.dk, self._code, value
        )
        _push(self.coordinator, self._code, value)


def _push(coordinator: OukitelCoordinator, code: str, value: str) -> None:
    updated = dict(coordinator.data or {})
    updated[code] = value
    coordinator.async_set_updated_data(updated)
