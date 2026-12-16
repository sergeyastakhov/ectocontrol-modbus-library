"""Settings read-back and writes to the writable holding registers."""

from __future__ import annotations

import math

import pytest
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import (
    BoilerAdapter,
    ExternalConnection,
    OperatingModes,
    ValueOutOfRangeError,
)


def _device(mock_modbus_unit: MockModbusUnit) -> BoilerAdapter:
    """Build an adapter with a supported header."""
    return BoilerAdapter(mock_modbus_unit, make_header())


async def test_read_settings_scenario(mock_modbus_unit: MockModbusUnit) -> None:
    """Settings are returned with their statuses, without hiding stored values."""
    mock_modbus_unit.holding[0x0030] = [0, 0, 650, 10, 80, 0, 0, 60, 100, 7]
    mock_modbus_unit.holding[0x0060] = [0, 1, 0, -1, -1, 1, 1, 1, 1, 1]
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    settings = await _device(mock_modbus_unit).async_read_settings()

    assert settings.external_connection is ExternalConnection.ADAPTER_TO_BOILER
    assert settings.ch_setpoint == 0.0
    assert settings.ch_failsafe_setpoint == 65.0
    assert settings.ch_min_setpoint == 10
    assert settings.ch_max_setpoint == 80
    assert settings.dhw_min_setpoint == 0
    assert settings.dhw_max_setpoint == 0
    assert settings.dhw_setpoint == 60
    assert settings.max_modulation == 100
    assert settings.modes == OperatingModes(heating=True, dhw=True, second_circuit=True)
    assert settings.statuses == {
        "external_connection": 0,
        "ch_setpoint": 1,
        "ch_failsafe_setpoint": 0,
        "ch_min_setpoint": -1,
        "ch_max_setpoint": -1,
        "dhw_min_setpoint": 1,
        "dhw_max_setpoint": 1,
        "dhw_setpoint": 1,
        "max_modulation": 1,
        "modes": 1,
    }
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [
        (0x0030, 10),
        (0x0060, 10),
    ]
    assert writes == []


async def test_status_one_does_not_hide_stored_value(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """Status 1 means the master did not write after boot, not that the value is absent."""
    mock_modbus_unit.holding[0x0037] = 60
    mock_modbus_unit.holding[0x0067] = 1
    mock_modbus_unit.holding[0x0031] = 450
    mock_modbus_unit.holding[0x0061] = 1

    settings = await _device(mock_modbus_unit).async_read_settings()

    assert settings.dhw_setpoint == 60
    assert settings.statuses["dhw_setpoint"] == 1
    assert settings.ch_setpoint == 45.0
    assert settings.statuses["ch_setpoint"] == 1


async def test_external_connection_enum_and_unknown(mock_modbus_unit: MockModbusUnit) -> None:
    """A documented external-connection value maps to the enum; an unknown one is None."""
    mock_modbus_unit.holding[0x0030] = 1
    first = await _device(mock_modbus_unit).async_read_settings()
    mock_modbus_unit.holding[0x0030] = 2
    second = await _device(mock_modbus_unit).async_read_settings()

    assert first.external_connection is ExternalConnection.BOILER_TO_EXTERNAL
    assert second.external_connection is None


@pytest.mark.parametrize(
    ("method", "argument", "address", "expected"),
    [
        pytest.param("async_set_external_connection", 1, 0x0030, 1, id="external"),
        pytest.param("async_set_ch_setpoint", 45.0, 0x0031, 450, id="ch-setpoint"),
        pytest.param("async_set_ch_failsafe_setpoint", 65.0, 0x0032, 650, id="ch-failsafe"),
        pytest.param("async_set_ch_min_setpoint", 30, 0x0033, 30, id="ch-min"),
        pytest.param("async_set_ch_max_setpoint", 80, 0x0034, 80, id="ch-max"),
        pytest.param("async_set_dhw_min_setpoint", 35, 0x0035, 35, id="dhw-min"),
        pytest.param("async_set_dhw_max_setpoint", 65, 0x0036, 65, id="dhw-max"),
        pytest.param("async_set_dhw_setpoint", 60, 0x0037, 60, id="dhw-setpoint"),
        pytest.param("async_set_max_modulation", 100, 0x0038, 100, id="modulation"),
    ],
)
async def test_single_register_writes(
    mock_modbus_unit: MockModbusUnit,
    method: str,
    argument: float | int,
    address: int,
    expected: int,
) -> None:
    """One setter sends one function-0x10 write to exactly one register."""
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)
    device = _device(mock_modbus_unit)

    result = await getattr(device, method)(argument)

    assert result is None
    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (address, [expected], 0x10)
    ]
    assert mock_modbus_unit.read_events == []


