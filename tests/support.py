"""Small helpers shared by the library tests."""

from __future__ import annotations

from ectocontrol_modbus_library import DeviceHeader

UID = 0xA7E1A4


def make_header(
    *,
    uid: int = UID,
    bus_address: int = 1,
    device_type: int = 0x14,
    channel_count: int = 0,
) -> DeviceHeader:
    """Build the header of the OpenTherm adapter used by most tests."""
    return DeviceHeader(
        uid=uid,
        bus_address=bus_address,
        device_type=device_type,
        channel_count=channel_count,
    )
