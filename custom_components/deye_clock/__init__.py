"""Deye Clock: keeps the clock of a Deye inverter right, through Deye Local."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .const import CONF_SOURCE_ENTRY, DOMAIN
from .manager import ClockManager

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]

type DeyeClockConfigEntry = ConfigEntry[ClockManager]


async def async_setup_entry(hass: HomeAssistant, entry: DeyeClockConfigEntry) -> bool:
    if hass.config_entries.async_get_entry(entry.data[CONF_SOURCE_ENTRY]) is None:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="source_removed")
    entry.runtime_data = ClockManager(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.runtime_data.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DeyeClockConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
