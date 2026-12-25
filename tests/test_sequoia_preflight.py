import unittest
import plistlib
from pathlib import Path
from sequoia_preflight import active, verify_usb_map, x86_64_macho, verify, TARGET, MONTEREY, ROOT


class PreflightTests(unittest.TestCase):
    def test_exact_candidate(self):
        result = verify(ROOT)
        self.assertEqual(result["bundles"], 14)
        self.assertEqual(result["target_kexts"], 10)
        self.assertEqual(result["usb_ports"], 11)
        self.assertTrue(result["blockers"])

    def test_wifi_kernel_boundaries(self):
        entries = plistlib.loads((ROOT / "EFI/OC/config.plist").read_bytes())["Kernel"]["Add"]
        entry = next(x for x in entries if x["BundlePath"] == "AirportItlwm.kext")
        self.assertTrue(active(entry, MONTEREY))
        for version in [(20, 6, 0), (22, 0, 0), (23, 6, 0), TARGET, (24, 6, 0)]:
            self.assertFalse(active(entry, version))

    def test_bluetooth_components_share_kernel_range(self):
        entries = plistlib.loads((ROOT / "EFI/OC/config.plist").read_bytes())["Kernel"]["Add"]
        for name in ("IntelBluetoothFirmware.kext", "IntelBTPatcher.kext", "BlueToolFixup.kext"):
            entry = next(x for x in entries if x["BundlePath"] == name)
            self.assertTrue(active(entry, MONTEREY))
            self.assertTrue(active(entry, (23, 6, 0)))
            self.assertFalse(active(entry, TARGET))
            self.assertFalse(active(entry, (24, 6, 0)))

    def test_usb_dependency_rejects_incorrect_identifier(self):
        paths = ROOT / "EFI/OC/Kexts/UTBMap.kext/Contents/Info.plist"
        usb = plistlib.loads(paths.read_bytes())
        with self.assertRaises(ValueError):
            verify_usb_map(usb, "com.USBToolBox.USBToolBox")

    def test_usb_port_count_and_duplicates(self):
        usb = plistlib.loads((ROOT / "EFI/OC/Kexts/UTBMap.kext/Contents/Info.plist").read_bytes())
        merge = usb["IOKitPersonalities"]["XHC"]["IOProviderMergeProperties"]
        merge["port-count"] = b"\x01\x00\x00\x00"
        with self.assertRaises(ValueError):
            verify_usb_map(usb, "com.dhinakg.USBToolBox.kext")
        merge["ports"]["HS02"]["port"] = merge["ports"]["HS01"]["port"]
        with self.assertRaises(ValueError):
            verify_usb_map(usb, "com.dhinakg.USBToolBox.kext")

    def test_bad_macho_rejects(self):
        for invalid in [b"", b"MZ" + bytes(50), b"\xca\xfe\xba\xbe" + b"\xff" * 40,
                        b"\xcf\xfa\xed\xfe" + bytes(40)]:
            self.assertFalse(x86_64_macho(invalid))

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            active({"Enabled": True, "MinKernel": "24.0.1", "MaxKernel": "21.0.0"}, TARGET)


if __name__ == "__main__":
    unittest.main()
