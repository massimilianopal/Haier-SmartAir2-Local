"""One supervised asyncio session per ordinary-profile appliance.

Development stage: mutations are disabled by default; only the dedicated power
and fixed-profile temperature trials can be explicitly enabled.
"""

import asyncio
import math
import random
from ipaddress import IPv4Address, IPv4Network, ip_address
from collections.abc import Callable
from dataclasses import dataclass, field

from .codec import decode_state
from .errors import (
    Busy,
    CommandRejected,
    NotReady,
    ProtocolError,
    SessionError,
    UncertainResult,
    UnsupportedCommand,
)
from .framing import (
    MAX_CHUNK,
    StreamDecoder,
    encode_request,
    encode_fan_trial,
    encode_mode_trial,
    encode_expanded_mode_trial,
    encode_non_heat_temperature_trial,
    encode_swing_trial,
    encode_temperature_trial,
    normalize_identity,
)
from .models import (
    MANUAL_MODE_TRIAL_MODES,
    MODE_TRIAL_MODES,
    NON_HEAT_TEMPERATURE_MODES,
    MODE_TRIAL_TARGET,
    TEMPERATURE_RANGE_C,
    Command,
    DeviceState,
    Fan,
    FrameType,
    Mode,
)


@dataclass(frozen=True, slots=True)
class Timing:
    connect_timeout: float = 5.0
    response_timeout: float = 3.0
    min_gap: float = 0.15
    heartbeat: float = 15.0
    stale_after: float = 45.0
    backoff_min: float = 1.0
    backoff_max: float = 30.0
    cleanup_timeout: float = 1.0
    queue_limit: int = 8

    def __post_init__(self) -> None:
        for value in (
            self.connect_timeout,
            self.response_timeout,
            self.min_gap,
            self.heartbeat,
            self.stale_after,
            self.backoff_min,
            self.backoff_max,
            self.cleanup_timeout,
        ):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Timing values must be finite and positive")
        if (
            self.stale_after <= self.heartbeat + self.response_timeout + self.min_gap
            or self.backoff_max < self.backoff_min
            or type(self.queue_limit) is not int
            or self.queue_limit < 1
        ):
            raise ValueError("Invalid freshness, backoff or queue configuration")


@dataclass(frozen=True, slots=True)
class Snapshot:
    available: bool
    state: DeviceState | None
    generation: int


@dataclass(slots=True, repr=False)
class _Pending:
    sequence: int
    result: asyncio.Future[DeviceState | None]


@dataclass(slots=True, repr=False)
class _Session:
    generation: int
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    decoder: StreamDecoder
    last_valid: float
    closed: asyncio.Event = field(default_factory=asyncio.Event)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    pending: _Pending | None = None
    sequence: int = 0
    last_tx: float = -math.inf
    waiting: int = 0
    synchronized: bool = False
    state: DeviceState | None = None
    reader_task: asyncio.Task[None] | None = None


