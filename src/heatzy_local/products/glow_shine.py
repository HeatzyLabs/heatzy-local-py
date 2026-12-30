"""Shared Glow and Shine datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

GLOW_PRODUCT_KEY = "cffa0df68a52449085c5d1e72c2f6bb0"
SHINE_PRODUCT_KEY = "2884feb88e0b4f30b75ea5572276a102"
SUPPORTED_PRODUCT_KEYS = frozenset((GLOW_PRODUCT_KEY, SHINE_PRODUCT_KEY))
MODES = ("cft", "eco", "fro", "stop")
_STATE_BYTES = 103
_CONTROL_MASK_BYTES = 13
_PROGRAM_FIRST_ID = 11

# State byte offsets for fields that occupy a whole byte.
_STATE_FIELDS = {
    "cur_mode": 99,
    "LOCK_C": 100,
    "derog_mode": 96,
    "derog_time": 102,
}

# Control fields: mask byte, mask bit, value byte, minimum, maximum, bit shift.
# mode and on_off share value byte 0, so their encoded bits are combined.
_FIELDS = {
    "on_off": (12, 0x01, 0, 0, 1, 0),
    "mode": (12, 0x02, 0, 0, 3, 1),
    "LOCK_C": (0, 0x20, 100, 0, 1, 0),
    "derog_mode": (0, 0x02, 96, 0, 5, 0),
    "derog_time": (0, 0x80, 102, 0, 255, 0),
}
_PROGRAM = re.compile(r"p([1-7])_data([1-9]|1[0-2])\Z")


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def decode_state(payload: bytes) -> dict:
    """Decode 103 state bytes, optionally preceded by a P0 action byte."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("Glow and Shine state payload must be bytes")
    if len(payload) == _STATE_BYTES + 1:
        payload = payload[1:]
    if len(payload) != _STATE_BYTES:
        raise ValueError("Glow and Shine state payload must contain 103 state bytes")
    state = {"mode": MODES[(payload[0] >> 1) & 3], "on_off": payload[0] & 1}
    for day in range(1, 8):
        for block in range(1, 13):
            state[f"p{day}_data{block}"] = payload[_PROGRAM_FIRST_ID + (day - 1) * 12 + block - 1]
    state.update({field: payload[index] for field, index in _STATE_FIELDS.items()})
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode a partial update as an action, 13-byte mask and 103 values."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty Glow and Shine control mapping is required")
    mask, values = bytearray(_CONTROL_MASK_BYTES), bytearray(_STATE_BYTES)
    for field, value in update.items():
        if field in _FIELDS:
            mask_byte, mask_bit, index, minimum, maximum, shift = _FIELDS[field]
            if field == "mode":
                if not isinstance(value, str) or value not in MODES:
                    raise ValueError(f"unsupported Glow and Shine mode: {value!r}")
                encoded = MODES.index(value)
            elif field in ("on_off", "LOCK_C"):
                if not isinstance(value, bool) and (not _integer(value) or not minimum <= value <= maximum):
                    raise ValueError(f"{field} must be 0, 1, False or True")
                encoded = int(value)
            else:
                if not _integer(value) or not minimum <= value <= maximum:
                    raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
                encoded = value
            mask[mask_byte] |= mask_bit
            values[index] |= encoded << shift
        else:
            match = _PROGRAM.fullmatch(field) if isinstance(field, str) else None
            if not match:
                raise ValueError(f"unsupported Glow and Shine control field: {field}")
            if not _integer(value) or not 0 <= value <= 255:
                raise ValueError(f"{field} must be an integer from 0 to 255")
            day, block = map(int, match.groups())
            index = _PROGRAM_FIRST_ID + (day - 1) * 12 + block - 1
            bit = index + 1
            mask[_CONTROL_MASK_BYTES - 1 - bit // 8] |= 1 << (bit % 8)
            values[index] = value
    return b"\x01" + mask + values


def create_control_request(sequence: int, update: Mapping) -> bytes:
    if not _integer(sequence) or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("sequence must be an unsigned 32-bit integer")
    return encode_frame(0x93, sequence.to_bytes(4, "big") + encode_control(update))


def is_control_applied(state: Mapping, update: Mapping) -> bool:
    encode_control(update)
    if not isinstance(state, Mapping):
        raise ValueError("a decoded Glow and Shine state is required")
    return all(state.get(field) == (int(value) if isinstance(value, bool) else value)
               for field, value in update.items())
