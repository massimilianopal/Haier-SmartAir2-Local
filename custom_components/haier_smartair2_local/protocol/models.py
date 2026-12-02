"""Immutable wire and state types; no Home Assistant dependencies."""

from dataclasses import dataclass
from enum import IntEnum


# Remote-confirmed setpoint limits for this reference HEAT profile.
TEMPERATURE_MIN_C = 16
TEMPERATURE_MAX_C = 30
TEMPERATURE_RANGE_C = range(TEMPERATURE_MIN_C, TEMPERATURE_MAX_C + 1)


class Direction(IntEnum):
    REQUEST = 0x2714
    RESPONSE = 0x2715


class FrameType(IntEnum):
    REQUEST = 0x01
    CORRELATED_STATUS = 0x02
    AUXILIARY_REPORT = 0x04
    PUSH_STATUS = 0x06


class Command(IntEnum):
    QUERY = 0x4D01
    ON = 0x4D02
    OFF = 0x4D03
    GROUP_SET = 0x4D5F
    STATUS = 0x6D01
    AUXILIARY_REPORT = 0x0F5A


class Mode(IntEnum):
    SMART = 0
    COOL = 1
    HEAT = 2
    FAN = 3
    DRY = 4


# First mode-only hardware trial: the common settings observed during IR discovery.
MODE_TRIAL_MODES = (Mode.HEAT, Mode.COOL, Mode.DRY, Mode.SMART)
MODE_TRIAL_TARGET = 24
NON_HEAT_TEMPERATURE_MODES = (Mode.COOL, Mode.DRY)
MANUAL_MODE_TRIAL_MODES = (Mode.HEAT, *NON_HEAT_TEMPERATURE_MODES)


class Fan(IntEnum):
    HIGH = 0
    MEDIUM = 1
    LOW = 2
    AUTO = 3


@dataclass(frozen=True, slots=True, repr=False)
class Frame:
    """Validated ordinary frame; repr deliberately avoids identity/raw bytes."""

    direction: Direction
    identity: str
    sequence: int
    kind: FrameType
    command: Command
    inner: bytes

    def __repr__(self) -> str:
        return (
            f"Frame(direction={self.direction.name}, sequence={self.sequence}, "
            f"kind={self.kind.name}, command={self.command.name})"
        )


@dataclass(frozen=True, slots=True)
class DeviceState:
    """Reported settings, not intended controls or physical actuator motion."""

    power: bool
    ambient_temperature: int | None
    target_temperature: int | None
    mode: Mode | None
    fan: Fan | None
    raw_mode: int
    raw_fan: int
    vertical_oscillation: bool
    horizontal_oscillation: bool
    airflow_word: int
    power_flags: int
    extra_flags: int
    word11: int
