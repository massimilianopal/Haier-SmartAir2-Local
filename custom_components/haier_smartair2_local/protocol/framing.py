"""Strict streaming framing for the ordinary flags-zero word profile.

Invalid framing is fatal to the stream: discard the connection rather than
searching arbitrary bytes for a plausible marker inside corrupted payloads.
A new connection starts with an empty decoder. No network I/O occurs here.
"""

import re

from .errors import IdentityError, ProtocolError, UnsupportedCommand
from .models import (
    MANUAL_MODE_TRIAL_MODES,
    MODE_TRIAL_MODES,
    NON_HEAT_TEMPERATURE_MODES,
    MODE_TRIAL_TARGET,
    TEMPERATURE_MIN_C,
    TEMPERATURE_RANGE_C,
    Command,
    Direction,
    Fan,
    Frame,
    FrameType,
    Mode,
)

ENVELOPE_SIZE = 80
SHORT_INNER = 13
REPORT_INNER = 19
STATUS_INNER = 37
MAX_CHUNK = 4096
MAX_FRAME = ENVELOPE_SIZE + STATUS_INNER
_MAC_COMPACT = re.compile(r"[0-9A-Fa-f]{12}\Z")
_MAC_COLON = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\Z")
_MAC_HYPHEN = re.compile(r"(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\Z")


def normalize_identity(value: str) -> str:
    """Normalize only canonical compact or six-octet identifiers."""
    if not isinstance(value, str) or not any(
        p.fullmatch(value) for p in (_MAC_COMPACT, _MAC_COLON, _MAC_HYPHEN)
    ):
        raise IdentityError("Invalid device identity format")
    return value.replace(":", "").replace("-", "").upper()


def checksum(inner_without_checksum: bytes) -> int:
    """Additive checksum for ordinary inner frames only."""
    return sum(inner_without_checksum[2:]) & 0xFF


def _validate_header(header: bytes, direction: Direction) -> int:
    if len(header) != ENVELOPE_SIZE:
        raise ProtocolError("Incomplete LAN envelope")
    if header[:4] != direction.to_bytes(4, "big"):
        raise ProtocolError("Unexpected LAN direction marker")
    if header[72:75] != bytes(3) or header[76:79] != bytes(3):
        raise ProtocolError("Unsupported sequence or length width")
    inner_length = header[79]
    allowed = (
        (REPORT_INNER, STATUS_INNER)
        if direction is Direction.RESPONSE
        else (SHORT_INNER, STATUS_INNER)
    )
    if inner_length not in allowed:
        raise ProtocolError("Unsupported LAN payload length")
    return inner_length


