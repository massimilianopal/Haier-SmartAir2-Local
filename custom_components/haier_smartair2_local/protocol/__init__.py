"""Independent, simulator-testable SmartAir2 protocol implementation."""

# The supervisor has no dependency on HA. Power candidates are disabled by
# default, with a separate explicitly enabled hardware power trial.
from .client import Client, Snapshot, Timing
from .errors import Busy, CommandRejected, NotReady, SessionError, UncertainResult
from .codec import decode_state
from .errors import IdentityError, ProtocolError, UnsupportedCommand
from .framing import StreamDecoder, decode_frame, encode_request
from .models import Command, DeviceState, Direction, Fan, Frame, FrameType, Mode

__all__ = [
    "Command",
    "DeviceState",
    "Direction",
    "Fan",
    "Frame",
    "FrameType",
    "IdentityError",
    "Mode",
    "ProtocolError",
    "StreamDecoder",
    "UnsupportedCommand",
    "decode_frame",
    "decode_state",
    "encode_request",
]

__all__ += [
    "Busy",
    "Client",
    "CommandRejected",
    "NotReady",
    "SessionError",
    "Snapshot",
    "Timing",
    "UncertainResult",
]
