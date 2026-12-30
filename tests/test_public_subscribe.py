import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

from heatzy_local import connect, getState, subscribe
from heatzy_local.transport import encode_frame
from test_transport import FakeWriter

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "pilote_soc_c3.json").read_text())
REPORT = bytes.fromhex(FIXTURE["frames"]["frostStateReport"])
READ = bytes.fromhex(FIXTURE["frames"]["localFrostStateReport"])


class SubscribeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.reader = asyncio.StreamReader()
        self.writer = FakeWriter(self.reader)
        self.opener = patch("asyncio.open_connection", new_callable=AsyncMock,
                            return_value=(self.reader, self.writer))
        self.opener.start()
        self.device = await connect("127.0.0.1", {"autoReconnect": False})

    async def asyncTearDown(self):
        await self.device.close()
        self.opener.stop()

    async def test_filters_reports_and_unsubscribes(self):
        states = []
        unsubscribe = subscribe(self.device, states.append)
        self.assertEqual(states, [])
        self.reader.feed_data(READ + encode_frame(0x94, b"\x00\x00\x00\x01") + REPORT)
        await asyncio.sleep(0.01)
        self.assertEqual(len(states), 1)
        self.assertEqual(states[0]["mode"], "fro")
        self.assertEqual(states[0]["time_hour"], 37)
        unsubscribe()
        unsubscribe()
        self.reader.feed_data(REPORT)
        await asyncio.sleep(0.01)
        self.assertEqual(len(states), 1)
        self.assertTrue(self.device.connected)

    async def test_aliases_and_multiple_subscribers(self):
        raw, aliased = [], []
        stop_raw = subscribe(self.device, raw.append)
        stop_alias = subscribe(self.device, aliased.append, {"useAliases": True})
        self.reader.feed_data(REPORT)
        await asyncio.sleep(0.01)
        self.assertEqual(raw[0]["time_hour"], 37)
        self.assertEqual(aliased[0]["localTime"], "18:30")
        self.assertEqual(len(aliased[0]["programs"]), 7)
        stop_raw()
        stop_alias()

    async def test_elec_pro_subscription(self):
        self.device.options["productKey"] = "9dacde7ef459421eaf8dc4bea9385634"
        states = []
        unsubscribe = subscribe(self.device, states.append, {"useAliases": True})
        self.reader.feed_data(REPORT)
        await asyncio.sleep(0.01)
        self.assertEqual(states[0]["localTime"], "18:30")
        unsubscribe()

    async def test_invalid_options_and_product(self):
        for options in ([], {"useAliases": 1}):
            with self.assertRaises(TypeError):
                subscribe(self.device, lambda _: None, options)
        with self.assertRaises(TypeError):
            subscribe(self.device, None)
        with self.assertRaises(TypeError):
            subscribe(None, lambda _: None)
        self.device.options["productKey"] = "other"
        with self.assertRaises(ValueError):
            subscribe(self.device, lambda _: None)
        self.assertEqual(len(self.device._listeners), 0)

    async def test_subscription_survives_reconnection(self):
        await self.device.close()
        readers = []
        async def open_connection(*args):
            reader = asyncio.StreamReader()
            readers.append(reader)
            return reader, FakeWriter(reader)
        self.opener.stop()
        self.opener = patch("asyncio.open_connection", side_effect=open_connection)
        self.opener.start()
        self.device = await connect("127.0.0.1", {"reconnectDelay": 10})
        reports = []
        unsubscribe = subscribe(self.device, reports.append)
        readers[0].feed_eof()
        for _ in range(100):
            await asyncio.sleep(0.005)
            if len(readers) > 1 and self.device.connected:
                break
        self.assertTrue(self.device.connected)
        readers[-1].feed_data(REPORT)
        await asyncio.sleep(0.01)
        self.assertEqual(reports[0]["mode"], "fro")
        unsubscribe()
