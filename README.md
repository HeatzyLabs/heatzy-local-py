# heatzy-local

![Status: alpha](https://img.shields.io/badge/status-alpha-orange)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A Python library for controlling Heatzy devices and reading their status over
the local Wi-Fi network, without relying on the cloud.

`heatzy-local` is a port of [heatzy-local-js](https://github.com/heatzy-labs/heatzy-local-js).
See its [wiki](https://github.com/heatzy-labs/heatzy-local-js/wiki) for more
background. Its Gizwits transport is based on
[Apollon77/node-ph803w](https://github.com/Apollon77/node-ph803w).

The library implements the Gizwits/GAgent LAN transport (discovery, local TCP session,
authentication, heartbeat and reconnection) and exposes a small product-level API: discover a device, connect to it, read its decoded state and send a command.

The device must already have been provisioned on Wi-Fi. The library does not
configure Wi-Fi and does not provide remote access outside the local network.

> This project is still in alpha release

## Compatibility

Products marked **Compatible** have a supported codec. Real-device validation
is indicated separately; Elec'Pro shares the Pilote C3 codec and has not yet
been validated on a real device with this Python port.

| Device                                    | Product key                        | Status                  |
| ----------------------------------------- | ---------------------------------- | ----------------------- |
| Pilote (4th generation / `Pilote_Soc_C3`) | `46409c7f29d4411c85a3a46e5ee3703e` | **Compatible** _tested_ |
| Elec'Pro (BLE)                            | `9dacde7ef459421eaf8dc4bea9385634` | **Compatible**          |
| Pilote Pro                                | `a77a929fcf0d4631bc4f669080376891` | **To be added**         |
| Glow (BLE)                                | `cffa0df68a52449085c5d1e72c2f6bb0` | **To be added**         |
| Shine                                     | `2884feb88e0b4f30b75ea5572276a102` | **To be added**         |

## Install

The [PyPI package](https://pypi.org/project/heatzy-local/) requires Python 3.10
or newer. Install the latest pre-release with:

```bash
python -m pip install --pre heatzy-local
```

## API

The commands below use the example scripts from a local checkout of the
repository. Replace the example IP address with your device's IP address.

### Discover devices

```bash
python examples/discover.py
```

Lists devices discovered on the local network, with their product and IP address.

### Open a connection

```bash
python examples/connect.py 192.168.1.42
```

Connects and authenticates with the device, then closes the connection.

### Read the device state

```bash
python examples/getState.py 192.168.1.42 --aliases
```

Reads the current state using common aliases. Omit `--aliases` to see datapoints.

### Subscribe to state updates

```bash
python examples/subscribe.py 192.168.1.42
```

Displays spontaneous state reports until Ctrl+C. Subscriptions remain active
across reconnections; use `getState()` separately for the initial state.

### Send a command

```bash
python examples/sendCommand.py 192.168.1.42 eco
```

Changes the device mode to `eco` and reports whether the command was acknowledged
or confirmed by a state read.

## Commands

### Using data points

Commands use the same data point model as HTTP API.

Examples :

```js
{
  mode: "cft";
} // also: eco, fro, stop, cft1, cft2
{
  lock_switch: true;
}
{
  timer_switch: true;
}
{
  derog_mode: 0;
}
{
  derog_time: 30;
}
{
  p1_data1: 170;
}
```

> Some data points are ignored by the API, obsolete or unused data points are thus not supported.

## Local-network requirements and troubleshooting

- The device must already be connected to Wi-Fi and reachable on the local network.
- Discovery uses UDP broadcast to port `12414`; the local session uses TCP
  port `12416`. A firewall, guest Wi-Fi isolation, VLANs or container networking
  can block traffic.
- If discovery misses a device, retry or connect using its known IP. A longer
  discovery timeout or an explicit `broadcastAddresses` list may also help.
- If a command cannot be confirmed, read the state before retrying: the device
  may have applied the command even if the response was missed.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

## License and provenance

This project is a Python port of
[heatzy-local-js](https://github.com/heatzy-labs/heatzy-local-js), whose
transport is derived from [Apollon77/node-ph803w](https://github.com/Apollon77/node-ph803w).
It retains the MIT licence and copyright notice in [LICENSE](LICENSE).
