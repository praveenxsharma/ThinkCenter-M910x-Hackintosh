import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequoia_graphics import CandidateError
from sequoia_wireless import apply_itlwm, clear_sample_networks, read_official_archive


class WirelessTests(unittest.TestCase):
    def config(self):
        return {"Kernel": {"Add": [
            {"BundlePath": "IntelMausi.kext", "MinKernel": "", "MaxKernel": "", "Enabled": True},
            {"BundlePath": "AirportItlwm.kext", "MinKernel": "21.0.0", "MaxKernel": "21.99.99", "Enabled": True},
            {"BundlePath": "IntelBTPatcher.kext", "MaxKernel": "23.99.99", "Enabled": True},
        ]}, "PlatformInfo": {"Generic": {"ROM": b"synthetic"}}}

    def test_sequoia_only_non_overlapping_entry(self):
        before = self.config()
        output = apply_itlwm(before)
        new = output["Kernel"]["Add"][2]
        self.assertEqual(new["BundlePath"], "itlwm.kext")
        self.assertEqual((new["MinKernel"], new["MaxKernel"]), ("24.0.0", "24.99.99"))
        output["Kernel"]["Add"].pop(2)
        self.assertEqual(output, before)

    def test_unbounded_airport_rejected(self):
        before = self.config()
        before["Kernel"]["Add"][1]["MaxKernel"] = ""
        with self.assertRaises(CandidateError):
            apply_itlwm(before)

    def test_duplicate_driver_refused(self):
        with self.assertRaises(CandidateError):
            apply_itlwm(apply_itlwm(self.config()))

    def test_sample_networks_are_not_carried_forward(self):
        info = {"CFBundleVersion": "2.3.0", "CFBundleIdentifier": "com.zxystd.itlwm",
                "CFBundleExecutable": "itlwm",
                "OSBundleLibraries": {"com.apple.iokit.IONetworkingFamily": "1.5.0"},
                "IOKitPersonalities": {"itlwm": {"WiFiConfig": {"WiFi_1": {"ssid": "sample", "password": "sample"}},
                                                     "IOProviderClass": "IOPCIDevice"}}}
        original = deepcopy(info)
        cleaned = clear_sample_networks(info)
        self.assertEqual(info, original)
        self.assertNotIn("WiFiConfig", cleaned["IOKitPersonalities"]["itlwm"])
        del original["IOKitPersonalities"]["itlwm"]["WiFiConfig"]
        self.assertEqual(cleaned, original)

    def test_wrong_archive_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "not-release.zip"
            f.write_bytes(b"bad")
            with self.assertRaises(CandidateError):
                read_official_archive(f)

    def test_wrong_archive_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "not-release.zip"
            f.write_bytes(b"bad")
            with patch("sequoia_wireless.ARCHIVE_SIZE", 3), self.assertRaises(CandidateError):
                read_official_archive(f)


if __name__ == "__main__":
    unittest.main()
