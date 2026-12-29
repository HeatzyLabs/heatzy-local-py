"""Read-only LAN discovery and raw state check for a Pilote C3.

Run from the project root with PYTHONPATH=src python examples/check_transport.py.
Use --ip to connect directly or --broadcast to add a directed broadcast address.
"""

import argparse
import asyncio

from heatzy_local.transport import GizwitsSession, discover
from heatzy_local.transport.discovery import get_broadcast_addresses

PILOTE_C3 = "46409c7f29d4411c85a3a46e5ee3703e"


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", help="Pilote C3 IP address (skip discovery)")
    parser.add_argument("--broadcast", action="append", default=[],
                        help="additional IPv4 broadcast address")
    args = parser.parse_args()
    ip = args.ip
    if not ip:
        addresses = tuple(dict.fromkeys((*get_broadcast_addresses(), *args.broadcast)))
        devices = await discover(broadcast_addresses=addresses)
        matches = [device for device in devices if device.product_key == PILOTE_C3]
        print(f"Discovered {len(devices)} Gizwits device(s), {len(matches)} Pilote C3.")
        if len(matches) != 1:
            print("Specify --ip when discovery finds none or more than one Pilote C3.")
            return
        ip = matches[0].ip
    print(f"Connecting to {ip}...")
    async with GizwitsSession(ip, auto_reconnect=False) as session:
        state = await session.read_state()
        print(f"Authenticated; received {len(state)} bytes of raw state: {state.hex()}")


if __name__ == "__main__":
    asyncio.run(main())
