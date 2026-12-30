import asyncio
import json
from pathlib import Path
import unittest

from heatzy_local import sendCommand
from heatzy_local.transport import Frame, FrameParser, encode_frame

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "pilote_soc_c3.json").read_text())
FROST = bytes.fromhex(FIXTURE["frames"]["frostStateReport"])[8:]
COMFORT = bytes.fromhex(FIXTURE["frames"]["stateReport"])[8:]


class FakeDevice:
    def __init__(self):
        self.options = {}
        self._command_lock = asyncio.Lock()
        self._command_sequence = 0
        self.listeners = set()
        self.sent = []
        self.frames_on_send = []
        self.read_result = FROST
        self.read_count = 0
        self.send_error = None

    def subscribe(self, callback):
        self.listeners.add(callback)
        return lambda: self.listeners.discard(callback)

    async def send_frame(self, command, payload):
        if self.send_error:
            raise self.send_error
        self.sent.append(encode_frame(command, payload))
        for frame in self.frames_on_send:
            for listener in tuple(self.listeners):
                listener(frame)

    async def read_state(self):
        self.read_count += 1
        if isinstance(self.read_result, Exception):
            raise self.read_result
        return self.read_result


class SendCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.device = FakeDevice()

    async def test_matching_spontaneous_report_confirms_exact_frame(self):
        self.device.frames_on_send = [Frame(0x91, FROST)]
        self.assertTrue(await sendCommand(self.device, {"mode": "fro"}))
        self.assertEqual(self.device.sent[0].hex(), FIXTURE["frames"]["frostControlRequest"])
        self.assertEqual(self.device.read_count, 0)
        self.assertFalse(self.device.listeners)

    async def test_ack_for_command_confirms_without_a_state_read(self):
        self.device.frames_on_send = [Frame(0x94, b"\x00\x00\x00\x01\x00\x03abc", 1)]
        self.assertTrue(await sendCommand(self.device, {"mode": "fro"}))
        self.assertEqual(self.device.read_count, 0)
        self.assertFalse(self.device.listeners)

    async def test_unrelated_ack_or_mismatched_report_do_not_confirm(self):
        self.device.frames_on_send = [Frame(0x94, b"\x00\x00\x00\x02"), Frame(0x91, COMFORT)]
        self.device.read_result = COMFORT
        self.assertFalse(await sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 0}))
        self.assertEqual(self.device.read_count, 1)
        self.assertFalse(self.device.listeners)

    async def test_fallback_state_and_aliases(self):
        self.assertTrue(await sendCommand(self.device, {"mode": "fro", "lock": False},
                                          {"useAliases": True, "responseTimeout": 0}))
        frame = FrameParser().feed(self.device.sent[0])[0]
        self.assertEqual(frame.command, 0x93)
        self.assertEqual(frame.payload[4 + 1:4 + 13].hex(), "008000000000000000000001")
        self.assertEqual(self.device.read_count, 1)

    async def test_elec_pro_command_uses_pilote_codec(self):
        self.device.options["productKey"] = "9dacde7ef459421eaf8dc4bea9385634"
        self.assertTrue(await sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 0}))
        self.assertEqual(self.device.sent[0].hex(), FIXTURE["frames"]["frostControlRequest"])

    async def test_read_or_send_failure_and_cleanup(self):
        self.device.read_result = ConnectionError("disconnected")
        with self.assertLogs("heatzy_local.api.sendCommand", level="WARNING"):
            self.assertFalse(await sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 0}))
        self.device.send_error = ConnectionError("disconnected")
        with self.assertRaises(ConnectionError):
            await sendCommand(self.device, {"mode": "fro"})
        self.assertFalse(self.device.listeners)

    async def test_validation_happens_before_send(self):
        for command, options in (({"mode": "wrong"}, {}), ({"lock": 1}, {"useAliases": True}),
                                 ({"mode": "eco"}, {"responseTimeout": -1}),
                                 ({"mode": "eco"}, {"useAliases": 1})):
            with self.subTest(command=command, options=options), self.assertRaises((ValueError, TypeError)):
                await sendCommand(self.device, command, options)
        self.device.options["productKey"] = "unsupported"
        with self.assertRaises(ValueError):
            await sendCommand(self.device, {"mode": "eco"})
        self.assertEqual(self.device.sent, [])

    async def test_concurrent_commands_are_serialized_and_sequenced(self):
        results = await asyncio.gather(
            sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 0}),
            sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 0}),
        )
        self.assertEqual(results, [True, True])
        self.assertEqual([int.from_bytes(FrameParser().feed(frame)[0].payload[:4], "big")
                          for frame in self.device.sent], [1, 2])

    async def test_cancel_wait_cleans_up(self):
        task = asyncio.create_task(sendCommand(self.device, {"mode": "fro"}, {"responseTimeout": 5000}))
        await asyncio.sleep(0)
        self.assertEqual(len(self.device.listeners), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(self.device.listeners)
