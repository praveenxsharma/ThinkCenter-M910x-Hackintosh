import sys
import unittest
from pathlib import Path
from copy import deepcopy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequoia_graphics import CandidateError, IGPU, LEGACY, DIRECT_DP, apply_direct_dp


class GraphicsProfileTests(unittest.TestCase):
    def config(self):
        # Synthetic tokens only; no real identity/account values in a test.
        return {
            "DeviceProperties": {"Add": {IGPU: deepcopy(LEGACY), "other": {"value": 12}}},
            "PlatformInfo": {"Generic": {"SystemProductName": "example", "ROM": b"synthetic"}},
            "NVRAM": {"Add": {"example": {"boot-args": "example"}}},
            "Misc": {"Security": {"Enabled": True}},
            "Kernel": {"Add": []},
            "Booter": {"Quirks": {}},
        }

    def test_only_graphics_entry_changed(self):
        original = self.config()
        source = deepcopy(original)
        output = apply_direct_dp(original)
        self.assertEqual(original, source)
        expected = deepcopy(source)
        expected["DeviceProperties"]["Add"][IGPU] = DIRECT_DP
        self.assertEqual(output, expected)
        # Pair uses the data type and byte order expected by the plist schema.
        self.assertEqual(int.from_bytes(DIRECT_DP["device-id"], "little"), 0x5912)
        self.assertEqual(int.from_bytes(DIRECT_DP["AAPL,ig-platform-id"], "little"), 0x59120000)
        self.assertFalse(any(k.startswith("framebuffer-") for k in output["DeviceProperties"]["Add"][IGPU]))

    def test_custom_properties_refused(self):
        source = self.config()
        source["DeviceProperties"]["Add"][IGPU]["framebuffer-con0-busid"] = b"custom"
        with self.assertRaises(CandidateError):
            apply_direct_dp(source)

    def test_missing_profile_refused(self):
        source = self.config()
        del source["DeviceProperties"]["Add"][IGPU]
        with self.assertRaises(CandidateError):
            apply_direct_dp(source)

    def test_already_staged_is_idempotent(self):
        once = apply_direct_dp(self.config())
        self.assertEqual(apply_direct_dp(once), once)


if __name__ == "__main__":
    unittest.main()
