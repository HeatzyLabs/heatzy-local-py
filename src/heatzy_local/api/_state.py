"""Shared product state decoding for the public API."""

from collections.abc import Mapping

from ..products import pilote_soc_c3, pilote_soc_c3_aliases


def validate_state_options(device, options):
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
    if product_key is not None and product_key not in pilote_soc_c3.SUPPORTED_PRODUCT_KEYS:
        raise ValueError(f"unsupported product key: {product_key!r}")
    return use_aliases


def decode_state(payload, use_aliases):
    state = pilote_soc_c3.decode_state(payload)
    return pilote_soc_c3_aliases.apply_aliases(state) if use_aliases else state
