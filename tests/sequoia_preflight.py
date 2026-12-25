#!/usr/bin/env python3
"""Read-only, offline checks for the M910x Sequoia compatibility candidate.

No output contains SMBIOS serial numbers, ROM values, UUIDs, or raw config data.
A successful static check does not establish that macOS will boot.
"""
import argparse
import hashlib
import json
import plistlib
import re
import struct
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
TARGET = (24, 0, 0)  # macOS 15: Darwin 24.x
MONTEREY = (21, 6, 0)
OPENCORE_VERSION = "1.0.8"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_file(root, rel):
    """Require a normal, contained file; never traverse an injected config path."""
    path = PurePosixPath(rel)
    require(not path.is_absolute() and ".." not in path.parts and
            "\\" not in rel and path.parts, "Unsafe referenced file path")
    candidate = root.joinpath(*path.parts)
    require(candidate.resolve().is_relative_to(root.resolve()), "Referenced file escapes EFI")
    require(not candidate.is_symlink() and candidate.is_file(), "Missing referenced file")
    return candidate


def version(value):
    require(re.fullmatch(r"\d+\.\d+\.\d+", value) is not None, "Invalid kernel bound")
    return tuple(map(int, value.split(".")))


def active(entry, target):
    if not entry["Enabled"]:
        return False
    lo = version(entry["MinKernel"]) if entry["MinKernel"] else (0, 0, 0)
    hi = version(entry["MaxKernel"]) if entry["MaxKernel"] else (999, 999, 999)
    require(lo <= hi, "Reversed kernel range")
    return lo <= target <= hi


def x86_64_macho(data):
    # Thin little-endian Mach-O and standard universal (big-endian FAT) files.
    cpu = 0x01000007
    if len(data) >= 32 and data[:4] == b"\xcf\xfa\xed\xfe":
        return struct.unpack_from("<I", data, 4)[0] == cpu
    if len(data) < 8 or data[:4] != b"\xca\xfe\xba\xbe":
        return False
    count = struct.unpack_from(">I", data, 4)[0]
    if not 0 < count <= 32 or len(data) < 8 + 20 * count:
        return False
    for i in range(count):
        kind, _, offset, size, _ = struct.unpack_from(">IIIII", data, 8 + i * 20)
        if kind == cpu and 32 <= size <= len(data) - offset:
            return x86_64_macho(data[offset:offset + size]) if data[offset:offset + 4] == b"\xcf\xfa\xed\xfe" else False
    return False


def verify_usb_map(info, driver_id):
    require(info["OSBundleLibraries"] == {driver_id: "1.0.0"}, "USB map dependency mismatch")
    personalities = info["IOKitPersonalities"]
    require(set(personalities) == {"XHC"}, "Unexpected USB controller selector")
    p = personalities["XHC"]
    require(p["CFBundleIdentifier"] == driver_id and p["IOClass"] == "USBToolBox" and
            p["IOMatchCategory"] == "USBToolBox" and p["IOProviderClass"] == "IOPCIDevice" and
            p["IONameMatch"] == "XHC", "USB map personality mismatch")
    merge = p["IOProviderMergeProperties"]
    ports = merge["ports"]
    require(0 < len(ports) <= 15, "USB port count outside expected range")
    indices = set()
    for value in ports.values():
        require(set(value) == {"port", "UsbConnector"}, "Unexpected USB port schema")
        index = value["port"]
        require(isinstance(index, bytes) and len(index) == 4, "Invalid USB port index")
        num = int.from_bytes(index, "little")
        require(0 < num <= 255 and num not in indices, "Duplicate or invalid USB port number")
        require(type(value["UsbConnector"]) is int and value["UsbConnector"] in (0, 3, 9, 10, 255),
                "Unexpected USB connector type")
        indices.add(num)
    require(merge["port-count"] == max(indices).to_bytes(4, "little"), "USB port-count mismatch")
    return len(ports)


