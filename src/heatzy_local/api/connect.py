"""Establish and authenticate a Gizwits LAN session."""

from collections.abc import Mapping
import math

from ..transport import GizwitsSession


async def connect(ip: str | Mapping, options: Mapping | None = None) -> GizwitsSession:
    """Connect using ``connect(ip, options)`` or ``connect(options)``.

    Options use the JavaScript names; durations are in milliseconds. The caller
    must close the returned authenticated session with ``await device.close()``.
    A product key is retained for subsequent product-level operations.
    """
    if isinstance(ip, Mapping):
        if options is not None:
            raise TypeError("options must not be supplied twice")
        settings = dict(ip)
        address = settings.get("ip")
    else:
        if options is not None and not isinstance(options, Mapping):
            raise TypeError("options must be a mapping")
        settings = dict(options or {})
        address = ip or settings.get("ip")
    if not isinstance(address, str) or not address:
        raise ValueError("an IP address is required")
    settings["ip"] = address

    def seconds(name, default, *, allow_zero=False):
        value = settings.get(name, default)
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero)):
            raise ValueError(f"{name} must be a {'non-negative' if allow_zero else 'positive'} finite number in milliseconds")
        return value / 1000

    port = settings.get("port", 12416)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("port must be an integer between 1 and 65535")
    passcode = settings.get("devicePasscode")
    if passcode is not None and not isinstance(passcode, (str, bytes)):
        raise TypeError("devicePasscode must be a string or bytes")
    auto_reconnect = settings.get("autoReconnect", True)
    if not isinstance(auto_reconnect, bool):
        raise TypeError("autoReconnect must be a boolean")
    product_key = settings.get("productKey")
    if product_key is not None and not isinstance(product_key, str):
        raise TypeError("productKey must be a string")
    session = GizwitsSession(
        address, port=port, passcode=passcode, auto_reconnect=auto_reconnect,
        reconnect_delay=seconds("reconnectDelay", 10000, allow_zero=True),
        response_timeout=seconds("responseTimeout", 5000),
        ping_interval=seconds("pingInterval", 4000),
    )
    session.options = settings
    await session.connect()
    return session
