"""Discover Gizwits LAN devices.

From the project root: PYTHONPATH=src python3 examples/discover.py
"""

import asyncio
import sys

from heatzy_local import discover


async def main():
    print("Discovering Gizwits LAN devices...")
    devices = await discover()
    if not devices:
        print("No devices found.")
        return
    for device in devices:
        product = device["product"]
        label = f"{product['name']} ({product['status']})" if product else "unknown product"
        print(f"{label}: {device['id']} discovered on {device['ip']}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except OSError as error:
        print(f"Discovery failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
