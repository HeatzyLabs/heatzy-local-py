"""Discover devices: PYTHONPATH=src python3 examples/discover.py."""

import asyncio

from heatzy_local import discover


async def main():
    for device in await discover():
        print(device)


if __name__ == "__main__":
    asyncio.run(main())
