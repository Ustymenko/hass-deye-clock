"""Read and set the inverter clock through the Deye Local connection."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import ACCEPTED_DRIFT, DOMAIN, MAX_CORRECTION, MIDNIGHT_MARGIN

READ_ATTEMPTS = 6
READ_PAUSE = 3  # seconds
SETTLE_TIME = 2  # seconds


class ClockError(HomeAssistantError):
    """The clock could not be checked or set."""

    def __init__(self, key: str, **placeholders: str) -> None:
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders=placeholders or None,
        )


@dataclass(frozen=True)
class SyncResult:
    """Differences are inverter time minus Home Assistant time, in seconds."""

    found: float
    difference: float
    written: bool


def decode(words: Sequence[int]) -> datetime:
    """Year and month, day and hour, minute and second: one byte each."""
    a, b, c = words
    return datetime(2000 + (a >> 8), a & 0xFF, b >> 8, b & 0xFF, c >> 8, c & 0xFF)


def encode(value: datetime) -> list[int]:
    return [
        (value.year - 2000) << 8 | value.month,
        value.day << 8 | value.hour,
        value.minute << 8 | value.second,
    ]


def local_now() -> datetime:
    """Wall clock time, which is what the inverter keeps."""
    return dt_util.now().replace(tzinfo=None)


def near_midnight(value: datetime) -> bool:
    midnight = value.replace(hour=0, minute=0, second=0, microsecond=0)
    return min(value - midnight, midnight + timedelta(days=1) - value) < MIDNIGHT_MARGIN


def clock_register(coordinator: Any) -> int:
    """First of the three clock registers, as Deye Local knows them for this model."""
    for sensor in coordinator.family.sensors:
        if sensor.key == "inverter_clock":
            first = sensor.registers[0]
            if tuple(sensor.registers) == (first, first + 1, first + 2):
                return first
    raise ClockError("no_clock")


async def _async_difference(transport: Any, register: int) -> float:
    """Return the difference once two reads in a row agree on it.

    Some loggers repeat an old reply now and then, so one read is not enough.
    """
    previous: float | None = None
    for attempt in range(READ_ATTEMPTS):
        if attempt:
            await asyncio.sleep(READ_PAUSE)
        words = await transport.async_read(register, 3)
        try:
            difference = (decode(words) - local_now()).total_seconds()
        except ValueError:
            previous = None
            continue
        if previous is not None and abs(difference - previous) <= 2:
            return difference
        previous = difference
    raise ClockError("unreadable")


async def _async_sync(transport: Any, register: int, max_drift: float) -> SyncResult:
    found = await _async_difference(transport, register)
    if abs(found) <= max_drift:
        return SyncResult(found, found, False)
    if abs(found) > MAX_CORRECTION:
        raise ClockError("too_far", difference=f"{found:.0f}")
    now = local_now()
    if near_midnight(now) or near_midnight(now + timedelta(seconds=found)):
        raise ClockError("near_midnight")

    # Half a second makes up for the time the write takes.
    await transport.async_write(register, encode(local_now() + timedelta(seconds=0.5)))
    await asyncio.sleep(SETTLE_TIME)
    difference = await _async_difference(transport, register)
    if abs(difference) > ACCEPTED_DRIFT:
        raise ClockError("not_accepted", difference=f"{difference:.0f}")
    return SyncResult(found, difference, True)


async def async_sync_clock(coordinator: Any, max_drift: float) -> SyncResult:
    """Compare the inverter clock with Home Assistant and correct it if needed.

    Only the three clock registers are ever written. The session lock keeps the
    exchange apart from Deye Local's own polls.
    """
    try:
        register = clock_register(coordinator)
        transport = coordinator.transport
        session_lock = coordinator._session_lock
        keep_connected = coordinator.keep_connected
    except AttributeError as err:
        raise ClockError("incompatible", error=str(err)) from err
    async with session_lock:
        try:
            await transport.async_connect()
            return await _async_sync(transport, register, max_drift)
        except ClockError:
            raise
        except (AttributeError, TypeError) as err:
            raise ClockError("incompatible", error=str(err)) from err
        except Exception as err:
            await transport.async_disconnect()
            raise ClockError("no_connection", error=str(err)) from err
        finally:
            if not keep_connected:
                await transport.async_disconnect()
