"""Pilote Pro alias conversions."""

import math
from collections.abc import Mapping

from . import pilote_soc_c3_aliases as common

_TEMPERATURES = {
    "comfortTemp": ("cft_temp", 15, 30, 0),
    "ecoTemp": ("eco_temp", 10, 19, 0),
    "currentTemp": ("cur_temp", 0, 50, 0),
    "compensation": ("com_temp", -5, 5, 50),
}


def _valid_number(value, minimum, maximum):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and minimum <= value <= maximum
            and abs(value * 10 - round(value * 10)) < 1e-9)


def apply_aliases(state: Mapping) -> dict:
    """Replace valid Pilote Pro datapoints with their common aliases."""
    if not isinstance(state, Mapping):
        raise TypeError("state must be a mapping")
    result = common.apply_aliases(state)
    if result.get("derog_mode") == 3 and type(result["derog_mode"]) is int and "derogation" not in result:
        result["derogation"] = "presence"
        del result["derog_mode"]
    for alias, (field, minimum, maximum, offset) in _TEMPERATURES.items():
        if field not in state or alias in result:
            continue
        raw = state[field]
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            value = (raw - offset) / 10
            if _valid_number(value, minimum, maximum):
                result[alias] = value
                del result[field]
    return result


def expand_aliases(command: Mapping) -> dict:
    """Expand writable aliases to Pilote Pro datapoints."""
    if not isinstance(command, Mapping):
        raise TypeError("command must be a mapping")
    remaining = dict(command)
    converted = {}
    if "localTime" in remaining:
        raise ValueError("localTime is not writable for Pilote Pro")
    if "currentTemp" in remaining:
        raise ValueError("currentTemp is not writable")
    if remaining.get("derogation") == "presence":
        del remaining["derogation"]
        converted["derog_mode"] = 3
    for alias, (field, minimum, maximum, offset) in _TEMPERATURES.items():
        if alias not in remaining:
            continue
        value = remaining.pop(alias)
        if not _valid_number(value, minimum, maximum):
            raise ValueError(f"invalid value for {alias}")
        converted[field] = math.floor(value * 10 + 0.5) + offset
    for field, value in converted.items():
        if field in remaining and (type(remaining[field]) is not type(value) or remaining[field] != value):
            raise ValueError(f"conflicting values for alias and {field}")
        remaining[field] = value
    return common.expand_aliases(remaining)
