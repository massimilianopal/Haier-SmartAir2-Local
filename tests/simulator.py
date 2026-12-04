"""Deterministic synthetic loopback TCP appliance (never physical traffic)."""

import asyncio
from collections.abc import Callable

from custom_components.haier_smartair2_local.protocol import (
    Command,
    Direction,
    ProtocolError,
    StreamDecoder,
)
from tests.synthetic import IDENTITY, auxiliary_report, changed, status


class Simulator:
    def __init__(self, *, identity=IDENTITY):
        self.identity = identity
        self.server = None
        self.writers = set()
        self.send_locks = {}
        self.tasks = set()
        self.connections = 0
        self.requests = []
        self.request_times = []
        self.inbound_idle_timeout: float | None = None
        self.idle_closures = 0
        self.power = False
        self.target = 23
        self.swing = 3
        self.mode = 2
        self.fan = 1
        self.ambient = 17
        self.extra = 0
        self.word11 = 0
        self.flags_extra = 0
        self.change_swing_on_temperature = False
        self.reject_temperature = False
        self.reject_fan = False
        self.reject_swing = False
        self.reject_mode = False
        self.group_frames = []
        self.delay = 0
        self.fragment = False
        self.drop_next = False
        self.reset_next = False
        self.silence = False
        self.reject_power = False
        self.change_swing_on_power = False
        self.only_push = False
        self.send_unexpected = False
        self.bad_next = False
        self.startup_report = False
        self.report_only = False
        self.before_reply: Callable[[], None] | None = None

    async def start(self):
        self.server = await asyncio.start_server(self._accept, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    def _accept(self, reader, writer):
        self.connections += 1
        self.writers.add(writer)
        self.send_locks[writer] = asyncio.Lock()
        task = asyncio.create_task(self._handle(reader, writer))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def state(self, *, seq=0, kind=6):
        return status(
            identity=self.identity,
            seq=seq,
            kind=kind,
            ambient=self.ambient,
            mode=self.mode,
            fan=self.fan,
            swing=self.swing,
            flags=int(self.power) | self.flags_extra,
            extra=self.extra,
            word11=self.word11,
            target=self.target,
        )

    async def _send(self, writer, data):
        async with self.send_locks[writer]:
            if self.fragment:
                for i in range(0, len(data), 7):
                    writer.write(data[i : i + 7])
                    await writer.drain()
                    await asyncio.sleep(0)
            else:
                writer.write(data)
                await writer.drain()

    async def _handle(self, reader, writer):
        decoder = StreamDecoder(
            self.identity,
            Direction.REQUEST,
            allow_temperature_trial=True,
            allow_fan_trial=True,
            allow_swing_trial=True,
            allow_mode_trial=True,
            allow_non_heat_temperature_trial=True,
            allow_expanded_mode_trial=True,
        )
        try:
            if self.startup_report:
                await self._send(writer, auxiliary_report(identity=self.identity) + self.state())
            while True:
                # Model a peer that closes when the client sends nothing,
                # regardless of spontaneous outbound reports.
                try:
                    async with asyncio.timeout(self.inbound_idle_timeout):
                        chunk = await reader.read(4096)
                except TimeoutError:
                    self.idle_closures += 1
                    return
                if not chunk:
                    break
                frames = decoder.feed(chunk)
                for frame in frames:
                    self.requests.append((frame.command, frame.sequence))
                    self.request_times.append(asyncio.get_running_loop().time())
                    if self.drop_next:
                        self.drop_next = False
                        writer.close()
                        return
                    if self.reset_next:
                        self.reset_next = False
                        writer.transport.abort()
                        return
                    if frame.command in (Command.ON, Command.OFF) and not self.reject_power:
                        self.power = frame.command is Command.ON
                        if self.change_swing_on_power:
                            self.swing ^= 2
                    if frame.command is Command.GROUP_SET:
                        self.group_frames.append(frame.inner)
                        if not self.reject_power:
                            self.power = bool(frame.inner[29] & 1)
                        if not self.reject_mode:
                            self.mode = frame.inner[23]
                        if not self.reject_fan:
                            self.fan = frame.inner[25]
                        if not self.reject_swing:
                            self.swing = frame.inner[27]
                        if not self.reject_temperature:
                            self.target = frame.inner[35] + 16
                            if self.change_swing_on_temperature:
                                self.swing ^= 2
                    if self.before_reply:
                        self.before_reply()
                    if self.delay:
                        await asyncio.sleep(self.delay)
                    if self.silence:
                        continue
                    if self.report_only:
                        await self._send(writer, auxiliary_report(identity=self.identity))
                        continue
                    if self.only_push:
                        await self._send(writer, self.state())
                        continue
                    if self.send_unexpected:
                        wrong = status(
                            identity=self.identity,
                            seq=(frame.sequence + 1) & 255,
                            flags=1,
                            target=30,
                        )
                        await self._send(writer, wrong)
                    reply = self.state(seq=frame.sequence, kind=2)
                    if self.bad_next:
                        self.bad_next = False
                        reply = changed(reply, 116, reply[116] ^ 1)
                    await self._send(writer, reply + self.state())
        except (OSError, ProtocolError, asyncio.CancelledError):
            pass
        finally:
            self.writers.discard(writer)
            self.send_locks.pop(writer, None)
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def push(self):
        for writer in tuple(self.writers):
            await self._send(writer, self.state())

    async def report(self):
        for writer in tuple(self.writers):
            await self._send(writer, auxiliary_report(identity=self.identity))

    async def disconnect(self):
        for writer in tuple(self.writers):
            writer.close()

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        for writer in tuple(self.writers):
            writer.close()
        for task in tuple(self.tasks):
            task.cancel()
        await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
