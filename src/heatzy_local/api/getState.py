"""Read the decoded state of a connected Heatzy device."""

from collections.abc import Mapping

from ._state import decode_state, validate_state_options


async def getState(device, options: Mapping | None = None) -> dict:
    """Read state, optionally replacing datapoints with ``useAliases``.

    As in the JavaScript API, a connection without a product key defaults to
    the Pilote C3 codec, also used for Elec'Pro. Explicitly unsupported keys
    cannot be decoded by this Python port.
    """
    if not callable(getattr(device, "read_state", None)):
        raise TypeError("getState requires a connected device")
    use_aliases = validate_state_options(device, options)
    return decode_state(await device.read_state(), use_aliases)