def decode_frame(
    data: bytes,
    identity: str,
    direction: Direction,
    *,
    allow_temperature_trial: bool = False,
    allow_fan_trial: bool = False,
    allow_swing_trial: bool = False,
    allow_mode_trial: bool = False,
    allow_non_heat_temperature_trial: bool = False,
    allow_expanded_mode_trial: bool = False,
) -> Frame:
    """Validate a complete single frame, without guessing other dialects."""
    if not isinstance(direction, Direction):
        raise ProtocolError("Unknown direction")
    expected = normalize_identity(identity)
    if len(data) < ENVELOPE_SIZE:
        raise ProtocolError("Incomplete LAN envelope")
    header = data[:ENVELOPE_SIZE]
    inner_length = _validate_header(header, direction)
    if len(data) != ENVELOPE_SIZE + inner_length:
        raise ProtocolError("Envelope length mismatch")

    raw_identity = header[40:52]
    if raw_identity != expected.encode("ascii"):
        # Exact uppercase bytes, not a permissive wire normalization.
        raise IdentityError("Unexpected device identity")

    inner = data[ENVELOPE_SIZE:]
    if inner[:2] != b"\xff\xff" or inner[2] + 3 != inner_length:
        raise ProtocolError("Invalid inner prefix or length")
    if inner[3] != 0:
        raise ProtocolError("Unsupported inner flags")
    if checksum(inner[:-1]) != inner[-1]:
        raise ProtocolError("Invalid inner checksum")

    try:
        kind = FrameType(inner[9])
        command = Command(int.from_bytes(inner[10:12], "big"))
    except ValueError:
        raise ProtocolError("Unsupported frame type or opcode") from None

    sequence = header[75]
    if direction is Direction.RESPONSE:
        if inner_length == REPORT_INNER:
            # Observed spontaneous startup report. Its six data bytes are opaque.
            if (
                kind is not FrameType.AUXILIARY_REPORT
                or command is not Command.AUXILIARY_REPORT
                or sequence != 0
            ):
                raise ProtocolError("Unsupported auxiliary report")
        else:
            if command is not Command.STATUS or kind not in (
                FrameType.CORRELATED_STATUS,
                FrameType.PUSH_STATUS,
            ):
                raise ProtocolError("Unsupported response class")
            if kind is FrameType.PUSH_STATUS and sequence != 0:
                raise ProtocolError("Unsupported push sequence")
    else:
        if kind is not FrameType.REQUEST:
            raise ProtocolError("Unsupported request class")
        if command in (Command.QUERY, Command.ON, Command.OFF):
            if inner_length != SHORT_INNER:
                raise ProtocolError("Invalid short request length")
        elif (
            command is Command.GROUP_SET
            and (
                allow_temperature_trial is True
                or allow_fan_trial is True
                or allow_swing_trial is True
                or allow_mode_trial is True
                or allow_non_heat_temperature_trial is True
                or allow_expanded_mode_trial is True
            )
            and inner_length == STATUS_INNER
            and inner[4:9] == bytes(5)
            and inner[12:22] == bytes(10)
            and (
                (
                    allow_mode_trial is True
                    and inner[22] == 0
                    and inner[23] in MODE_TRIAL_MODES
                    and inner[24:28] == bytes.fromhex("0003 0000")
                    and inner[34:36] == bytes((0, MODE_TRIAL_TARGET - TEMPERATURE_MIN_C))
                )
                or (
                    (allow_non_heat_temperature_trial is True or allow_expanded_mode_trial is True)
                    and inner[22] == 0
                    and (
                        inner[23] in NON_HEAT_TEMPERATURE_MODES
                        or (allow_expanded_mode_trial is True and inner[23] in MODE_TRIAL_MODES)
                    )
                    and inner[24] == 0
                    and inner[25] in range(4)
                    and inner[26] == 0
                    and inner[27] in range(4)
                )
                or (
                    inner[22:24] == bytes.fromhex("0002")
                    and (
                        allow_temperature_trial is True
                        or allow_fan_trial is True
                        or allow_swing_trial is True
                    )
                    and (
                        (allow_temperature_trial is True and inner[24:26] == b"\x00\x01")
                        or (
                            (allow_fan_trial is True or allow_swing_trial is True)
                            and inner[24] == 0
                            and inner[25] in range(4)
                        )
                    )
                    and (
                        inner[26:28] == b"\x00\x03"
                        or (allow_swing_trial is True and inner[26] == 0 and inner[27] in range(4))
                    )
                )
            )
            and inner[28:34] == bytes.fromhex("0001 0000 0000")
            and inner[34] == 0
            and inner[35] + TEMPERATURE_MIN_C in TEMPERATURE_RANGE_C
        ):
            pass  # Fixed profile and bounded setpoint, never general group requests.
        else:
            raise UnsupportedCommand("Request opcode is not enabled")
    return Frame(direction, expected, sequence, kind, command, inner)


def encode_request(identity: str, sequence: int, command: Command) -> bytes:
    """Construct an ordinary query or dedicated power candidate.

    This pure encoder does not authorize or send a command. The only group
    encoder is the separately gated, fixed-profile temperature trial.
    """
    if not isinstance(command, Command) or command not in (Command.QUERY, Command.ON, Command.OFF):
        raise UnsupportedCommand("Request opcode is not enabled")
    if type(sequence) is not int or not 0 <= sequence <= 255:
        raise ProtocolError("Sequence must be one byte")
    canonical = normalize_identity(identity).encode("ascii")
    inner = bytearray(SHORT_INNER)
    inner[:2] = b"\xff\xff"
    inner[2] = SHORT_INNER - 3
    inner[9] = FrameType.REQUEST
    inner[10:12] = command.to_bytes(2, "big")
    inner[-1] = checksum(bytes(inner[:-1]))
    envelope = bytearray(ENVELOPE_SIZE)
    envelope[:4] = Direction.REQUEST.to_bytes(4, "big")
    envelope[40:52] = canonical
    envelope[75] = sequence
    envelope[79] = len(inner)
    return bytes(envelope + inner)


