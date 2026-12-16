"""Exceptions raised by the library itself."""

from __future__ import annotations

from typing import Any


class EctocontrolError(Exception):
    """Base exception for decisions made by this library."""


class UnsupportedDeviceError(EctocontrolError):
    """The header describes a device this library does not serve."""

    def __init__(self, device_type: int) -> None:
        """Remember the unsupported type code from the header."""
        self.device_type = device_type
        super().__init__(f"unsupported ectoControl device type 0x{device_type:02X}")


class ValueOutOfRangeError(EctocontrolError):
    """A value was rejected before a frame was sent."""

    def __init__(self, field: str, value: Any, minimum: Any, maximum: Any) -> None:
        """Remember the field, the rejected value and the allowed bounds."""
        self.field = field
        self.value = value
        self.minimum = minimum
        self.maximum = maximum
        super().__init__(
            f"{field}: {value!r} is outside {minimum!r}..{maximum!r}",
        )


class CommandFailedError(EctocontrolError):
    """The adapter reported a failed command."""

    def __init__(self, code: int) -> None:
        """Remember the command response code."""
        self.code = code
        super().__init__(f"command failed with code {code}")


class CommandTimeoutError(EctocontrolError):
    """A command or a reboot did not finish before the timeout."""

    def __init__(self, message: str = "command did not finish in time") -> None:
        """Describe why the wait ended."""
        super().__init__(message)


class AddressingUnavailableError(EctocontrolError):
    """The unit or transport does not expose the tmodbus path for address functions."""

    def __init__(self, message: str = "tmodbus client is not available") -> None:
        """Describe the missing optional path."""
        super().__init__(message)
