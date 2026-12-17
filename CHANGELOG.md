# Changelog

## 0.3.0 - 2026-12-17

- Added public `SettingSpec` and `SETTING_SPECS` for the eight numeric settings: name, register
  address, minimum, maximum, step, unit, raw bounds and integer flag, with `coerce()` and
  `matches()` helpers. The setpoint bounds are now available to callers without duplicating
  protocol values.
- The write validators use the public specification as their single source of bounds.
- Existing read and write methods and their arguments are unchanged.

## 0.2.0 - 2026-12-16

- Added `async_read_broadcast_address(unit)`: sends `0x46` to the broadcast address `0` and returns
  the address from the answer, which the adapter sends from its current address. It uses the
  existing tmodbus RTU serial connection and does not open or close a connection. A Modbus TCP
  gateway, RTU over TCP, ASCII transport and the pymodbus backend are not supported.
- The broadcast operation raises `AddressingUnavailableError` for a missing tmodbus client or a
  non-RTU transport. A timeout or an invalid answer raises the transport/protocol error; no default
  address is substituted.
- Tests cover returned addresses `1` and `255`, a timeout, a wrong function code, the unsupported
  transport and a unit without a tmodbus client.

## 0.1.1 - 2026-12-16

- Address operations now establish the existing `TmodbusUnit` connection before using the
  private tmodbus client. A closed or not-yet-opened connection no longer appears as
  `AddressingUnavailableError`.
- Transport errors from connection establishment or from the client are no longer converted into
  `AddressingUnavailableError`; that error is reserved for a missing or non-tmodbus client.
- Added tests for a lazy connection on both address operations and for a failing connection.

## 0.1.0 - 2026-12-16

First release of the typed Modbus library for ectoControl boiler adapters of the second hardware
revision.

- Reads the device header (`0x0000…0x0003`) and accepts the OpenTherm (`0x14`), eBus (`0x15`) and
  Navien (`0x16`) adapter types; the first revision (`0x11`) and unknown types are rejected before
  family registers are read.
- Reads adapter info and boiler measurements from `0x0010…0x0023` together with the status block
  `0x0040…0x0053`. Non-valid statuses and documented sentinels become `None`; a valid zero stays
  zero.
- Reads and writes the settings block `0x0030…0x0039`; settings statuses are returned with the
  values and a status of `1` does not hide a stored value. Writes validate ranges before a frame is
  sent, use function `0x10`, and do not verify the stored value.
- Executes command `3` with polling of `0x0081` and command `2` by waiting for the adapter header;
  both report failures with the existing exception hierarchy and never repeat a command.
- Provides raw holding-register dumps and a stateless adapter object over a caller-owned
  `ModbusUnit`; the library does not import Home Assistant or open a connection.
- Supports reading and changing the bus address through `0x46`/`0x47` and the tmodbus client hidden
  behind `TmodbusUnit._client`. The new address range is `1…255`; `0` is broadcast and is not
  written as a device address, while the client's current address may be `0`. The address write
  waits a configurable save pause `commit_delay` (default five seconds; `0` returns immediately)
  so the adapter can store it.
- Tests run on the `modbus-connection` mock backend with a 95 % coverage gate; CI also runs the
  lower and the latest `modbus-connection` 4.x release. The live path was verified on an OpenTherm
  DIN `ec01057` without a boiler.

Behaviour that needs a real boiler, the bit layout of `0x0010`/`0x0023`, the documented factory
address and two adapters on one bus remain open and are listed in `docs/boiler-adapter/DEVICE-FACTS.md`.
