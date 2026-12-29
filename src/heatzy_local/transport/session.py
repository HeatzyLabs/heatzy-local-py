"""Async Gizwits TCP session. Payloads remain product-independent."""

import asyncio
import contextlib
import logging
from collections.abc import Callable

from .framing import Frame, FrameParser, ProtocolError, encode_frame

_LOGGER = logging.getLogger(__name__)


class AuthenticationError(ConnectionError):
    """The device rejected authentication."""


class GizwitsSession:
    def __init__(self, ip: str, *, port: int = 12416, passcode: bytes | str | None = None,
                 response_timeout: float = 5, ping_interval: float = 4,
                 reconnect_delay: float = 10, auto_reconnect: bool = True):
        if not ip or response_timeout <= 0 or ping_interval <= 0 or reconnect_delay < 0:
            raise ValueError("invalid address or timeout")
        self.ip, self.port = ip, port
        self.passcode = passcode.encode() if isinstance(passcode, str) else passcode
        self.response_timeout, self.ping_interval = response_timeout, ping_interval
        self.reconnect_delay, self.auto_reconnect = reconnect_delay, auto_reconnect
        self._writer = None
        self._reader_task = None
        self._heartbeat_task = None
        self._reconnect_task = None
        self._pending = {}
        self._request_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._command_sequence = 0
        self._ready = asyncio.Event()
        self._closed = True
        self._listeners: set[Callable[[Frame], None]] = set()

    @property
    def connected(self) -> bool:
        return self._ready.is_set()

    def subscribe(self, callback: Callable[[Frame], None]) -> Callable[[], None]:
        self._listeners.add(callback)
        return lambda: self._listeners.discard(callback)

    async def connect(self):
        if not self._closed:
            raise RuntimeError("session is already open")
        self._closed = False
        try:
            await self._open()
        except BaseException:
            await self.close()
            raise
        return self

    async def _open(self):
        reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.ip, self.port), self.response_timeout)
        self._reader_task = asyncio.create_task(self._read_loop(reader))
        try:
            if self.passcode is None:
                reply = await self._request(6, b"", 7)
                if len(reply) < 2 or len(reply) != 2 + int.from_bytes(reply[:2], "big"):
                    raise ProtocolError("invalid passcode response")
                self.passcode = reply[2:]
            if len(self.passcode) > 65535:
                raise ValueError("passcode too long")
            reply = await self._request(8, len(self.passcode).to_bytes(2, "big") + self.passcode, 9)
            if len(reply) != 1:
                raise ProtocolError("invalid login response")
            if reply[0] != 0:
                raise AuthenticationError("device rejected login")
            self._ready.set()
            self._heartbeat_task = asyncio.create_task(self._heartbeat())
        except BaseException:
            await self._shutdown_connection()
            raise

    async def _request(self, command: int, payload: bytes, response: int) -> bytes:
        async with self._request_lock:
            if not self._writer:
                raise ConnectionError("session is disconnected")
            future = asyncio.get_running_loop().create_future()
            self._pending[response] = future
            try:
                self._writer.write(encode_frame(command, payload))
                await self._writer.drain()
                return await asyncio.wait_for(future, self.response_timeout)
            finally:
                self._pending.pop(response, None)
                if not future.done():
                    future.cancel()
                elif not future.cancelled():
                    future.exception()

    async def read_state(self) -> bytes:
        if not self.connected:
            raise ConnectionError("session is not authenticated")
        return await self._request(0x90, b"\x02", 0x91)

    async def send_frame(self, command: int, payload: bytes):
        if not self.connected or not self._writer:
            raise ConnectionError("session is not authenticated")
        self._writer.write(encode_frame(command, payload))
        await self._writer.drain()

    async def _read_loop(self, reader):
        parser = FrameParser()
        try:
            while data := await reader.read(4096):
                for frame in parser.feed(data):
                    _LOGGER.debug("Received Gizwits frame type 0x%04x (%d bytes)",
                                  frame.command, len(frame.payload))
                    future = self._pending.get(frame.command)
                    spontaneous = frame.command == 0x91 and frame.payload[:1] == b"\x04"
                    if future and not future.done() and not spontaneous:
                        future.set_result(frame.payload)
                    if frame.command in (0x91, 0x94):
                        for listener in tuple(self._listeners):
                            try:
                                listener(frame)
                            except Exception:
                                _LOGGER.exception("Gizwits listener failed")
            if parser.has_pending:
                raise ProtocolError("connection ended mid-frame")
        except (OSError, ProtocolError) as error:
            _LOGGER.debug("Gizwits receive loop stopped: %s", error)
        finally:
            was_ready = self._ready.is_set()
            self._ready.clear()
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(ConnectionError("device disconnected"))
        if was_ready and not self._closed and self.auto_reconnect:
            self._reconnect_task = asyncio.create_task(self._reconnect())

    async def _heartbeat(self):
        try:
            while True:
                await asyncio.sleep(self.ping_interval)
                await self._request(0x15, b"", 0x16)
        except asyncio.CancelledError:
            raise
        except (OSError, TimeoutError, ConnectionError):
            if self._writer:
                self._writer.close()

    async def _reconnect(self):
        await self._shutdown_connection()
        while not self._closed:
            await asyncio.sleep(self.reconnect_delay)
            try:
                await self._open()
                return
            except (OSError, TimeoutError, ProtocolError, AuthenticationError):
                continue

    async def _shutdown_connection(self):
        self._ready.clear()
        current = asyncio.current_task()
        for task in (self._heartbeat_task, self._reader_task):
            if task and task is not current:
                task.cancel()
        if self._writer:
            self._writer.close()
            with contextlib.suppress(OSError):
                await self._writer.wait_closed()
            self._writer = None
        for task in (self._heartbeat_task, self._reader_task):
            if task and task is not current:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        self._heartbeat_task = self._reader_task = None

    async def close(self):
        self._closed = True
        if self._reconnect_task and self._reconnect_task is not asyncio.current_task():
            self._reconnect_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reconnect_task
        self._reconnect_task = None
        await self._shutdown_connection()

    async def __aenter__(self):
        return await self.connect()

    async def __aexit__(self, *args):
        await self.close()
