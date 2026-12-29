"""UDP discovery of Gizwits LAN devices."""

import asyncio
from dataclasses import dataclass
import ipaddress
import socket
import struct

try:
    import fcntl
except ImportError:  # Windows: callers can provide directed broadcast addresses.
    fcntl = None

from .framing import FrameParser, ProtocolError, encode_frame


def get_broadcast_addresses() -> tuple[str, ...]:
    """Return the global broadcast and, on Linux, interface broadcasts."""
    addresses = {"255.255.255.255"}
    if fcntl is None or not hasattr(socket, "if_nameindex"):
        return tuple(sorted(addresses))
    # SIOCGIFADDR and SIOCGIFNETMASK have Linux-specific request numbers.
    import sys
    if not sys.platform.startswith("linux"):
        return tuple(sorted(addresses))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            try:
                interface = struct.pack("256s", name.encode()[:15])
                ip = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), 0x8915, interface)[20:24])
                mask = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), 0x891b, interface)[20:24])
                address = ipaddress.IPv4Address(ip)
                if not address.is_loopback:
                    addresses.add(str(ipaddress.IPv4Network(f"{ip}/{mask}", strict=False).broadcast_address))
            except (OSError, ValueError):
                continue
    return tuple(sorted(addresses))


@dataclass(frozen=True)
class DiscoveredDevice:
    ip: str
    id: str
    mac: str
    wifi_firmware: str
    product_key: str
    api_server: str
    firmware: str
    extra: bytes


def parse_discovery(data: bytes, ip: str) -> DiscoveredDevice | None:
    parser = FrameParser()
    frames = parser.feed(data)
    if parser.has_pending or len(frames) != 1:
        raise ProtocolError("incomplete or multiple discovery frames")
    frame = frames[0]
    if frame.command != 4:
        return None
    payload = frame.payload
    pos = 0

    def take(count):
        nonlocal pos
        if pos + count > len(payload):
            raise ProtocolError("truncated discovery reply")
        result = payload[pos:pos + count]
        pos += count
        return result

    def sized():
        return take(int.from_bytes(take(2), "big"))

    def terminated():
        nonlocal pos
        end = payload.find(b"\0", pos)
        if end < 0:
            raise ProtocolError("unterminated discovery field")
        value = payload[pos:end]
        pos = end + 1
        return value

    try:
        device_id = sized().decode("ascii")
        mac = sized().hex()
        wifi_firmware = sized().decode("ascii")
        product_key = sized().decode("ascii")
        take(8)
        api_server = terminated().decode("ascii")
        firmware = terminated().decode("ascii")
    except UnicodeDecodeError as exc:
        raise ProtocolError("invalid discovery text") from exc
    return DiscoveredDevice(ip, device_id, mac, wifi_firmware, product_key,
                            api_server, firmware, payload[pos:])


class _DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self):
        self.devices = {}
        self.error = None

    def datagram_received(self, data, addr):
        try:
            device = parse_discovery(data, addr[0])
            if device:
                self.devices[device.id or device.ip] = device
        except ProtocolError:
            pass

    def error_received(self, exc):
        self.error = exc


async def discover(*, timeout: float = 3, listen_address: str = "0.0.0.0",
                   broadcast_addresses: tuple[str, ...] | None = None,
                   port: int = 12414) -> list[DiscoveredDevice]:
    if timeout < 0:
        raise ValueError("timeout must be non-negative")
    loop = asyncio.get_running_loop()
    transport, protocol = await loop.create_datagram_endpoint(
        _DiscoveryProtocol, local_addr=(listen_address, 0), family=socket.AF_INET,
        allow_broadcast=True)
    try:
        addresses = broadcast_addresses if broadcast_addresses is not None else get_broadcast_addresses()
        for address in addresses:
            transport.sendto(encode_frame(3), (address, port))
        await asyncio.sleep(timeout)
        if protocol.error:
            raise protocol.error
        return list(protocol.devices.values())
    finally:
        transport.close()
