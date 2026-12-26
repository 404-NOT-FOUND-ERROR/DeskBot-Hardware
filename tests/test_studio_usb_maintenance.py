"""Verify USB ownership is handed back through the workbench's existing bridge."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from protocol.studio_usb_maintenance import UsbMaintenance
from tests.test_body_network_workbench import Bridge, DEVICE
from tests.test_character_profiles import service_module


ROOT = Path(__file__).resolve().parents[1]


def acquisition():
    return {"action": "acquire", "task_run_id": "task-ab123456", "request_id": "lease-" + "a" * 32,
            "port": "COM4", "device_id": DEVICE}


def release(value):
    return {key: item for key, item in {**value, "action": "release"}.items() if key not in {"port", "device_id"}}


class UsbMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge()
        self.owner = UsbMaintenance(self.bridge)

    def test_handoff_and_repeated_requests_keep_one_owner(self):
        value = acquisition()
        self.assertEqual(self.owner.request(value)["result"], "acquired")
        self.assertTrue(self.bridge.network_maintenance)
        self.assertFalse(self.bridge.operation.acquire(blocking=False))
        self.assertEqual(self.owner.request(value)["result"], "acquired")
        with self.assertRaisesRegex(ValueError, "another device task"):
            self.owner.request({**value, "request_id": "lease-" + "b" * 32})
        with self.assertRaisesRegex(ValueError, "another task"):
            self.owner.request(release({**value, "task_run_id": "task-1234abcd"}))
        self.assertEqual(self.owner.request(release(value))["observation_restored"], True)
        self.assertEqual(self.owner.request(release(value))["result"], "released")
        self.assertEqual(self.bridge.trace, ["disconnect", "connect"])
        self.assertFalse(self.bridge.network_maintenance)
        self.assertTrue(self.bridge.operation.acquire(blocking=False))
        self.bridge.operation.release()

    def test_busy_command_and_missing_reconnect_release_the_lock(self):
        value = acquisition()
        self.bridge.pending = True
        with self.assertRaisesRegex(ValueError, "command"):
            self.owner.request(value)
        self.bridge.pending = False
        self.owner.request(value)
        self.bridge.ports = lambda: {"ports": []}
        result = self.owner.request(release(value))
        self.assertFalse(result["observation_restored"])
        self.assertIsNone(self.bridge.device_maintenance)
        self.assertTrue(self.bridge.operation.acquire(blocking=False))
        self.bridge.operation.release()

    def test_body_console_calls_fail_promptly_while_the_task_owns_usb(self):
        from protocol.studio_body_bridge import ConsoleBridge

        bridge = ConsoleBridge()
        bridge.device_maintenance = "lease-" + "a" * 32
        with self.assertRaisesRegex(ValueError, "firmware task"):
            bridge.connect("COM4", "a" * 64)
        with self.assertRaisesRegex(ValueError, "firmware task"):
            bridge.disconnect()
        bridge.close()

    def test_production_http_route_retains_header_and_origin_checks(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tmp", prefix="usb-task-http-"))
        folder = Path(temporary)
        server = service_module().StudioServer(0, bridge=self.bridge, state_path=folder / "state.json",
            profiles_path=folder / "profiles.json", shell_root=folder / "shells", package_output=folder / "packages")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        opener = build_opener(ProxyHandler({}))

        def request(value, headers=None):
            headers = headers or {"Content-Type": "application/json", "X-DeskBot-Studio": "e3c6"}
            target = f"http://127.0.0.1:{server.server_port}/api/body/maintenance"
            try:
                with opener.open(Request(target, json.dumps(value).encode(), headers), timeout=5) as result:
                    return result.status, json.load(result)
            except HTTPError as error:
                return error.code, json.load(error)

        try:
            self.assertEqual(request(acquisition(), {"Content-Type": "application/json"})[0], 415)
            self.assertEqual(request(acquisition(), {"Content-Type": "application/json",
                "X-DeskBot-Studio": "e3c6", "Origin": "http://other.invalid"})[0], 403)
            self.assertEqual(request(acquisition())[0], 200)
            self.assertEqual(request(release(acquisition()))[1]["result"], "released")
        finally:
            server.shutdown()
            server.server_close()
            worker.join(3)


if __name__ == "__main__":
    unittest.main()