def encode_temperature_trial(identity: str, sequence: int, temperature: int) -> bytes:
    """Reviewed fixed mask: ON, HEAT, MEDIUM, both swings, 16–30 °C.

    No telemetry, dynamic bit 0x10, extra feature or unknown status word copied.
    The client must validate the live precondition before calling this encoder.
    """
    return _encode_group_trial(identity, sequence, temperature, Fan.MEDIUM)


def encode_fan_trial(identity: str, sequence: int, temperature: int, fan: Fan) -> bytes:
    """Fixed HEAT/ON/both-swing mask with a validated retained setpoint."""
    return _encode_group_trial(identity, sequence, temperature, fan)


def encode_swing_trial(
    identity: str, sequence: int, temperature: int, fan: Fan, swing: int
) -> bytes:
    """Known oscillation bits only; no fixed vane-angle or extra-feature writes."""
    return _encode_group_trial(identity, sequence, temperature, fan, swing)


def encode_mode_trial(
    identity: str, sequence: int, mode: Mode, temperature: int = MODE_TRIAL_TARGET
) -> bytes:
    """Auto fan, swing off; SMART only at the original 24 °C profile."""
    if not isinstance(mode, Mode) or mode not in MODE_TRIAL_MODES:
        raise UnsupportedCommand("Operating mode is not enabled")
    if mode not in MANUAL_MODE_TRIAL_MODES and temperature != MODE_TRIAL_TARGET:
        raise UnsupportedCommand("SMART requires the original setpoint")
    return _encode_group_for_mode(identity, sequence, mode, temperature, Fan.AUTO, 0)


def encode_expanded_mode_trial(
    identity: str, sequence: int, mode: Mode, temperature: int, fan: Fan, swing: int
) -> bytes:
    """Explicit mode selection with known retained settings and power on."""
    if not isinstance(mode, Mode) or mode not in MODE_TRIAL_MODES:
        raise UnsupportedCommand("Operating mode is not enabled")
    return _encode_group_for_mode(identity, sequence, mode, temperature, fan, swing)


def encode_non_heat_temperature_trial(
    identity: str, sequence: int, mode: Mode, temperature: int, fan: Fan, swing: int
) -> bytes:
    """Retain the known COOL/DRY mode, fan and oscillation mask."""
    if not isinstance(mode, Mode) or mode not in NON_HEAT_TEMPERATURE_MODES:
        raise UnsupportedCommand("Mode not enabled for non-HEAT temperature trial")
    return _encode_group_for_mode(identity, sequence, mode, temperature, fan, swing)


def _encode_group_for_mode(
    identity: str, sequence: int, mode: Mode, temperature: int, fan: Fan, swing: int
) -> bytes:
    packet = bytearray(_encode_group_trial(identity, sequence, temperature, fan, swing))
    packet[ENVELOPE_SIZE + 23] = mode.value
    packet[-1] = checksum(bytes(packet[ENVELOPE_SIZE:-1]))
    return bytes(packet)


