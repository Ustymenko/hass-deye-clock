"""Base entity: sits on the inverter's own device page."""

from __future__ import annotations

from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity import Entity

from .const import CONF_SOURCE_ENTRY
from .manager import ClockManager


class DeyeClockEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: ClockManager, key: str) -> None:
        self.manager = manager
        self._attr_translation_key = key
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self.device_entry = _inverter_device(manager)


def _inverter_device(manager: ClockManager) -> dr.DeviceEntry | None:
    """Find the device Deye Local made for the inverter, not for a battery module."""
    source = manager.hass.config_entries.async_get_entry(manager.entry.data[CONF_SOURCE_ENTRY])
    if source is None:
        return None
    connection = (dr.CONNECTION_BLUETOOTH, source.data.get(CONF_ADDRESS))
    devices = dr.async_entries_for_config_entry(dr.async_get(manager.hass), source.entry_id)
    return next((device for device in devices if connection in device.connections), None)
