"""Commands 2 and 3: waiting, failures and the absence of automatic retries."""

from __future__ import annotations

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
from support import UID, make_header

import ectocontrol_modbus_library.device as device_module
from ectocontrol_modbus_library import (
    BoilerAdapter,
    CommandFailedError,
    CommandResponse,
    CommandTimeoutError,
    ValueOutOfRangeError,
)


def _device(mock_modbus_unit: MockModbusUnit) -> BoilerAdapter:
    """Build an adapter with a supported header."""
    return BoilerAdapter(mock_modbus_unit, make_header())


async def test_command_3_success(mock_modbus_unit: MockModbusUnit) -> None:
    """Writing 3 and reading 0 from ``0x0081`` completes the command."""
    mock_modbus_unit.holding[0x0081] = 0
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    response = await _device(mock_modbus_unit).async_reset_boiler_errors(
        timeout=0.05,
        poll_interval=0.001,
    )

    assert response is CommandResponse.SUCCESS
    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (0x0080, [3], 0x10)
    ]
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [(0x0081, 1)]


async def test_command_3_polls_while_processing(mock_modbus_unit: MockModbusUnit) -> None:
    """The response register is polled while it reports 2."""
    responses = iter([2, 2, 0])
    mock_modbus_unit.holding[0x0081] = lambda: next(responses)

    response = await _device(mock_modbus_unit).async_reset_boiler_errors(
        timeout=0.2,
        poll_interval=0.001,
    )

    assert response is CommandResponse.SUCCESS
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [
        (0x0081, 1),
        (0x0081, 1),
        (0x0081, 1),
    ]


async def test_command_3_failure_code(mock_modbus_unit: MockModbusUnit) -> None:
    """A negative response becomes CommandFailedError with the same code."""
    mock_modbus_unit.holding[0x0081] = -4

    with pytest.raises(CommandFailedError) as caught:
        await _device(mock_modbus_unit).async_reset_boiler_errors(
            timeout=0.05,
            poll_interval=0.001,
        )

    assert caught.value.code == -4


async def test_command_3_positive_no_command_is_a_failure(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """A final 1 means no command was recorded, not a successful reset."""
    mock_modbus_unit.holding[0x0081] = 1

    with pytest.raises(CommandFailedError) as caught:
        await _device(mock_modbus_unit).async_reset_boiler_errors(
            timeout=0.05,
            poll_interval=0.001,
        )

    assert caught.value.code == 1


async def test_command_3_timeout_does_not_repeat(mock_modbus_unit: MockModbusUnit) -> None:
    """A processing response that never ends raises after one command frame."""
    mock_modbus_unit.holding[0x0081] = 2
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    with pytest.raises(CommandTimeoutError):
        await _device(mock_modbus_unit).async_reset_boiler_errors(
            timeout=0.01,
            poll_interval=0.001,
        )

    assert [event.address for event in writes] == [0x0080]


@pytest.mark.parametrize("command", [0, 1, 4, 255, True])
async def test_invalid_command_never_writes(
    mock_modbus_unit: MockModbusUnit,
    command: int,
) -> None:
    """Only commands 2 and 3 are accepted; bad values produce no frame."""
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await _device(mock_modbus_unit).async_execute_command(command)

    assert caught.value.field == "command"
    assert caught.value.value == command
    assert writes == []
    assert mock_modbus_unit.read_events == []


async def test_command_2_waits_for_header_not_0x0081(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """Command 2 writes once, reads only the header and never polls ``0x0081``."""
    mock_modbus_unit.holding[0x0000] = [0x00A7, 0xE1A4, 0x0001, 0x1400]
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    response = await _device(mock_modbus_unit).async_reboot(
        timeout=0.1,
        poll_interval=0.001,
        reboot_settle=0.0,
    )

    assert response is CommandResponse.SUCCESS
    assert [(event.address, event.values, event.function_code) for event in writes] == [
        (0x0080, [2], 0x10)
    ]
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [(0x0000, 4)]


async def test_command_2_tolerates_transient_header_failure(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing header during reboot is retried until the adapter returns."""
    attempts = 0

    async def fake_header(unit: object) -> object:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ModbusTimeoutError("reboot")
        return make_header()

    monkeypatch.setattr(device_module, "async_read_header", fake_header)

    response = await _device(mock_modbus_unit).async_reboot(
        timeout=0.2,
        poll_interval=0.001,
        reboot_settle=0.0,
    )

    assert response is CommandResponse.SUCCESS
    assert attempts == 2


async def test_command_2_gives_up_without_retrying_the_command(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A silent adapter after command 2 raises CommandTimeoutError once."""
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    async def always_timeout(unit: object) -> object:
        raise ModbusTimeoutError("reboot")

    monkeypatch.setattr(device_module, "async_read_header", always_timeout)

    with pytest.raises(CommandTimeoutError):
        await _device(mock_modbus_unit).async_reboot(
            timeout=0.01,
            poll_interval=0.001,
            reboot_settle=0.0,
        )

    assert [event.address for event in writes] == [0x0080]


async def test_command_2_rejects_another_device_header(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A different UID is not accepted as the adapter returning from reboot."""
    calls = 0

    async def other_uid_then_ours(unit: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            return make_header(uid=UID + 1)
        return make_header()

    monkeypatch.setattr(device_module, "async_read_header", other_uid_then_ours)

    response = await _device(mock_modbus_unit).async_reboot(
        timeout=0.2,
        poll_interval=0.001,
        reboot_settle=0.0,
    )

    assert response is CommandResponse.SUCCESS
    assert calls == 2
