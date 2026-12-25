"""Decides when to check the clock and keeps the last result."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .clock import ClockError, SyncResult, async_sync_clock
from .const import (
    CONF_MAX_DRIFT,
    CONF_SOURCE_ENTRY,
    CONF_TIME,
    DEFAULT_MAX_DRIFT,
    DEFAULT_TIME,
    DOMAIN,
    MAX_ATTEMPTS,
    RETRY_DELAY,
    STARTUP_DELAY,
)

_LOGGER = logging.getLogger(__name__)


class ClockManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.result: SyncResult | None = None
        self.last_checked: datetime | None = None
        self.last_set: datetime | None = None
        self._max_drift = entry.options.get(CONF_MAX_DRIFT, DEFAULT_MAX_DRIFT)
        self._utc_offset = dt_util.now().utcoffset()
        self._listeners: set[CALLBACK_TYPE] = set()
        self._lock = asyncio.Lock()
        self._cancel_timer: CALLBACK_TYPE | None = None
        self._issue_id = f"sync_failed_{entry.entry_id}"

    @callback
    def async_start(self) -> None:
        at = dt_util.parse_time(self.entry.options.get(CONF_TIME, DEFAULT_TIME))
        assert at is not None
        for unsubscribe in (
            async_track_time_change(self.hass, self._daily, at.hour, at.minute, at.second),
            async_track_time_change(self.hass, self._minute, second=0),
            # Home Assistant may have been off when the clocks changed.
            async_at_started(self.hass, self._started),
        ):
            self.entry.async_on_unload(unsubscribe)
        self.entry.async_on_unload(self._stop)

    @callback
    def _stop(self) -> None:
        self._clear_timer()
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    async def async_sync(self) -> None:
        """Check the clock now. Raises ClockError."""
        async with self._lock:
            source = self.hass.config_entries.async_get_entry(self.entry.data[CONF_SOURCE_ENTRY])
            if source is None or source.state is not ConfigEntryState.LOADED:
                raise ClockError("not_loaded")
            self.result = await async_sync_clock(source.runtime_data, self._max_drift)
            self.last_checked = dt_util.utcnow()
            if self.result.written:
                self.last_set = self.last_checked
                _LOGGER.info("Inverter clock corrected, it was off by %.0f s", self.result.found)
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        for listener in list(self._listeners):
            listener()

    async def _started(self, _hass: HomeAssistant) -> None:
        self._schedule(STARTUP_DELAY, 1)

    async def _daily(self, _now: datetime) -> None:
        await self._run(1)

    async def _minute(self, _now: datetime) -> None:
        offset = dt_util.now().utcoffset()
        if offset != self._utc_offset:
            self._utc_offset = offset
            await self._run(1)

    async def _run(self, attempt: int) -> None:
        self._clear_timer()
        try:
            await self.async_sync()
        except ClockError as err:
            _LOGGER.debug("Clock check failed, attempt %d: %s", attempt, err)
            if attempt < MAX_ATTEMPTS:
                self._schedule(RETRY_DELAY, attempt + 1)
                return
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="sync_failed",
                translation_placeholders={"error": str(err)},
            )

    @callback
    def _schedule(self, delay: float, attempt: int) -> None:
        self._clear_timer()

        async def fire(_now: datetime) -> None:
            self._cancel_timer = None
            await self._run(attempt)

        self._cancel_timer = async_call_later(self.hass, delay, fire)

    @callback
    def _clear_timer(self) -> None:
        cancel: Callable[[], None] | None = self._cancel_timer
        self._cancel_timer = None
        if cancel is not None:
            cancel()
