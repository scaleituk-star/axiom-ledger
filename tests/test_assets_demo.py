"""Icons, licence and demo stay wired and honest."""
import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AssetsTest(unittest.TestCase):
    def test_icons_exist_wired_and_sized(self):
        manifest = json.loads((ROOT / "extension/manifest.json").read_text())
        for size in (16, 32, 48, 128):
            rel = f"icons/icon-{size}.png"
            self.assertEqual(manifest["icons"][str(size)], rel)
            self.assertEqual(manifest["action"]["default_icon"][str(size)], rel)
            data = (ROOT / "extension" / rel).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual((width, height), (size, size))

    def test_licence_is_mit_company_only(self):
        text = (ROOT / "LICENSE").read_text()
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (c) 2026 Scale IT UK Ltd", text)

    def test_demo_runs_and_stays_honest(self):
        out = subprocess.run([sys.executable, "demo/demo.py"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("DISAGREES Acme Ltd / price", out.stdout)
        self.assertIn("AGREES    Acme Ltd / oven temperature", out.stdout)
        self.assertIn("Ledger chain valid: True", out.stdout)
        self.assertIn("does not prove any claim is true", out.stdout)


if __name__ == "__main__":
    unittest.main()
