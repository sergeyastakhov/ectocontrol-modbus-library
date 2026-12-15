# ectocontrol-modbus-library

Async Modbus RTU library for ectoControl devices. The first family is the boiler adapter of the
second hardware revision (OpenTherm, eBus and Navien interfaces); the instance available for
verification is the OpenTherm adapter in a DIN-rail enclosure, article `ec01057`.

![OpenTherm DIN adapter, article ec01057](https://raw.githubusercontent.com/sergeyastakhov/ectocontrol-modbus-library/main/docs/boiler-adapter/images/adapter-opentherm-din-1.jpg)

The library is being prepared. The protocol register map and open questions are collected in
[`docs/boiler-adapter/DEVICE-FACTS.md`](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/DEVICE-FACTS.md);
the live verification programme is in
[`docs/boiler-adapter/BENCH-PLAN.md`](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/BENCH-PLAN.md).
No public API exists until the documentation has been confirmed on the device and the OpenSpec
change is approved.

## Intended contract

- The caller owns the `ModbusUnit` from
  [`modbus-connection`](https://home-assistant-libs.github.io/modbus-connection/); the library never
  opens or closes a connection and never imports Home Assistant.
- The adapter has a common device header with a unique identifier, bus address, type and channel
  count, and a family-specific register map for the boiler adapter.
- Values documented as “not supported” or “not read yet” are returned as missing data, not as
  numbers.
- Reading and changing the bus address is planned through the protocol functions `0x46`/`0x47` and
  the tmodbus client. Those functions are outside the `ModbusUnit` contract, so the address path
  relies on the closed `TmodbusUnit._client` attribute; when it is unavailable the operation raises
  `AddressingUnavailableError` instead of opening a second connection. Address change is targeted at
  the current address and is confirmed by reading the header at the new address; the library does
  not broadcast the change. After the write it waits at least five seconds without bus requests,
  because the adapter stores the address with a delay: in the live test the address reverted after
  0.3 s and a power cycle, while a 5 s pause kept it.

## Dependencies and tests

The planned dependency is `modbus-connection[tmodbus]>=4.12.4,<5`; the floor is the version pinned
by the `modbus` integration of Home Assistant 2026.10.4, and tmodbus is needed for the address PDU.
The library is typed (`py.typed`) and its tests are planned to run on the mock backend of
`modbus-connection`, without hardware and without Home Assistant; the address path is tested against
the tmodbus version of that Home Assistant release.

## Documentation

- [Device facts and register map](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/DEVICE-FACTS.md)
- [Bench plan](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/BENCH-PLAN.md)
- [Research log](https://github.com/sergeyastakhov/ectocontrol-modbus-library/blob/main/docs/boiler-adapter/RESEARCH-LOG.md)

## License

MIT.
