import asyncio
import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bluetooth_test


class BluetoothTestTests(unittest.TestCase):
    def run_test(self, address, devices, connected=True):
        scanner = SimpleNamespace(discovered_devices_and_advertisement_data=devices)
        client = SimpleNamespace(is_connected=connected)

        class FakeScanner:
            async def __aenter__(self):
                return scanner

            async def __aexit__(self, *args):
                pass

        class FakeClient:
            def __init__(self, device, timeout):
                self.device = device
                self.timeout = timeout
                connections.append(device.address)

            async def __aenter__(self):
                return client

            async def __aexit__(self, *args):
                pass

        connections = []
        output = io.StringIO()
        errors = io.StringIO()
        with (
            patch.object(bluetooth_test, "BleakScanner", FakeScanner),
            patch.object(bluetooth_test, "BleakClient", FakeClient),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            result = asyncio.run(bluetooth_test.test_bluetooth(address, 0))
        return result, connections, output.getvalue(), errors.getvalue()

    def test_scan_only_and_connect_to_selected_address(self):
        device = SimpleNamespace(address="AA:BB:CC:DD:EE:FF", name="OMRON")
        advertisement = SimpleNamespace(local_name=None, rssi=-50)
        devices = {device.address: (device, advertisement)}

        result, connections, output, _ = self.run_test(None, devices)
        self.assertEqual(result, 0)
        self.assertEqual(connections, [])
        self.assertIn("OMRON", output)

        result, connections, output, _ = self.run_test("aa:bb:cc:dd:ee:ff", devices)
        self.assertEqual(result, 0)
        self.assertEqual(connections, [device.address])
        self.assertIn("Connected successfully.", output)
        self.assertIn("Disconnected.", output)

    def test_missing_devices_or_address_fail_without_connecting(self):
        result, connections, _, errors = self.run_test(None, {})
        self.assertEqual(result, 1)
        self.assertEqual(connections, [])
        self.assertIn("No Bluetooth LE devices found", errors)

        device = SimpleNamespace(address="AA:BB", name=None)
        advertisement = SimpleNamespace(local_name="Monitor", rssi=-70)
        result, connections, _, errors = self.run_test("CC:DD", {"AA:BB": (device, advertisement)})
        self.assertEqual(result, 1)
        self.assertEqual(connections, [])
        self.assertIn("was not found", errors)

    def test_unsuccessful_connection_is_reported(self):
        device = SimpleNamespace(address="AA:BB", name="OMRON")
        advertisement = SimpleNamespace(local_name=None, rssi=-50)
        result, connections, output, errors = self.run_test(
            "AA:BB", {"AA:BB": (device, advertisement)}, connected=False
        )
        self.assertEqual(result, 1)
        self.assertEqual(connections, ["AA:BB"])
        self.assertNotIn("Connected successfully.", output)
        self.assertIn("Connection failed.", errors)

    def test_timeout_must_be_positive_and_finite(self):
        for value in ("0", "-1", "nan", "inf", "invalid"):
            with self.subTest(value=value), self.assertRaises(
                bluetooth_test.argparse.ArgumentTypeError
            ):
                bluetooth_test.positive_seconds(value)


if __name__ == "__main__":
    unittest.main()
