"""Sensor entities for Oukitel P2001."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OukitelCoordinator
from .tsl import TslProperty


@dataclass(frozen=True)
class OukitelSensorDescription(SensorEntityDescription):
    property_code: str = ""


SENSORS: tuple[OukitelSensorDescription, ...] = (
    # Battery
    OukitelSensorDescription(
        key="battery_percentage",
        property_code="battery_percentage",
        name="Battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    OukitelSensorDescription(
        key="remain_time",
        property_code="remain_time",
        name="Remaining Discharge Time",
        icon="mdi:battery-clock",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    OukitelSensorDescription(
        key="remain_charging_time",
        property_code="remain_charging_time",
        name="Remaining Charge Time",
        icon="mdi:battery-charging-clock",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    # Input power
    OukitelSensorDescription(
        key="total_input_power",
        property_code="total_input_power",
        name="Total Input Power",
        icon="mdi:transmission-tower-import",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="ac_input",
        property_code="ac_input",
        name="AC Charging Power",
        icon="mdi:power-plug",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="dc_input",
        property_code="dc_input",
        name="DC Charging Power",
        icon="mdi:solar-power-variant",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    # Output power — total and per-port
    OukitelSensorDescription(
        key="total_output_power",
        property_code="total_output_power",
        name="Total Output Power",
        icon="mdi:transmission-tower-export",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="ac_data.ac1_output",
        property_code="ac_data.ac1_output",
        name="AC Output Power",
        icon="mdi:power-socket-eu",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="dc_data.car1_output",
        property_code="dc_data.car1_output",
        name="DC Output Power",
        icon="mdi:car-electric",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="typec_data.Typec1_output",
        property_code="typec_data.Typec1_output",
        name="USB-C 1 Power",
        icon="mdi:usb-c-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="typec_data.Typec2_output",
        property_code="typec_data.Typec2_output",
        name="USB-C 2 Power",
        icon="mdi:usb-c-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="typec_data.Typec3_output",
        property_code="typec_data.Typec3_output",
        name="USB-C 3 Power",
        icon="mdi:usb-c-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="typec_data.Typec4_output",
        property_code="typec_data.Typec4_output",
        name="USB-C 4 Power",
        icon="mdi:usb-c-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="usb_data.USB_QC1_output",
        property_code="usb_data.USB_QC1_output",
        name="USB-A 1 Power",
        icon="mdi:usb-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    OukitelSensorDescription(
        key="usb_data.USB_QC2_output",
        property_code="usb_data.USB_QC2_output",
        name="USB-A 2 Power",
        icon="mdi:usb-port",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    # Environment / info
    OukitelSensorDescription(
        key="temp",
        property_code="temp",
        name="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    OukitelSensorDescription(
        key="AC_Version",
        property_code="AC_Version",
        name="Inverter Firmware",
        icon="mdi:chip",
        entity_registry_enabled_default=False,
    ),
    OukitelSensorDescription(
        key="BMS_Version",
        property_code="BMS_Version",
        name="BMS Firmware",
        icon="mdi:chip",
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OukitelCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list = [OukitelSensor(coordinator, desc) for desc in SENSORS]

    # Add generic sensors for TSL properties not covered by hardcoded descriptions.
    known = {desc.property_code for desc in SENSORS}
    registry = er.async_get(hass)
    for prop in coordinator.tsl_properties:
        if prop.has_control:
            # Versions before 1.1.4 also made a sensor of it
            unique_id = f"{coordinator.pk}_{coordinator.dk}_{prop.code}"
            if entity_id := registry.async_get_entity_id("sensor", DOMAIN, unique_id):
                registry.async_remove(entity_id)
            continue
        if prop.data_type in ("INT", "FLOAT", "TEXT", "ENUM") and prop.is_readable:
            if prop.code not in known:
                entities.append(OukitelDynamicSensor(coordinator, prop))
        elif prop.data_type == "STRUCT":
            for sub in prop.struct_specs:
                if sub.data_type == "BOOL":
                    continue  # These repeat the switches
                sub_code = f"{prop.code}.{sub.code}"
                # Devices do not send every value in their schema
                if sub_code not in known and sub_code in coordinator.data:
                    entities.append(OukitelDynamicStructSensor(coordinator, prop.code, sub))

    async_add_entities(entities)


class OukitelSensor(CoordinatorEntity[OukitelCoordinator], SensorEntity):
    entity_description: OukitelSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OukitelCoordinator,
        description: OukitelSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float | int | str | None:
        data = self.coordinator.data
        code = self.entity_description.property_code

        # The device sends one number for both: time to full when charging, else time to empty
        if code in ("remain_time", "remain_charging_time") and (
            not self.coordinator.remaining_time_settled
            or self.coordinator.charging != (code == "remain_charging_time")
        ):
            return None

        raw = data.get(code)
        if raw is None:
            return None
        if self.native_unit_of_measurement in (
            UnitOfPower.WATT, PERCENTAGE,
            UnitOfTemperature.CELSIUS, UnitOfTime.MINUTES,
        ):
            try:
                f = float(raw)
                return int(f) if f == int(f) else f
            except (ValueError, TypeError):
                return None
        return raw


class OukitelDynamicSensor(CoordinatorEntity[OukitelCoordinator], SensorEntity):
    """Auto-generated sensor for a TSL property not covered by a hardcoded description."""
    _attr_has_entity_name = True

    def __init__(self, coordinator: OukitelCoordinator, prop: TslProperty) -> None:
        super().__init__(coordinator)
        self._code = prop.code
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{prop.code}"
        self._attr_name = prop.name
        self._attr_native_unit_of_measurement = prop.unit
        self._attr_device_info = coordinator.device_info
        if prop.data_type in ("INT", "FLOAT"):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | int | str | None:
        raw = self.coordinator.data.get(self._code)
        if raw is None:
            return None
        try:
            f = float(raw)
            return int(f) if f == int(f) else f
        except (ValueError, TypeError):
            return raw


class OukitelDynamicStructSensor(CoordinatorEntity[OukitelCoordinator], SensorEntity):
    """Auto-generated sensor for a single sub-property inside a STRUCT TSL property."""
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: OukitelCoordinator, struct_code: str, sub: TslProperty
    ) -> None:
        super().__init__(coordinator)
        self._code = f"{struct_code}.{sub.code}"
        self._attr_unique_id = f"{coordinator.pk}_{coordinator.dk}_{self._code}"
        self._attr_name = sub.name
        self._attr_native_unit_of_measurement = sub.unit
        self._attr_device_info = coordinator.device_info
        if sub.data_type in ("INT", "FLOAT"):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | int | str | None:
        raw = self.coordinator.data.get(self._code)
        if raw is None:
            return None
        try:
            f = float(raw)
            return int(f) if f == int(f) else f
        except (ValueError, TypeError):
            return raw
