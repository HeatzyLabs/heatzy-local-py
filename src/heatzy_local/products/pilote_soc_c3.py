"""Pilote C3 datapoint encoding and decoding."""

import re
from collections.abc import Mapping

from heatzy_local.transport.framing import encode_frame

PRODUCT_KEY = "46409c7f29d4411c85a3a46e5ee3703e"
ELEC_PRO_PRODUCT_KEY = "9dacde7ef459421eaf8dc4bea9385634"
SUPPORTED_PRODUCT_KEYS = frozenset((PRODUCT_KEY, ELEC_PRO_PRODUCT_KEY))
MODES = ("cft", "eco", "fro", "stop", "cft1", "cft2")
_FIELDS = {
    "derog_mode": (85, 0, 2), "derog_time": (86, 0, 255),
    "lock_switch": (87, None, None), "time_week": (88, 1, 7),
    "time_hour": (89, 0, 47), "timer_switch": (91, None, None),
}
_PROGRAM = re.compile(r"p([0-9]+)_data([0-9]+)\Z")


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def decode_state(payload: bytes) -> dict:
    """Decode 96 state bytes, optionally preceded by a P0 action byte."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("state payload must be bytes")
    if len(payload) == 97:
        payload = payload[1:]
    if len(payload) != 96:
        raise ValueError("state payload must contain 96 state bytes")
    mode = payload[0] & 7
    state = {"mode": MODES[mode] if mode < len(MODES) else None}
    for day in range(1, 8):
        for block in range(1, 13):
            state[f"p{day}_data{block}"] = payload[1 + (day - 1) * 12 + block - 1]
    state.update({name: payload[info[0]] for name, info in _FIELDS.items()})
    return state


def encode_control(update: Mapping) -> bytes:
    """Encode a partial datapoint update as action, mask and 96 values."""
    if not isinstance(update, Mapping) or not update:
        raise ValueError("a non-empty control mapping is required")
    flags, values = bytearray(12), bytearray(96)
    for field, value in update.items():
        if field == "mode":
            if not isinstance(value, str) or value not in MODES:
                raise ValueError(f"unsupported mode: {value!r}")
            index, encoded = 0, MODES.index(value)
        elif isinstance(field, str) and (match := _PROGRAM.fullmatch(field)):
            day, block = map(int, match.groups())
            if not (1 <= day <= 7 and 1 <= block <= 12):
                raise ValueError(f"unsupported control field: {field}")
            index = 1 + (day - 1) * 12 + block - 1
            if not _integer(value) or not 0 <= value <= 255:
                raise ValueError(f"{field} must be an integer from 0 to 255")
            encoded = value
        elif field in _FIELDS:
            index, minimum, maximum = _FIELDS[field]
            if minimum is None:
                if not isinstance(value, bool):
                    raise ValueError(f"{field} must be a boolean")
                encoded = int(value)
            else:
                if not _integer(value) or not minimum <= value <= maximum:
                    raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
                encoded = value
        else:
            raise ValueError(f"unsupported control field: {field}")
        flags[11 - index // 8] |= 1 << (index % 8)
        values[index] = encoded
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


