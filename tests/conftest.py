"""A Deye Local entry with a simulated inverter behind it."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.deye_clock import clock
from custom_components.deye_clock.const import CONF_SOURCE_ENTRY, DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:FF"


class FakeTransport:
    """Stands in for DeyeTransport. ``off`` is how far the clock is off, in seconds."""

    def __init__(self, first: int, off: float) -> None:
        self.first = first
        self.off = off
        self.writes: list[list[int]] = []
        self.reads = 0
        self.disconnects = 0
        self.fail = False
        self.garbage = False
        self.refuse = False
        self.stale_reads: set[int] = set()

    async def async_connect(self) -> None:
        if self.fail:
            raise OSError("logger not found")

    async def async_disconnect(self) -> None:
        self.disconnects += 1

    async def async_read(self, start: int, count: int) -> list[int]:
        assert (start, count) == (self.first, 3)
        self.reads += 1
        if self.garbage:
            return [0, 0, 0]
        age = 107 if self.reads in self.stale_reads else 0
        return clock.encode(clock.local_now() + timedelta(seconds=self.off - age))

    async def async_write(self, start: int, values: list[int]) -> None:
        assert start == self.first
        assert len(values) == 3
        self.writes.append(values)
        if not self.refuse:
            self.off = (clock.decode(values) - clock.local_now()).total_seconds()


def make_coordinator(registers=(22, 23, 24), off: float = 0.0, keep_connected: bool = True):
    return SimpleNamespace(
        family=SimpleNamespace(
            sensors=[
                SimpleNamespace(key="fault", registers=(103,)),
                SimpleNamespace(key="inverter_clock", registers=registers),
            ]
        ),
        transport=FakeTransport(registers[0], off),
        keep_connected=keep_connected,
        _session_lock=asyncio.Lock(),
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch):
    monkeypatch.setattr(clock, "READ_PAUSE", 0)
    monkeypatch.setattr(clock, "SETTLE_TIME", 0)


@pytest.fixture
async def source(hass):
    await hass.config.async_set_time_zone("Europe/Kyiv")
    entry = MockConfigEntry(domain="deye_local", title="Deye", data={"address": ADDRESS})
    entry.add_to_hass(hass)
    entry.runtime_data = make_coordinator()
    entry.mock_state(hass, ConfigEntryState.LOADED)
    return entry


@pytest.fixture
def clock_entry(hass, source):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Deye",
        unique_id=source.entry_id,
        data={CONF_SOURCE_ENTRY: source.entry_id},
    )
    entry.add_to_hass(hass)
    return entry
