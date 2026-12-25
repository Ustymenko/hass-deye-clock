"""Sensor with the difference between the inverter clock and Home Assistant."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DeyeClockConfigEntry
from .entity import DeyeClockEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DeyeClockConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([ClockDifferenceSensor(entry.runtime_data, "clock_difference")])


class ClockDifferenceSensor(DeyeClockEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.manager.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> float | None:
        result = self.manager.result
        return None if result is None else round(result.difference, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        result = self.manager.result
        return {
            "found": None if result is None else round(result.found, 1),
            "last_checked": self.manager.last_checked,
            "last_set": self.manager.last_set,
        }
