import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

from heatzy_local import getState
from heatzy_local.products.pilote_soc_c3 import PRODUCT_KEY


class GetStateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" / "pilote_soc_c3.json").read_text())
        self.payload = bytes.fromhex(fixture["frames"]["localFrostStateReport"])[8:]
        self.device = type("Device", (), {})()
        self.device.options = {"productKey": PRODUCT_KEY}
        self.device.read_state = AsyncMock(return_value=self.payload)

    async def test_raw_state(self):
        state = await getState(self.device)
        self.assertEqual(state["mode"], "fro")
        self.assertEqual(state["time_hour"], 37)
        self.assertEqual(len([field for field in state if field.startswith("p")]), 84)
        self.device.read_state.assert_awaited_once_with()

    async def test_aliases(self):
        state = await getState(self.device, {"useAliases": True})
        self.assertEqual(state["mode"], "fro")
        self.assertEqual(state["localTime"], "18:30")
        self.assertEqual(len(state["programs"]), 7)
        self.assertNotIn("time_hour", state)

    async def test_default_codec_without_key(self):
        self.device.options = {}
        self.assertEqual((await getState(self.device))["mode"], "fro")

    async def test_elec_pro_uses_pilote_codec_and_aliases(self):
        self.device.options = {"productKey": "9dacde7ef459421eaf8dc4bea9385634"}
        state = await getState(self.device, {"useAliases": True})
        self.assertEqual((state["mode"], state["localTime"]), ("fro", "18:30"))

    async def test_invalid_options_and_unsupported_product_do_not_read(self):
        for options in ([], {"useAliases": 1}, {"useAliases": "true"}):
            with self.subTest(options=options), self.assertRaises(TypeError):
                await getState(self.device, options)
        self.device.options = {"productKey": "other"}
        with self.assertRaises(ValueError):
            await getState(self.device)
        self.device.read_state.assert_not_awaited()
        with self.assertRaises(TypeError):
            await getState(None)

    async def test_transport_and_decoder_errors_propagate(self):
        self.device.read_state.side_effect = ConnectionError("disconnected")
        with self.assertRaises(ConnectionError):
            await getState(self.device)
        self.device.read_state.side_effect = None
        self.device.read_state.return_value = b"short"
        with self.assertRaises(ValueError):
            await getState(self.device)
