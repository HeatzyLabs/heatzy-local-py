"""Public asynchronous API for Heatzy local control."""

from collections.abc import Mapping
import math

from ..transport import discovery as _discovery

_PRODUCTS = {
    "46409c7f29d4411c85a3a46e5ee3703e": ("Pilote_Soc_C3", "supported"),
    "9dacde7ef459421eaf8dc4bea9385634": ("Elec'Pro", "supported"),
    "a77a929fcf0d4631bc4f669080376891": ("Pilote_Pro", "known"),
    "cffa0df68a52449085c5d1e72c2f6bb0": ("Glow", "known"),
    "2884feb88e0b4f30b75ea5572276a102": ("Shine", "known"),
}


async def discover(options: Mapping | None = None) -> list[dict]:
    """Discover devices; options and returned fields follow the JavaScript API.

    ``timeout`` is in milliseconds (default 3000). ``listenAddress`` and
    ``broadcastAddresses`` select the local interface and probe addresses.
    Devices are collected until timeout and deduplicated by ID, or IP if no ID.
    Pilote C3 and Elec'Pro are supported by the Python port; other known
    products are identified with status ``known``.
    """
    if options is None:
        options = {}
    if not isinstance(options, Mapping):
        raise TypeError("options must be a mapping")
    timeout = options.get("timeout", 3000)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0:
        raise ValueError("discovery timeout must be a non-negative finite number in milliseconds")
    listen_address = options.get("listenAddress") or "0.0.0.0"
    addresses = options.get("broadcastAddresses")
    if addresses is not None and (not isinstance(addresses, (list, tuple)) or
                                  any(not isinstance(address, str) for address in addresses)):
        raise TypeError("broadcastAddresses must be a list of addresses")
    devices = await _discovery.discover(timeout=timeout / 1000, listen_address=listen_address,
                                        broadcast_addresses=addresses)
    result = []
    for device in devices:
        metadata = _PRODUCTS.get(device.product_key)
        product = ({"key": device.product_key, "name": metadata[0], "status": metadata[1]}
                   if metadata else None)
        result.append({"ip": device.ip, "id": device.id, "data1": device.mac,
                       "data2": device.wifi_firmware, "data3": device.product_key,
                       "apiServer": device.api_server, "version": device.firmware,
                       "data4": device.extra.decode("latin-1"), "product": product})
    return result
