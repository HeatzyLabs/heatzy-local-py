"""Gizwits LAN frame encoding and incremental stream parsing."""

from dataclasses import dataclass

PREFIX = b"\x00\x00\x00\x03"
MAX_BODY = 65535


class ProtocolError(ValueError):
    """A message does not follow the supported Gizwits framing."""


@dataclass(frozen=True)
class Frame:
    command: int
    payload: bytes
    flag: int = 0


def encode_frame(command: int, payload: bytes = b"") -> bytes:
    if not 0 <= command <= 0xFFFF:
        raise ValueError("command must fit in two bytes")
    body = b"\x00" + command.to_bytes(2, "big") + bytes(payload)
    if len(body) > MAX_BODY:
        raise ValueError("frame body too large")
    length = len(body)
    encoded = bytearray()
    while length >= 128:
        encoded.append((length & 127) | 128)
        length >>= 7
    encoded.append(length)
    return PREFIX + bytes(encoded) + body


class FrameParser:
    def __init__(self):
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Frame]:
        self._buffer.extend(data)
        frames = []
        while self._buffer:
            if len(self._buffer) < 4:
                if not PREFIX.startswith(self._buffer):
                    raise ProtocolError("invalid frame prefix")
                break
            if self._buffer[:4] != PREFIX:
                raise ProtocolError("invalid frame prefix")
            length = 0
            for index in range(3):
                pos = 4 + index
                if pos >= len(self._buffer):
                    return frames
                byte = self._buffer[pos]
                length |= (byte & 127) << (7 * index)
                if not byte & 128:
                    break
            else:
                raise ProtocolError("invalid frame length")
            if length < 3 or length > MAX_BODY:
                raise ProtocolError("invalid frame body length")
            end = pos + 1 + length
            if len(self._buffer) < end:
                break
            body = bytes(self._buffer[pos + 1:end])
            del self._buffer[:end]
            command = int.from_bytes(body[1:3], "big")
            if body[0] != 0 and not (body[0] == 1 and command == 0x94):
                raise ProtocolError("invalid frame flag")
            frames.append(Frame(command, body[3:], body[0]))
        return frames

    @property
    def has_pending(self) -> bool:
        return bool(self._buffer)
