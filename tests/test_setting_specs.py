"""Public descriptions of the numeric settings and their write bounds."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit
from support import make_header

from ectocontrol_modbus_library import (
    SETTING_SPECS,
    BoilerAdapter,
    SettingField,
    SettingSpec,
    ValueOutOfRangeError,
)


def _device(mock_modbus_unit: MockModbusUnit) -> BoilerAdapter:
    """Build an adapter with a supported header."""
    return BoilerAdapter(mock_modbus_unit, make_header())


def test_setting_specs_describe_every_numeric_setting() -> None:
    """The eight numeric settings expose their address, bounds and units."""
    assert dict(SETTING_SPECS) == {
        "ch_setpoint": SettingSpec(
            "ch_setpoint",
            int(SettingField.CH_SETPOINT),
            0.0,
            100.0,
            0.1,
            "°C",
            0,
            1000,
            False,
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
            "ch_min_setpoint",
            int(SettingField.CH_MIN_SETPOINT),
            0,
            100,
            1.0,
            "°C",
            0,
            100,
            True,
        ),
        "ch_max_setpoint": SettingSpec(
            "ch_max_setpoint",
            int(SettingField.CH_MAX_SETPOINT),
            0,
            100,
            1.0,
            "°C",
            0,
            100,
            True,
        ),
        "dhw_min_setpoint": SettingSpec(
            "dhw_min_setpoint",
            int(SettingField.DHW_MIN_SETPOINT),
            0,
            100,
            1.0,
            "°C",
            0,
            100,
            True,
        ),
        "dhw_max_setpoint": SettingSpec(
            "dhw_max_setpoint",
            int(SettingField.DHW_MAX_SETPOINT),
            0,
            100,
            1.0,
            "°C",
            0,
            100,
            True,
        ),
        "dhw_setpoint": SettingSpec(
            "dhw_setpoint",
            int(SettingField.DHW_SETPOINT),
            0,
            100,
            1.0,
            "°C",
            0,
            100,
            True,
        ),
        "max_modulation": SettingSpec(
            "max_modulation",
            int(SettingField.MAX_MODULATION),
            0,
            100,
            1.0,
            "%",
            0,
            100,
            True,
        ),
    }


def test_non_numeric_settings_have_no_numeric_spec() -> None:
    """External connection and modes stay enum/value objects, not numeric specs."""
    assert "external_connection" not in SETTING_SPECS
    assert "modes" not in SETTING_SPECS


def test_spec_coerces_and_matches_a_stored_value() -> None:
    """The public value behavior rounds to the step and compares with its tolerance."""
    spec = SETTING_SPECS["ch_setpoint"]

    assert spec.coerce("45.06") == 45.1
    assert spec.matches(45.1, 45.14) is True
    assert spec.matches(45.1, 45.2) is False
    assert spec.matches(45.1, None) is False
    with pytest.raises(ValueError):
        spec.coerce(100.1)


@pytest.mark.parametrize(
    "value",
    [True, "not a number", float("nan")],
    ids=["bool", "text", "nan"],
)
def test_spec_coerce_rejects_non_numeric_values(value: object) -> None:
    """Booleans, text and non-finite numbers are not valid setting values."""
    with pytest.raises(ValueError):
        SETTING_SPECS["ch_setpoint"].coerce(value)


def test_spec_coerce_returns_an_integer_for_integer_settings() -> None:
    """Integer settings snap and return an int."""
    assert SETTING_SPECS["ch_min_setpoint"].coerce("45.6") == 46


@pytest.mark.parametrize(
    ("method", "argument", "field"),
    [
        pytest.param("async_set_ch_setpoint", 100.1, "ch_setpoint", id="ch-setpoint"),
        pytest.param(
            "async_set_ch_failsafe_setpoint", 100.1, "ch_failsafe_setpoint", id="failsafe"
        ),
        pytest.param("async_set_ch_min_setpoint", 101, "ch_min_setpoint", id="ch-min"),
        pytest.param("async_set_ch_max_setpoint", -1, "ch_max_setpoint", id="ch-max"),
        pytest.param("async_set_dhw_min_setpoint", 101, "dhw_min_setpoint", id="dhw-min"),
        pytest.param("async_set_dhw_max_setpoint", -1, "dhw_max_setpoint", id="dhw-max"),
        pytest.param("async_set_dhw_setpoint", 101, "dhw_setpoint", id="dhw-setpoint"),
        pytest.param("async_set_max_modulation", 101, "max_modulation", id="modulation"),
    ],
)
async def test_invalid_write_uses_the_public_bounds(
    mock_modbus_unit: MockModbusUnit,
    method: str,
    argument: int | float,
    field: str,
) -> None:
    """The write validators reject exactly the public minimum and maximum."""
    spec = SETTING_SPECS[field]
    device = _device(mock_modbus_unit)

    with pytest.raises(ValueOutOfRangeError) as caught:
        await getattr(device, method)(argument)

    assert caught.value.field == field
    assert caught.value.minimum == spec.minimum
    assert caught.value.maximum == spec.maximum
