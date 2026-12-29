"""Listen for spontaneous states: PYTHONPATH=src python3 examples/subscribe.py DEVICE_IP."""

import argparse
import asyncio
import json

from heatzy_local import connect, subscribe


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip")
    args = parser.parse_args()
    device = await connect(args.ip)
    unsubscribe = subscribe(device, lambda state: print(json.dumps(state, indent=2)),
                            {"useAliases": True})
    try:
        print("Listening for spontaneous states. Press Ctrl+C to stop.")
        await asyncio.Event().wait()
    finally:
        unsubscribe()
        await device.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
