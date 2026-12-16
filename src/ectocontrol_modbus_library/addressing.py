"""Bus-address functions ``0x46``/``0x47`` executed through the tmodbus client."""

from __future__ import annotations

import asyncio
import math
from typing import TYPE_CHECKING

from tmodbus.client import AsyncModbusClient
from tmodbus.pdu import BaseClientPDU

from .const import ADDRESS_COMMIT_DELAY_SECONDS, ADDRESS_MAX, ADDRESS_MIN
from .errors import AddressingUnavailableError, ValueOutOfRangeError

if TYPE_CHECKING:
    from modbus_connection import ModbusUnit


class ProgReadPDU(BaseClientPDU[int]):
    """Read the current bus address with function ``0x46``."""

    function_code = 0x46
    rtu_request_data_length = 0
    rtu_response_data_length = 1
    expects_response = True

    def encode_request(self) -> bytes:
        """Send only the function code."""
        return bytes([self.function_code])

    def decode_response(self, response: bytes) -> int:
        """Return the address byte from the answer."""
        if len(response) < 2 or response[0] != self.function_code:
            raise ValueError("invalid PROG_READ response")
        return int(response[1])


class ProgWritePDU(BaseClientPDU[None]):
    """Write a new bus address with function ``0x47`` without waiting for its reply."""

    function_code = 0x47
    rtu_request_data_length = 1
    rtu_response_data_length = 1
    expects_response = False

    def __init__(self, address: int) -> None:
        """Keep the target address, rejecting broadcast and out-of-range values."""
        if (
            isinstance(address, bool)
            or not isinstance(address, int)
            or not ADDRESS_MIN <= address <= ADDRESS_MAX
        ):
            raise ValueOutOfRangeError("address", address, ADDRESS_MIN, ADDRESS_MAX)
        self.address = address

    def encode_request(self) -> bytes:
        """Send the function code and the new address."""
        return bytes([self.function_code, self.address])

    def decode_response(self, response: bytes) -> None:
        """No answer is expected for this request."""
        return None


def _client(unit: ModbusUnit) -> AsyncModbusClient:
    """Return the real tmodbus client hidden behind the unit, or refuse."""
    try:
        client = unit._client  # type: ignore[attr-defined]
    except AttributeError as err:
        raise AddressingUnavailableError("unit has no tmodbus client") from err
    if not isinstance(client, AsyncModbusClient):
        raise AddressingUnavailableError("unit does not use the tmodbus backend")
    return client


async def _connected_client(unit: ModbusUnit) -> AsyncModbusClient:
    """Establish the existing unit connection before using its private client."""
    connection = getattr(unit, "_conn", None)
    connect = getattr(connection, "connect", None)
    if callable(connect):
        await connect()
    return _client(unit)


async def async_read_address(unit: ModbusUnit) -> int:
    """Read the current address through ``0x46`` using the existing connection."""
    client = await _connected_client(unit)
    return int(await client.execute(ProgReadPDU()))


async def async_change_address(
    unit: ModbusUnit,
    address: int,
    commit_delay: float = ADDRESS_COMMIT_DELAY_SECONDS,
) -> None:
    """Change the address through ``0x47`` and optionally wait for the EEPROM save.

    The write is sent to the client's current address; if that address is the
    broadcast address ``0``, the request is broadcast. The new address must be
    ``1…255``: ``0`` is the broadcast address and is not written as a device
    address. The adapter is not polled during the save pause, and the new
    address is verified by the caller with a subsequent header read.
    ``commit_delay`` is the pause in seconds; its default is five seconds and
    ``0`` returns immediately. A shorter pause is the caller's risk.
    """
    if (
        isinstance(address, bool)
        or not isinstance(address, int)
        or not ADDRESS_MIN <= address <= ADDRESS_MAX
    ):
        raise ValueOutOfRangeError("address", address, ADDRESS_MIN, ADDRESS_MAX)
    if (
        isinstance(commit_delay, bool)
        or not isinstance(commit_delay, (int, float))
        or not math.isfinite(commit_delay)
        or commit_delay < 0
    ):
        raise ValueOutOfRangeError("commit_delay", commit_delay, 0.0, math.inf)
    client = await _connected_client(unit)
    current = client.unit_id
    if current == address:
        return
    await client.execute(ProgWritePDU(address))
    if commit_delay > 0:
        await asyncio.sleep(commit_delay)


__all__ = ["async_change_address", "async_read_address"]
