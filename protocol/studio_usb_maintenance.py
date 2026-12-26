"""Borrow the existing workbench's USB owner for one firmware task."""

from copy import deepcopy
import re
import threading


class UsbMaintenance:
    def __init__(self, bridge):
        self.bridge = bridge
        self.lock = threading.RLock()
        self.active = None
        self.last_release = None

    def request(self, value):
        if (not isinstance(value, dict) or value.get("action") not in {"acquire", "release"}
                or not re.fullmatch(r"task-[a-z0-9_]{8}", value.get("task_run_id", ""))
                or not re.fullmatch(r"lease-[a-f0-9]{32}", value.get("request_id", ""))):
            raise ValueError("invalid USB maintenance request")
        with self.lock:
            if value["action"] == "release":
                if set(value) != {"action", "task_run_id", "request_id"}:
                    raise ValueError("invalid USB release fields")
                return self.release(value)
            if (set(value) != {"action", "task_run_id", "request_id", "port", "device_id"}
                    or value["port"] != "COM4" or not re.fullmatch(r"device-[a-f0-9]{32}", value["device_id"])):
                raise ValueError("invalid USB acquisition fields")
            if self.active:
                if self.active["request"] == value:
                    return {"result": "acquired", "request_id": value["request_id"]}
                raise ValueError("another device task owns USB maintenance")
            if not self.bridge.operation.acquire(blocking=False):
                raise ValueError("USB operation is busy")
            try:
                body = self.bridge.snapshot()
                previous = body["connection"]
                hello = body.get("identity", {}).get("hello")
                if (previous.get("status") in {"connected", "connecting"} and previous["port"] != value["port"]
                        or hello and hello["device_id"] != value["device_id"]):
                    raise ValueError("the workbench is connected to another device")
                state = self.bridge.control()
                if state.get("pending") or state.get("host_command"):
                    raise ValueError("a device command is still in progress")
                row = next((item for item in self.bridge.ports()["ports"] if item["port"] == value["port"]), None)
                if row is None:
                    raise ValueError("the registered head is unavailable")
                with self.bridge.lock:
                    self.bridge.network_maintenance = True
                    self.bridge.device_maintenance = value["request_id"]
                self.bridge._disconnect()
                self.active = {"request": deepcopy(value), "port": row,
                               "reconnect": previous.get("status") in {"connected", "connecting"}}
                self.last_release = None
                return {"result": "acquired", "request_id": value["request_id"]}
            except BaseException:
                with self.bridge.lock:
                    self.bridge.network_maintenance = False
                    self.bridge.device_maintenance = None
                self.bridge.operation.release()
                raise

    def release(self, value):
        if not self.active:
            if self.last_release and self.last_release["request"] == value:
                return deepcopy(self.last_release["result"])
            raise ValueError("USB maintenance lease is unavailable")
        saved = self.active
        if any(saved["request"][key] != value[key] for key in ("task_run_id", "request_id")):
            raise ValueError("USB maintenance belongs to another task")
        result = {"result": "released", "observation_restored": not saved["reconnect"]}
        try:
            if saved["reconnect"]:
                row = next((item for item in self.bridge.ports()["ports"] if item["key"] == saved["port"]["key"]), None)
                if row is None:
                    raise ValueError("waiting for the original head USB device")
                self.bridge._connect(row["port"], row["key"])
                result["observation_restored"] = True
        except (OSError, ValueError) as error:
            result["error"] = str(error)
        finally:
            with self.bridge.lock:
                self.bridge.network_maintenance = False
                self.bridge.device_maintenance = None
            self.active = None
            self.bridge.operation.release()
        self.last_release = {"request": deepcopy(value), "result": deepcopy(result)}
        return result
