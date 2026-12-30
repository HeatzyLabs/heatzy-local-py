"""Pilote Pro datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

PRODUCT_KEY = "a77a929fcf0d4631bc4f669080376891"
_MODES = {0: "cft", 2: "eco", 4: "fro", 6: "stop", 8: "cft1", 10: "cft2"}
_MODE_VALUES = {name: value for value, name in _MODES.items()}
_PROGRAM = re.compile(r"p([0-9]+)_data([0-9]+)\Z")

# mask byte, mask bit, value offset, minimum, maximum, width
# A None minimum identifies boolean fields. time_hour is read-only until its
# write encoding is established, as in the JavaScript codec.
_FIELDS = {
    "derog_mode": (2, 0x80, 85, 0, 3, 1),
    "derog_time": (1, 0x01, 86, 0, 255, 1),
    "lock_switch": (1, 0x02, 87, None, None, 1),
    "time_week": (1, 0x04, 88, 1, 7, 1),
    "timer_switch": (1, 0x20, 91, None, None, 1),
    "com_temp": (0, 0x04, 96, 0, 100, 1),
    "cft_temp": (0, 0x08, 97, 150, 300, 2),
    "eco_temp": (0, 0x10, 99, 100, 190, 2),
}


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def decode_state(payload: bytes) -> dict:
    """Decode 105 state bytes, optionally preceded by a P0 action byte."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("Pilote Pro state payload must be bytes")
    if len(payload) == 106:
        payload = payload[1:]
    if len(payload) != 105:
        raise ValueError("Pilote Pro state payload must contain 105 state bytes")
    state = {"mode": _MODES.get(payload[0]), "cur_mode": _MODES.get((payload[101] >> 4) * 2)}
    for day in range(1, 8):
        for block in range(1, 13):
            state[f"p{day}_data{block}"] = payload[1 + (day - 1) * 12 + block - 1]
    for field, index in (("derog_mode", 85), ("derog_time", 86), ("lock_switch", 87),
                         ("time_week", 88), ("time_hour", 89), ("time_min", 90),
                         ("timer_switch", 91), ("boost_switch", 92), ("boost_time", 93),
                         ("data1", 94), ("data2", 95), ("com_temp", 96),
                         ("cur_humi", 102), ("cur_temp", 104)):
        state[field] = payload[index]
    # The upstream window_switch location overlaps cft_temp and is unverified,
    # so it is not exposed until the layout is clarified.
    state["cft_temp"] = int.from_bytes(payload[97:99], "big")
    state["eco_temp"] = int.from_bytes(payload[99:101], "big")
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode an action byte, 13-byte write mask and 101 value bytes."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty Pilote Pro control mapping is required")
    flags, values = bytearray(13), bytearray(101)
    for field, value in update.items():
        if field == "mode":
            if not isinstance(value, str) or value not in _MODE_VALUES:
                raise ValueError(f"unsupported Pilote Pro mode: {value!r}")
            flag_byte, flag_mask, index, width, encoded = 12, 0x02, 0, 1, _MODE_VALUES[value]
        else:
            attribute = _FIELDS.get(field)
            match = _PROGRAM.fullmatch(field) if isinstance(field, str) else None
            if attribute is None and match:
                day, block = map(int, match.groups())
                if 1 <= day <= 7 and 1 <= block <= 12:
                    index = 1 + (day - 1) * 12 + block - 1
                    bit = index + 2
                    attribute = (12 - bit // 8, 1 << (bit % 8), index, 0, 255, 1)
            if attribute is None:
                raise ValueError(f"unsupported Pilote Pro control field: {field}")
            flag_byte, flag_mask, index, minimum, maximum, width = attribute
            if minimum is None:
                if not isinstance(value, bool):
                    raise ValueError(f"{field} must be a boolean")
                encoded = int(value)
            else:
                if not _integer(value) or not minimum <= value <= maximum:
                    raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
                encoded = value
        flags[flag_byte] |= flag_mask
        values[index:index + width] = encoded.to_bytes(width, "big")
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
