import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from heatzy_local import connect
from heatzy_local.transport import AuthenticationError
from test_transport import FakeWriter

class ConnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_connect_with_ip_and_options(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader)
        options = {"ip": "ignored", "productKey": "46409c7f29d4411c85a3a46e5ee3703e",
                   "reconnectDelay": 2500, "responseTimeout": 2000,
                   "pingInterval": 3000, "autoReconnect": False, "port": 12416}
        with patch("asyncio.open_connection", new_callable=AsyncMock, return_value=(reader, writer)) as opener:
            device = await connect("127.0.0.1", options)
            try:
                self.assertTrue(device.connected)
                self.assertEqual(device.options["ip"], "127.0.0.1")
                self.assertEqual(device.options["productKey"], options["productKey"])
                self.assertEqual((device.reconnect_delay, device.response_timeout, device.ping_interval), (2.5, 2, 3))
                self.assertFalse(device.auto_reconnect)
                opener.assert_awaited_once_with("127.0.0.1", 12416)
            finally:
                await device.close()
        self.assertTrue(writer.closed)

    async def test_options_only_and_provided_passcode(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader)
        with patch("asyncio.open_connection", new_callable=AsyncMock, return_value=(reader, writer)):
            device = await connect({"ip": "127.0.0.1", "devicePasscode": "abc"})
            self.assertEqual(writer.commands, [8])
            await device.close()

    async def test_authentication_error_closes_connection(self):
        reader = asyncio.StreamReader()
        writer = FakeWriter(reader, reject=True)
        with patch("asyncio.open_connection", new_callable=AsyncMock, return_value=(reader, writer)):
            with self.assertRaises(AuthenticationError):
                await connect("127.0.0.1")
        self.assertTrue(writer.closed)

    async def test_invalid_arguments(self):
        for address, options in (("", None), ("host", {"responseTimeout": -1}),
                                 ("host", {"pingInterval": float("nan")}),
                                 ("host", {"port": True}), ("host", {"autoReconnect": 1}),
                                 ("host", {"devicePasscode": 42}), ({"ip": "host"}, {})):
            with self.subTest(address=address, options=options), self.assertRaises((ValueError, TypeError)):
                await connect(address, options)
