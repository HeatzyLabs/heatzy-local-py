"""Change mode: PYTHONPATH=src python3 examples/sendCommand.py DEVICE_IP eco."""

import argparse
import asyncio

from heatzy_local import connect, sendCommand


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip")
    parser.add_argument("mode", choices=("cft", "eco", "fro", "stop", "cft1", "cft2"))
    args = parser.parse_args()
    device = await connect(args.ip)
    try:
        confirmed = await sendCommand(device, {"mode": args.mode})
        print("Command confirmed." if confirmed else "Command could not be confirmed.")
    finally:
        await device.close()


if __name__ == "__main__":
    asyncio.run(main())
