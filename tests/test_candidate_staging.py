import sys
import tempfile
import unittest
import plistlib
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequoia_graphics import CandidateError, IGPU, LEGACY, apply_direct_dp
from prepare_sequoia_candidate import (apply_open_hfs, check_name, private_config,
                                     read_oc_archive, validate_private_invariants)


class LocalStagingTests(unittest.TestCase):
    def config(self):
        return {
            "DeviceProperties": {"Add": {IGPU: deepcopy(LEGACY)}},
            "PlatformInfo": {"Generic": {"SystemProductName": "example-model",
                                          "SystemSerialNumber": "example", "SystemUUID": "example",
                                          "ROM": b"example", "MLB": "example"}},
            "NVRAM": {"Add": {"example": {"value": b"example"}}},
            "Misc": {"Security": {"Example": True}},
            "Booter": {"Quirks": {}},
            "ACPI": {"Add": []},
            "Kernel": {"Add": [], "Quirks": {}, "Patch": [], "Block": [], "Force": []},
            "UEFI": {"Drivers": [{"Path": "HfsPlus.efi", "Enabled": True, "Comment": "old"},
                                 {"Path": "OpenRuntime.efi", "Enabled": True, "Comment": "keep"}]},
        }

    def test_output_names(self):
        for invalid in ("../live-efi", "/dev/sda", ".", "..", "", "X:\\boot", "CON", "NUL", "a" * 61):
            with self.subTest(invalid=invalid), self.assertRaises(CandidateError):
                check_name(invalid)
        self.assertEqual(check_name("candidate_S15-8"), "candidate_S15-8")

    def test_private_input_only_four_specific_fields(self):
        before = self.config()
        supplied = deepcopy(before)
        supplied["PlatformInfo"]["Generic"]["ROM"] = b"local-private"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "local.plist"
            p.write_bytes(plistlib.dumps(supplied))
            self.assertEqual(private_config(p, before), supplied)
            supplied["PlatformInfo"]["Generic"]["SystemProductName"] = "other-model"
            p.write_bytes(plistlib.dumps(supplied))
            with self.assertRaises(CandidateError):
                private_config(p, before)

    def test_private_input_rejects_security_changes(self):
        before = self.config()
        supplied = deepcopy(before)
        supplied["Misc"]["Security"]["Example"] = False
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "local.plist"
            p.write_bytes(plistlib.dumps(supplied))
            with self.assertRaises(CandidateError):
                private_config(p, before)

    def test_optional_hfs_does_not_mix(self):
        base = self.config()
        after = apply_open_hfs(base)
        self.assertEqual(after["UEFI"]["Drivers"][0]["Path"], "OpenHfsPlus.efi")
        self.assertEqual(after["UEFI"]["Drivers"][1], base["UEFI"]["Drivers"][1])
        with self.assertRaises(CandidateError):
            apply_open_hfs(after)

    def test_invariant_rejects_identity_modifier(self):
        base = self.config()
        current = apply_direct_dp(base)
        validate_private_invariants(base, current)
        current["PlatformInfo"]["Generic"]["SystemProductName"] = "other-model"
        with self.assertRaises(CandidateError):
            validate_private_invariants(base, current)

    def test_open_core_archive_rejects_wrong_digest(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "not-release.zip"
            p.write_bytes(b"bad")
            with patch("prepare_sequoia_candidate.OC_ARCHIVE_SIZE", 3), self.assertRaises(CandidateError):
                read_oc_archive(p)


if __name__ == "__main__":
    unittest.main()
