"""Read the decoded state of a connected Heatzy device."""

from collections.abc import Mapping

from ..products import pilote_soc_c3, pilote_soc_c3_aliases


async def getState(device, options: Mapping | None = None) -> dict:
    """Read state, optionally replacing datapoints with ``useAliases``.

    As in the JavaScript API, a connection without a product key defaults to
    the Pilote C3 codec. Explicitly unsupported keys cannot be decoded by this
    Python port.
    """
    if not callable(getattr(device, "read_state", None)):
        raise TypeError("getState requires a connected device")
    if options is None:
        options = {}
    if not isinstance(options, Mapping):
        raise TypeError("options must be a mapping")
    use_aliases = options.get("useAliases", False)
    if not isinstance(use_aliases, bool):
        raise TypeError("useAliases must be a boolean")
    device_options = getattr(device, "options", {})
    if not isinstance(device_options, Mapping):
        raise TypeError("device options must be a mapping")
    product_key = device_options.get("productKey")
    if product_key not in (None, pilote_soc_c3.PRODUCT_KEY):
        raise ValueError(f"unsupported product key: {product_key!r}")
    state = pilote_soc_c3.decode_state(await device.read_state())
    return pilote_soc_c3_aliases.apply_aliases(state) if use_aliases else state
