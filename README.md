# ectocontrol-modbus-library

Async Modbus RTU library for ectoControl devices. The first family is the boiler adapter of the
second hardware revision (OpenTherm, eBus and Navien interfaces); the instance available for
verification is the OpenTherm adapter in a DIN-rail enclosure, article `ec01057`.

![OpenTherm DIN adapter, article ec01057](https://raw.githubusercontent.com/sergeyastakhov/ectocontrol-modbus-library/main/docs/boiler-adapter/images/adapter-opentherm-din-1.jpg)

The protocol register map, the live-verification report and the remaining open questions are in
[`docs/boiler-adapter/DEVICE-FACTS.md`](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/DEVICE-FACTS.md)
and
[`docs/boiler-adapter/RESEARCH-LOG.md`](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/RESEARCH-LOG.md).
The first live session was run without a boiler; behaviour that needs a boiler is marked as
unverified.

## Installation

```console
pip install ectocontrol-modbus-library
```

The library requires Python 3.14 and `modbus-connection[tmodbus]>=4.12.4,<5`. It does not import
Home Assistant and it never opens or closes a connection: the caller passes a `ModbusUnit` from
[`modbus-connection`](https://home-assistant-libs.github.io/modbus-connection/).

## Reading

```python
import asyncio

from modbus_connection import ModbusSerialParams
from modbus_connection.tmodbus import ModbusConnection

from ectocontrol_modbus_library import BoilerAdapter, async_read_header


async def main() -> None:
    connection = ModbusConnection(ModbusSerialParams(device="/dev/ttyUSB0", baudrate=19200))
    await connection.connect()
    try:
        unit = connection.for_unit(1)
        header = await async_read_header(unit)
        device = BoilerAdapter(unit, header)
        info, measurements = await device.async_read_state()
        settings = await device.async_read_settings()
        print(header.uid_hex, info, measurements, settings)
    finally:
        await connection.close()


asyncio.run(main())
```

The adapter answers with a UID, device type, channel count, adapter information, boiler
measurements and readable settings. Each read operation addresses the bus again; the object keeps
no measurement cache. A reading whose status register is not valid comes back as `None`, not as
zero. This matters without a boiler: measurements then arrive as zeros with status `1` or `-1`.

The supported device types are `0x14` (OpenTherm), `0x15` (eBus) and `0x16` (Navien). Type `0x11`
and any other type raise `UnsupportedDeviceError` before the family registers are read.

## Writing and commands

```python
from ectocontrol_modbus_library import ExternalConnection, OperatingModes

await device.async_set_ch_setpoint(45.0)
await device.async_set_dhw_setpoint(60)
await device.async_set_max_modulation(100)
await device.async_set_modes(OperatingModes(heating=True, dhw=True, second_circuit=False))
await device.async_set_external_connection(ExternalConnection.ADAPTER_TO_BOILER)

await device.async_reset_boiler_errors()
await device.async_reboot()
```

Writes are checked against their ranges before a frame is sent. The library sends the write and
does not wait for or verify the stored value; read the settings back if confirmation is needed.
Status `1` in a settings register means that the master did not write the value after boot, not
that the value is absent. In particular, `0x0031` reads back as zero after a restart while `0x0039`
is retained.

The bounds of the eight numeric settings are public:

```python
from ectocontrol_modbus_library import SETTING_SPECS, SettingField

setpoint = SETTING_SPECS["ch_setpoint"]
assert setpoint.name == "ch_setpoint"
assert setpoint.address == SettingField.CH_SETPOINT
assert (setpoint.minimum, setpoint.maximum, setpoint.step, setpoint.unit) == (
    0.0,
    100.0,
    0.1,
    "°C",
)
assert (setpoint.raw_minimum, setpoint.raw_maximum, setpoint.integer) == (0, 1000, False)
assert setpoint.coerce("45.06") == 45.1
assert setpoint.matches(45.1, 45.14)
```

`SETTING_SPECS` covers `ch_setpoint`, `ch_failsafe_setpoint`, `ch_min_setpoint`,
`ch_max_setpoint`, `dhw_min_setpoint`, `dhw_max_setpoint`, `dhw_setpoint` and `max_modulation`.
External connection and operating modes are represented by `ExternalConnection` and `OperatingModes`
instead of numeric bounds.

Command `3` writes `0x0080` and polls `0x0081` until it leaves the processing state. A negative
answer raises `CommandFailedError` with the code; a timeout raises `CommandTimeoutError` and the
command is not repeated. Command `2` reboots the adapter, does not rely on `0x0081`, waits for the
adapter header to return and raises `CommandTimeoutError` if it does not. Without a boiler, command
`3` can return `0`; the library does not claim that the boiler executed the reset.

## Bus address

```python
from ectocontrol_modbus_library import (
    async_change_address,
    async_read_address,
    async_read_broadcast_address,
)

current = await async_read_address(unit)
found = await async_read_broadcast_address(unit)
await async_change_address(unit, 5)
```

`0x46` and `0x47` are not part of the public `ModbusUnit` contract. The address functions therefore
use the tmodbus client hidden behind `TmodbusUnit._client`; if the unit has no such client (for
example, the pymodbus backend), they raise `AddressingUnavailableError` and send no frame. They do
not open a second connection.

`async_read_broadcast_address` sends `0x46` to the broadcast address `0` and reads the answer from
the adapter's current address. The adapter answers from that current address, so this operation
works over a local serial port with the tmodbus RTU transport, including when it is wrapped by
`AsyncSmartTransport`. It is unavailable through a Modbus TCP gateway, the RTU-over-TCP and ASCII
transports, and the pymodbus backend; those raise `AddressingUnavailableError`. The other address
operations do not use this RTU-protocol-specific path and remain limited only by the tmodbus client
and by whether a gateway forwards the extended functions `0x46`/`0x47`. The caller decides whether
the returned address is usable and what to do if more than one adapter is on the bus; the operation
never substitutes a default address. A missing answer or an invalid answer raises an error.

The new address must be in `1…255`; `0` is the Modbus broadcast address and is rejected as an
address to write. The write is sent to the client's current address and expects no response; that
current address may itself be `0`, in which case the request is broadcast and the consequences for
other devices on the bus are the caller's risk. The only decision about whether a write is needed
is the comparison of the requested address with the current one; equal addresses produce no frame.
After the write, the library waits
for the configurable save pause `commit_delay`; the default is five seconds, and `0` returns without
waiting:

```python
await async_change_address(unit, 5)  # five-second default
await async_change_address(unit, 5, commit_delay=0.5)  # caller's own pause
await async_change_address(unit, 5, commit_delay=0)  # no wait
```

The pause is needed because the adapter stores the address with a delay: after 0.3 s and a power
cycle the address reverted, after 5 s it was retained. A shorter pause is the caller's risk. The
caller checks the new address by reading the header, and a caller must not poll the same adapter
during a positive save pause.

## Limitations

- Only the boiler adapter of the second hardware revision is supported.
- The live session used an OpenTherm adapter without a boiler. Values, flags and commands that
  need a real boiler, the bit layout of `0x0010`/`0x0023`, the factory address and behaviour with
  two adapters on one bus remain unverified.
- The read-back of a setting is not automatic. `0x0031` may read as zero with status `1` after a
  restart, while `0x0039` is kept.
- The address path depends on the private tmodbus client attribute. It is covered by tests with a
  fake transport and was checked on the live adapter with `modbus-connection` 4.12.4 and
  `tmodbus` 0.6.2; it must be checked again on a live Home Assistant when the dependency changes.
- Broadcast address reading uses the private tmodbus RTU protocol to accept an answer from an
  unknown address. It works only through a serial tmodbus RTU port, not through a Modbus TCP
  gateway, RTU over TCP, ASCII or the pymodbus backend. The caller must handle a bus with more than
  one adapter.
- Addresses `248…255` are reserved by the Modbus specification but work directly on the tested
  adapter; TCP gateways were not tested with them.

## Documentation

- [Device facts and register map](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/DEVICE-FACTS.md)
- [Bench plan](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/BENCH-PLAN.md)
- [Research log](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/RESEARCH-LOG.md)
- [Changelog](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/CHANGELOG.md)

## Development

```console
pip install -e ".[test]"
ruff format --check .
ruff check .
mypy src
pytest --cov=ectocontrol_modbus_library --cov-report=term-missing
```

Tests use the mock backend of `modbus-connection`; no hardware and no Home Assistant are needed.
CI runs the suite against the lower and the latest `modbus-connection` 4.x release and checks the
version/tag pair before publishing.

## License

MIT.
