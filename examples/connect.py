"""Connect by IP: PYTHONPATH=src python3 examples/connect.py 192.0.2.1."""

import argparse
import asyncio

from heatzy_local import connect


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip")
    args = parser.parse_args()
    device = await connect(args.ip)
    try:
        print("Connected and authenticated:", device.connected)
    finally:
        await device.close()


if __name__ == "__main__":
    asyncio.run(main())
