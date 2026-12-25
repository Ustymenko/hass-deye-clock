"""Button that checks the inverter clock at once."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DeyeClockConfigEntry
from .entity import DeyeClockEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DeyeClockConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([SyncClockButton(entry.runtime_data, "sync_clock")])


class SyncClockButton(DeyeClockEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.manager.async_sync()
