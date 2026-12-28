import asyncio
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

if not sys.platform.startswith("linux"):
    raise unittest.SkipTest("The BlueZ pairing agent is Linux-only")

from dbus_fast import DBusError
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, method

from bp_app.linux_bluetooth_agent import PairingAuthorization, _pair_with_confirmation


class FakeManager:
    def __init__(self):
        self.calls = []

    async def call_register_agent(self, path, capability):
        self.calls.append(("register", path, capability))

    async def call_request_default_agent(self, path):
        self.calls.append(("default", path))

    async def call_unregister_agent(self, path):
        self.calls.append(("unregister", path))


class FakeBus:
    def __init__(self, **_kwargs):
        self.manager = FakeManager()
        self.agent = None
        self.disconnected = False

    async def connect(self):
        return self

    def export(self, _path, agent):
        self.agent = agent

    async def introspect(self, *_args):
        return None

    def get_proxy_object(self, *_args):
        return self

    def get_interface(self, _name):
        return self.manager

    def disconnect(self):
        self.disconnected = True


class LinuxBluetoothAgentTests(unittest.IsolatedAsyncioTestCase):
    async def run_pair(self, device, approved):
        loop = asyncio.get_running_loop()
        bus = FakeBus()
        notifications = []

        def notify(kind, request):
            notifications.append(kind)
            if kind == "request":
                request.answer(approved)

        def pair(_folder, _address, _model):
            method = next(
                item for item in ServiceInterface._get_methods(bus.agent)
                if item.name == "RequestAuthorization"
            )
            future = asyncio.run_coroutine_threadsafe(method.fn(bus.agent, device), loop)
            future.result(timeout=3)

        with patch("dbus_fast.aio.MessageBus", return_value=bus):
            try:
                await _pair_with_confirmation(None, "11:22:33:44:55:66", "HEM-7600T", notify, pair)
                error = None
            except DBusError as exc:
                error = exc
        self.assertEqual([call[0] for call in bus.manager.calls], ["register", "default", "unregister"])
        self.assertTrue(bus.disconnected)
        return error, notifications

    async def test_confirmation_requires_approval_for_selected_monitor(self):
        path = "/org/bluez/hci0/dev_11_22_33_44_55_66"
        error, notifications = await self.run_pair(path, True)
        self.assertIsNone(error)
        self.assertEqual(notifications, ["request", "dismiss"])
        error, notifications = await self.run_pair(path, False)
        self.assertIsInstance(error, DBusError)
        self.assertEqual(notifications, ["request", "dismiss"])

    async def test_other_devices_are_rejected_without_prompting(self):
        error, notifications = await self.run_pair("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", True)
        self.assertIsInstance(error, DBusError)
        self.assertEqual(notifications, [])

    async def test_agent_is_unregistered_when_pairing_fails(self):
        bus = FakeBus()

        def pair(*_args):
            raise RuntimeError("pairing failed")

        with patch("dbus_fast.aio.MessageBus", return_value=bus):
            with self.assertRaisesRegex(RuntimeError, "pairing failed"):
                await _pair_with_confirmation(None, "11:22:33:44:55:66", "HEM-7600T", lambda *_: None, pair)
        self.assertEqual(bus.manager.calls[-1][0], "unregister")
        self.assertTrue(bus.disconnected)

    async def test_agent_is_unregistered_when_default_registration_fails(self):
        bus = FakeBus()

        async def fail_default(_path):
            raise DBusError("org.bluez.Error.Rejected", "not permitted")

        bus.manager.call_request_default_agent = fail_default
        with patch("dbus_fast.aio.MessageBus", return_value=bus):
            with self.assertRaises(DBusError):
                await _pair_with_confirmation(None, "11:22:33:44:55:66", "HEM-7600T", lambda *_: None, None)
        self.assertEqual(bus.manager.calls[-1][0], "unregister")
        self.assertTrue(bus.disconnected)

    def test_expired_request_cannot_be_approved_later(self):
        request = PairingAuthorization("Approve?")
        request.result.cancel()
        request.answer(True)
        self.assertTrue(request.result.cancelled())

    @unittest.skipUnless(shutil.which("dbus-daemon"), "dbus-daemon is required")
    async def test_real_dbus_authorization_round_trip(self):
        daemon = subprocess.Popen(
            ["dbus-daemon", "--session", "--nofork", "--print-address=1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(daemon.wait, timeout=5)
        self.addCleanup(daemon.terminate)
        self.addCleanup(daemon.stdout.close)
        self.addCleanup(daemon.stderr.close)
        bus_address = daemon.stdout.readline().strip()
        self.assertTrue(bus_address)
        server = await MessageBus(bus_address=bus_address).connect()
        client = await MessageBus(bus_address=bus_address).connect()
        self.addCleanup(server.disconnect)
        self.addCleanup(client.disconnect)
        await server.request_name("org.bluez")

        class Manager(ServiceInterface):
            def __init__(self):
                super().__init__("org.bluez.AgentManager1")
                self.calls = []

            @method()
            def RegisterAgent(self, path: "o", capability: "s"):
                self.calls.append(("register", path, capability))

            @method()
            def RequestDefaultAgent(self, path: "o"):
                self.calls.append(("default", path))

            @method()
            def UnregisterAgent(self, path: "o"):
                self.calls.append(("unregister", path))

        manager = Manager()
        server.export("/org/bluez", manager)
        loop = asyncio.get_running_loop()
        notifications = []

        def notify(kind, request):
            notifications.append(kind)
            if kind == "request":
                request.answer(True)

        async def authorize():
            path = "/org/meatabular/PairingAgent"
            introspection = await server.introspect(client.unique_name, path)
            proxy = server.get_proxy_object(client.unique_name, path, introspection)
            agent = proxy.get_interface("org.bluez.Agent1")
            await agent.call_request_authorization("/org/bluez/hci0/dev_11_22_33_44_55_66")

        def pair(*_args):
            asyncio.run_coroutine_threadsafe(authorize(), loop).result(timeout=5)

        class ExistingClient:
            async def connect(self):
                return client

        with patch("dbus_fast.aio.MessageBus", return_value=ExistingClient()):
            await _pair_with_confirmation(None, "11:22:33:44:55:66", "HEM-7600T", notify, pair)
        self.assertEqual(notifications, ["request", "dismiss"])
        self.assertEqual([call[0] for call in manager.calls], ["register", "default", "unregister"])
