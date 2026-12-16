"""Bus-address functions executed through the existing tmodbus client."""

from __future__ import annotations

import asyncio
import math
from typing import Any

import pytest
from modbus_connection import ModbusConnectionError
from modbus_connection.mock import MockModbusUnit
from support import make_header
from tmodbus.client import AsyncModbusClient
from tmodbus.exceptions import FunctionCodeError
from tmodbus.pdu import BaseClientPDU
from tmodbus.transport import AsyncSmartTransport
from tmodbus.transport.async_base import AsyncBaseTransport
from tmodbus.transport.async_rtu import AsyncRtuTransport, ModbusRtuProtocol
from tmodbus.utils.crc import calculate_crc16

import ectocontrol_modbus_library.addressing as addressing
from ectocontrol_modbus_library import (
    AddressingUnavailableError,
    BoilerAdapter,
    CommandResponse,
    ValueOutOfRangeError,
    async_change_address,
    async_read_address,
    async_read_broadcast_address,
)
from ectocontrol_modbus_library.addressing import ProgReadPDU, ProgWritePDU


class FakeTransport(AsyncBaseTransport):
    """Record PDUs and answer the address read, without a serial port."""

    def __init__(self) -> None:
        self.open_flag = False
        self.calls: list[tuple[int, int, bytes, bool]] = []

    async def open(self) -> None:
        """Mark the fake port open."""
        self.open_flag = True

    async def close(self) -> None:
        """Mark the fake port closed."""
        self.open_flag = False

    def is_open(self) -> bool:
        """Report the fake port state."""
        return self.open_flag

    async def send_and_receive(self, unit_id: int, pdu: BaseClientPDU[Any]) -> Any:
        """Record the PDU and return the address for ``0x46`` only."""
        self.calls.append((unit_id, pdu.function_code, pdu.encode_request(), pdu.expects_response))
        if pdu.function_code == 0x46:
            return 0x55
        return None


class FakeUnit:
    """A unit that exposes just the private client the library needs."""

    def __init__(self, client: object) -> None:
        """Keep the client object."""
        self._client = client


class NotConnectedUnit:
    """A unit whose private client raises like an unopened connection."""

    @property
    def _client(self) -> object:
        """Raise the backend error."""
        raise ModbusConnectionError("connection is not established")


class FakeConnection:
    """A connection that has to be established before the unit can use it."""

    def __init__(self) -> None:
        """Start disconnected."""
        self.connected = False
        self.connect_calls = 0

    async def connect(self) -> None:
        """Mark the connection as established."""
        self.connect_calls += 1
        self.connected = True


class LazyUnit:
    """A unit that refuses its private client until its connection is opened."""

    def __init__(self, client: object) -> None:
        """Keep the client and a connection that is not open yet."""
        self._conn = FakeConnection()
        self._client_object = client

    @property
    def _client(self) -> object:
        """Raise the backend error until the connection is opened."""
        if not self._conn.connected:
            raise ModbusConnectionError("connection is not established")
        return self._client_object


class FailingConnection:
    """A connection whose establishment fails."""

    async def connect(self) -> None:
        """Raise a transport error."""
        raise ModbusConnectionError("could not open serial port")


class FailingUnit:
    """A unit whose connection cannot be established."""

    def __init__(self) -> None:
        """Keep the failing connection."""
        self._conn = FailingConnection()

    @property
    def _client(self) -> object:
        """The client must not be reached before the connection is established."""
        raise AssertionError("client must not be accessed")


class FakeRtuWriteTransport(asyncio.WriteTransport):
    """An asyncio transport that answers a broadcast address request."""

    def __init__(
        self,
        protocol: ModbusRtuProtocol,
        address: int,
        respond: bool,
        response_function: int,
    ) -> None:
        """Keep the protocol and the answer parameters."""
        super().__init__()
        self.protocol = protocol
        self.address = address
        self.respond = respond
        self.response_function = response_function
        self.writes: list[bytes] = []
        self._closing = False

    def write(self, data: bytes) -> None:
        """Record the request and schedule the answer from the current address."""
        self.writes.append(bytes(data))
        if not self.respond:
            return
        response = bytes((self.address, self.response_function, self.address))
        response += calculate_crc16(response)
        asyncio.get_running_loop().call_soon(self.protocol.data_received, response)

    def is_closing(self) -> bool:
        """Report whether the fake transport was closed."""
        return self._closing

    def close(self) -> None:
        """Mark the fake transport as closed."""
        self._closing = True

    def abort(self) -> None:
        """Mark the fake transport as closed."""
        self._closing = True

    def get_extra_info(self, name: str, default: Any = None) -> Any:
        """Return no extra transport information."""
        return default


