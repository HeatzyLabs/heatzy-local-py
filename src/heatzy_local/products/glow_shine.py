"""Shared Glow and Shine datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

GLOW_PRODUCT_KEY = "cffa0df68a52449085c5d1e72c2f6bb0"
SHINE_PRODUCT_KEY = "2884feb88e0b4f30b75ea5572276a102"
SUPPORTED_PRODUCT_KEYS = frozenset((GLOW_PRODUCT_KEY, SHINE_PRODUCT_KEY))
MODES = ("cft", "eco", "fro", "stop")
_STATE_BYTES = 103
_CONTROL_VALUE_BYTES = 103
_CONTROL_MASK_BYTES = 13
_MODE_STATE_BYTE = 0
_MODE_STATE_SHIFT = 1
_MODE_STATE_MASK = 0x03
_POWER_STATE_BYTE = 0
_POWER_STATE_MASK = 0x01
_PROGRAM_DAYS = 7
_PROGRAM_BLOCKS_PER_DAY = 12
_PROGRAM_FIRST_ID = 11
_PROGRAM_MASK_BIT_OFFSET = 1
_PROGRAM_VALUE_MIN = 0
_PROGRAM_VALUE_MAX = 255
_BOOLEAN_OR_INTEGER_FIELDS = frozenset(("on_off", "LOCK_C"))

# State fields: byte offset, number of bytes.
_STATE_FIELDS = {
    "cft_tempL": (1, 1),
    "cft_tempH": (2, 1),
    "eco_tempL": (3, 1),
    "eco_tempH": (4, 1),
    "cur_tempL": (6, 1),
    "cur_tempH": (7, 1),
    "cur_mode": (99, 1),
    "LOCK_C": (100, 1),
    "com_temp": (101, 1),
    "derog_mode": (96, 1),
    "derog_time": (102, 1),
}

# Control fields: mask byte, mask bit, value byte, minimum, maximum, width, shift.
# mode and on_off share value byte 0, so their encoded bits are combined.
_FIELDS = {
    "on_off": (12, 0x01, 0, 0, 1, 1, 0),
    "mode": (12, 0x02, 0, 0, 3, 1, 1),
    "cft_tempL": (12, 0x04, 1, 0, 255, 1, 0),
    "cft_tempH": (12, 0x08, 2, 0, 1, 1, 0),
    "eco_tempL": (12, 0x10, 3, 0, 255, 1, 0),
    "eco_tempH": (12, 0x20, 4, 0, 1, 1, 0),
    "LOCK_C": (0, 0x20, 100, 0, 1, 1, 0),
    "com_temp": (0, 0x40, 101, 0, 255, 1, 0),
    "derog_mode": (0, 0x02, 96, 0, 5, 1, 0),
    "derog_time": (0, 0x80, 102, 0, 255, 1, 0),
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
    state = {"mode": MODES[(payload[_MODE_STATE_BYTE] >> _MODE_STATE_SHIFT) & _MODE_STATE_MASK],
             "on_off": payload[_POWER_STATE_BYTE] & _POWER_STATE_MASK}
    for day in range(1, _PROGRAM_DAYS + 1):
        for block in range(1, _PROGRAM_BLOCKS_PER_DAY + 1):
            state[f"p{day}_data{block}"] = payload[_PROGRAM_FIRST_ID + (day - 1) * _PROGRAM_BLOCKS_PER_DAY + block - 1]
    state.update({field: int.from_bytes(payload[index:index + width], "big")
                  for field, (index, width) in _STATE_FIELDS.items()})
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode a partial update as an action, 13-byte mask and 103 values."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty Glow and Shine control mapping is required")
    mask, values = bytearray(_CONTROL_MASK_BYTES), bytearray(_CONTROL_VALUE_BYTES)
    for field, value in update.items():
        if field in _FIELDS:
            mask_byte, mask_bit, index, minimum, maximum, width, shift = _FIELDS[field]
            if field == "mode":
                if not isinstance(value, str) or value not in MODES:
                    raise ValueError(f"unsupported Glow and Shine mode: {value!r}")
                encoded = MODES.index(value)
            elif field in _BOOLEAN_OR_INTEGER_FIELDS:
                if not isinstance(value, bool) and (not _integer(value) or not minimum <= value <= maximum):
                    raise ValueError(f"{field} must be 0, 1, False or True")
                encoded = int(value)
            else:
                if not _integer(value) or not minimum <= value <= maximum:
                    raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
                encoded = value
            mask[mask_byte] |= mask_bit
            encoded_bytes = (encoded << shift).to_bytes(width, "big")
            for offset, byte in enumerate(encoded_bytes):
                values[index + offset] |= byte
        else:
            match = _PROGRAM.fullmatch(field) if isinstance(field, str) else None
            if not match:
                raise ValueError(f"unsupported Glow and Shine control field: {field}")
            if not _integer(value) or not _PROGRAM_VALUE_MIN <= value <= _PROGRAM_VALUE_MAX:
                raise ValueError(f"{field} must be an integer from {_PROGRAM_VALUE_MIN} to {_PROGRAM_VALUE_MAX}")
            day, block = map(int, match.groups())
            index = _PROGRAM_FIRST_ID + (day - 1) * _PROGRAM_BLOCKS_PER_DAY + block - 1
            bit = index + _PROGRAM_MASK_BIT_OFFSET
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
