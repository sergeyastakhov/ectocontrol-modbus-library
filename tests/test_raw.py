"""Raw holding-register dumps for diagnostics."""

from __future__ import annotations

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import BoilerAdapter, ValueOutOfRangeError


def _device(mock_modbus_unit: MockModbusUnit) -> BoilerAdapter:
    """Build an adapter with a supported header."""
    return BoilerAdapter(mock_modbus_unit, make_header())


async def test_raw_dump_returns_values_in_address_order(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """The dump returns unprocessed 16-bit words, including sentinels."""
    mock_modbus_unit.holding[0x0010] = [
        0x0001,
        0x0002,
        0x0003,
        0x0004,
        0x7FFF,
        0x0006,
        0x0007,
        0x0008,
    ]
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)
    device = _device(mock_modbus_unit)

    raw = await device.async_read_raw(0x0010, 8)

    assert raw == [1, 2, 3, 4, 0x7FFF, 6, 7, 8]
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [(0x0010, 8)]
    assert writes == []


async def test_raw_dump_propagates_transport_error_without_partial_data(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A failed read is handed to the caller as the same exception object."""
    error = ModbusTimeoutError("dump timed out")
    mock_modbus_unit.fail_read(0x0010, error)

    with pytest.raises(ModbusTimeoutError) as caught:
        await _device(mock_modbus_unit).async_read_raw(0x0010, 20)

    assert caught.value is error


@pytest.mark.parametrize(
    ("start", "count", "field"),
    [
        pytest.param(0x0010, 0, "count", id="zero-count"),
        pytest.param(0x0010, 126, "count", id="count-over-limit"),
        pytest.param(-1, 1, "start_address", id="negative-start"),
        pytest.param(0xFFFF, 2, "start_address", id="range-past-end"),
    ],
)
async def test_raw_dump_validates_length_before_the_bus(
    mock_modbus_unit: MockModbusUnit,
    start: int,
    count: int,
    field: str,
) -> None:
    """Invalid ranges do not produce a read event."""
    with pytest.raises(ValueOutOfRangeError) as caught:
        await _device(mock_modbus_unit).async_read_raw(start, count)

    assert caught.value.field == field
    assert mock_modbus_unit.read_events == []


async def test_raw_dump_accepts_a_full_block_at_the_top_of_the_address_space(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """One byte at the top of the holding range is a valid dump."""
    raw = await _device(mock_modbus_unit).async_read_raw(0xFFFF, 1)

    assert raw == [0]