class FakeRtuTransport(AsyncRtuTransport):
    """An RTU transport with a real tmodbus protocol and a fake wire."""

    def __init__(
        self,
        protocol: ModbusRtuProtocol,
        wire: FakeRtuWriteTransport,
    ) -> None:
        """Keep the already connected protocol and wire."""
        self._protocol = protocol
        self._transport = wire

    async def open(self) -> None:
        """The broadcast operation must reuse the existing connection."""
        raise AssertionError("broadcast address read must not open a connection")

    async def close(self) -> None:
        """The broadcast operation must leave the existing connection open."""
        raise AssertionError("broadcast address read must not close a connection")


class DisconnectedRtuTransport(AsyncRtuTransport):
    """An RTU transport that has no protocol yet."""

    def __init__(self) -> None:
        """Leave the transport disconnected."""
        self._protocol = None
        self._transport = None


class ReadyConnection:
    """A connection that is already available for a lazy broadcast request."""

    async def connect(self) -> None:
        """Do nothing: the test transport is already open."""


class BroadcastUnit:
    """A unit whose client uses the fake RTU transport."""

    def __init__(self, client: AsyncModbusClient) -> None:
        """Keep the client and a ready connection."""
        self._client = client
        self._conn = ReadyConnection()


def _make_unit(unit_id: int = 1) -> tuple[FakeTransport, AsyncModbusClient, FakeUnit]:
    """Build a fake transport, a real tmodbus client and a fake unit."""
    transport = FakeTransport()
    client = AsyncModbusClient(transport, unit_id=unit_id)
    return transport, client, FakeUnit(client)


def _make_rtu_client(
    address: int,
    *,
    respond: bool = True,
    response_function: int = 0x46,
    timeout: float = 0.05,
) -> tuple[AsyncModbusClient, FakeRtuWriteTransport, ModbusRtuProtocol]:
    """Build a client over a real RTU protocol with a fake wire."""
    protocol = ModbusRtuProtocol(
        on_connection_lost=lambda exc: None,
        timeout=timeout,
    )
    wire = FakeRtuWriteTransport(protocol, address, respond, response_function)
    protocol.connection_made(wire)
    transport = FakeRtuTransport(protocol, wire)
    return AsyncModbusClient(transport, unit_id=1), wire, protocol


