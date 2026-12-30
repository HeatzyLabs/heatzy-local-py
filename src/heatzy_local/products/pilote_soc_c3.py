"""Pilote C3 datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

PRODUCT_KEY = "46409c7f29d4411c85a3a46e5ee3703e"
ELEC_PRO_PRODUCT_KEY = "9dacde7ef459421eaf8dc4bea9385634"
SUPPORTED_PRODUCT_KEYS = frozenset((PRODUCT_KEY, ELEC_PRO_PRODUCT_KEY))
MODES = ("cft", "eco", "fro", "stop", "cft1", "cft2")
_STATE_BYTES = 96
_CONTROL_VALUE_BYTES = 96
_CONTROL_MASK_BYTES = 12
_MODE_STATE_BYTE = 0
_MODE_STATE_MASK = 0x07
_PROGRAM_DAYS = 7
_PROGRAM_BLOCKS_PER_DAY = 12
_PROGRAM_FIRST_ID = 1
_PROGRAM_MASK_BIT_OFFSET = 0
_PROGRAM_VALUE_MIN = 0
_PROGRAM_VALUE_MAX = 255
_PROGRAM = re.compile(r"p([0-9]+)_data([0-9]+)\Z")

# State fields: byte offset, number of bytes.
_STATE_FIELDS = {
    "derog_mode": (85, 1),
    "derog_time": (86, 1),
    "lock_switch": (87, 1),
    "time_week": (88, 1),
    "time_hour": (89, 1),
    "timer_switch": (91, 1),
}

# Control fields: mask byte, mask bit, value byte, minimum, maximum, width, shift.
# A None minimum denotes a boolean; mode is validated against MODES.
_FIELDS = {
    "mode": (11, 0x01, 0, 0, 5, 1, 0),
    "derog_mode": (1, 0x20, 85, 0, 2, 1, 0),
    "derog_time": (1, 0x40, 86, 0, 255, 1, 0),
    "lock_switch": (1, 0x80, 87, None, None, 1, 0),
    "time_week": (0, 0x01, 88, 1, 7, 1, 0),
    "time_hour": (0, 0x02, 89, 0, 47, 1, 0),
    "timer_switch": (0, 0x08, 91, None, None, 1, 0),
}


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def decode_state(payload: bytes) -> dict:
    """Decode 96 state bytes, optionally preceded by a P0 action byte."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("state payload must be bytes")
    if len(payload) == _STATE_BYTES + 1:
        payload = payload[1:]
    if len(payload) != _STATE_BYTES:
        raise ValueError("state payload must contain 96 state bytes")
    mode = payload[_MODE_STATE_BYTE] & _MODE_STATE_MASK
    state = {"mode": MODES[mode] if mode < len(MODES) else None}
    for day in range(1, _PROGRAM_DAYS + 1):
        for block in range(1, _PROGRAM_BLOCKS_PER_DAY + 1):
            state[f"p{day}_data{block}"] = payload[_PROGRAM_FIRST_ID + (day - 1) * _PROGRAM_BLOCKS_PER_DAY + block - 1]
    state.update({name: int.from_bytes(payload[index:index + width], "big")
                  for name, (index, width) in _STATE_FIELDS.items()})
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode a partial datapoint update as action, mask and 96 values."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty control mapping is required")
    flags, values = bytearray(_CONTROL_MASK_BYTES), bytearray(_CONTROL_VALUE_BYTES)
    for field, value in update.items():
        attribute = _FIELDS.get(field)
        match = _PROGRAM.fullmatch(field) if isinstance(field, str) else None
        if attribute is None and match:
            day, block = map(int, match.groups())
            if 1 <= day <= _PROGRAM_DAYS and 1 <= block <= _PROGRAM_BLOCKS_PER_DAY:
                index = _PROGRAM_FIRST_ID + (day - 1) * _PROGRAM_BLOCKS_PER_DAY + block - 1
                bit = index + _PROGRAM_MASK_BIT_OFFSET
                attribute = (_CONTROL_MASK_BYTES - 1 - bit // 8, 1 << (bit % 8),
                             index, _PROGRAM_VALUE_MIN, _PROGRAM_VALUE_MAX, 1, 0)
        if attribute is None:
            raise ValueError(f"unsupported control field: {field}")
        flag_byte, flag_mask, index, minimum, maximum, width, shift = attribute
        if field == "mode":
            if not isinstance(value, str) or value not in MODES:
                raise ValueError(f"unsupported mode: {value!r}")
            encoded = MODES.index(value)
        elif minimum is None:
            if not isinstance(value, bool):
                raise ValueError(f"{field} must be a boolean")
            encoded = int(value)
        else:
            if not _integer(value) or not minimum <= value <= maximum:
                raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
            encoded = value
        flags[flag_byte] |= flag_mask
        values[index:index + width] = (encoded << shift).to_bytes(width, "big")
    return b"\x01" + flags + values


def create_control_request(sequence: int, update: Mapping) -> bytes:
    if not _integer(sequence) or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("sequence must be an unsigned 32-bit integer")
    return encode_frame(0x93, sequence.to_bytes(4, "big") + encode_control(update))


def is_control_applied(state: Mapping, update: Mapping) -> bool:
    if not isinstance(state, Mapping) or not _integer(state.get("lock_switch")):
        raise ValueError("a decoded Pilote state is required")
    encode_control(update)
    return all(state.get(field) == (int(value) if isinstance(value, bool) else value)
               for field, value in update.items())


