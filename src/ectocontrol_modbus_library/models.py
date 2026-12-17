"""Typed values returned by the adapter object."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, ClassVar

from .const import AdapterType, BoilerStatusBit, ErrorFlag, ExternalConnection, SettingField


@dataclass(frozen=True, slots=True)
class DeviceHeader:
    """Identity of one device on the bus, from holding registers ``0x0000…0x0003``."""

    uid: int
    bus_address: int
    device_type: int
    channel_count: int

    @property
    def adapter_type(self) -> AdapterType | None:
        """Supported adapter family, or ``None`` for an unsupported type code."""
        try:
            return AdapterType(self.device_type)
        except ValueError:
            return None

    @property
    def uid_hex(self) -> str:
        """UID as the six hexadecimal digits shown in the documentation."""
        return f"{self.uid:06X}"


class _StatusProxy:
    """A read-only view that masks fields whose status is not valid.

    The values are copied once from the decoded component, so a later poll does
    not change an already returned object. A field maps to one status address
    or, for a multi-register value such as uptime, to several.
    """

    _ADDRESSES: ClassVar[Mapping[str, tuple[int, ...]]] = {}
    __slots__ = ("_statuses", "_values")

    def __init__(self, source: object, statuses: Mapping[int, int]) -> None:
        """Copy the fields named in ``_ADDRESSES`` and the status map."""
        self._values = {name: getattr(source, name) for name in self._ADDRESSES}
        self._statuses = dict(statuses)

    def __getattr__(self, name: str) -> Any:
        """Return a field only when every guarding status register is valid."""
        addresses = self._ADDRESSES.get(name)
        if addresses is None:
            raise AttributeError(name)
        if any(self._statuses.get(address) != 0 for address in addresses):
            return None
        return self._values[name]


class AdapterInfo(_StatusProxy):
    """Adapter health, versions, uptime and setpoint limits from ``0x0010…0x0017``."""

    __slots__ = ()

    interface: AdapterType | None
    boiler_connected: bool | None
    reset_code: int | None
    hardware_version: int | None
    software_version: int | None
    uptime_seconds: int | None
    ch_min_setpoint: int | None
    ch_max_setpoint: int | None
    dhw_min_setpoint: int | None
    dhw_max_setpoint: int | None

    _ADDRESSES: ClassVar[Mapping[str, tuple[int, ...]]] = {
        "interface": (0x0010,),
        "boiler_connected": (0x0010,),
        "reset_code": (0x0010,),
        "hardware_version": (0x0011,),
        "software_version": (0x0011,),
        "uptime_seconds": (0x0012, 0x0013),
        "ch_min_setpoint": (0x0014,),
        "ch_max_setpoint": (0x0015,),
        "dhw_min_setpoint": (0x0016,),
        "dhw_max_setpoint": (0x0017,),
    }


class BoilerMeasurements(_StatusProxy):
    """Boiler readings and state from ``0x0018…0x0023``."""

    __slots__ = ()

    ch_temperature: float | None
    dhw_temperature: float | None
    pressure: float | None
    dhw_flow: float | None
    modulation: int | None
    flame: bool | None
    heating: bool | None
    dhw: bool | None
    outdoor_temperature: int | None
    error_code_main: int | None
    error_code_additional: int | None
    manufacturer_code: int | None
    model_code: int | None
    error_flags: ErrorFlag | None

    _ADDRESSES: ClassVar[Mapping[str, tuple[int, ...]]] = {
        "ch_temperature": (0x0018,),
        "dhw_temperature": (0x0019,),
        "pressure": (0x001A,),
        "dhw_flow": (0x001B,),
        "modulation": (0x001C,),
        "flame": (0x001D,),
        "heating": (0x001D,),
        "dhw": (0x001D,),
        "outdoor_temperature": (0x0020,),
        "error_code_main": (0x001E,),
        "error_code_additional": (0x001F,),
        "manufacturer_code": (0x0021,),
        "model_code": (0x0022,),
        "error_flags": (0x0023,),
    }

    @property
    def status_bits(self) -> BoilerStatusBit | None:
        """The live boiler flags together, or ``None`` if any of them is unknown."""
        if self.flame is None or self.heating is None or self.dhw is None:
            return None
        bits = BoilerStatusBit(0)
        if self.flame:
            bits |= BoilerStatusBit.FLAME
        if self.heating:
            bits |= BoilerStatusBit.HEATING
        if self.dhw:
            bits |= BoilerStatusBit.DHW
        return bits


@dataclass(frozen=True, slots=True)
class OperatingModes:
    """The three circuit modes stored in bits 0…2 of ``0x0039``."""

    heating: bool
    dhw: bool
    second_circuit: bool

    def as_bits(self) -> int:
        """Packed value with only bits 0…2 populated."""
        bits = 0
        if self.heating:
            bits |= 1 << 0
        if self.dhw:
            bits |= 1 << 1
        if self.second_circuit:
            bits |= 1 << 2
        return bits


@dataclass(frozen=True, slots=True)
class SettingSpec:
    """One numeric setting and the bounds accepted by the library."""

    name: str
    address: int
    minimum: int | float
    maximum: int | float
    step: float
    unit: str | None
    raw_minimum: int
    raw_maximum: int
    integer: bool

    def coerce(self, value: object) -> float | int:
        """Snap a value to the step and reject anything outside the range."""
        if isinstance(value, bool) or not isinstance(value, int | float | str):
            raise ValueError(f"{self.name} takes a number, not {value!r}")
        try:
            number = float(value)
        except ValueError as err:
            raise ValueError(f"{self.name} takes a number, not {value!r}") from err
        if not math.isfinite(number):
            raise ValueError(f"{self.name} takes a finite number, not {value!r}")
        number = round(number, _digits(self.step))
        if not self.minimum <= number <= self.maximum:
            raise ValueError(
                f"{self.name} must be between {self.minimum} and {self.maximum}"
                f" {self.unit or ''}".rstrip()
                + f", not {value!r}"
            )
        return int(number) if self.integer else number

    def matches(self, expected: float | int, stored: Any) -> bool:
        """Whether the value read back is the value that was written."""
        if stored is None:
            return False
        return abs(float(stored) - float(expected)) <= self.step / 2


def _digits(step: float) -> int:
    """How many decimal places the step grants."""
    text = f"{step:f}".rstrip("0")
    return len(text.split(".")[1]) if "." in text else 0


SETTING_SPECS: Mapping[str, SettingSpec] = MappingProxyType(
    {
        "ch_setpoint": SettingSpec(
            "ch_setpoint", int(SettingField.CH_SETPOINT), 0.0, 100.0, 0.1, "°C", 0, 1000, False
        ),
        "ch_failsafe_setpoint": SettingSpec(
            "ch_failsafe_setpoint",
            int(SettingField.CH_FAILSAFE_SETPOINT),
            0.0,
            100.0,
            0.1,
            "°C",
            0,
            1000,
            False,
        ),
        "ch_min_setpoint": SettingSpec(
            "ch_min_setpoint", int(SettingField.CH_MIN_SETPOINT), 0, 100, 1.0, "°C", 0, 100, True
        ),
        "ch_max_setpoint": SettingSpec(
            "ch_max_setpoint", int(SettingField.CH_MAX_SETPOINT), 0, 100, 1.0, "°C", 0, 100, True
        ),
        "dhw_min_setpoint": SettingSpec(
            "dhw_min_setpoint", int(SettingField.DHW_MIN_SETPOINT), 0, 100, 1.0, "°C", 0, 100, True
        ),
        "dhw_max_setpoint": SettingSpec(
            "dhw_max_setpoint", int(SettingField.DHW_MAX_SETPOINT), 0, 100, 1.0, "°C", 0, 100, True
        ),
        "dhw_setpoint": SettingSpec(
            "dhw_setpoint", int(SettingField.DHW_SETPOINT), 0, 100, 1.0, "°C", 0, 100, True
        ),
        "max_modulation": SettingSpec(
            "max_modulation", int(SettingField.MAX_MODULATION), 0, 100, 1.0, "%", 0, 100, True
        ),
    }
)


@dataclass(frozen=True, slots=True)
class AdapterSettings:
    """Writable settings plus their read-back statuses."""

    external_connection: ExternalConnection | None
    ch_setpoint: float
    ch_failsafe_setpoint: float
    ch_min_setpoint: int
    ch_max_setpoint: int
    dhw_min_setpoint: int
    dhw_max_setpoint: int
    dhw_setpoint: int
    max_modulation: int
    modes: OperatingModes
    statuses: Mapping[str, int]
