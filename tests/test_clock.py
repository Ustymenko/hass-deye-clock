from datetime import datetime

import pytest

from custom_components.deye_clock.clock import ClockError, async_sync_clock, decode, encode

from .conftest import make_coordinator


@pytest.fixture(autouse=True)
async def noon(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Kyiv")
    freezer.move_to("2026-12-25T10:10:00+00:00")


def test_register_format():
    # Taken from a real SUN-6K-SG06LP1 that showed 2026-12-25 23:11:39.
    assert decode([6668, 6423, 2855]) == datetime(2026, 12, 25, 23, 11, 39)
    assert encode(datetime(2026, 12, 25, 23, 11, 39)) == [6668, 6423, 2855]


@pytest.mark.parametrize("off", [-107, 90, 3600, -3600])
async def test_corrects_the_clock(hass, off):
    coordinator = make_coordinator(off=off)
    result = await async_sync_clock(coordinator, 20)
    assert result.written
    assert result.found == pytest.approx(off, abs=1)
    assert abs(result.difference) <= 1
    assert len(coordinator.transport.writes) == 1
    assert coordinator.transport.disconnects == 0


async def test_small_difference_is_left_alone(hass):
    coordinator = make_coordinator(off=-8)
    result = await async_sync_clock(coordinator, 20)
    assert not result.written
    assert coordinator.transport.writes == []


async def test_uses_the_registers_of_the_model(hass):
    coordinator = make_coordinator(registers=(62, 63, 64), off=60)
    assert (await async_sync_clock(coordinator, 20)).written


@pytest.mark.parametrize("stale", [{1}, {2}, {1, 3}])
async def test_repeated_old_replies(hass, stale):
    coordinator = make_coordinator()
    coordinator.transport.stale_reads = stale
    result = await async_sync_clock(coordinator, 20)
    assert abs(result.difference) <= 1
    assert coordinator.transport.writes == []


async def test_disconnects_when_the_connection_is_not_kept(hass):
    coordinator = make_coordinator(keep_connected=False)
    await async_sync_clock(coordinator, 20)
    assert coordinator.transport.disconnects == 1


@pytest.mark.parametrize(
    ("change", "key", "writes"),
    [
        ({"off": -10800}, "too_far", 0),
        ({"garbage": True}, "unreadable", 0),
        ({"fail": True}, "no_connection", 0),
        ({"off": -107, "refuse": True}, "not_accepted", 1),
    ],
)
async def test_failures(hass, change, key, writes):
    coordinator = make_coordinator()
    for name, value in change.items():
        setattr(coordinator.transport, name, value)
    with pytest.raises(ClockError) as err:
        await async_sync_clock(coordinator, 20)
    assert err.value.translation_key == key
    assert len(coordinator.transport.writes) == writes
    assert not coordinator._session_lock.locked()


@pytest.mark.parametrize("registers", [(22, 23, 25), (22, 23)])
async def test_unknown_registers(hass, registers):
    with pytest.raises(ClockError) as err:
        await async_sync_clock(make_coordinator(registers=registers), 20)
    assert err.value.translation_key == "no_clock"


@pytest.mark.parametrize("now", ["2026-12-25T21:50:00+00:00", "2026-12-25T22:05:00+00:00"])
async def test_not_around_midnight(hass, freezer, now):
    freezer.move_to(now)
    coordinator = make_coordinator(off=-107)
    with pytest.raises(ClockError) as err:
        await async_sync_clock(coordinator, 20)
    assert err.value.translation_key == "near_midnight"
    assert coordinator.transport.writes == []


@pytest.mark.parametrize("missing", ["family", "transport", "_session_lock"])
async def test_changed_deye_local(hass, missing):
    coordinator = make_coordinator(off=-107)
    delattr(coordinator, missing)
    with pytest.raises(ClockError) as err:
        await async_sync_clock(coordinator, 20)
    assert err.value.translation_key == "incompatible"


async def test_changed_deye_local_transport(hass):
    coordinator = make_coordinator(off=-107)
    coordinator.transport.async_read = None
    with pytest.raises(ClockError) as err:
        await async_sync_clock(coordinator, 20)
    assert err.value.translation_key == "incompatible"
    assert not coordinator._session_lock.locked()
