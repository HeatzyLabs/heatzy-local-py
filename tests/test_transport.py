import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from heatzy_local.transport import (AuthenticationError, FrameParser, GizwitsSession,
                                    ProtocolError, discover, encode_frame)
from heatzy_local.transport.discovery import parse_discovery

FIXTURES = Path(__file__).parent / "fixtures"


class FramingTests(unittest.TestCase):
    def test_reference_requests_and_fragmented_frames(self):
        frames = json.loads((FIXTURES / "transport.json").read_text())["frames"]
        for name, command, payload in (("discovery", 3, b""), ("passcode", 6, b""),
                                       ("heartbeat", 0x15, b""), ("read_state", 0x90, b"\x02")):
            self.assertEqual(encode_frame(command, payload).hex(), frames[name])
        raw = encode_frame(0x91, bytes(range(140))) + encode_frame(0x16)
        parser = FrameParser()
        parsed = []
        for byte in raw:
            parsed.extend(parser.feed(bytes([byte])))
        self.assertEqual([(f.command, len(f.payload)) for f in parsed], [(0x91, 140), (0x16, 0)])
        self.assertFalse(parser.has_pending)

    def test_invalid_frames(self):
        for raw in (b"\x01", bytes.fromhex("00000003020000"),
                    bytes.fromhex("00000003808080"), bytes.fromhex("0000000303010003")):
            with self.subTest(raw=raw), self.assertRaises(ProtocolError):
                FrameParser().feed(raw)

    def test_control_ack_with_flag_one(self):
        raw = bytes.fromhex("000000031f010094000000010016") + b"abcdefghijklmnopqrstuv"
        frames = FrameParser().feed(raw)
        self.assertEqual(len(frames), 1)
        self.assertEqual((frames[0].flag, frames[0].command), (1, 0x94))
        self.assertEqual(frames[0].payload[:4], b"\x00\x00\x00\x01")

    def test_discovery_reply(self):
        data = bytes.fromhex("00000003680000040016434671704a5453796d434539504c6c703144706268590006483fda87dc4700000020326433643935346439626237343162346131396261313135333130343933326200000000000000026170692e67697a776974732e636f6d3a383000342e302e3800")
        device = parse_discovery(data, "127.0.0.1")
        self.assertEqual((device.id, device.mac, device.product_key, device.firmware),
                         ("CFqpJTSymCE9PLlp1DpbhY", "483fda87dc47", "2d3d954d9bb741b4a19ba1153104932b", "4.0.8"))
        with self.assertRaises(ProtocolError):
            parse_discovery(data[:-1], "127.0.0.1")


class FakeWriter:
    def __init__(self, reader, *, reject=False):
        self.reader, self.reject, self.closed = reader, reject, False
        self.commands = []

    def write(self, data):
        frame = FrameParser().feed(data)[0]
        self.commands.append(frame.command)
        if frame.command == 6:
            reply = encode_frame(7, b"\x00\x03abc")
        elif frame.command == 8:
            reply = encode_frame(9, bytes([int(self.reject)]))
        elif frame.command == 0x90:
            reply = encode_frame(0x91, b"\x04event") + encode_frame(0x91, b"\x03state")
        elif frame.command == 0x15:
            reply = encode_frame(0x16)
        else:
            return
        self.reader.feed_data(reply[:3])
        self.reader.feed_data(reply[3:])

    async def drain(self):
        pass

    def close(self):
        if not self.closed:
            self.closed = True
            self.reader.feed_eof()

    async def wait_closed(self):
        pass


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_collects_and_deduplicates(self):
        reply = bytes.fromhex("00000003680000040016434671704a5453796d434539504c6c703144706268590006483fda87dc4700000020326433643935346439626237343162346131396261313135333130343933326200000000000000026170692e67697a776974732e636f6d3a383000342e302e3800")
        class FakeTransport:
            closed = False
            def sendto(self, data, address):
                self.assert_request = data
                protocol.datagram_received(reply, ("127.0.0.1", 12414))
                protocol.datagram_received(reply, ("127.0.0.1", 12414))
                protocol.datagram_received(b"bad", ("127.0.0.1", 12414))
            def close(self):
                self.closed = True
        transport = FakeTransport()
        async def endpoint(factory, **kwargs):
            nonlocal protocol
            protocol = factory()
            return transport, protocol
        protocol = None
        with patch.object(asyncio.get_running_loop(), "create_datagram_endpoint", side_effect=endpoint):
            devices = await discover(timeout=0, broadcast_addresses=("127.0.0.1",))
        self.assertEqual(len(devices), 1)
        self.assertEqual(transport.assert_request, encode_frame(3))
        self.assertTrue(transport.closed)

    async def test_authenticate_read_heartbeat_and_close(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader)
        with patch("asyncio.open_connection", return_value=(reader, writer)):
            session = GizwitsSession("127.0.0.1", ping_interval=0.01)
            await session.connect()
            events = []
            unsubscribe = session.subscribe(events.append)
            self.assertEqual(await session.read_state(), b"\x03state")
            self.assertEqual([e.payload for e in events], [b"\x04event", b"\x03state"])
            unsubscribe()
            await asyncio.sleep(0.04)
            self.assertIn(0x15, writer.commands)
            await session.close()
            self.assertFalse(session.connected)
            self.assertTrue(writer.closed)

    async def test_authentication_failure_cleans_up(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader, reject=True)
        with patch("asyncio.open_connection", return_value=(reader, writer)):
            session = GizwitsSession("127.0.0.1")
            with self.assertRaises(AuthenticationError):
                await session.connect()
            self.assertTrue(writer.closed)
            self.assertFalse(session.connected)

    async def test_disconnect_reconnects_and_authenticates(self):
        writers = []
        async def open_connection(*args):
            reader = asyncio.StreamReader()
            writer = FakeWriter(reader)
            writers.append(writer)
            return reader, writer
        with patch("asyncio.open_connection", side_effect=open_connection):
            session = GizwitsSession("127.0.0.1", reconnect_delay=0.01)
            await session.connect()
            writers[0].reader.feed_eof()
            for _ in range(100):
                await asyncio.sleep(0.005)
                if len(writers) > 1 and session.connected:
                    break
            self.assertTrue(session.connected)
            self.assertEqual(writers[1].commands[:1], [8])
            self.assertEqual(await session.read_state(), b"\x03state")
            await session.close()

    async def test_request_timeout_and_close(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader)
        original_write = writer.write
        def drop_read(data):
            if FrameParser().feed(data)[0].command != 0x90:
                original_write(data)
        writer.write = drop_read
        with patch("asyncio.open_connection", return_value=(reader, writer)):
            session = GizwitsSession("127.0.0.1", response_timeout=0.02)
            await session.connect()
            with self.assertRaises(TimeoutError):
                await session.read_state()
            await session.close()
            self.assertTrue(writer.closed)
