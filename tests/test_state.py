"""Adapter info, boiler readings, statuses and statelessness."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import (
    AdapterType,
    BoilerAdapter,
    BoilerStatusBit,
    ErrorFlag,
)
from ectocontrol_modbus_library.blocks import StateBlock, StateStatusBlock


def _set_statuses(unit: MockModbusUnit, statuses: list[int]) -> None:
    """Set the twenty state statuses in data-address order."""
    unit.holding[0x0040] = statuses


def test_state_component_flags_are_unknown_before_read(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A state block that has not been read exposes no invented flags."""
    block = StateBlock(mock_modbus_unit)

    assert block.flame is None
    assert block.heating is None
    assert block.dhw is None


async def test_status_block_is_indexed(mock_modbus_unit: MockModbusUnit) -> None:
    """The repeating group gives statuses by position, not by getattr names."""
    mock_modbus_unit.holding[0x0040] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    block = StateStatusBlock(mock_modbus_unit)

    await block.async_update()

    assert block.values[0].value == 0
    assert block.values[8].value == 1
    assert block.as_map()[0x0018] == 1
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [
        (0x0040, 20)
    ]


async def test_adapter_info_scenario(mock_modbus_unit: MockModbusUnit) -> None:
    """Both bytes of ``0x0010``/``0x0011`` and the limits are decoded without scaling."""
    mock_modbus_unit.holding[0x0010] = [
        0x0802,
        0x0205,
        0x0001,
        86400 - 0x10000,
        45,
        80,
        40,
        60,
    ]
    _set_statuses(mock_modbus_unit, [0] * 20)
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    device = BoilerAdapter(mock_modbus_unit, make_header())
    info, measurements = await device.async_read_state()

    assert info.interface is AdapterType.OPEN_THERM
    assert info.boiler_connected is True
    assert info.reset_code == 2
    assert info.hardware_version == 2
    assert info.software_version == 5
    assert info.uptime_seconds == 86400
    assert info.ch_min_setpoint == 45
    assert info.ch_max_setpoint == 80
    assert info.dhw_min_setpoint == 40
    assert info.dhw_max_setpoint == 60
    assert measurements.ch_temperature == 0.0
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [
        (0x0010, 20),
        (0x0040, 20),
    ]
    assert writes == []


async def test_no_connection_to_boiler_is_reported(mock_modbus_unit: MockModbusUnit) -> None:
    """The adapter still returns its info when the link bit is zero."""
    mock_modbus_unit.holding[0x0010] = [0x0000, 0x0014, 0, 0, 0, 0, 0, 0]
    _set_statuses(mock_modbus_unit, [0] * 20)

    info, _ = await BoilerAdapter(mock_modbus_unit, make_header()).async_read_state()

    assert info.interface is AdapterType.OPEN_THERM
    assert info.boiler_connected is False
    assert info.reset_code == 0


async def test_interface_and_connection_bits(mock_modbus_unit: MockModbusUnit) -> None:
    """The high byte carries the interface and the link bit, the low byte the reset code."""
    mock_modbus_unit.holding[0x0010] = [0x0A07, 0x0000, 0, 0, 0, 0, 0, 0]
    _set_statuses(mock_modbus_unit, [0] * 20)

    info, _ = await BoilerAdapter(mock_modbus_unit, make_header()).async_read_state()

    assert info.interface is AdapterType.NAVIEN
    assert info.boiler_connected is True
    assert info.reset_code == 7


async def test_unknown_interface_code_is_none(mock_modbus_unit: MockModbusUnit) -> None:
    """A type code outside the documented three yields no guessed interface."""
    mock_modbus_unit.holding[0x0010] = [0x0300, 0, 0, 0, 0, 0, 0, 0]
    _set_statuses(mock_modbus_unit, [0] * 20)

    info, _ = await BoilerAdapter(mock_modbus_unit, make_header()).async_read_state()

    assert info.interface is None
    assert info.boiler_connected is False


async def test_invalid_info_status_hides_info_fields(mock_modbus_unit: MockModbusUnit) -> None:
    """A non-zero status makes adapter info unknown rather than zero."""
    mock_modbus_unit.holding[0x0010] = [0x0802, 0x0205, 1, 86400 - 0x10000, 45, 80, 40, 60]
    statuses = [0] * 20
    statuses[0] = 1
    statuses[4] = -1
    _set_statuses(mock_modbus_unit, statuses)

    info, _ = await BoilerAdapter(mock_modbus_unit, make_header()).async_read_state()

    assert info.interface is None
    assert info.boiler_connected is None
    assert info.reset_code is None
    assert info.ch_min_setpoint is None
    assert info.ch_max_setpoint == 80


