"""Addresses, ranges and enumerations are part of the protocol contract."""

from __future__ import annotations

from ectocontrol_modbus_library import (
    AdapterType,
    BoilerStatusBit,
    Command,
    CommandResponse,
    ErrorFlag,
    ExternalConnection,
    RegisterStatus,
    SettingField,
)
from ectocontrol_modbus_library.const import (
    ADDRESS_MAX,
    ADDRESS_MIN,
    HEADER_COUNT,
    HEADER_START,
    SETTINGS_COUNT,
    SETTINGS_START,
    SETTINGS_STATUS_START,
    STATE_COUNT,
    STATE_START,
    STATE_STATUS_START,
)


def test_register_blocks() -> None:
    """The three readable blocks have the documented start and length."""
    assert (HEADER_START, HEADER_COUNT) == (0x0000, 4)
    assert (STATE_START, STATE_COUNT) == (0x0010, 20)
    assert (STATE_STATUS_START, STATE_COUNT) == (0x0040, 20)
    assert (SETTINGS_START, SETTINGS_COUNT) == (0x0030, 10)
    assert (SETTINGS_STATUS_START, SETTINGS_COUNT) == (0x0060, 10)
    assert (ADDRESS_MIN, ADDRESS_MAX) == (1, 255)


def test_protocol_enumerations() -> None:
    """Addresses, flags, commands and response codes keep their wire values."""
    assert AdapterType.OPEN_THERM == 0x14
    assert AdapterType.EBUS == 0x15
    assert AdapterType.NAVIEN == 0x16
    assert BoilerStatusBit.FLAME == 0x01
    assert BoilerStatusBit.HEATING == 0x02
    assert BoilerStatusBit.DHW == 0x04
    assert ErrorFlag.BOILER_LOCKED == 0x02
    assert ErrorFlag.IGNITION_FAILURE == 0x08
    assert RegisterStatus.EXCHANGE_ERROR == -2
    assert RegisterStatus.VALID == 0
    assert Command.REBOOT_ADAPTER == 2
    assert Command.RESET_BOILER_ERRORS == 3
    assert CommandResponse.PROCESSING == 2
    assert CommandResponse.NO_RESPONSE == -1
    assert CommandResponse.UNSUPPORTED_BY_BOILER == -4
    assert ExternalConnection.ADAPTER_TO_BOILER == 0
    assert ExternalConnection.BOILER_TO_EXTERNAL == 1
    assert SettingField.CH_SETPOINT == 0x0031
    assert SettingField.MODES == 0x0039
