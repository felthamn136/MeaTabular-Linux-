"""Optional, temporary BlueZ pairing confirmation for the selected monitor."""

import asyncio
import re
from concurrent.futures import Future, InvalidStateError
from dataclasses import dataclass, field


@dataclass
class PairingAuthorization:
    message: str
    result: Future = field(default_factory=Future)

    def answer(self, approved):
        try:
            self.result.set_result(approved)
        except InvalidStateError:
            # The request may have expired while its dialog was open.
            pass


def pair_with_confirmation(folder, address, model, notify):
    """Run pairing with a temporary default agent, reporting requests to the UI."""
    from .omblepy_adapter import pair_device

    try:
        from dbus_fast.errors import AuthError, DBusError, InterfaceNotFoundError
    except ImportError as exc:
        raise RuntimeError("In-app Linux confirmation requires dbus-fast.") from exc
    try:
        asyncio.run(_pair_with_confirmation(folder, address, model, notify, pair_device))
    except (AuthError, DBusError, InterfaceNotFoundError) as exc:
        raise RuntimeError(f"Linux Bluetooth confirmation failed: {exc}") from exc


async def _pair_with_confirmation(folder, address, model, notify, pair):
    from dbus_fast import BusType, DBusError
    from dbus_fast.aio import MessageBus
    from dbus_fast.service import ServiceInterface, method

    if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", address):
        raise ValueError("In-app Linux confirmation requires a Bluetooth MAC address.")
    device_pattern = r"/org/bluez/hci[0-9]+/dev_" + address.replace(":", "_")
    pending = set()

    class Agent(ServiceInterface):
        def __init__(self):
            super().__init__("org.bluez.Agent1")

        async def confirm(self, device, message):
            if not re.fullmatch(device_pattern, device, re.IGNORECASE):
                raise DBusError("org.bluez.Error.Rejected", "Not the selected monitor")
            request = PairingAuthorization(message)
            pending.add(request.result)
            notify("request", request)
            try:
                approved = await asyncio.wait_for(asyncio.wrap_future(request.result), timeout=60)
                if not approved:
                    raise DBusError("org.bluez.Error.Rejected", "Pairing was not approved")
            except asyncio.TimeoutError as exc:
                raise DBusError("org.bluez.Error.Canceled", "Pairing confirmation timed out") from exc
            except asyncio.CancelledError as exc:
                raise DBusError("org.bluez.Error.Canceled", "Pairing confirmation was canceled") from exc
            finally:
                pending.discard(request.result)
                notify("dismiss", request)

        @method()
        async def RequestAuthorization(self, device: "o"):
            await self.confirm(device, "Allow Bluetooth pairing with the selected monitor?")

        @method()
        async def RequestConfirmation(self, device: "o", passkey: "u"):
            await self.confirm(device, f"Does the monitor show the code {passkey:06d}?")

        @method()
        async def AuthorizeService(self, device: "o", uuid: "s"):
            await self.confirm(device, f"Allow the selected monitor to use Bluetooth service {uuid}?")

        @method()
        def Cancel(self):
            for result in tuple(pending):
                result.cancel()

        @method()
        def Release(self):
            for result in tuple(pending):
                result.cancel()

    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    path = "/org/meatabular/PairingAgent"
    registered = False
    manager = None
    try:
        agent = Agent()
        bus.export(path, agent)
        introspection = await bus.introspect("org.bluez", "/org/bluez")
        proxy = bus.get_proxy_object("org.bluez", "/org/bluez", introspection)
        manager = proxy.get_interface("org.bluez.AgentManager1")
        await manager.call_register_agent(path, "DisplayYesNo")
        registered = True
        await manager.call_request_default_agent(path)
        await asyncio.to_thread(pair, folder, address, model)
    finally:
        try:
            if registered:
                await manager.call_unregister_agent(path)
        finally:
            bus.disconnect()
