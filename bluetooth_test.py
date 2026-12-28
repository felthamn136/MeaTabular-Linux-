import argparse
import asyncio
import math
import sys

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError


def positive_seconds(value):
    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive number") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return seconds


async def test_bluetooth(address, timeout):
    print(f"Scanning for {timeout:g} seconds. Make sure the monitor is advertising.", flush=True)
    async with BleakScanner() as scanner:
        await asyncio.sleep(timeout)
        discovered = scanner.discovered_devices_and_advertisement_data
        devices = sorted(discovered.values(), key=lambda item: item[0].address)

        if not devices:
            print("No Bluetooth LE devices found.", file=sys.stderr)
            return 1

        print("Nearby Bluetooth LE devices:")
        for device, advertisement in devices:
            name = device.name or advertisement.local_name or "(unknown)"
            print(f"  {device.address}  {name}  RSSI: {advertisement.rssi} dBm")

        if address is None:
            print("To test a connection, rerun with --address and the device address.")
            return 0

        device = next(
            (device for device, _ in devices if device.address.lower() == address.lower()),
            None,
        )
        if device is None:
            print(f"Device {address} was not found during the scan.", file=sys.stderr)
            return 1

        print(f"Connecting to {device.address}...")
        async with BleakClient(device, timeout=timeout) as client:
            if not client.is_connected:
                print("Connection failed.", file=sys.stderr)
                return 1
            print("Connected successfully.")
        print("Disconnected.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Scan for BLE devices and test a connection.")
    parser.add_argument("--address", help="Address of the device to connect to after scanning")
    parser.add_argument(
        "--timeout", type=positive_seconds, default=10,
        help="Scan duration and connection timeout in seconds (default: 10)",
    )
    args = parser.parse_args()
    try:
        return asyncio.run(test_bluetooth(args.address, args.timeout))
    except (BleakError, OSError, TimeoutError) as exc:
        print(f"Bluetooth test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
