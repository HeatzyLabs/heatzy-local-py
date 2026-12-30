import unittest
from unittest.mock import AsyncMock, patch

from heatzy_local import discover
from heatzy_local.transport.discovery import DiscoveredDevice


class DiscoverTests(unittest.IsolatedAsyncioTestCase):
    async def test_defaults_and_javascript_fields(self):
        device = DiscoveredDevice("192.0.2.1", "id", "abcd", "wifi",
                                  "46409c7f29d4411c85a3a46e5ee3703e", "server", "v1", b"\xff")
        with patch("heatzy_local.transport.discovery.discover", new_callable=AsyncMock, return_value=[device]) as transport:
            result = await discover()
        transport.assert_awaited_once_with(timeout=3, listen_address="0.0.0.0", broadcast_addresses=None)
        self.assertEqual(result, [{"ip": "192.0.2.1", "id": "id", "data1": "abcd", "data2": "wifi",
                                   "data3": device.product_key, "apiServer": "server", "version": "v1",
                                   "data4": "ÿ", "product": {"key": device.product_key,
                                   "name": "Pilote_Soc_C3", "status": "supported"}}])

    async def test_options_and_unrecognized_or_unsupported_products(self):
        devices = [DiscoveredDevice("192.0.2.1", "a", "", "", "unknown", "", "", b""),
                   DiscoveredDevice("192.0.2.2", "b", "", "", "a77a929fcf0d4631bc4f669080376891", "", "", b"")]
        with patch("heatzy_local.transport.discovery.discover", new_callable=AsyncMock, return_value=devices) as transport:
            result = await discover({"timeout": 250, "listenAddress": "127.0.0.1", "broadcastAddresses": ["127.0.0.1"]})
        transport.assert_awaited_once_with(timeout=0.25, listen_address="127.0.0.1", broadcast_addresses=["127.0.0.1"])
        self.assertIsNone(result[0]["product"])
        self.assertEqual(result[1]["product"]["status"], "known")

    async def test_invalid_options(self):
        for timeout in (-1, float("inf"), float("nan"), True, "3"):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                await discover({"timeout": timeout})
        with self.assertRaises(TypeError):
            await discover({"broadcastAddresses": "255.255.255.255"})
        with self.assertRaises(TypeError):
            await discover([])

    async def test_elec_pro_is_recognized_as_supported(self):
        key = "9dacde7ef459421eaf8dc4bea9385634"
        device = DiscoveredDevice("192.0.2.1", "id", "", "", key, "", "", b"")
        with patch("heatzy_local.transport.discovery.discover", new_callable=AsyncMock, return_value=[device]):
            result = await discover()
        self.assertEqual(result[0]["product"], {"key": key, "name": "Elec'Pro", "status": "supported"})
