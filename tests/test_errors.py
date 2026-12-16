"""Own exception hierarchy and transparent transport errors."""

from __future__ import annotations

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import (
    AddressingUnavailableError,
    BoilerAdapter,
    CommandFailedError,
    CommandTimeoutError,
    EctocontrolError,
    UnsupportedDeviceError,
    ValueOutOfRangeError,
)


def _device(mock_modbus_unit: MockModbusUnit) -> BoilerAdapter:
    """Build an adapter with a supported header."""
    return BoilerAdapter(mock_modbus_unit, make_header())


def test_own_exception_hierarchy() -> None:
    """Every library decision is an EctocontrolError subclass."""
    for error_type in (
        UnsupportedDeviceError,
        ValueOutOfRangeError,
        CommandFailedError,
        CommandTimeoutError,
        AddressingUnavailableError,
    ):
        assert issubclass(error_type, EctocontrolError)


async def test_command_errors_keep_their_code() -> None:
    """Command failures and starting values are visible to the caller."""
    failed = CommandFailedError(-4)
    timeout = CommandTimeoutError("wait")

    assert failed.code == -4
    assert str(failed) == "command failed with code -4"
    assert str(timeout) == "wait"


async def test_transport_error_from_state_read_is_not_wrapped(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A timeout from the transport reaches the caller unchanged."""
    error = ModbusTimeoutError("state timed out")
    mock_modbus_unit.fail_requests(error)

    with pytest.raises(ModbusTimeoutError) as caught:
        await _device(mock_modbus_unit).async_read_state()

    assert caught.value is error


async def test_transport_error_from_settings_read_is_not_wrapped(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """The same rule holds for the settings block."""
    error = ModbusTimeoutError("settings timed out")
    mock_modbus_unit.fail_requests(error)

    with pytest.raises(ModbusTimeoutError) as caught:
        await _device(mock_modbus_unit).async_read_settings()

    assert caught.value is error


async def test_transport_error_from_write_is_not_wrapped(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A write failure is transport failure, not a library exception."""
    error = ModbusTimeoutError("write timed out")
    mock_modbus_unit.fail_requests(error)

    with pytest.raises(ModbusTimeoutError) as caught:
        await _device(mock_modbus_unit).async_set_dhw_setpoint(60)

    assert caught.value is error


async def test_transport_error_from_command_is_not_wrapped(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """The command write propagates the transport error unchanged."""
    error = ModbusTimeoutError("command timed out")
    mock_modbus_unit.fail_requests(error)

    with pytest.raises(ModbusTimeoutError):
        await _device(mock_modbus_unit).async_reset_boiler_errors()
