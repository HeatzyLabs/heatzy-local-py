"""Subscribe to spontaneous decoded device state reports."""

from collections.abc import Mapping

from ._state import decode_state, validate_state_options


def subscribe(device, callback, options: Mapping | None = None):
    """Call ``callback(state)`` for spontaneous reports and return unsubscribe.

    No initial read is requested. ``useAliases`` selects the same state format
    as getState. The subscription remains active across reconnections; calling
    the returned function removes it without closing the connection.
    """
    if not callable(getattr(device, "subscribe", None)):
        raise TypeError("subscribe requires a connected device")
    if not callable(callback):
        raise TypeError("callback must be callable")
    use_aliases = validate_state_options(device, options)

    def on_frame(frame):
        if frame.command == 0x91 and frame.payload[:1] == b"\x04":
            callback(decode_state(frame.payload, use_aliases))

    return device.subscribe(on_frame)
