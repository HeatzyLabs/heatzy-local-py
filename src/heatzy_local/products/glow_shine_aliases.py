"""Shared Glow and Shine alias conversions."""

from collections.abc import Mapping

_PROGRAM_DAYS = 7
_PROGRAM_BLOCKS_PER_DAY = 12
_DEROGATION_VALUES = {"none": 0, "vacation": 2}
_DEROGATION_MODES = {
    0: (False, "none"),
    1: (True, "none"),
    2: (False, "vacation"),
}
_UNSUPPORTED_ALIASES = frozenset((
    "localTime", "dayOfWeek", "comfortTemp", "ecoTemp", "currentTemp", "compensation",
))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _programs_valid(value):
    return (isinstance(value, list) and len(value) == _PROGRAM_DAYS
            and all(isinstance(day, list) and len(day) == _PROGRAM_BLOCKS_PER_DAY
                    and all(_integer(item) for item in day) for day in value))


def apply_aliases(state: Mapping) -> dict:
    """Replace recognized datapoints with common aliases without mutating state."""
    if not isinstance(state, Mapping):
        raise TypeError("state must be a mapping")
    result = dict(state)
    lock = state.get("LOCK_C")
    if _integer(lock) and lock in (0, 1) and "lock" not in result:
        result["lock"] = bool(lock)
        del result["LOCK_C"]
    duration = state.get("derog_time")
    if _integer(duration) and "derogationTime" not in result:
        result["derogationTime"] = duration
        del result["derog_time"]
    mode = state.get("derog_mode")
    if (_integer(mode) and mode in _DEROGATION_MODES
            and "programSwitch" not in result and "derogation" not in result):
        result["programSwitch"], result["derogation"] = _DEROGATION_MODES[mode]
        del result["derog_mode"]
    if "programs" not in result:
        fields = [[f"p{day}_data{block}" for block in range(1, _PROGRAM_BLOCKS_PER_DAY + 1)]
                  for day in range(1, _PROGRAM_DAYS + 1)]
        if all(field in state for day in fields for field in day):
            programs = [[state[field] for field in day] for day in fields]
            if _programs_valid(programs):
                result["programs"] = programs
                for day in fields:
                    for field in day:
                        del result[field]
    return result


def expand_aliases(command: Mapping) -> dict:
    """Expand command aliases, rejecting unsupported or conflicting values."""
    if not isinstance(command, Mapping):
        raise TypeError("command must be a mapping")
    result = dict(command)
    for alias, value in command.items():
        converted = None
        if alias in ("lock", "programSwitch"):
            if not isinstance(value, bool):
                raise ValueError(f"{alias} must be a boolean")
            converted = {"LOCK_C": value} if alias == "lock" else {"derog_mode": int(value)}
        elif alias == "derogation":
            if not isinstance(value, str) or value not in _DEROGATION_VALUES:
                raise ValueError(f"unsupported Glow and Shine derogation: {value!r}")
            converted = {"derog_mode": _DEROGATION_VALUES[value]}
        elif alias == "derogationTime":
            if not _integer(value):
                raise ValueError("derogationTime must be an integer")
            converted = {"derog_time": value}
        elif alias == "programs":
            if not _programs_valid(value):
                raise ValueError("programs must contain seven days of twelve integers")
            converted = {f"p{day}_data{block}": value[day - 1][block - 1]
                         for day in range(1, _PROGRAM_DAYS + 1)
                         for block in range(1, _PROGRAM_BLOCKS_PER_DAY + 1)}
        elif alias in _UNSUPPORTED_ALIASES:
            raise ValueError(f"alias not supported for Glow and Shine: {alias}")
        if converted is not None:
            for field, mapped in converted.items():
                if field in result and (type(result[field]) is not type(mapped) or result[field] != mapped):
                    raise ValueError(f"conflicting values for {alias} and {field}")
                result[field] = mapped
            del result[alias]
    return result