class Client:
    """Own connection lifecycle and publish only validated state.

    One event loop only. Host and identity are intentionally absent from
    exceptions and repr; callbacks must be synchronous and non-blocking.
    """

    def __init__(
        self,
        host: str,
        identity: str,
        *,
        port: int = 56800,
        timing: Timing | None = None,
        allow_power_commands: bool = False,
        hardware_power_trial: bool = False,
        allow_temperature_trial: bool = False,
        allow_fan_trial: bool = False,
        allow_combined_trial: bool = False,
        allow_swing_trial: bool = False,
        allow_mode_trial: bool = False,
        allow_non_heat_temperature_trial: bool = False,
        allow_expanded_mode_trial: bool = False,
    ) -> None:
        if not host or not isinstance(host, str) or not 1 <= port <= 65535:
            raise ValueError("Invalid endpoint")
        # No DNS, public IP or alternate hardware port for the explicit trial.
        if allow_power_commands is True:
            try:
                address = ip_address(host)
                private_trial = (
                    hardware_power_trial is True
                    and port == 56800
                    and isinstance(address, IPv4Address)
                    and any(
                        address in net
                        and address not in (net.network_address, net.broadcast_address)
                        for net in (
                            IPv4Network("10.0.0.0/8"),
                            IPv4Network("172.16.0.0/12"),
                            IPv4Network("192.168.0.0/16"),
                        )
                    )
                )
                allowed = address.is_loopback or private_trial
            except ValueError:
                allowed = False
            if not allowed:
                raise UnsupportedCommand("Power requires a loopback or confirmed private LAN trial")
        if allow_temperature_trial is True and not (
            allow_power_commands is True and hardware_power_trial is True
        ):
            raise UnsupportedCommand("Temperature trial requires explicit power trial")
        if allow_fan_trial is True and allow_temperature_trial is not True:
            raise UnsupportedCommand("Fan trial requires explicit temperature trial")
        if allow_combined_trial is True and allow_fan_trial is not True:
            raise UnsupportedCommand("Combined trial requires explicit fan trial")
        if allow_swing_trial is True and allow_combined_trial is not True:
            raise UnsupportedCommand("Swing trial requires explicit combined trial")
        if allow_mode_trial is True and allow_swing_trial is not True:
            raise UnsupportedCommand("Mode trial requires explicit swing trial")
        if allow_non_heat_temperature_trial is True and allow_mode_trial is not True:
            raise UnsupportedCommand("Non-HEAT temperature trial requires explicit mode trial")
        if allow_expanded_mode_trial is True and allow_non_heat_temperature_trial is not True:
            raise UnsupportedCommand(
                "Expanded mode trial requires explicit non-HEAT temperature trial"
            )
        self._allow_expanded_mode = allow_expanded_mode_trial is True
        self._allow_non_heat_temperature = allow_non_heat_temperature_trial is True
        self._allow_mode = allow_mode_trial is True
        self._allow_swing = allow_swing_trial is True
        self._allow_combined = allow_combined_trial is True
        self._allow_fan = allow_fan_trial is True
        self._allow_temperature = allow_temperature_trial is True
        self._host = host
        self._identity = normalize_identity(identity)
        self._port = port
        self._timing = timing or Timing()
        self._allow_power = allow_power_commands is True
        self._hardware_power_trial = hardware_power_trial is True
        self._power_lock = asyncio.Lock()
        self._supervisor: asyncio.Task[None] | None = None
        self._session: _Session | None = None
        self._generation = 0
        self._ready = asyncio.Event()
        self._stopping = False
        self._state: DeviceState | None = None
        self._snapshot = Snapshot(False, None, 0)
        self._listeners: list[Callable[[Snapshot], None]] = []
        self._lifecycle_lock = asyncio.Lock()
        self.connect_attempts = 0
        self.callback_errors = 0
        self._phase = "stopped"
        self._last_valid_at: float | None = None
        self._confirmed_at: float | None = None
        self._last_failure: str | None = None
        self._timeout_count = 0
        self._transport_error_count = 0
        self._protocol_error_count = 0
        self._auxiliary_report_count = 0

    def diagnostics(self) -> dict[str, str | int | float | bool | None]:
        """Allowlisted session metadata only, safe even without a loaded device."""
        now = asyncio.get_running_loop().time()
        last_tx = self._session.last_tx if self._session is not None else -math.inf
        return {
            "phase": self._phase,
            "available": self._snapshot.available,
            "session_generation": self._generation,
            "connect_attempts": self.connect_attempts,
            "reconnections": max(0, self._generation - 1),
            "timeouts": self._timeout_count,
            "transport_errors": self._transport_error_count,
            "protocol_errors": self._protocol_error_count,
            "auxiliary_reports": self._auxiliary_report_count,
            "callback_errors": self.callback_errors,
            "last_failure": self._last_failure,
            "last_tx_age_seconds": (
                round(max(0.0, now - last_tx), 1) if math.isfinite(last_tx) else None
            ),
            "last_valid_age_seconds": (
                round(max(0.0, now - self._last_valid_at), 1)
                if self._last_valid_at is not None
                else None
            ),
            "confirmed_state_age_seconds": (
                round(max(0.0, now - self._confirmed_at), 1)
                if self._confirmed_at is not None
                else None
            ),
        }

    def _record_failure(self, reason: str) -> None:
        # Only internal constant reason codes, never an exception message.
        self._last_failure = reason
        if reason in ("connect_timeout", "response_timeout", "stale"):
            self._timeout_count += 1
        elif reason == "protocol":
            self._protocol_error_count += 1
        else:
            self._transport_error_count += 1

    @property
    def snapshot(self) -> Snapshot:
        return self._snapshot

    def _power_profile_supported(self, state: DeviceState | None) -> bool:
        if self._allow_expanded_mode and self._known_expanded_mode_settings(state):
            return True
        if self._allow_non_heat_temperature and self._known_non_heat_temperature_settings(state):
            return True
        if self._allow_mode and self._known_mode_trial_settings(state):
            return True
        if self._allow_combined and self._known_group_settings(state):
            return True
        return (
            state is not None
            and state.mode is Mode.HEAT
            and state.fan in (Fan.MEDIUM, Fan.LOW)
            and state.target_temperature is not None
            and not state.airflow_word & ~3
            and not state.power_flags & ~0x11
            and state.extra_flags == 0
        )

    @staticmethod
    def _retained_settings(state: DeviceState) -> tuple[int | None, ...]:
        return (
            state.raw_mode,
            state.raw_fan,
            state.target_temperature,
            state.airflow_word,
            state.extra_flags,
            state.word11,
            state.power_flags & ~0x11,
        )

    @property
    def power_control_available(self) -> bool:
        return (
            self._allow_power
            and self._snapshot.available
            and self._power_profile_supported(self._snapshot.state)
        )

    def _known_group_settings(self, state: DeviceState | None) -> bool:
        return (
            state is not None
            and state.mode is Mode.HEAT
            and state.fan is not None
            and state.target_temperature in TEMPERATURE_RANGE_C
            and (state.airflow_word == 3 or (self._allow_swing and state.airflow_word in range(4)))
            and not state.power_flags & ~0x11
            and state.extra_flags == 0
            and state.word11 == 0
        )

    @staticmethod
    def _known_mode_trial_settings(state: DeviceState | None) -> bool:
        return (
            state is not None
            and state.mode in MODE_TRIAL_MODES
            and state.fan is Fan.AUTO
            and state.target_temperature == MODE_TRIAL_TARGET
            and state.airflow_word == 0
            and not state.power_flags & ~0x11
            and state.extra_flags == 0
            and state.word11 == 0
        )

    @staticmethod
    def _known_non_heat_temperature_settings(state: DeviceState | None) -> bool:
        return (
            state is not None
            and state.mode in NON_HEAT_TEMPERATURE_MODES
            and state.fan is not None
            and state.target_temperature in TEMPERATURE_RANGE_C
            and state.airflow_word in range(4)
            and not state.power_flags & ~0x11
            and state.extra_flags == 0
            and state.word11 == 0
        )

    @staticmethod
    def _known_expanded_mode_settings(state: DeviceState | None) -> bool:
        return (
            state is not None
            and state.mode in MODE_TRIAL_MODES
            and state.fan is not None
            and state.target_temperature in TEMPERATURE_RANGE_C
            and state.airflow_word in range(4)
            and not state.power_flags & ~0x11
            and state.extra_flags == 0
            and state.word11 == 0
        )

    def _mode_choices_for(self, state: DeviceState | None) -> tuple[Mode, ...]:
        # A deliberate mode selection can power on directly. No preliminary ON
        # in the remembered mode; no group write with power off.
        if self._allow_expanded_mode and self._known_expanded_mode_settings(state):
            return MODE_TRIAL_MODES
        if not self._allow_mode or state is None or not state.power:
            return ()
        if self._known_mode_trial_settings(state):
            return MODE_TRIAL_MODES
        # After a manual-mode setpoint change, retain the original Auto fan /
        # swing-off restriction. Do not silently restore 24 or enter SMART.
        if (
            self._allow_non_heat_temperature
            and state.mode in MANUAL_MODE_TRIAL_MODES
            and state.fan is Fan.AUTO
            and state.airflow_word == 0
            and (
                self._known_group_settings(state)
                or self._known_non_heat_temperature_settings(state)
            )
        ):
            return MANUAL_MODE_TRIAL_MODES
        return ()

    @property
    def mode_choices(self) -> tuple[Mode, ...]:
        return self._mode_choices_for(self._snapshot.state) if self._snapshot.available else ()

    @property
    def mode_control_available(self) -> bool:
        return bool(self.mode_choices)

    def _mode_matches(
        self, state: DeviceState, mode: Mode, target: int, fan: Fan, swing: int
    ) -> bool:
        return (
            state.power
            and state.fan is fan
            and state.airflow_word == swing
            and mode in self._mode_choices_for(state)
            and state.mode is mode
            and state.target_temperature == target
        )

    def _group_profile_supported(self, state: DeviceState | None) -> bool:
        return state is not None and state.power and self._known_group_settings(state)

    def _fan_swing_profile_supported(self, state: DeviceState | None) -> bool:
        return self._group_profile_supported(state) or (
            self._allow_expanded_mode
            and state is not None
            and state.power
            and self._known_non_heat_temperature_settings(state)
        )

    def _temperature_profile_supported(self, state: DeviceState | None) -> bool:
        return (
            state is not None
            and state.power
            and (
                (
                    (state.fan is Fan.MEDIUM or self._allow_combined)
                    and self._known_group_settings(state)
                )
                or (
                    self._allow_non_heat_temperature
                    and self._known_non_heat_temperature_settings(state)
                )
            )
        )

    def _group_matches(
        self, state: DeviceState, target: int, fan: Fan, swing: int, *, mode: Mode = Mode.HEAT
    ) -> bool:
        return (
            state.mode is mode
            and state.power
            and (
                self._known_group_settings(state)
                or (
                    self._allow_non_heat_temperature
                    and self._known_non_heat_temperature_settings(state)
                )
            )
            and state.target_temperature == target
            and state.fan is fan
            and state.airflow_word == swing
        )

    @property
    def swing_control_available(self) -> bool:
        return (
            self._allow_swing
            and self._snapshot.available
            and self._fan_swing_profile_supported(self._snapshot.state)
        )

    @property
    def fan_control_available(self) -> bool:
        return (
            self._allow_fan
            and self._snapshot.available
            and self._fan_swing_profile_supported(self._snapshot.state)
        )

    @property
    def temperature_control_available(self) -> bool:
        return (
            self._allow_temperature
            and self._snapshot.available
            and self._temperature_profile_supported(self._snapshot.state)
        )

    def subscribe(self, callback: Callable[[Snapshot], None]) -> Callable[[], None]:
        self._listeners.append(callback)

        def unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return unsubscribe

    def _publish(self, available: bool, state: DeviceState | None) -> None:
        snapshot = Snapshot(available, state, self._generation)
        if snapshot == self._snapshot:
            return
        self._snapshot = snapshot
        for callback in tuple(self._listeners):
            try:
                callback(snapshot)
            except Exception:
                # A consumer must not kill the protocol reader.
                self.callback_errors += 1

    async def start(self) -> None:
        async with self._lifecycle_lock:
            if self._supervisor is not None and not self._supervisor.done():
                return
            self._stopping = False
            self._phase = "connecting"
            self._ready.clear()
            self._supervisor = asyncio.create_task(self._supervise(), name="smartair2-supervisor")

    async def wait_ready(self, timeout: float = 10.0) -> Snapshot:
        """Wait for a synchronized session (without initiating a write)."""
        try:
            async with asyncio.timeout(timeout):
                while True:
                    await self._ready.wait()
                    if self._stopping:
                        raise NotReady("Client is stopped")
                    if self._snapshot.available:
                        return self._snapshot
        except TimeoutError:
            raise NotReady("Timed out waiting for synchronized state") from None

    async def stop(self) -> None:
        """Idempotently close streams, settle transactions and await owned tasks."""
        async with self._lifecycle_lock:
            self._stopping = True
            self._phase = "stopping"
            session = self._session
            if session is not None:
                self._retire(session)
            task = self._supervisor
            if task is not None:
                task.cancel()
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    current = asyncio.current_task()
                    if current is not None and current.cancelling():
                        # Wait for the already-cancelled supervisor without
                        # propagating another cancellation into its cleanup.
                        await asyncio.gather(task, return_exceptions=True)
                        raise
                finally:
                    # Cancellation may have arrived during normal cleanup.
                    if self._session is not None:
                        await self._cleanup(self._session)
                    self._supervisor = None
                    self._phase = "stopped"
                    self._ready.set()
                    self._publish(False, self._state)
                    self._listeners.clear()
            else:
                self._phase = "stopped"
                self._ready.set()
                self._publish(False, self._state)
                self._listeners.clear()

    def _retire(self, session: _Session, reason: str | None = None) -> None:
        """Synchronous failure signal; reader and supervisor never retry recv."""
        if session.closed.is_set():
            return
        session.closed.set()
        if session.pending is not None and not session.pending.result.done():
            session.pending.result.set_result(None)
        session.writer.close()
        if self._session is session:
            if reason is not None:
                self._record_failure(reason)
            self._phase = "stopping" if self._stopping else "disconnected"
            self._ready.clear()
            self._publish(False, self._state)

    async def _cleanup(self, session: _Session) -> None:
        self._retire(session)
        if session.reader_task is not None:
            session.reader_task.cancel()
            await asyncio.gather(session.reader_task, return_exceptions=True)
        try:
            async with asyncio.timeout(self._timing.cleanup_timeout):
                await session.writer.wait_closed()
        except (OSError, TimeoutError):
            session.writer.transport.abort()
        except asyncio.CancelledError:
            session.writer.transport.abort()
            current = asyncio.current_task()
            if current is not None and current.cancelling():
                raise
        finally:
            if self._session is session:
                self._session = None

    async def _reader(self, session: _Session) -> None:
        loop = asyncio.get_running_loop()
        reason: str | None = None
        try:
            while not session.closed.is_set():
                chunk = await session.reader.read(MAX_CHUNK)
                if not chunk:
                    session.decoder.end_of_stream()
                    reason = "eof"
                    break
                for frame in session.decoder.feed(chunk):
                    if session.closed.is_set() or self._session is not session:
                        return
                    if frame.kind is FrameType.AUXILIARY_REPORT:
                        # Validated, but not climate telemetry or a query response.
                        # Do not refresh state, freshness, or the pending transaction.
                        self._auxiliary_report_count += 1
                        continue
                    pending = session.pending
                    if frame.kind is FrameType.CORRELATED_STATUS:
                        if (
                            pending is None
                            or pending.result.done()
                            or frame.sequence != pending.sequence
                        ):
                            continue  # unexpected/stale reply cannot change state
                    state = decode_state(frame)
                    session.last_valid = loop.time()
                    self._last_valid_at = session.last_valid
                    session.state = state
                    if session.synchronized:
                        self._confirmed_at = session.last_valid
                        self._state = state
                        self._publish(True, state)
                    if frame.kind is FrameType.CORRELATED_STATUS:
                        # pending cannot be None after the match above.
                        assert pending is not None
                        pending.result.set_result(state)
                    # A push can publish state but cannot resolve a request.
        except OSError:
            reason = "transport"
        except ProtocolError:
            reason = "protocol"
        finally:
            self._retire(session, reason)

    async def _supervise(self) -> None:
        delay = self._timing.backoff_min
        loop = asyncio.get_running_loop()
        while not self._stopping:
            session: _Session | None = None
            try:
                self._phase = "connecting"
                self.connect_attempts += 1
                async with asyncio.timeout(self._timing.connect_timeout):
                    reader, writer = await asyncio.open_connection(self._host, self._port)
                self._generation += 1
                session = _Session(
                    self._generation,
                    reader,
                    writer,
                    StreamDecoder(self._identity),
                    loop.time(),
                )
                self._session = session
                self._phase = "synchronizing"
                session.reader_task = asyncio.create_task(
                    self._reader(session), name="smartair2-reader"
                )
                state = await self._transaction(session, Command.QUERY, syncing=True)
                if session.closed.is_set():
                    raise NotReady("Session closed during synchronization")
                # A newer validated push received in the same receive batch wins.
                latest = session.state or state
                if (
                    state.mode is None
                    or state.fan is None
                    or latest.mode is None
                    or latest.fan is None
                ):
                    raise ProtocolError("Unrecognized reference-profile state")
                session.synchronized = True
                self._phase = "ready"
                self._confirmed_at = session.last_valid
                self._state = latest
                self._publish(True, latest)
                self._ready.set()
                delay = self._timing.backoff_min
                await self._maintain(session)
            # TimeoutError is an OSError subclass; classify deadlines first.
            except TimeoutError:
                if session is None:
                    self._record_failure("connect_timeout")
                else:
                    self._retire(session, "response_timeout")
            except OSError:
                if session is None:
                    self._record_failure("connect_error")
                else:
                    self._retire(session, "transport")
            except ProtocolError:
                if session is not None:
                    self._retire(session, "protocol")
            except SessionError:
                pass  # The failed request or reader already retired the session.
            finally:
                if session is not None:
                    await self._cleanup(session)
            if self._stopping:
                break
            # Every attempt, including immediate refusal/EOF, has a real wait.
            self._phase = "backoff"
            await self._wait_backoff(min(self._timing.backoff_max, delay * random.uniform(1, 1.25)))
            delay = min(self._timing.backoff_max, delay * 2)

    async def _wait_backoff(self, delay: float) -> None:
        """Real monotonic wait between attempts; isolated for virtual-clock tests."""
        await asyncio.sleep(delay)

    async def _maintain(self, session: _Session) -> None:
        loop = asyncio.get_running_loop()
        timing = self._timing
        while not session.closed.is_set():
            now = loop.time()
            state_remaining = timing.stale_after - (now - session.last_valid)
            if state_remaining <= 0:
                self._retire(session, "stale")
                return
            # Keepalive cadence is determined by outbound TX, not incoming
            # telemetry. A steady stream of pushes must never starve requests.
            heartbeat_remaining = timing.heartbeat - (now - session.last_tx)
            if heartbeat_remaining > 0:
                try:
                    await asyncio.wait_for(
                        session.closed.wait(), min(heartbeat_remaining, state_remaining)
                    )
                    return
                except TimeoutError:
                    continue
            try:
                await self._transaction(session, Command.QUERY)
            except Busy:
                # Re-evaluate both deadlines after a bounded yield.
                await asyncio.sleep(min(timing.min_gap, state_remaining))

    def _require_session(self) -> _Session:
        session = self._session
        if session is None or not session.synchronized or session.closed.is_set():
            raise NotReady("Session is not synchronized")
        if asyncio.get_running_loop().time() - session.last_valid >= self._timing.stale_after:
            self._retire(session, "stale")
            raise NotReady("Confirmed state is stale")
        return session

    async def _transaction(
        self,
        session: _Session,
        command: Command,
        *,
        syncing: bool = False,
        preflight: DeviceState | None = None,
        requested_target: int | None = None,
        requested_fan: Fan | None = None,
        requested_swing: int | None = None,
        requested_mode: Mode | None = None,
    ) -> DeviceState:
        if session.waiting >= self._timing.queue_limit:
            raise Busy("Request queue is full")
        session.waiting += 1
        try:
            async with session.lock:
                if session.closed.is_set() or self._session is not session:
                    raise NotReady("Session is no longer active")
                if not syncing:
                    self._require_session()
                loop = asyncio.get_running_loop()
                gap = self._timing.min_gap - (loop.time() - session.last_tx)
                if gap > 0:
                    await asyncio.sleep(gap)
                if session.closed.is_set() or self._session is not session:
                    raise NotReady("Session is no longer active")
                if not syncing:
                    self._require_session()
                if command in (Command.ON, Command.OFF):
                    # Safety check *inside* the serialized operation, after pacing.
                    if not self._allow_power:
                        raise UnsupportedCommand("Power candidates are not enabled")
                    before = session.state
                    if (
                        before is None
                        or not self._power_profile_supported(before)
                        or (
                            preflight is not None
                            and (
                                before.power != preflight.power
                                or self._retained_settings(before)
                                != self._retained_settings(preflight)
                            )
                        )
                    ):
                        raise UnsupportedCommand(
                            "Retained settings are not validated for power control"
                        )
                    desired = command is Command.ON
                    if before.power == desired:
                        return before  # no redundant write
                elif command is Command.GROUP_SET:
                    before = session.state
                    if (
                        before is None
                        or preflight is None
                        or type(requested_target) is not int
                        or requested_target not in TEMPERATURE_RANGE_C
                        or before.power != preflight.power
                        or before.mode is not preflight.mode
                        or before.target_temperature != preflight.target_temperature
                        or before.fan is not preflight.fan
                        or before.airflow_word != preflight.airflow_word
                        or sum(
                            v is not None for v in (requested_fan, requested_swing, requested_mode)
                        )
                        > 1
                    ):
                        raise UnsupportedCommand("Group trial precondition not satisfied")
                    if requested_mode is not None:
                        if (
                            not isinstance(requested_mode, Mode)
                            or requested_mode not in self._mode_choices_for(before)
                            or requested_mode not in self._mode_choices_for(preflight)
                            or requested_target != before.target_temperature
                        ):
                            raise UnsupportedCommand("Mode trial precondition not satisfied")
                        if before.mode is requested_mode and before.power:
                            return before
                    elif requested_swing is not None:
                        if (
                            not self._allow_swing
                            or type(requested_swing) is not int
                            or requested_swing not in range(4)
                            or not self._fan_swing_profile_supported(before)
                            or not self._fan_swing_profile_supported(preflight)
                            or requested_target != before.target_temperature
                        ):
                            raise UnsupportedCommand("Swing trial precondition not satisfied")
                        if before.airflow_word == requested_swing:
                            return before
                    elif requested_fan is None:
                        if (
                            not self._allow_temperature
                            or not self._temperature_profile_supported(before)
                            or not self._temperature_profile_supported(preflight)
                        ):
                            raise UnsupportedCommand("Temperature trial precondition not satisfied")
                        if before.target_temperature == requested_target:
                            return before
                    else:
                        if (
                            not self._allow_fan
                            or not isinstance(requested_fan, Fan)
                            or not self._fan_swing_profile_supported(before)
                            or not self._fan_swing_profile_supported(preflight)
                            or requested_target != before.target_temperature
                        ):
                            raise UnsupportedCommand("Fan trial precondition not satisfied")
                        if before.fan is requested_fan:
                            return before
                else:
                    before = None

                sequence = session.sequence
                session.sequence = (sequence + 1) & 0xFF
                if command is Command.GROUP_SET:
                    assert requested_target is not None
                    assert before is not None and before.fan is not None and before.mode is not None
                    outbound_fan = before.fan if requested_fan is None else requested_fan
                    outbound_swing = (
                        before.airflow_word if requested_swing is None else requested_swing
                    )
                    if requested_mode is not None and self._allow_expanded_mode:
                        packet = encode_expanded_mode_trial(
                            self._identity,
                            sequence,
                            requested_mode,
                            requested_target,
                            outbound_fan,
                            outbound_swing,
                        )
                    elif requested_mode is not None:
                        packet = encode_mode_trial(
                            self._identity, sequence, requested_mode, requested_target
                        )
                    elif before.mode in NON_HEAT_TEMPERATURE_MODES:
                        packet = encode_non_heat_temperature_trial(
                            self._identity,
                            sequence,
                            before.mode,
                            requested_target,
                            outbound_fan,
                            outbound_swing,
                        )
                    elif requested_swing is not None or outbound_swing != 3:
                        packet = encode_swing_trial(
                            self._identity, sequence, requested_target, outbound_fan, outbound_swing
                        )
                    elif requested_fan is None and outbound_fan is Fan.MEDIUM:
                        packet = encode_temperature_trial(
                            self._identity, sequence, requested_target
                        )
                    else:
                        packet = encode_fan_trial(
                            self._identity, sequence, requested_target, outbound_fan
                        )
                else:
                    packet = encode_request(self._identity, sequence, command)
                pending = _Pending(sequence, loop.create_future())
                session.pending = pending
                try:
                    async with asyncio.timeout(self._timing.response_timeout):
                        session.last_tx = loop.time()
                        session.writer.write(packet)
                        await session.writer.drain()
                        state = await pending.result
                    if state is None:
                        raise OSError("Session closed before response")
                except asyncio.CancelledError:
                    self._retire(session)
                    raise
                except (TimeoutError, OSError) as exc:
                    self._retire(
                        session,
                        "response_timeout" if isinstance(exc, TimeoutError) else "transport",
                    )
                    if command is Command.QUERY:
                        raise SessionError("Query did not receive a valid response") from None
                    raise UncertainResult(
                        "Mutation outcome unknown; command not replayed"
                    ) from None
                finally:
                    session.pending = None
                if command is Command.GROUP_SET:
                    assert requested_target is not None
                    assert before is not None and before.mode is not None
                    if not (
                        self._mode_matches(
                            state, requested_mode, requested_target, outbound_fan, outbound_swing
                        )
                        if requested_mode is not None
                        else self._group_matches(
                            state, requested_target, outbound_fan, outbound_swing, mode=before.mode
                        )
                    ):
                        raise CommandRejected("Group command or retained settings differ")
                elif before is not None and (
                    state.power != (command is Command.ON)
                    or self._retained_settings(state) != self._retained_settings(before)
                ):
                    raise CommandRejected(
                        "Reported power or retained settings do not match request"
                    )
                return state
        finally:
            session.waiting -= 1

    async def query(self) -> DeviceState:
        """Bounded serialized status request; no mutation."""
        return await self._transaction(self._require_session(), Command.QUERY)

    async def set_power(self, power: bool, *, expected_mode: Mode | None = None) -> DeviceState:
        """Explicit power only; never retry a physical write."""
        if (
            type(power) is not bool
            or not self._allow_power
            or (
                expected_mode is not None
                and (not self._hardware_power_trial or not isinstance(expected_mode, Mode))
            )
        ):
            raise UnsupportedCommand("Power candidates are not enabled")
        if self._hardware_power_trial:
            if self._power_lock.locked():
                raise Busy("Another explicit power trial is in progress")
            async with self._power_lock:
                return await self._set_trial_power(power, expected_mode)
        session = self._require_session()
        try:
            return await self._transaction(session, Command.ON if power else Command.OFF)
        except CommandRejected:
            # Confirmation failed; a safe read-only refresh may establish state.
            try:
                await self._transaction(session, Command.QUERY)
            except SessionError:
                pass
            raise

    async def _set_trial_power(self, power: bool, expected_mode: Mode | None = None) -> DeviceState:
        session = self._require_session()
        before = await self._transaction(session, Command.QUERY)
        if not self._power_profile_supported(before) or (
            expected_mode is not None and before.mode is not expected_mode
        ):
            raise UnsupportedCommand("Retained settings are not validated for power control")
        try:
            await self._transaction(session, Command.ON if power else Command.OFF, preflight=before)
        except CommandRejected:
            # Do not replay; refresh state if possible.
            try:
                await self._transaction(session, Command.QUERY)
            except SessionError:
                pass
            raise
        # Independently confirm the same settings on the same connection.
        try:
            after = await self._transaction(session, Command.QUERY)
        except SessionError:
            raise UncertainResult("Power readback unavailable; command not replayed") from None
        if after.power != power or self._retained_settings(after) != self._retained_settings(
            before
        ):
            raise CommandRejected("Readback differs from requested postcondition")
        return after

    async def set_target_temperature(
        self, temperature: int, *, expected_mode: Mode | None = None
    ) -> DeviceState:
        """One explicit, narrow candidate group write; never replay."""
        if (
            not self._allow_temperature
            or type(temperature) is not int
            or temperature not in TEMPERATURE_RANGE_C
            or (expected_mode is not None and not isinstance(expected_mode, Mode))
        ):
            raise UnsupportedCommand("Temperature trial not permitted")
        if self._power_lock.locked():
            raise Busy("Another explicit mutation is in progress")
        async with self._power_lock:
            session = self._require_session()
            before = await self._transaction(session, Command.QUERY)
            if (
                not self._temperature_profile_supported(before)
                or before.fan is None
                or before.mode is None
                or (expected_mode is not None and before.mode is not expected_mode)
            ):
                raise UnsupportedCommand("Temperature trial precondition not satisfied")
            try:
                await self._transaction(
                    session,
                    Command.GROUP_SET,
                    preflight=before,
                    requested_target=temperature,
                )
            except CommandRejected:
                try:
                    await self._transaction(session, Command.QUERY)
                except SessionError:
                    pass
                raise
            try:
                after = await self._transaction(session, Command.QUERY)
            except SessionError:
                raise UncertainResult(
                    "Temperature readback unavailable; command not replayed"
                ) from None
            if not self._group_matches(
                after, temperature, before.fan, before.airflow_word, mode=before.mode
            ):
                raise CommandRejected("Temperature readback or retained settings differ")
            return after

    async def set_fan(self, fan: Fan, *, expected_mode: Mode | None = None) -> DeviceState:
        """One fan-only candidate group write retaining the live setpoint."""
        if (
            not self._allow_fan
            or not isinstance(fan, Fan)
            or (expected_mode is not None and not isinstance(expected_mode, Mode))
        ):
            raise UnsupportedCommand("Fan trial not permitted")
        if self._power_lock.locked():
            raise Busy("Another explicit mutation is in progress")
        async with self._power_lock:
            session = self._require_session()
            before = await self._transaction(session, Command.QUERY)
            if (
                not self._fan_swing_profile_supported(before)
                or before.target_temperature is None
                or before.mode is None
                or (expected_mode is not None and before.mode is not expected_mode)
            ):
                raise UnsupportedCommand("Fan trial precondition not satisfied")
            target = before.target_temperature
            try:
                await self._transaction(
                    session,
                    Command.GROUP_SET,
                    preflight=before,
                    requested_target=target,
                    requested_fan=fan,
                )
            except CommandRejected:
                try:
                    await self._transaction(session, Command.QUERY)
                except SessionError:
                    pass
                raise
            try:
                after = await self._transaction(session, Command.QUERY)
            except SessionError:
                raise UncertainResult("Fan readback unavailable; command not replayed") from None
            if not self._group_matches(after, target, fan, before.airflow_word, mode=before.mode):
                raise CommandRejected("Fan readback or retained settings differ")
            return after

    async def set_swing(self, swing: int, *, expected_mode: Mode | None = None) -> DeviceState:
        """Write one known oscillation mask, retaining the current fan and target."""
        if (
            not self._allow_swing
            or type(swing) is not int
            or swing not in range(4)
            or (expected_mode is not None and not isinstance(expected_mode, Mode))
        ):
            raise UnsupportedCommand("Swing trial not permitted")
        if self._power_lock.locked():
            raise Busy("Another explicit mutation is in progress")
        async with self._power_lock:
            session = self._require_session()
            before = await self._transaction(session, Command.QUERY)
            if (
                not self._fan_swing_profile_supported(before)
                or before.target_temperature is None
                or before.fan is None
                or before.mode is None
                or (expected_mode is not None and before.mode is not expected_mode)
            ):
                raise UnsupportedCommand("Swing trial precondition not satisfied")
            target, fan = before.target_temperature, before.fan
            try:
                await self._transaction(
                    session,
                    Command.GROUP_SET,
                    preflight=before,
                    requested_target=target,
                    requested_swing=swing,
                )
            except CommandRejected:
                try:
                    await self._transaction(session, Command.QUERY)
                except SessionError:
                    pass
                raise
            try:
                after = await self._transaction(session, Command.QUERY)
            except SessionError:
                raise UncertainResult("Swing readback unavailable; command not replayed") from None
            if not self._group_matches(after, target, fan, swing, mode=before.mode):
                raise CommandRejected("Swing readback or retained settings differ")
            return after

    async def set_mode(self, mode: Mode, *, expected_power: bool | None = None) -> DeviceState:
        """Explicit mode selection; expanded opt-in may power on directly."""
        if (
            not self._allow_mode
            or not isinstance(mode, Mode)
            or mode not in MODE_TRIAL_MODES
            or (expected_power is not None and type(expected_power) is not bool)
        ):
            raise UnsupportedCommand("Mode trial not permitted")
        if self._power_lock.locked():
            raise Busy("Another explicit mutation is in progress")
        async with self._power_lock:
            session = self._require_session()
            before = await self._transaction(session, Command.QUERY)
            if (
                mode not in self._mode_choices_for(before)
                or before.target_temperature is None
                or before.fan is None
                or (expected_power is not None and before.power != expected_power)
            ):
                raise UnsupportedCommand("Mode trial precondition not satisfied")
            target = before.target_temperature
            try:
                await self._transaction(
                    session,
                    Command.GROUP_SET,
                    preflight=before,
                    requested_target=target,
                    requested_mode=mode,
                )
            except CommandRejected:
                try:
                    await self._transaction(session, Command.QUERY)
                except SessionError:
                    pass
                raise
            try:
                after = await self._transaction(session, Command.QUERY)
            except SessionError:
                raise UncertainResult("Mode readback unavailable; command not replayed") from None
            if not self._mode_matches(after, mode, target, before.fan, before.airflow_word):
                raise CommandRejected("Mode readback or retained settings differ")
            return after
