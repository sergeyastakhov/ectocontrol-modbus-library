"""The adapter object and its read, write and command operations."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, cast

from modbus_connection import ModbusError

from .blocks import (
    CommandBlock,
    HeaderBlock,
    SettingsBlock,
    SettingsStatusBlock,
    StateBlock,
    StateStatusBlock,
)
from .const import (
    COMMAND_POLL_INTERVAL_SECONDS,
    COMMAND_RESPONSE_REGISTER,
    COMMAND_TIMEOUT_SECONDS,
    RAW_COUNT_MAX,
    RAW_START_MAX,
    REBOOT_SETTLE_SECONDS,
    SETTING_NAMES,
    SUPPORTED_DEVICE_TYPES,
    Command,
    CommandResponse,
    ExternalConnection,
)
from .errors import (
    CommandFailedError,
    CommandTimeoutError,
    UnsupportedDeviceError,
    ValueOutOfRangeError,
)
from .models import (
    AdapterInfo,
    AdapterSettings,
    BoilerMeasurements,
    DeviceHeader,
    OperatingModes,
)

if TYPE_CHECKING:
    from modbus_connection import ModbusUnit


def _command_value(command: object) -> Command:
    """Accept only the two documented commands."""
    if isinstance(command, bool) or not isinstance(command, int):
        raise ValueOutOfRangeError("command", command, 2, 3)
    try:
        value = Command(command)
    except (TypeError, ValueError) as err:
        raise ValueOutOfRangeError("command", command, 2, 3) from err
    return value


def _settings_from(
    block: SettingsBlock,
    statuses: Mapping[int, int],
) -> AdapterSettings:
    """Build the public settings model from the decoded component."""
    return AdapterSettings(
        external_connection=block.external_connection,
        ch_setpoint=cast(float, block.ch_setpoint),
        ch_failsafe_setpoint=cast(float, block.ch_failsafe_setpoint),
        ch_min_setpoint=cast(int, block.ch_min_setpoint),
        ch_max_setpoint=cast(int, block.ch_max_setpoint),
        dhw_min_setpoint=cast(int, block.dhw_min_setpoint),
        dhw_max_setpoint=cast(int, block.dhw_max_setpoint),
        dhw_setpoint=cast(int, block.dhw_setpoint),
        max_modulation=cast(int, block.max_modulation),
        modes=block.operating_modes,
        statuses=MappingProxyType(
            {SETTING_NAMES[address]: statuses[address] for address in SETTING_NAMES}
        ),
    )


async def async_read_header(unit: ModbusUnit) -> DeviceHeader:
    """Read and parse holding registers ``0x0000…0x0003``."""
    block = HeaderBlock(unit)
    await block.async_update()
    return DeviceHeader(
        uid=(cast(int, block.uid_high) << 16) | cast(int, block.uid_low),
        bus_address=cast(int, block.bus_address),
        device_type=cast(int, block.device_type),
        channel_count=cast(int, block.channel_count),
    )


class BoilerAdapter:
    """One ectoControl boiler adapter reached through a caller-owned ``ModbusUnit``.

    The object does not open or close the transport and does not cache readings:
    each read operation asks the adapter again. It keeps only the header it was
    constructed with and the connection-bound register blocks.
    """

    def __init__(self, unit: ModbusUnit, header: DeviceHeader) -> None:
        """Bind to one unit after checking that the header type is supported."""
        if header.device_type not in SUPPORTED_DEVICE_TYPES:
            raise UnsupportedDeviceError(header.device_type)
        self._unit = unit
        self.header = header
        self._state_status_block = StateStatusBlock(unit)
        self._state_block = StateBlock(unit)
        self._settings_block = SettingsBlock(unit)
        self._settings_status_block = SettingsStatusBlock(unit)
        self._command_block = CommandBlock(unit)

    async def async_read_state(self) -> tuple[AdapterInfo, BoilerMeasurements]:
        """Read adapter info and boiler measurements, then mask invalid statuses."""
        await self._state_block.async_update()
        await self._state_status_block.async_update()
        statuses = self._state_status_block.as_map()
        return (
            AdapterInfo(self._state_block, statuses),
            BoilerMeasurements(self._state_block, statuses),
        )

    async def async_read_settings(self) -> AdapterSettings:
        """Read settings and their statuses without hiding stored values."""
        await self._settings_block.async_update()
        await self._settings_status_block.async_update()
        return _settings_from(self._settings_block, self._settings_status_block.as_map())

    async def async_read_raw(self, start_address: int, count: int) -> list[int]:
        """Read any contiguous holding-register range without decoding it."""
        if (
            isinstance(start_address, bool)
            or not isinstance(start_address, int)
            or not 0 <= start_address <= RAW_START_MAX
        ):
            raise ValueOutOfRangeError("start_address", start_address, 0, RAW_START_MAX)
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= RAW_COUNT_MAX:
            raise ValueOutOfRangeError("count", count, 1, RAW_COUNT_MAX)
        if start_address + count - 1 > RAW_START_MAX:
            raise ValueOutOfRangeError("start_address", start_address, 0, RAW_START_MAX - count + 1)
        values = await self._unit.read_holding_registers(start_address, count)
        return [int(value) for value in values]

    async def async_set_external_connection(self, mode: ExternalConnection | int) -> None:
        """Write the external-connection mode at ``0x0030``."""
        await self._settings_block.write("external_connection", mode)

    async def async_set_ch_setpoint(self, value: float) -> None:
        """Write the CH setpoint at ``0x0031`` in 0.1 °C steps."""
        await self._settings_block.write("ch_setpoint", value)

    async def async_set_ch_failsafe_setpoint(self, value: float) -> None:
        """Write the CH failsafe setpoint at ``0x0032`` in 0.1 °C steps."""
        await self._settings_block.write("ch_failsafe_setpoint", value)

    async def async_set_ch_min_setpoint(self, value: int) -> None:
        """Write the CH lower limit at ``0x0033`` in °C."""
        await self._settings_block.write("ch_min_setpoint", value)

    async def async_set_ch_max_setpoint(self, value: int) -> None:
        """Write the CH upper limit at ``0x0034`` in °C."""
        await self._settings_block.write("ch_max_setpoint", value)

    async def async_set_dhw_min_setpoint(self, value: int) -> None:
        """Write the DHW lower limit at ``0x0035`` in °C."""
        await self._settings_block.write("dhw_min_setpoint", value)

    async def async_set_dhw_max_setpoint(self, value: int) -> None:
        """Write the DHW upper limit at ``0x0036`` in °C."""
        await self._settings_block.write("dhw_max_setpoint", value)

    async def async_set_dhw_setpoint(self, value: int) -> None:
        """Write the DHW setpoint at ``0x0037`` in °C."""
        await self._settings_block.write("dhw_setpoint", value)

    async def async_set_max_modulation(self, value: int) -> None:
        """Write the modulation limit at ``0x0038`` in percent."""
        await self._settings_block.write("max_modulation", value)

    async def async_set_modes(self, modes: OperatingModes) -> None:
        """Write bits 0…2 of ``0x0039`` and preserve its other bits."""
        current = (await self._unit.read_holding_registers(0x0039, 1))[0]
        raw = (current & ~0x0007) | modes.as_bits()
        await self._settings_block.write("modes", raw)

    async def async_execute_command(
        self,
        command: int | Command,
        *,
        timeout: float = COMMAND_TIMEOUT_SECONDS,
        poll_interval: float = COMMAND_POLL_INTERVAL_SECONDS,
        reboot_settle: float = REBOOT_SETTLE_SECONDS,
    ) -> CommandResponse:
        """Execute command 2 or 3, or reject any other value before writing."""
        value = _command_value(command)
        await self._command_block.write("command", int(value))
        if value is Command.RESET_BOILER_ERRORS:
            return await self._wait_for_reset(timeout, poll_interval)
        return await self._wait_for_reboot(timeout, poll_interval, reboot_settle)

    async def _wait_for_reset(self, timeout: float, poll_interval: float) -> CommandResponse:
        """Poll ``0x0081`` until command 3 leaves the processing state."""
        deadline = time.monotonic() + max(timeout, 0.0)
        while True:
            response = await self._unit.read_holding_registers(COMMAND_RESPONSE_REGISTER, 1)
            code = response[0]
            code = code - 0x10000 if code >= 0x8000 else code
            if code == CommandResponse.SUCCESS:
                return CommandResponse.SUCCESS
            if code == CommandResponse.PROCESSING:
                if time.monotonic() >= deadline:
                    raise CommandTimeoutError("command 3 did not finish in time")
                await asyncio.sleep(max(poll_interval, 0.0))
                continue
            raise CommandFailedError(code)

    async def _wait_for_reboot(
        self,
        timeout: float,
        poll_interval: float,
        reboot_settle: float,
    ) -> CommandResponse:
        """Wait for the adapter header after command 2 without polling ``0x0081``."""
        deadline = time.monotonic() + max(timeout, 0.0)
        await asyncio.sleep(min(max(reboot_settle, 0.0), max(timeout, 0.0)))
        while True:
            try:
                header = await async_read_header(self._unit)
            except ModbusError:
                header = None
            if (
                header is not None
                and header.uid == self.header.uid
                and header.device_type == self.header.device_type
            ):
                return CommandResponse.SUCCESS
            if time.monotonic() >= deadline:
                raise CommandTimeoutError("adapter did not return after reboot")
            remaining = deadline - time.monotonic()
            await asyncio.sleep(min(max(poll_interval, 0.0), max(remaining, 0.0)))

    async def async_reset_boiler_errors(
        self,
        *,
        timeout: float = COMMAND_TIMEOUT_SECONDS,
        poll_interval: float = COMMAND_POLL_INTERVAL_SECONDS,
    ) -> CommandResponse:
        """Run command 3 and wait for its response."""
        return await self.async_execute_command(
            Command.RESET_BOILER_ERRORS,
            timeout=timeout,
            poll_interval=poll_interval,
        )

    async def async_reboot(
        self,
        *,
        timeout: float = COMMAND_TIMEOUT_SECONDS,
        poll_interval: float = COMMAND_POLL_INTERVAL_SECONDS,
        reboot_settle: float = REBOOT_SETTLE_SECONDS,
    ) -> CommandResponse:
        """Run command 2 and wait for the adapter to answer again."""
        return await self.async_execute_command(
            Command.REBOOT_ADAPTER,
            timeout=timeout,
            poll_interval=poll_interval,
            reboot_settle=reboot_settle,
        )


__all__ = ["BoilerAdapter", "async_read_header"]
