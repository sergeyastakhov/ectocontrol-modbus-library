"""Declarative holding-register blocks read from the adapter."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, cast

from modbus_connection.model import (
    Component,
    NumberField,
    RegisterSpace,
    bits,
    enum,
    gauge,
    integer,
    repeating_group,
    uint32,
)

from .const import (
    COMMAND_REGISTER,
    HEADER_START,
    INTERFACE_BY_CODE,
    SETTINGS_START,
    SETTINGS_STATUS_START,
    STATE_START,
    STATE_STATUS_START,
    TENTHS,
    AdapterType,
    BoilerStatusBit,
    ErrorFlag,
    ExternalConnection,
    SettingField,
)
from .errors import ValueOutOfRangeError
from .models import OperatingModes


def _u8(raw: int) -> int:
    """Take the low byte of an unsigned byte field."""
    return raw & 0xFF


def _scaled_range(
    scale: float,
    minimum: int,
    maximum: int,
) -> Callable[[int], float | None]:
    """Scale a value and reject values outside its documented range."""

    def convert(raw: int) -> float | None:
        if not minimum <= raw <= maximum:
            return None
        return raw * scale

    return convert


def _scaled_u8(scale: float) -> Callable[[int], float]:
    """Scale the low byte of an unsigned byte field."""
    return lambda raw: (raw & 0xFF) * scale


def _interface(raw: int) -> AdapterType | None:
    """Decode the interface type from the high byte of ``0x0010``."""
    return INTERFACE_BY_CODE.get(((raw >> 8) & 0xFF) & 0x07)


def _boiler_connected(raw: int) -> bool:
    """Decode the boiler-link bit from the high byte of ``0x0010``."""
    return bool((raw >> 8) & 0x08)


def _reset_code(raw: int) -> int:
    """Decode the last-reset code from the low byte of ``0x0010``."""
    return raw & 0xFF


def _hardware_version(raw: int) -> int:
    """Decode the hardware version from the high byte of ``0x0011``."""
    return (raw >> 8) & 0xFF


def _software_version(raw: int) -> int:
    """Decode the software version from the low byte of ``0x0011``."""
    return raw & 0xFF


def _modulation(raw: int) -> int | None:
    """Decode the modulation percentage and reject values above 100 %."""
    value = raw & 0xFF
    return value if value <= 100 else None


def _boiler_status(raw: int) -> BoilerStatusBit:
    """Decode the live boiler flags from ``0x001D``."""
    return BoilerStatusBit(raw & 0x3F)


def _error_flags(raw: int) -> ErrorFlag:
    """Decode the OpenTherm error flags from ``0x0023``."""
    return ErrorFlag(raw & 0x3F)


def _outdoor_temperature(raw: int) -> int | None:
    """Decode the signed one-byte outdoor temperature."""
    low = raw & 0xFF
    value = low - 0x100 if low >= 0x80 else low
    return value if -65 <= value <= 100 else None


def _status_bit(value: BoilerStatusBit | None, bit: BoilerStatusBit) -> bool | None:
    """Return one flag of a decoded bit field, or None when it is unknown."""
    if value is None:
        return None
    return bool(value & bit)


def _validate_int(field: str, minimum: int, maximum: int) -> Callable[[Any], int]:
    """Return a validator for an integer field."""

    def validate(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueOutOfRangeError(field, value, minimum, maximum)
        return value

    return validate


def _validate_tenths(field: str, minimum: float, maximum: float) -> Callable[[Any], float]:
    """Return a validator for a decimal field stored in tenths."""

    def validate(value: Any) -> float:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not minimum <= value <= maximum
        ):
            raise ValueOutOfRangeError(field, value, minimum, maximum)
        return float(value)

    return validate


class HeaderBlock(Component):
    """The four header registers ``0x0000…0x0003``."""

    register_space: RegisterSpace = "holding"

    uid_high = bits(HEADER_START, 0, 8)
    uid_low = integer(HEADER_START + 1, signed=False)
    bus_address = bits(HEADER_START + 2, 0, 8)
    device_type = bits(HEADER_START + 3, 8, 8)
    channel_count = bits(HEADER_START + 3, 0, 8)


class StateStatusWord(Component):
    """One signed status word, repeated at ``0x0040…0x0053``."""

    register_space: RegisterSpace = "holding"

    value = integer(STATE_STATUS_START, signed=True)


class StateStatusBlock(Component):
    """Status words guarding the state registers ``0x0010…0x0023``."""

    register_space: RegisterSpace = "holding"

    values = repeating_group(20, StateStatusWord, stride=1)

    def as_map(self) -> dict[int, int]:
        """Map each data-register address to its status."""
        return {
            STATE_START + index: cast(int, word.value) for index, word in enumerate(self.values)
        }


class StateBlock(Component):
    """Adapter info and boiler readings ``0x0010…0x0023``.

    Fields carry their own codecs and sentinels. Status validity is applied by
    the returned ``AdapterInfo`` and ``BoilerMeasurements`` proxies.
    """

    register_space: RegisterSpace = "holding"

    interface: NumberField[AdapterType] = NumberField(
        0x0010,
        signed=False,
        convert=_interface,
    )
    boiler_connected: NumberField[bool] = NumberField(
        0x0010,
        signed=False,
        convert=_boiler_connected,
    )
    reset_code: NumberField[int] = NumberField(
        0x0010,
        signed=False,
        convert=_reset_code,
    )
    hardware_version: NumberField[int] = NumberField(
        0x0011,
        signed=False,
        convert=_hardware_version,
    )
    software_version: NumberField[int] = NumberField(
        0x0011,
        signed=False,
        convert=_software_version,
    )
    uptime_seconds = uint32(0x0012)
    ch_min_setpoint: NumberField[int] = NumberField(
        0x0014,
        signed=False,
        unit="°C",
        nan=(0x7F, 0xFF),
        convert=_u8,
    )
    ch_max_setpoint: NumberField[int] = NumberField(
        0x0015,
        signed=False,
        unit="°C",
        nan=(0x7F, 0xFF),
        convert=_u8,
    )
    dhw_min_setpoint: NumberField[int] = NumberField(
        0x0016,
        signed=False,
        unit="°C",
        nan=(0x7F, 0xFF),
        convert=_u8,
    )
    dhw_max_setpoint: NumberField[int] = NumberField(
        0x0017,
        signed=False,
        unit="°C",
        nan=(0x7F, 0xFF),
        convert=_u8,
    )
    ch_temperature: NumberField[float] = NumberField(
        0x0018,
        signed=True,
        unit="°C",
        nan=0x7FFF,
        convert=_scaled_range(TENTHS, -1000, 1000),
    )
    dhw_temperature: NumberField[float] = NumberField(
        0x0019,
        signed=False,
        unit="°C",
        nan=0x7FFF,
        convert=_scaled_range(TENTHS, 0, 1000),
    )
    pressure: NumberField[float] = NumberField(
        0x001A,
        signed=False,
        unit="bar",
        nan=(0x7F, 0xFF),
        convert=_scaled_u8(TENTHS),
    )
    dhw_flow: NumberField[float] = NumberField(
        0x001B,
        signed=False,
        unit="L/min",
        nan=(0x7F, 0xFF),
        convert=_scaled_u8(TENTHS),
    )
    modulation: NumberField[int] = NumberField(
        0x001C,
        signed=False,
        unit="%",
        nan=(0x7F, 0xFF),
        convert=_modulation,
    )
    boiler_status: NumberField[BoilerStatusBit] = NumberField(
        0x001D,
        signed=False,
        convert=_boiler_status,
    )
    error_code_main = integer(0x001E, signed=False, nan=0x7FFF)
    error_code_additional = integer(0x001F, signed=False, nan=0x7FFF)
    outdoor_temperature: NumberField[int] = NumberField(
        0x0020,
        signed=False,
        unit="°C",
        nan=(0x7F, 0xFF),
        convert=_outdoor_temperature,
    )
    manufacturer_code = integer(0x0021, signed=False, nan=0x7FFF)
    model_code = integer(0x0022, signed=False, nan=0x7FFF)
    error_flags: NumberField[ErrorFlag] = NumberField(
        0x0023,
        signed=False,
        convert=_error_flags,
    )

    @property
    def flame(self) -> bool | None:
        """Whether the burner is lit."""
        return _status_bit(self.boiler_status, BoilerStatusBit.FLAME)

    @property
    def heating(self) -> bool | None:
        """Whether the heating circuit is active."""
        return _status_bit(self.boiler_status, BoilerStatusBit.HEATING)

    @property
    def dhw(self) -> bool | None:
        """Whether domestic hot water is active."""
        return _status_bit(self.boiler_status, BoilerStatusBit.DHW)


class SettingsStatusWord(Component):
    """One signed status word, repeated at ``0x0060…0x0069``."""

    register_space: RegisterSpace = "holding"

    value = integer(SETTINGS_STATUS_START, signed=True)


class SettingsStatusBlock(Component):
    """Status words guarding the settings ``0x0030…0x0039``."""

    register_space: RegisterSpace = "holding"

    values = repeating_group(10, SettingsStatusWord, stride=1)

    def as_map(self) -> dict[int, int]:
        """Map each settings-data address to its status."""
        return {
            SETTINGS_START + index: cast(int, word.value) for index, word in enumerate(self.values)
        }


class SettingsBlock(Component):
    """The ten settings registers ``0x0030…0x0039``."""

    register_space: RegisterSpace = "holding"

    external_connection = enum(
        SettingField.EXTERNAL_CONNECTION,
        ExternalConnection,
        signed=False,
        writable=_validate_int("external_connection", 0, 1),
        force_fc16=True,
    )
    ch_setpoint = gauge(
        SettingField.CH_SETPOINT,
        TENTHS,
        signed=True,
        unit="°C",
        writable=_validate_tenths("ch_setpoint", 0.0, 100.0),
        force_fc16=True,
    )
    ch_failsafe_setpoint = gauge(
        SettingField.CH_FAILSAFE_SETPOINT,
        TENTHS,
        signed=True,
        unit="°C",
        writable=_validate_tenths("ch_failsafe_setpoint", 0.0, 100.0),
        force_fc16=True,
    )
    ch_min_setpoint: NumberField[int] = NumberField(
        SettingField.CH_MIN_SETPOINT,
        signed=False,
        unit="°C",
        convert=_u8,
        writable=_validate_int("ch_min_setpoint", 0, 100),
        force_fc16=True,
    )
    ch_max_setpoint: NumberField[int] = NumberField(
        SettingField.CH_MAX_SETPOINT,
        signed=False,
        unit="°C",
        convert=_u8,
        writable=_validate_int("ch_max_setpoint", 0, 100),
        force_fc16=True,
    )
    dhw_min_setpoint: NumberField[int] = NumberField(
        SettingField.DHW_MIN_SETPOINT,
        signed=False,
        unit="°C",
        convert=_u8,
        writable=_validate_int("dhw_min_setpoint", 0, 100),
        force_fc16=True,
    )
    dhw_max_setpoint: NumberField[int] = NumberField(
        SettingField.DHW_MAX_SETPOINT,
        signed=False,
        unit="°C",
        convert=_u8,
        writable=_validate_int("dhw_max_setpoint", 0, 100),
        force_fc16=True,
    )
    dhw_setpoint: NumberField[int] = NumberField(
        SettingField.DHW_SETPOINT,
        signed=False,
        unit="°C",
        convert=_u8,
        writable=_validate_int("dhw_setpoint", 0, 100),
        force_fc16=True,
    )
    max_modulation: NumberField[int] = NumberField(
        SettingField.MAX_MODULATION,
        signed=False,
        unit="%",
        convert=_u8,
        writable=_validate_int("max_modulation", 0, 100),
        force_fc16=True,
    )
    modes: NumberField[int] = NumberField(
        SettingField.MODES,
        signed=False,
        writable=_validate_int("modes", 0, 0xFFFF),
        force_fc16=True,
    )

    @property
    def operating_modes(self) -> OperatingModes:
        """The three circuit flags as a value object."""
        value = self.modes or 0
        return OperatingModes(
            heating=bool(value & 0x01),
            dhw=bool(value & 0x02),
            second_circuit=bool(value & 0x04),
        )


class CommandBlock(Component):
    """The command register ``0x0080``, written through the component API."""

    register_space: RegisterSpace = "holding"

    command: NumberField[int] = NumberField(
        COMMAND_REGISTER,
        signed=False,
        writable=_validate_int("command", 2, 3),
        force_fc16=True,
    )
