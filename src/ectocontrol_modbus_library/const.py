"""Addresses, value types and protocol constants of ectoControl boiler adapters."""

from __future__ import annotations

from enum import IntEnum, IntFlag

MANUFACTURER = "ectoControl"

HEADER_START = 0x0000
HEADER_COUNT = 4

STATE_START = 0x0010
STATE_COUNT = 20
STATE_STATUS_START = 0x0040
STATE_STATUS_COUNT = 20

SETTINGS_START = 0x0030
SETTINGS_COUNT = 10
SETTINGS_STATUS_START = 0x0060
SETTINGS_STATUS_COUNT = 10

COMMAND_REGISTER = 0x0080
COMMAND_RESPONSE_REGISTER = 0x0081

ADDRESS_MIN = 1
ADDRESS_MAX = 255
ADDRESS_COMMIT_DELAY_SECONDS = 5.0
ADDRESSING_RETRY_DELAY_SECONDS = 0.2

COMMAND_TIMEOUT_SECONDS = 10.0
COMMAND_POLL_INTERVAL_SECONDS = 0.2
REBOOT_SETTLE_SECONDS = 1.0

RAW_START_MAX = 0xFFFF
RAW_COUNT_MAX = 125

SENTINEL_16 = 0x7FFF
SENTINEL_8_VALUES = (0x7F, 0xFF)
TENTHS = 0.1

SUPPORTED_DEVICE_TYPES = frozenset({0x14, 0x15, 0x16})


class AdapterType(IntEnum):
    """Supported adapter families of the second hardware revision."""

    OPEN_THERM = 0x14
    EBUS = 0x15
    NAVIEN = 0x16


class BoilerStatusBit(IntFlag):
    """Bits of ``0x001D``: what the boiler is doing right now."""

    FLAME = 1 << 0
    HEATING = 1 << 1
    DHW = 1 << 2


class ErrorFlag(IntFlag):
    """OpenTherm error bits of ``0x0023``."""

    MAINTENANCE_REQUIRED = 1 << 0
    BOILER_LOCKED = 1 << 1
    LOW_WATER_PRESSURE = 1 << 2
    IGNITION_FAILURE = 1 << 3
    LOW_AIR_PRESSURE = 1 << 4
    OVERHEAT = 1 << 5


class RegisterStatus(IntEnum):
    """Meaning of a status register ``X + 0x30`` for data register ``X``."""

    EXCHANGE_ERROR = -2
    UNSUPPORTED = -1
    VALID = 0
    NOT_READY = 1


class ExternalConnection(IntEnum):
    """Where the adapter sits in the heating circuit (``0x0030``)."""

    ADAPTER_TO_BOILER = 0
    BOILER_TO_EXTERNAL = 1


class Command(IntEnum):
    """Commands accepted in ``0x0080``."""

    REBOOT_ADAPTER = 2
    RESET_BOILER_ERRORS = 3


class CommandResponse(IntEnum):
    """Values of the command response register ``0x0081``."""

    SUCCESS = 0
    NO_COMMAND = 1
    PROCESSING = 2
    NO_RESPONSE = -1
    UNSUPPORTED_BY_ADAPTER = -2
    UNSUPPORTED_DEVICE_ID = -3
    UNSUPPORTED_BY_BOILER = -4
    EXECUTION_ERROR = -5


class SettingField(IntEnum):
    """Holding-register addresses of the writable settings."""

    EXTERNAL_CONNECTION = 0x0030
    CH_SETPOINT = 0x0031
    CH_FAILSAFE_SETPOINT = 0x0032
    CH_MIN_SETPOINT = 0x0033
    CH_MAX_SETPOINT = 0x0034
    DHW_MIN_SETPOINT = 0x0035
    DHW_MAX_SETPOINT = 0x0036
    DHW_SETPOINT = 0x0037
    MAX_MODULATION = 0x0038
    MODES = 0x0039


SETTING_STATUS_OFFSET = 0x0030
SETTING_NAMES: dict[int, str] = {
    0x0030: "external_connection",
    0x0031: "ch_setpoint",
    0x0032: "ch_failsafe_setpoint",
    0x0033: "ch_min_setpoint",
    0x0034: "ch_max_setpoint",
    0x0035: "dhw_min_setpoint",
    0x0036: "dhw_max_setpoint",
    0x0037: "dhw_setpoint",
    0x0038: "max_modulation",
    0x0039: "modes",
}

INTERFACE_BY_CODE: dict[int, AdapterType] = {
    0: AdapterType.OPEN_THERM,
    1: AdapterType.EBUS,
    2: AdapterType.NAVIEN,
}
