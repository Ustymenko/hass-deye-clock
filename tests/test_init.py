from datetime import timedelta

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.deye_clock.const import (
    CONF_MAX_DRIFT,
    CONF_SOURCE_ENTRY,
    CONF_TIME,
    DOMAIN,
    MAX_ATTEMPTS,
)

from .conftest import ADDRESS


async def tick(hass, freezer, to):
    """Move the time in one step and run what is due then."""
    if isinstance(to, timedelta):
        freezer.tick(to)
    else:
        freezer.move_to(to)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def entity_id(hass, entry, platform, key):
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert found
    return found


async def test_flow(hass, source):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SOURCE_ENTRY: source.entry_id}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["reason"] == "already_configured"


async def test_flow_without_deye_local(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["reason"] == "no_inverter"


async def test_options_change_the_time(hass, source, clock_entry, freezer):
    freezer.move_to("2026-12-25T06:00:00+00:00")
    await setup(hass, clock_entry)
    result = await hass.config_entries.options.async_init(clock_entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TIME: "12:30:00", CONF_MAX_DRIFT: 60}
    )
    await hass.async_block_till_done()
    await tick(hass, freezer, timedelta(minutes=5))
    transport = source.runtime_data.transport
    transport.off = -45
    before = transport.reads
    await tick(hass, freezer, "2026-12-25T08:10:00+00:00")
    assert transport.reads == before
    await tick(hass, freezer, "2026-12-25T10:30:00+00:00")
    assert transport.reads > before
    assert transport.writes == []


async def test_button_sensor_and_device(hass, source, clock_entry, freezer):
    freezer.move_to("2026-12-25T10:00:00+00:00")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("deye_local", "x")},
        connections={(dr.CONNECTION_BLUETOOTH, ADDRESS)},
        name="Deye inverter",
    )
    source.runtime_data.transport.off = -107
    await setup(hass, clock_entry)
    sensor = entity_id(hass, clock_entry, "sensor", "clock_difference")
    button = entity_id(hass, clock_entry, "button", "sync_clock")
    assert er.async_get(hass).async_get(sensor).device_id == device.id
    assert dr.async_get(hass).async_get(device.id).name == "Deye inverter"
    assert hass.states.get(sensor).state == "unknown"

    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    state = hass.states.get(sensor)
    assert abs(float(state.state)) <= 1
    assert state.attributes["found"] == pytest.approx(-107, abs=1)
    assert state.attributes["last_set"] is not None

    source.mock_state(hass, ConfigEntryState.NOT_LOADED)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)


async def test_checks_after_start_and_daily(hass, source, clock_entry, freezer):
    freezer.move_to("2026-12-25T06:00:00+00:00")
    transport = source.runtime_data.transport
    transport.off = -107
    await setup(hass, clock_entry)
    assert transport.reads == 0
    await tick(hass, freezer, timedelta(minutes=3))
    assert len(transport.writes) == 1

    transport.off = 40
    await tick(hass, freezer, "2026-12-25T08:09:00+00:00")
    assert len(transport.writes) == 1
    await tick(hass, freezer, "2026-12-25T08:10:00+00:00")
    assert len(transport.writes) == 2


@pytest.mark.parametrize(
    ("before", "after", "off"),
    [
        ("2027-03-28T00:59:00+00:00", "2027-03-28T01:00:00+00:00", -3600),
        ("2027-10-31T00:59:00+00:00", "2027-10-31T01:00:00+00:00", 3600),
    ],
)
async def test_daylight_saving(hass, source, clock_entry, freezer, before, after, off):
    freezer.move_to("2027-03-27T12:00:00+00:00" if off < 0 else "2027-10-30T12:00:00+00:00")
    await setup(hass, clock_entry)
    await tick(hass, freezer, timedelta(minutes=3))
    transport = source.runtime_data.transport
    await tick(hass, freezer, before)
    assert transport.writes == []
    transport.off = off  # the inverter goes on as if nothing had happened
    await tick(hass, freezer, after)
    assert len(transport.writes) == 1
    assert abs(transport.off) <= 1


@pytest.mark.parametrize("day", ["2027-03-28", "2027-10-31"])
async def test_zone_without_daylight_saving(hass, source, clock_entry, freezer, day):
    """Where the clocks never change, only the daily check is left."""
    await hass.config.async_set_time_zone("Asia/Tashkent")  # UTC+5 all year
    freezer.move_to(f"{day}T00:00:00+00:00")
    await setup(hass, clock_entry)
    await tick(hass, freezer, timedelta(minutes=3))
    transport = source.runtime_data.transport
    transport.off = -40
    before = transport.reads
    # The moment the clocks change in Europe.
    await tick(hass, freezer, f"{day}T00:59:00+00:00")
    await tick(hass, freezer, f"{day}T01:00:00+00:00")
    assert transport.reads == before
    # 10:10 in Tashkent.
    await tick(hass, freezer, f"{day}T05:10:00+00:00")
    assert len(transport.writes) == 1
    assert abs(transport.off) <= 1


async def test_retries_then_reports_then_clears(hass, source, clock_entry, freezer):
    freezer.move_to("2026-12-25T06:00:00+00:00")
    transport = source.runtime_data.transport
    transport.fail = True
    await setup(hass, clock_entry)
    issues = ir.async_get(hass)
    issue = (DOMAIN, f"sync_failed_{clock_entry.entry_id}")
    await tick(hass, freezer, timedelta(minutes=2, seconds=1))
    for _ in range(MAX_ATTEMPTS - 1):
        assert issues.async_get_issue(*issue) is None
        await tick(hass, freezer, timedelta(minutes=5, seconds=1))
    assert issues.async_get_issue(*issue) is not None
    failed = transport.disconnects
    assert failed == MAX_ATTEMPTS
    await tick(hass, freezer, timedelta(minutes=6))
    assert transport.disconnects == failed

    transport.fail = False
    await tick(hass, freezer, "2026-12-25T08:10:00+00:00")
    assert issues.async_get_issue(*issue) is None


async def test_unload_stops_everything(hass, source, clock_entry, freezer):
    freezer.move_to("2026-12-25T06:00:00+00:00")
    await setup(hass, clock_entry)
    assert await hass.config_entries.async_unload(clock_entry.entry_id)
    await tick(hass, freezer, timedelta(minutes=3))
    await tick(hass, freezer, "2026-12-25T08:10:00+00:00")
    assert source.runtime_data.transport.reads == 0


async def test_deye_local_removed(hass, source, clock_entry):
    await hass.config_entries.async_remove(source.entry_id)
    assert not await hass.config_entries.async_setup(clock_entry.entry_id)
    assert clock_entry.state is ConfigEntryState.SETUP_ERROR
