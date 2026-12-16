"""Header parsing and supported device types."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import (
    AdapterType,
    BoilerAdapter,
    DeviceHeader,
    UnsupportedDeviceError,
    async_read_header,
)


async def test_header_example_from_protocol(mock_modbus_unit: MockModbusUnit) -> None:
    """The UID, address, type and channel count follow the documented byte layout."""
    mock_modbus_unit.holding[0x0000] = [0x00A7, 0xE1A4, 0x0001, 0x1401]
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    header = await async_read_header(mock_modbus_unit)

    assert header == DeviceHeader(
        uid=0xA7E1A4,
        bus_address=1,
        device_type=0x14,
        channel_count=1,
    )
    assert header.uid_hex == "A7E1A4"
    assert header.adapter_type is AdapterType.OPEN_THERM
    assert [(event.address, event.count) for event in mock_modbus_unit.read_events] == [(0x0000, 4)]
    assert writes == []


@pytest.mark.parametrize(
    ("device_type", "expected"),
    [
        pytest.param(0x14, AdapterType.OPEN_THERM, id="opentherm"),
        pytest.param(0x15, AdapterType.EBUS, id="ebus"),
        pytest.param(0x16, AdapterType.NAVIEN, id="navien"),
        pytest.param(0x11, None, id="first-version"),
        pytest.param(0x22, None, id="temperature-sensor"),
    ],
)
def test_adapter_type_mapping(device_type: int, expected: AdapterType | None) -> None:
    """Only the three second-revision families are typed."""
    header = DeviceHeader(uid=1, bus_address=1, device_type=device_type, channel_count=0)

    assert header.adapter_type is expected


@pytest.mark.parametrize("device_type", [0x14, 0x15, 0x16])
def test_adapter_accepts_second_revision_types(
    mock_modbus_unit: MockModbusUnit,
    device_type: int,
) -> None:
    """All three documented second-revision types construct without bus traffic."""
    device = BoilerAdapter(
        mock_modbus_unit,
        make_header(device_type=device_type),
    )

    assert device.header is not None
    assert mock_modbus_unit.read_events == []


@pytest.mark.parametrize("device_type", [0x11, 0x22, 0x00])
def test_adapter_rejects_unsupported_types_before_family_reads(
    mock_modbus_unit: MockModbusUnit,
    device_type: int,
) -> None:
    """An unsupported header type never reaches ``0x0010`` or ``0x0023``."""
    writes: list[object] = []
    mock_modbus_unit.on_write(writes.append)

    with pytest.raises(UnsupportedDeviceError) as caught:
        BoilerAdapter(mock_modbus_unit, make_header(device_type=device_type))

    assert caught.value.device_type == device_type
    assert mock_modbus_unit.read_events == []
    assert writes == []
