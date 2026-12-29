"""Pilote C3 alias conversions."""

import re
from collections.abc import Mapping

_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z")
_DEROGATION = ("none", "vacation", "boost")
_OTHER_ALIASES = {"comfortTemp", "ecoTemp", "currentTemp", "compensation"}


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)

def _programs_valid(value):
    return (isinstance(value, list) and len(value) == 7 and
            all(isinstance(day, list) and len(day) == 12 and all(_integer(v) for v in day)
                for day in value))


def apply_aliases(state: Mapping) -> dict:
    """Replace valid C3 datapoints with JavaScript-compatible alias names."""
    if not isinstance(state, Mapping):
        raise TypeError("state must be a mapping")
    result = dict(state)
    conversions = {
        "lock_switch": ("lock", lambda v: bool(v) if _integer(v) and v in (0, 1) else None),
        "timer_switch": ("programSwitch", lambda v: bool(v) if _integer(v) and v in (0, 1) else None),
        "derog_mode": ("derogation", lambda v: _DEROGATION[v] if _integer(v) and 0 <= v <= 2 else None),
        "derog_time": ("derogationTime", lambda v: v if _integer(v) else None),
        "time_week": ("dayOfWeek", lambda v: v if _integer(v) and 1 <= v <= 7 else None),
        "time_hour": ("localTime", lambda v: f"{v // 2:02d}:{(v % 2) * 30:02d}" if _integer(v) and 0 <= v <= 47 else None),
    }
    for field, (alias, convert) in conversions.items():
        if field in state and alias not in result:
            value = convert(state[field])
            if value is not None:
                result[alias] = value
                del result[field]
    fields = [[f"p{day}_data{block}" for block in range(1, 13)] for day in range(1, 8)]
    if "programs" not in result and all(field in state for day in fields for field in day):
        programs = [[state[field] for field in day] for day in fields]
        if _programs_valid(programs):
            result["programs"] = programs
            for day in fields:
                for field in day:
                    del result[field]
    return result


def expand_aliases(command: Mapping) -> dict:
    """Expand aliases to canonical datapoints, rejecting conflicting updates."""
    if not isinstance(command, Mapping):
        raise TypeError("command must be a mapping")
    result = dict(command)
    for alias, value in command.items():
        converted = None
        if alias in ("lock", "programSwitch"):
            if not isinstance(value, bool):
                raise ValueError(f"{alias} must be a boolean")
            converted = {"lock_switch" if alias == "lock" else "timer_switch": value}
        elif alias == "derogation":
            if not isinstance(value, str) or value not in _DEROGATION:
                raise ValueError("unsupported Pilote derogation")
            converted = {"derog_mode": _DEROGATION.index(value)}
        elif alias in ("derogationTime", "dayOfWeek"):
            if not _integer(value) or (alias == "dayOfWeek" and not 1 <= value <= 7):
                raise ValueError(f"invalid {alias}")
            converted = {"derog_time" if alias == "derogationTime" else "time_week": value}
        elif alias == "localTime":
            if not isinstance(value, str) or not _TIME.fullmatch(value):
                raise ValueError("localTime must be in HH:MM format")
            hour, minute = map(int, value.split(":"))
            converted = {"time_hour": hour * 2 + minute // 30}
        elif alias == "programs":
            if not _programs_valid(value):
                raise ValueError("programs must contain seven days of twelve integers")
            converted = {f"p{day}_data{block}": value[day - 1][block - 1]
                         for day in range(1, 8) for block in range(1, 13)}
        elif alias in _OTHER_ALIASES:
            raise ValueError(f"alias not supported for Pilote C3: {alias}")
        if converted is not None:
            for field, mapped in converted.items():
                if field in result and (type(result[field]) is not type(mapped) or result[field] != mapped):
                    raise ValueError(f"conflicting values for {alias} and {field}")
                result[field] = mapped
            del result[alias]
    return result
