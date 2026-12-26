"""Run the ESP-NOW packet parser and encounter gate from the firmware."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PeerPresenceTests(unittest.TestCase):
    def test_packets_and_sustained_nearby_encounter(self):
        spec = importlib.util.spec_from_file_location("peer_compiler", ROOT / "scripts/test-expression-e1-26-cpp.py")
        compiler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(compiler)
        found = compiler.find_compiler()
        self.assertIsNotNone(found, "C++17 compiler required")
        command, kind = found
        with tempfile.TemporaryDirectory(prefix="peer-presence-", dir=ROOT / "tmp") as folder:
            binary = Path(folder) / "peer.exe"
            args = command + (["c++"] if kind == "zig-c++" else [])
            args += ["-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                     "-I", str(ROOT / "firmware/body/main/boards/esp_vocat"),
                     str(ROOT / "tests/cpp/peer_presence_test.cc"), "-o", str(binary)]
            result = subprocess.run(args, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            subprocess.run([str(binary)], check=True, timeout=10)
