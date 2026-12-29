"""Send a partial Pilote C3 update and wait for acknowledgement or state."""

import asyncio
from collections.abc import Mapping
import logging
import math

from ..products import pilote_soc_c3, pilote_soc_c3_aliases
from ._state import validate_state_options
from .getState import getState

_LOGGER = logging.getLogger(__name__)


async def sendCommand(device, command: Mapping, options: Mapping | None = None) -> bool:
    """Send a command; ``responseTimeout`` is in milliseconds (default 1000).

    ``useAliases`` accepts the JavaScript alias names. Returns True on a matching
    control acknowledgement or when observed state matches the requested values.
    Without a response, reads the state as a fallback. Send errors propagate; a
    failed follow-up read returns False. Commands on one device are serialized.
    """
    if not all(callable(getattr(device, name, None)) for name in ("send_frame", "subscribe", "read_state")):
        raise TypeError("sendCommand requires a connected device")
    if options is None:
        options = {}
    if not isinstance(options, Mapping):
        raise TypeError("options must be a mapping")
    use_aliases = validate_state_options(device, options)
    timeout = options.get("responseTimeout", 1000)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0:
        raise ValueError("responseTimeout must be a non-negative finite number in milliseconds")
    update = pilote_soc_c3_aliases.expand_aliases(command) if use_aliases else command
    payload = pilote_soc_c3.encode_control(update)
    update = dict(update)

    async with device._command_lock:
        device._command_sequence = (device._command_sequence + 1) & 0xFFFFFFFF
        sequence = device._command_sequence.to_bytes(4, "big")
        confirmed = asyncio.get_running_loop().create_future()

        def on_frame(frame):
            if confirmed.done():
                return
            if frame.command == 0x94 and len(frame.payload) >= 4:
                if frame.payload[:4] == sequence:
                    confirmed.set_result(True)
                return
            if frame.command != 0x91:
                return
            try:
                state = pilote_soc_c3.decode_state(frame.payload)
                if pilote_soc_c3.is_control_applied(state, update):
                    confirmed.set_result(True)
            except (TypeError, ValueError):
                pass

        unsubscribe = device.subscribe(on_frame)
        try:
            await device.send_frame(0x93, sequence + payload)
            if confirmed.done():
                return True
            if timeout:
                try:
                    return await asyncio.wait_for(confirmed, timeout / 1000)
                except asyncio.TimeoutError:
                    pass
        finally:
            unsubscribe()
            if not confirmed.done():
                confirmed.cancel()

        try:
            return pilote_soc_c3.is_control_applied(await getState(device), update)
        except (OSError, asyncio.TimeoutError, ValueError) as error:
            _LOGGER.warning("Could not confirm Heatzy command: %s", error)
            return False
