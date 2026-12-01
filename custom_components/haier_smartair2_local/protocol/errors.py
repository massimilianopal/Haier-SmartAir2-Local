"""Sanitized failures for the ordinary SmartAir2 profile."""


class ProtocolError(Exception):
    """Invalid or unsupported protocol data."""


class IdentityError(ProtocolError):
    """Invalid identifier or frame from an unexpected device."""


class UnsupportedCommand(ProtocolError):
    """A command is outside the enabled profile."""


class SessionError(Exception):
    """Connection or transaction failure without private network details."""


class NotReady(SessionError):
    """No synchronized, available session."""


class Busy(SessionError):
    """Bounded request queue is full."""


class UncertainResult(SessionError):
    """A transmitted command has no validated outcome; never replay it."""


class CommandRejected(SessionError):
    """Device reported a state different from the requested postcondition."""