@pytest.mark.parametrize(
    ("method", "argument", "minimum", "maximum"),
    [
        pytest.param("async_set_ch_setpoint", 100.1, 0.0, 100.0, id="ch-setpoint-high"),
        pytest.param("async_set_ch_setpoint", -0.1, 0.0, 100.0, id="ch-setpoint-low"),
        pytest.param("async_set_ch_setpoint", math.nan, 0.0, 100.0, id="ch-setpoint-nan"),
        pytest.param("async_set_ch_failsafe_setpoint", 100.1, 0.0, 100.0, id="failsafe-high"),
        pytest.param("async_set_ch_min_setpoint", 101, 0, 100, id="ch-min-high"),
        pytest.param("async_set_ch_max_setpoint", -1, 0, 100, id="ch-max-low"),
        pytest.param("async_set_dhw_min_setpoint", 101, 0, 100, id="dhw-min-high"),
        pytest.param("async_set_dhw_max_setpoint", -1, 0, 100, id="dhw-max-low"),
        pytest.param("async_set_dhw_setpoint", 101, 0, 100, id="dhw-setpoint-high"),
        pytest.param("async_set_max_modulation", 101, 0, 100, id="modulation-high"),
        pytest.param("async_set_external_connection", 2, 0, 1, id="external-high"),
    ],
)
async def test_invalid_write_never_reaches_the_bus(
    mock_modbus_unit: MockModbusUnit,
    method: str,
    argument: float | int,
    minimum: float | int,
    maximum: float | int,
) -> None:
    """Range and finiteness are checked before any frame is sent."""
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)
    device = _device(mock_modbus_unit)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await getattr(device, method)(argument)

    assert caught.value.field != ""
    if isinstance(argument, float) and math.isnan(argument):
        assert math.isnan(caught.value.value)
    else:
        assert caught.value.value == argument
    assert caught.value.minimum == minimum
    assert caught.value.maximum == maximum
    assert writes == []
    assert mock_modbus_unit.read_events == []


async def test_modes_write_preserves_other_bits(mock_modbus_unit: MockModbusUnit) -> None:
    """Only bits 0…2 of ``0x0039`` change; higher bits are kept."""
    mock_modbus_unit.holding[0x0039] = 0x0807
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)
    device = _device(mock_modbus_unit)

    await device.async_set_modes(OperatingModes(heating=True, dhw=False, second_circuit=True))

    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (0x0039, [0x0805], 0x10)
    ]
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [(0x0039, 1)]


async def test_modes_do_not_write_setpoints(mock_modbus_unit: MockModbusUnit) -> None:
    """Changing the modes writes no other settings register."""
    mock_modbus_unit.holding[0x0039] = 0
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)
    device = _device(mock_modbus_unit)

    await device.async_set_modes(OperatingModes(heating=False, dhw=True, second_circuit=False))

    assert [event.address for event in writes] == [0x0039]


def test_operating_modes_as_bits() -> None:
    """The three flags occupy bits 0, 1 and 2."""
    assert OperatingModes(heating=True, dhw=False, second_circuit=False).as_bits() == 0b001
    assert OperatingModes(heating=False, dhw=True, second_circuit=False).as_bits() == 0b010
    assert OperatingModes(heating=False, dhw=False, second_circuit=True).as_bits() == 0b100
