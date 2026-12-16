"""Modbus library for ectoControl boiler adapters of the second hardware revision."""

from __future__ import annotations

from .addressing import (
    async_change_address,
    async_read_address,
    async_read_broadcast_address,
)
from .const import (
    AdapterType,
    BoilerStatusBit,
    Command,
    CommandResponse,
    ErrorFlag,
    ExternalConnection,
    RegisterStatus,
    SettingField,
)
from .device import BoilerAdapter, async_read_header
from .errors import (
    AddressingUnavailableError,
    CommandFailedError,
    CommandTimeoutError,
    EctocontrolError,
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

__version__ = "0.2.0"

__all__ = [
    "AdapterInfo",
    "AdapterSettings",
    "AdapterType",
    "AddressingUnavailableError",
    "BoilerAdapter",
    "BoilerMeasurements",
    "BoilerStatusBit",
    "Command",
    "CommandFailedError",
    "CommandResponse",
    "CommandTimeoutError",
    "DeviceHeader",
    "EctocontrolError",
    "ErrorFlag",
    "ExternalConnection",
    "OperatingModes",
    "RegisterStatus",
    "SettingField",
    "UnsupportedDeviceError",
    "ValueOutOfRangeError",
    "__version__",
    "async_change_address",
    "async_read_address",
    "async_read_broadcast_address",
    "async_read_header",
]