async def test_invalid_version_and_uptime_statuses_are_none(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """Versions and uptime follow the same status rule as the rest of adapter info."""
    mock_modbus_unit.holding[0x0011] = 0x0205
    mock_modbus_unit.holding[0x0012] = 1
    mock_modbus_unit.holding[0x0013] = 86400 - 0x10000
    statuses = [0] * 20
    statuses[1] = 1
    statuses[2] = 1
    _set_statuses(mock_modbus_unit, statuses)

    info, _ = await BoilerAdapter(mock_modbus_unit, make_header()).async_read_state()

    assert info.hardware_version is None
    assert info.software_version is None
    assert info.uptime_seconds is None


async def test_measurement_scenario(mock_modbus_unit: MockModbusUnit) -> None:
    """Every measurement is decoded with the documented unit and sign."""
    mock_modbus_unit.holding[0x0018] = [
        452,
        505,
        18,
        35,
        37,
        0x0003,
        1,
        2,
        0x00FB,
        10,
        20,
        0x000A,
    ]
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.ch_temperature == 45.2
    assert measurements.dhw_temperature == 50.5
    assert measurements.pressure == 1.8
    assert measurements.dhw_flow == 3.5
    assert measurements.modulation == 37
    assert measurements.flame is True
    assert measurements.heating is True
    assert measurements.dhw is False
    assert measurements.status_bits == (BoilerStatusBit.FLAME | BoilerStatusBit.HEATING)
    assert measurements.outdoor_temperature == -5
    assert measurements.error_code_main == 1
    assert measurements.error_code_additional == 2
    assert measurements.manufacturer_code == 10
    assert measurements.model_code == 20
    assert measurements.error_flags == (ErrorFlag.BOILER_LOCKED | ErrorFlag.IGNITION_FAILURE)


async def test_no_boiler_measurements_are_none(mock_modbus_unit: MockModbusUnit) -> None:
    """Zeros with not-ready or unsupported statuses are absent, not 0 °C."""
    mock_modbus_unit.holding[0x0018] = [0] * 12
    statuses = [0, 0, 0, 0] + [1] * 12 + [-1] * 3 + [1]
    _set_statuses(mock_modbus_unit, statuses)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.ch_temperature is None
    assert measurements.dhw_temperature is None
    assert measurements.pressure is None
    assert measurements.dhw_flow is None
    assert measurements.modulation is None
    assert measurements.flame is None
    assert measurements.heating is None
    assert measurements.dhw is None
    assert measurements.outdoor_temperature is None
    assert measurements.error_code_main is None
    assert measurements.error_code_additional is None
    assert measurements.manufacturer_code is None
    assert measurements.model_code is None
    assert measurements.error_flags is None
    assert measurements.status_bits is None


async def test_zero_is_valid_when_status_is_zero(mock_modbus_unit: MockModbusUnit) -> None:
    """A valid zero temperature is returned as 0.0, not None."""
    mock_modbus_unit.holding[0x0018] = 0
    mock_modbus_unit.holding[0x0019] = 0
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.ch_temperature == 0.0
    assert measurements.dhw_temperature == 0.0


@pytest.mark.parametrize(
    ("address", "raw", "field"),
    [
        pytest.param(0x0018, 0x7FFF, "ch_temperature", id="ch-temperature-sentinel"),
        pytest.param(0x0019, 0x7FFF, "dhw_temperature", id="dhw-temperature-sentinel"),
        pytest.param(0x001A, 0x7F, "pressure", id="pressure-sentinel-7f"),
        pytest.param(0x001A, 0xFF, "pressure", id="pressure-sentinel-ff"),
        pytest.param(0x001B, 0x7F, "dhw_flow", id="flow-sentinel-7f"),
        pytest.param(0x001B, 0xFF, "dhw_flow", id="flow-sentinel-ff"),
        pytest.param(0x001C, 0xFF, "modulation", id="modulation-sentinel"),
        pytest.param(0x0020, 0x7F, "outdoor_temperature", id="outdoor-sentinel-7f"),
        pytest.param(0x0020, 0xFF, "outdoor_temperature", id="outdoor-sentinel-ff"),
        pytest.param(0x001E, 0x7FFF, "error_code_main", id="error-code-sentinel"),
        pytest.param(0x0021, 0x7FFF, "manufacturer_code", id="manufacturer-sentinel"),
        pytest.param(0x0022, 0x7FFF, "model_code", id="model-sentinel"),
    ],
)
async def test_sentinels_are_none(
    mock_modbus_unit: MockModbusUnit,
    address: int,
    raw: int,
    field: str,
) -> None:
    """Every documented sentinel becomes None without an exception."""
    mock_modbus_unit.holding[address] = raw
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert getattr(measurements, field) is None


@pytest.mark.parametrize("status", [-2, -1, 1, 5, 0x7FFF])
async def test_invalid_status_makes_temperature_unknown(
    mock_modbus_unit: MockModbusUnit,
    status: int,
) -> None:
    """Unknown and documented non-valid statuses never make data valid."""
    mock_modbus_unit.holding[0x0018] = 0
    statuses = [0] * 20
    statuses[0x0018 - 0x0010] = status
    _set_statuses(mock_modbus_unit, statuses)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.ch_temperature is None


async def test_invalid_boiler_flags_status_hides_all_flags(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A non-zero status of ``0x001D`` makes every boolean unknown."""
    mock_modbus_unit.holding[0x001D] = 0x0007
    statuses = [0] * 20
    statuses[0x001D - 0x0010] = 1
    _set_statuses(mock_modbus_unit, statuses)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.flame is None
    assert measurements.heating is None
    assert measurements.dhw is None
    assert measurements.status_bits is None


async def test_status_bits_with_only_dhw(mock_modbus_unit: MockModbusUnit) -> None:
    """Each individual boiler flag maps to its own bit."""
    mock_modbus_unit.holding[0x001D] = 0x0004
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.status_bits == BoilerStatusBit.DHW


async def test_status_bits_with_no_flags(mock_modbus_unit: MockModbusUnit) -> None:
    """A valid all-zero bitfield is a non-None set of no flags."""
    mock_modbus_unit.holding[0x001D] = 0
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.status_bits == BoilerStatusBit(0)


async def test_read_state_does_not_cache_previous_values(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A second call reads the bus again and returns the new value."""
    mock_modbus_unit.holding[0x0018] = 452
    _set_statuses(mock_modbus_unit, [0] * 20)
    device = BoilerAdapter(mock_modbus_unit, make_header())

    _, first = await device.async_read_state()
    mock_modbus_unit.holding[0x0018] = 400
    _, second = await device.async_read_state()

    assert first.ch_temperature == 45.2
    assert second.ch_temperature == 40.0
    assert len(mock_modbus_unit.read_events) == 4


async def test_state_proxies_reject_unknown_attributes(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A proxy exposes only the declared measurements."""
    info, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    with pytest.raises(AttributeError):
        info.__getattr__("not_a_field")
    with pytest.raises(AttributeError):
        measurements.__getattr__("not_a_field")


async def test_limit_sentinel_is_none(mock_modbus_unit: MockModbusUnit) -> None:
    """A sentinel in a setpoint limit is absent, like any other reading."""
    mock_modbus_unit.holding[0x0014] = 0x7F
    _set_statuses(mock_modbus_unit, [0] * 20)

    info, _ = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert info.ch_min_setpoint is None


async def test_out_of_range_temperatures_are_none(mock_modbus_unit: MockModbusUnit) -> None:
    """Signed and unsigned temperatures are checked against their documented ranges."""
    mock_modbus_unit.holding[0x0018] = 0x8000
    mock_modbus_unit.holding[0x0019] = 0xFFFF
    mock_modbus_unit.holding[0x0020] = 0x80
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.ch_temperature is None
    assert measurements.dhw_temperature is None
    assert measurements.outdoor_temperature is None


async def test_modulation_above_one_hundred_is_none(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """The documented percentage range is enforced after the sentinel."""
    mock_modbus_unit.holding[0x001C] = 101
    _set_statuses(mock_modbus_unit, [0] * 20)

    _, measurements = await BoilerAdapter(
        mock_modbus_unit,
        make_header(),
    ).async_read_state()

    assert measurements.modulation is None
