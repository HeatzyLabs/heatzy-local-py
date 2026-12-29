"""Read the state: PYTHONPATH=src python3 examples/getState.py DEVICE_IP."""

import argparse
import asyncio

from heatzy_local import connect, getState


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip")
    parser.add_argument("--aliases", action="store_true")
    args = parser.parse_args()
    device = await connect(args.ip)
    try:
        print(await getState(device, {"useAliases": args.aliases}))
    finally:
        await device.close()


if __name__ == "__main__":
    asyncio.run(main())