def _encode_group_trial(
    identity: str, sequence: int, temperature: int, fan: Fan, swing: int = 3
) -> bytes:
    if type(swing) is not int or swing not in range(4):
        raise UnsupportedCommand("Unknown oscillation setting")
    if not isinstance(fan, Fan):
        raise UnsupportedCommand("Unknown fan setting")
    if type(temperature) is not int or temperature not in TEMPERATURE_RANGE_C:
        raise UnsupportedCommand("Only integer setpoints 16–30 °C are in the trial")
    if type(sequence) is not int or not 0 <= sequence <= 255:
        raise ProtocolError("Sequence must be one byte")
    canonical = normalize_identity(identity).encode("ascii")
    inner = bytearray(STATUS_INNER)
    inner[:4] = bytes.fromhex("ffff2200")
    inner[9] = FrameType.REQUEST
    inner[10:12] = Command.GROUP_SET.to_bytes(2, "big")
    inner[22:34] = bytes.fromhex("0002 0001 0003 0001 0000 0000")
    inner[25] = fan.value
    inner[27] = swing
    inner[35] = temperature - TEMPERATURE_MIN_C
    inner[-1] = checksum(bytes(inner[:-1]))
    envelope = bytearray(ENVELOPE_SIZE)
    envelope[:4] = Direction.REQUEST.to_bytes(4, "big")
    envelope[40:52] = canonical
    envelope[75] = sequence
    envelope[79] = len(inner)
    return bytes(envelope + inner)


class StreamDecoder:
    """Bounded TCP stream decoder with permanent failure after bad input."""

    def __init__(
        self,
        identity: str,
        direction: Direction = Direction.RESPONSE,
        *,
        allow_temperature_trial: bool = False,
        allow_fan_trial: bool = False,
        allow_swing_trial: bool = False,
        allow_mode_trial: bool = False,
        allow_non_heat_temperature_trial: bool = False,
        allow_expanded_mode_trial: bool = False,
    ) -> None:
        self._identity = normalize_identity(identity)
        if not isinstance(direction, Direction):
            raise ProtocolError("Unknown direction")
        self._direction = direction
        self._allow_temperature_trial = allow_temperature_trial is True
        self._allow_fan_trial = allow_fan_trial is True
        self._allow_swing_trial = allow_swing_trial is True
        self._allow_mode_trial = allow_mode_trial is True
        self._allow_non_heat_temperature_trial = allow_non_heat_temperature_trial is True
        self._allow_expanded_mode_trial = allow_expanded_mode_trial is True
        self._buffer = bytearray()
        self._failed = False

    @property
    def buffered_bytes(self) -> int:
        return len(self._buffer)

    def feed(self, chunk: bytes) -> list[Frame]:
        """Accept at most one bounded transport read, emit complete frames.

        On error, no frame from the failing batch is delivered; the caller
        must retire this decoder/connection. Partial frames are retained.
        """
        if self._failed:
            raise ProtocolError("Decoder session has failed")
        try:
            if len(chunk) > MAX_CHUNK:
                raise ProtocolError("Transport read exceeds bound")
            self._buffer.extend(chunk)
            frames: list[Frame] = []
            offset = 0
            while len(self._buffer) - offset >= ENVELOPE_SIZE:
                header = bytes(self._buffer[offset : offset + ENVELOPE_SIZE])
                total = ENVELOPE_SIZE + _validate_header(header, self._direction)
                if len(self._buffer) - offset < total:
                    break
                candidate = bytes(self._buffer[offset : offset + total])
                frames.append(
                    decode_frame(
                        candidate,
                        self._identity,
                        self._direction,
                        allow_temperature_trial=self._allow_temperature_trial,
                        allow_fan_trial=self._allow_fan_trial,
                        allow_swing_trial=self._allow_swing_trial,
                        allow_mode_trial=self._allow_mode_trial,
                        allow_non_heat_temperature_trial=self._allow_non_heat_temperature_trial,
                        allow_expanded_mode_trial=self._allow_expanded_mode_trial,
                    )
                )
                offset += total
            if offset:
                del self._buffer[:offset]
            if len(self._buffer) >= MAX_FRAME:
                raise ProtocolError("Incomplete frame exceeds bound")
            return frames
        except ProtocolError:
            self._failed = True
            self._buffer.clear()
            raise

    def end_of_stream(self) -> None:
        """Invalidate the decoder; distinguish EOF with incomplete bytes."""
        incomplete = bool(self._buffer)
        self._buffer.clear()
        self._failed = True
        if incomplete:
            raise ProtocolError("Truncated frame at end of stream")
