"""Pilote Pro datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

PRODUCT_KEY = "a77a929fcf0d4631bc4f669080376891"
_MODES = {0: "cft", 2: "eco", 4: "fro", 6: "stop", 8: "cft1", 10: "cft2"}
_MODE_VALUES = {name: value for value, name in _MODES.items()}
_STATE_BYTES = 105
_CONTROL_VALUE_BYTES = 101
_CONTROL_MASK_BYTES = 13
_MODE_STATE_BYTE = 0
_CURRENT_MODE_STATE_BYTE = 101
_CURRENT_MODE_SHIFT = 4
_CURRENT_MODE_SCALE = 2
_PROGRAM_DAYS = 7
_PROGRAM_BLOCKS_PER_DAY = 12
_PROGRAM_FIRST_ID = 1
_PROGRAM_MASK_BIT_OFFSET = 2
_PROGRAM_VALUE_MIN = 0
_PROGRAM_VALUE_MAX = 255
_PROGRAM = re.compile(r"p([0-9]+)_data([0-9]+)\Z")

# State fields: byte offset, number of bytes. window_switch is not exposed:
# its upstream location overlaps cft_temp and has not been verified.
_STATE_FIELDS = {
    "derog_mode": (85, 1),
    "derog_time": (86, 1),
    "lock_switch": (87, 1),
    "time_week": (88, 1),
    "time_hour": (89, 1),
    "time_min": (90, 1),
    "timer_switch": (91, 1),
    "boost_switch": (92, 1),
    "boost_time": (93, 1),
    "data1": (94, 1),
    "data2": (95, 1),
    "com_temp": (96, 1),
    "cft_temp": (97, 2),
    "eco_temp": (99, 2),
    "cur_humi": (102, 1),
    "cur_temp": (104, 1),
}

# Control fields: mask byte, mask bit, value byte, minimum, maximum, width, shift.
# A None minimum identifies boolean fields. time_hour is read-only until its
# write encoding is established, as in the JavaScript codec.
_FIELDS = {
    "mode": (12, 0x02, 0, 0, 10, 1, 0),
    "derog_mode": (2, 0x80, 85, 0, 3, 1, 0),
    "derog_time": (1, 0x01, 86, 0, 255, 1, 0),
    "lock_switch": (1, 0x02, 87, None, None, 1, 0),
    "time_week": (1, 0x04, 88, 1, 7, 1, 0),
    "timer_switch": (1, 0x20, 91, None, None, 1, 0),
    "com_temp": (0, 0x04, 96, 0, 100, 1, 0),
    "cft_temp": (0, 0x08, 97, 150, 300, 2, 0),
    "eco_temp": (0, 0x10, 99, 100, 190, 2, 0),
}


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def decode_state(payload: bytes) -> dict:
    """Decode 105 state bytes, optionally preceded by a P0 action byte."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("Pilote Pro state payload must be bytes")
    if len(payload) == _STATE_BYTES + 1:
        payload = payload[1:]
    if len(payload) != _STATE_BYTES:
        raise ValueError("Pilote Pro state payload must contain 105 state bytes")
    state = {"mode": _MODES.get(payload[_MODE_STATE_BYTE]),
             "cur_mode": _MODES.get((payload[_CURRENT_MODE_STATE_BYTE] >> _CURRENT_MODE_SHIFT) * _CURRENT_MODE_SCALE)}
    for day in range(1, _PROGRAM_DAYS + 1):
        for block in range(1, _PROGRAM_BLOCKS_PER_DAY + 1):
            state[f"p{day}_data{block}"] = payload[_PROGRAM_FIRST_ID + (day - 1) * _PROGRAM_BLOCKS_PER_DAY + block - 1]
    state.update({field: int.from_bytes(payload[index:index + width], "big")
                  for field, (index, width) in _STATE_FIELDS.items()})
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode an action byte, 13-byte write mask and 101 value bytes."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty Pilote Pro control mapping is required")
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
            raise ValueError(f"unsupported Pilote Pro control field: {field}")
        flag_byte, flag_mask, index, minimum, maximum, width, shift = attribute
        if field == "mode":
            if not isinstance(value, str) or value not in _MODE_VALUES:
                raise ValueError(f"unsupported Pilote Pro mode: {value!r}")
            encoded = _MODE_VALUES[value]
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
        raise ValueError("a decoded Pilote Pro state is required")
    encode_control(update)
    return all(state.get(field) == (int(value) if isinstance(value, bool) else value)
               for field, value in update.items())