async def test_read_address_uses_targeted_0x46(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The current address is read with function 0x46 and an expected answer."""
    transport, _client, unit = _make_unit(0x20)

    address = await async_read_address(unit)

    assert address == 0x55
    assert transport.calls == [(0x20, 0x46, b"\x46", True)]


async def test_change_address_sends_targeted_0x47_and_waits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A valid new address is written without expecting a reply."""
    transport, _client, unit = _make_unit(1)
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(addressing.asyncio, "sleep", fake_sleep)

    await async_change_address(unit, 255)

    assert transport.calls == [(1, 0x47, b"\x47\xff", False)]
    assert sleeps == [5.0]


async def test_change_address_uses_the_current_client_binding() -> None:
    """The request is sent to the unit's current address, not to a new one."""
    transport, _client, unit = _make_unit(5)

    await async_change_address(unit, 32, commit_delay=0.0)

    assert transport.calls == [(5, 0x47, b"\x47\x20", False)]


@pytest.mark.parametrize(
    ("delay", "expected_sleeps"),
    [
        pytest.param(0.0, [], id="no-wait"),
        pytest.param(0.25, [0.25], id="custom-wait"),
    ],
)
async def test_change_address_uses_the_configured_delay(
    monkeypatch: pytest.MonkeyPatch,
    delay: float,
    expected_sleeps: list[float],
) -> None:
    """The caller can wait less, more or not at all."""
    transport, _client, unit = _make_unit(1)
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(addressing.asyncio, "sleep", fake_sleep)

    await async_change_address(unit, 32, commit_delay=delay)

    assert transport.calls == [(1, 0x47, b"\x47\x20", False)]
    assert sleeps == expected_sleeps


@pytest.mark.parametrize(
    "delay",
    [
        pytest.param(-0.1, id="negative"),
        pytest.param(math.nan, id="nan"),
        pytest.param(math.inf, id="infinity"),
        pytest.param(True, id="boolean"),
        pytest.param("5", id="string"),
    ],
)
async def test_invalid_commit_delay_never_reaches_the_bus(
    delay: object,
) -> None:
    """A negative, non-finite or non-numeric pause is rejected before client use."""
    transport, _client, unit = _make_unit(1)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await async_change_address(unit, 32, commit_delay=delay)  # type: ignore[arg-type]

    assert caught.value.field == "commit_delay"
    assert transport.calls == []


async def test_same_address_sends_no_frame() -> None:
    """When the requested address equals the current one, nothing is sent."""
    transport, _client, unit = _make_unit(5)

    await async_change_address(unit, 5)

    assert transport.calls == []


@pytest.mark.parametrize("address", [0, -1, 256])
async def test_new_address_is_checked_before_the_client(
    address: int,
) -> None:
    """An invalid target raises before client access or any frame."""
    transport, _client, unit = _make_unit(1)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await async_change_address(unit, address)

    assert caught.value.field == "address"
    assert caught.value.minimum == 1
    assert caught.value.maximum == 255
    assert transport.calls == []


async def test_zero_new_address_is_rejected() -> None:
    """Broadcast is not a valid new device address and never reaches the bus."""
    transport, _client, unit = _make_unit(1)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await async_change_address(unit, 0, commit_delay=0.0)

    assert caught.value.field == "address"
    assert transport.calls == []


async def test_broadcast_current_address_is_used() -> None:
    """A client bound to broadcast sends the write from that address."""
    transport, _client, unit = _make_unit(0)

    await async_change_address(unit, 5, commit_delay=0.0)

    assert transport.calls == [(0, 0x47, b"\x47\x05", False)]


async def test_unit_without_tmodbus_client_is_refused() -> None:
    """A unit without the private client raises AddressingUnavailableError."""

    class NoClient:
        pass

    with pytest.raises(AddressingUnavailableError):
        await async_change_address(NoClient(), 5)


async def test_unit_with_another_backend_is_refused() -> None:
    """A private attribute that is not a tmodbus client is not accepted."""
    with pytest.raises(AddressingUnavailableError):
        await async_change_address(FakeUnit(object()), 5)


async def test_read_address_connects_a_lazy_tmodbus_unit() -> None:
    """The address read establishes the connection before touching the client."""
    transport, client, _ = _make_unit(0x20)
    unit = LazyUnit(client)

    address = await async_read_address(unit)

    assert address == 0x55
    assert transport.calls == [(0x20, 0x46, b"\x46", True)]
    assert unit._conn.connected
    assert unit._conn.connect_calls == 1


async def test_change_address_connects_a_lazy_tmodbus_unit() -> None:
    """The address write establishes the connection before touching the client."""
    transport, client, _ = _make_unit(5)
    unit = LazyUnit(client)

    await async_change_address(unit, 32, commit_delay=0.0)

    assert transport.calls == [(5, 0x47, b"\x47\x20", False)]
    assert unit._conn.connected
    assert unit._conn.connect_calls == 1


async def test_connection_failure_is_not_reported_as_missing_client() -> None:
    """A transport failure propagates and no address frame is sent."""
    with pytest.raises(ModbusConnectionError):
        await async_read_address(FailingUnit())


async def test_change_connection_failure_is_not_reported_as_missing_client() -> None:
    """A transport failure during a write propagates before any address frame."""
    with pytest.raises(ModbusConnectionError):
        await async_change_address(FailingUnit(), 32, commit_delay=0.0)


async def test_backend_error_from_the_client_is_not_masked() -> None:
    """A connection error from the private client is not an unavailable backend."""
    with pytest.raises(ModbusConnectionError):
        await async_read_address(NotConnectedUnit())


@pytest.mark.parametrize(
    "address", [pytest.param(1, id="address-1"), pytest.param(255, id="address-255")]
)
async def test_broadcast_read_uses_unit_zero_and_returns_the_answer(address: int) -> None:
    """A broadcast 0x46 reaches address 0 and accepts the answer from the adapter."""
    client, wire, _protocol = _make_rtu_client(address)

    result = await async_read_broadcast_address(BroadcastUnit(client))

    assert result == address
    assert wire.writes == [b"\x00\x46" + calculate_crc16(b"\x00\x46")]


async def test_broadcast_read_propagates_a_timeout() -> None:
    """No answer is an error, never a default address."""
    client, _wire, _protocol = _make_rtu_client(5, respond=False, timeout=0.01)

    with pytest.raises(TimeoutError):
        await async_read_broadcast_address(BroadcastUnit(client))


async def test_broadcast_read_unwraps_a_smart_transport() -> None:
    """The RTU transport stays in use when it is wrapped by AsyncSmartTransport."""
    protocol = ModbusRtuProtocol(
        on_connection_lost=lambda exc: None,
        timeout=0.05,
    )
    wire = FakeRtuWriteTransport(protocol, 7, True, 0x46)
    protocol.connection_made(wire)
    smart = AsyncSmartTransport(
        FakeRtuTransport(protocol, wire),
        auto_reconnect=False,
    )
    client = AsyncModbusClient(smart, unit_id=1)

    result = await async_read_broadcast_address(BroadcastUnit(client))

    assert result == 7
    assert wire.writes == [b"\x00\x46" + calculate_crc16(b"\x00\x46")]


async def test_broadcast_read_rejects_another_function() -> None:
    """An answer with a wrong function code is not decoded as an address."""
    client, _wire, _protocol = _make_rtu_client(5, response_function=0x47)

    with pytest.raises(FunctionCodeError):
        await async_read_broadcast_address(BroadcastUnit(client))


async def test_broadcast_read_refuses_non_rtu_transport() -> None:
    """A transport without an RTU protocol cannot read a broadcast answer."""
    client = AsyncModbusClient(FakeTransport(), unit_id=1)

    with pytest.raises(AddressingUnavailableError):
        await async_read_broadcast_address(FakeUnit(client))


async def test_broadcast_read_refuses_unit_without_tmodbus_client() -> None:
    """A unit without a tmodbus client cannot send the broadcast request."""

    class NoClient:
        pass

    with pytest.raises(AddressingUnavailableError):
        await async_read_broadcast_address(NoClient())


async def test_broadcast_read_refuses_a_disconnected_rtu_transport() -> None:
    """An RTU transport without a protocol cannot send a broadcast request."""
    client = AsyncModbusClient(DisconnectedRtuTransport(), unit_id=1)

    with pytest.raises(AddressingUnavailableError):
        await async_read_broadcast_address(BroadcastUnit(client))


def test_prog_read_pdu_bytes_and_decoding() -> None:
    """The 0x46 PDU contains the function code and decodes one address byte."""
    pdu = ProgReadPDU()

    assert pdu.encode_request() == b"\x46"
    assert pdu.decode_response(b"\x46\xc3") == 0xC3
    with pytest.raises(ValueError):
        pdu.decode_response(b"")
    with pytest.raises(ValueError):
        pdu.decode_response(b"\x47\x01")


def test_prog_write_pdu_bytes_and_limits() -> None:
    """The 0x47 PDU carries one address byte and expects no answer."""
    pdu = ProgWritePDU(255)

    assert pdu.encode_request() == b"\x47\xff"
    assert pdu.expects_response is False
    assert pdu.decode_response(b"") is None
    with pytest.raises(ValueOutOfRangeError):
        ProgWritePDU(0)
    with pytest.raises(ValueOutOfRangeError):
        ProgWritePDU(256)


async def test_ordinary_operations_need_no_tmodbus_client(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """Reads, writes and commands work through a unit without ``_client``."""
    assert not hasattr(mock_modbus_unit, "_client")
    mock_modbus_unit.holding[0x0040] = [0] * 20
    mock_modbus_unit.holding[0x0060] = [0] * 10
    mock_modbus_unit.holding[0x0081] = 0
    device = BoilerAdapter(mock_modbus_unit, make_header())

    await device.async_read_state()
    await device.async_read_settings()
    await device.async_read_raw(0x0010, 2)
    await device.async_set_dhw_setpoint(60)
    response = await device.async_reset_boiler_errors(timeout=0.05, poll_interval=0.001)

    assert response is CommandResponse.SUCCESS
