# heatzy-local

![Status: alpha](https://img.shields.io/badge/status-alpha-orange)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A Python library for controlling Heatzy devices and read their status, via the local WiFi network, without reporting to the cloud.

`heatzy/local` is a port of [heatzy-local-js](https://github.com/heatzy-labs/heatzy-local-js).
The original project is taken from [Apollon77/node-ph803w](https://github.com/Apollon77/node-ph803w).

The library implements the Gizwits/GAgent LAN transport (discovery, local TCP session,
authentication, heartbeat and reconnection) and exposes a small product-level API: discover a device, connect to it, read its decoded state and send a command.

The device must already have been provisioned on Wi-Fi. The library does not
configure Wi-Fi and does not provide remote access outside the local network.

> This project is still in alpha release

## Compatibility

Only a product marked **Compatible** below has a dedicated codec and commands
validated on a real device.

| Device                                    | Product key                        | Status          |
| ----------------------------------------- | ---------------------------------- | --------------- |
| Pilote (4th generation / `Pilote_Soc_C3`) | `46409c7f29d4411c85a3a46e5ee3703e` | **To be added** |
| Elec'Pro (BLE)                            | `9dacde7ef459421eaf8dc4bea9385634` | **To be added** |
| Pilote Pro                                | `a77a929fcf0d4631bc4f669080376891` | **To be added** |
| Glow (BLE)                                | `cffa0df68a52449085c5d1e72c2f6bb0` | **To be added** |
| Shine                                     | `2884feb88e0b4f30b75ea5572276a102` | **To be added** |
