"""Read-only decoding of ordinary status words; no guessed write mask."""

from .errors import ProtocolError
from .models import Command, DeviceState, Direction, Fan, Frame, FrameType, Mode


def decode_state(frame: Frame) -> DeviceState:
    """Interpret a frame already validated by the framing layer."""
    if (
        frame.direction is not Direction.RESPONSE
        or frame.command is not Command.STATUS
        or frame.kind not in (FrameType.CORRELATED_STATUS, FrameType.PUSH_STATUS)
        or len(frame.inner) != 37
    ):
        raise ProtocolError("Frame is not an ordinary status")

    def word(offset: int) -> int:
        return int.from_bytes(frame.inner[offset : offset + 2], "big")

    ambient = word(12)
    mode_raw = word(22)
    fan_raw = word(24)
    airflow = word(26)
    flags = word(28)
    target = word(34)
    try:
        mode = Mode(mode_raw)
    except ValueError:
        mode = None
    try:
        fan = Fan(fan_raw)
    except ValueError:
        fan = None
    return DeviceState(
        power=bool(flags & 1),
        # Provisional guard, not a validated physical sensor range.
        ambient_temperature=ambient if 11 <= ambient <= 50 else None,
        # Source-derived ordinary candidate setpoint range, not a write gate.
        target_temperature=target + 16 if 0 <= target <= 14 else None,
        mode=mode,
        fan=fan,
        raw_mode=mode_raw,
        raw_fan=fan_raw,
        vertical_oscillation=bool(airflow & 1),
        horizontal_oscillation=bool(airflow & 2),
        airflow_word=airflow,
        power_flags=flags,
        extra_flags=word(30),
        word11=word(32),
    )