def verify(root):
    oc = root / "EFI" / "OC"
    config_path = oc / "config.plist"
    config = plistlib.loads(config_path.read_bytes())
    # Check the recorded inventory of bytes retained or intentionally changed.
    lock = json.loads((root / "docs" / "efi-assets.json").read_text())
    require(lock["open_core_version"] == OPENCORE_VERSION, "Unexpected OpenCore version")
    assets = lock["files"]
    actual = {p.relative_to(root).as_posix() for p in (root / "EFI").rglob("*")
              if p.is_file() and p != config_path}
    require(actual == set(assets), "EFI asset inventory mismatch")
    for path, sha in assets.items():
        require(hashlib.sha256(local_file(root, path).read_bytes()).hexdigest() == sha,
                "EFI asset checksum failed: " + path)
    for entry in config["ACPI"]["Add"]:
        if entry["Enabled"]:
            raw = local_file(oc / "ACPI", entry["Path"]).read_bytes()
            require(len(raw) >= 36 and raw[:4] == b"SSDT" and
                    int.from_bytes(raw[4:8], "little") == len(raw) and sum(raw) % 256 == 0,
                    "Invalid ACPI header/length/checksum")
    for entry in config["UEFI"]["Drivers"]:
        if entry["Enabled"]:
            raw = local_file(oc / "Drivers", entry["Path"]).read_bytes()
            require(len(raw) >= 64 and raw[:2] == b"MZ", "Invalid EFI driver header")
            pos = struct.unpack_from("<I", raw, 0x3c)[0]
            require(0 <= pos <= len(raw) - 26 and raw[pos:pos+4] == b"PE\0\0" and
                    raw[pos+4:pos+6] == b"\x64\x86" and raw[pos+24:pos+26] == b"\x0b\x02",
                    "EFI driver is not PE32+ x86_64")
            require(type(entry["HideVerbose"]) is bool, "1.0.8 driver HideVerbose missing")
    require(config["Kernel"]["Quirks"]["DisableLinkeditJettison"] is True,
            "Lilu prerequisite missing")
    entries = config["Kernel"]["Add"]
    require(entries[0]["BundlePath"] == "Lilu.kext", "Lilu load ordering")
    by_path, by_id, active_order = {}, {}, set()
    records = []
    for entry in entries:
        path = entry["BundlePath"]
        require(path not in by_path, "Duplicate kext path")
        require(path.endswith(".kext") and "/" not in path, "Unexpected kext bundle path")
        rootpath = oc / "Kexts" / path
        info = plistlib.loads(local_file(rootpath, entry["PlistPath"]).read_bytes())
        cid = info["CFBundleIdentifier"]
        require(cid not in by_id, "Duplicate kext identifier")
        by_path[path] = (entry, info)
        by_id[cid] = entry
        expected = lock["bundles"][path]
        require(cid == expected["identifier"] and info["CFBundleVersion"] == expected["version"],
                "Unexpected kext identifier/version: " + path)
        exe = entry["ExecutablePath"]
        if exe:
            require(exe == "Contents/MacOS/" + info["CFBundleExecutable"], "Executable path mismatch")
            require(x86_64_macho(local_file(rootpath, exe).read_bytes()), "Missing x86_64 kext slice: " + path)
        else:
            require("CFBundleExecutable" not in info, "Executable missing for non-codeless kext")
        if active(entry, TARGET):
            deps = info.get("OSBundleLibraries", {})
            for dep in deps:
                if not dep.startswith("com.apple."):
                    require(dep in active_order, "Missing/late target kext dependency: " + path)
            active_order.add(cid)
            records.append(path)
    require(set(by_path) == set(lock["bundles"]), "Kext inventory differs from config")
    wifi, _ = by_path["AirportItlwm.kext"]
    require(active(wifi, MONTEREY) and not active(wifi, TARGET) and
            (wifi["MinKernel"], wifi["MaxKernel"]) == ("21.0.0", "21.99.99"),
            "Monterey AirportItlwm is not correctly bounded")
    require(active(by_path["IntelMausi.kext"][0], TARGET), "Ethernet fallback not present")
    for name in ("IntelBluetoothFirmware.kext", "IntelBTPatcher.kext", "BlueToolFixup.kext"):
        entry, _ = by_path[name]
        require(active(entry, MONTEREY) and not active(entry, TARGET) and
                entry["MaxKernel"] == "23.99.99", "Older Bluetooth stack active on Sequoia")
    port_count = verify_usb_map(by_path["UTBMap.kext"][1], by_path["USBToolBox.kext"][1]["CFBundleIdentifier"])
    # Both the checked-in baseline and its private staged candidate retain
    # the original identity. Distinguish a staged compatibility selection from
    # old native properties without claiming physical GPU acceleration.
    gpu = config["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x2,0x0)"]
    kbl = (gpu.get("device-id") == bytes.fromhex("12590000") and
           gpu.get("AAPL,ig-platform-id") == bytes.fromhex("00001259") and
           set(gpu) == {"AAPL,ig-platform-id", "device-id", "hda-gfx"})
    if "itlwm.kext" in by_path:
        itlwm, info = by_path["itlwm.kext"]
        require((itlwm["MinKernel"], itlwm["MaxKernel"]) == ("24.0.0", "24.99.99") and
                active(itlwm, TARGET) and not active(itlwm, MONTEREY),
                "Optional itlwm not isolated to Sequoia")
        require("WiFiConfig" not in info["IOKitPersonalities"]["itlwm"],
                "Optional itlwm has unexpected static Wi-Fi networks")
    # Explicit blockers rather than a boot-ready claim.
    blockers = [
        "Original iMac17,1 platform profile is outside Apple's macOS 15 compatibility list.",
        ("Documented Kaby Lake desktop DP selection is staged; actual HD530 acceleration is unverified."
         if kbl else "Native Skylake HD530 acceleration support ended after Monterey; graphics migration is unverified."),
        ("Optional standalone itlwm is staged, not radio-tested; native-menu Wi-Fi is not supported by this path."
         if "itlwm.kext" in by_path else
         "Intel AC8265 native-menu Wi-Fi is not verified on Sequoia; Ethernet is the intended fallback."),
        "The old Intel Bluetooth stack predates the upstream Sequoia fix; use wired peripherals.",
        "No real M910x boot, Metal, power, USB, Bluetooth, audio or performance test has been performed.",
        "Lenovo is outside Apple's supported Mac hardware and OCLP's supported model list.",
    ]
    return {"assets": len(assets), "bundles": len(by_path), "target_kexts": len(records),
            "usb_ports": port_count, "blockers": blockers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--ocvalidate", type=Path, help="official OpenCore 1.0.8 validator executable")
    parser.add_argument("--require-ready", action="store_true", help="return 2 while boot blockers remain")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        result = verify(root)
        if args.ocvalidate:
            completed = subprocess.run([str(args.ocvalidate.resolve()), str(root / "EFI/OC/config.plist")],
                                       capture_output=True, text=True, timeout=30)
            require(completed.returncode == 0 and "version 1.0.8!" in completed.stdout and
                    "No issues found." in completed.stdout, "Official OpenCore 1.0.8 validation failed")
            print("PASS: official OpenCore 1.0.8 ocvalidate")
        else:
            print("NOT RUN: official ocvalidate (pass --ocvalidate)")
        print("PASS: {assets} EFI assets, {bundles} bundles, {target_kexts} active target kexts, "
              "{usb_ports} retained USB entries".format(**result))
        print("NOT BOOT-READY: Sequoia compatibility blockers remain")
        for blocker in result["blockers"]:
            print("- " + blocker)
        return 2 if args.require_ready else 0
    except (ValueError, KeyError, TypeError, OSError, plistlib.InvalidFileException, subprocess.SubprocessError):
        # Don't leak arbitrary plist values or paths in exception text.
        print("FAIL: static validation rejected an inconsistent candidate", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
