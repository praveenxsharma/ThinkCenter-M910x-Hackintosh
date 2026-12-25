#!/usr/bin/env python3
"""Generate an isolated, locally validated hardware candidate (never install).

The checkout, source config, platform identity and live EFI are not modified.
Only a new ignored candidate directory is written. Input release archives are
local, pinned and verified before any member is read or executable is used.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from sequoia_graphics import IGPU, DIRECT_DP, CandidateError, apply_direct_dp
from sequoia_wireless import (apply_itlwm, read_official_archive, BUNDLE,
                              SOURCE, ARCHIVE_SHA256, SOURCE_FILES, INFO, EXECUTABLE)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from sequoia_preflight import verify, local_file

OC_ARCHIVE_SHA256 = "2011e8b7216ecb2645d97ea710df965947edd406846e92050b9bc4190be6d27b"
OC_ARCHIVE_SIZE = 10544084
VALIDATORS = {
    "Linux": ("ocvalidate.linux", 628392, "3411f3b7e645f94c7ba602687d42ce6bf4e5ee560f50c3f2ca134e26dfe394ab"),
    "Windows": ("ocvalidate.exe", 633979, "f459053cefdf1b2ff8c1d74d61d9dc5bb30ce72a4fcbf15bb29333e77d8d045f"),
    "Darwin": ("ocvalidate", 1112024, "c76f907d5caad299889a2314ae68f03cd8538ad53f65a3c2c7c95ae0d0bb0b38"),
}
OLD_HFS = "EFI/OC/Drivers/HfsPlus.efi"
OPEN_HFS = "EFI/OC/Drivers/OpenHfsPlus.efi"
OPEN_HFS_SHA256 = "ebc5d139ecfae078dcd618e72e7b2e229de5d60cca3d5edfef995e2f43b7ed31"
PRIVATE_FIELDS = ("MLB", "ROM", "SystemSerialNumber", "SystemUUID")


def digest(data):
    return sha256(data).hexdigest()


def check_name(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,59}", name):
        raise CandidateError("Candidate name must contain only letters, numbers, hyphens or underscores")
    if re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", name.upper()):
        raise CandidateError("Reserved candidate directory name")
    return name


def private_config(path, baseline):
    """Allow a local private config with only the four per-device values changed."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise CandidateError("Private config must be a regular local plist file")
    supplied = plistlib.loads(path.read_bytes())
    expected, supplied_compare = deepcopy(baseline), deepcopy(supplied)
    try:
        for field in PRIVATE_FIELDS:
            # Require these fields to exist and compare all others without
            # reading or reproducing their values in logs.
            expected["PlatformInfo"]["Generic"][field]
            supplied_compare["PlatformInfo"]["Generic"][field]
            del expected["PlatformInfo"]["Generic"][field]
            del supplied_compare["PlatformInfo"]["Generic"][field]
    except (KeyError, TypeError):
        raise CandidateError("Private config does not match baseline identity-field structure") from None
    if supplied_compare != expected:
        raise CandidateError("Private config differs beyond per-device values; manual review required")
    return supplied


def checked_member(archive, name, size, expected):
    members = [entry for entry in archive.infolist() if entry.filename == name and not entry.is_dir()]
    if len(members) != 1 or members[0].file_size != size:
        raise CandidateError("Unexpected verified archive member structure")
    content = archive.read(members[0])
    if len(content) != size or digest(content) != expected:
        raise CandidateError("Verified archive member checksum mismatch")
    return content


def read_oc_archive(path, want_open_hfs=False):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != OC_ARCHIVE_SIZE:
        raise CandidateError("Not the exact OpenCore 1.0.8 release archive")
    data = path.read_bytes()
    if digest(data) != OC_ARCHIVE_SHA256:
        raise CandidateError("OpenCore archive SHA-256 mismatch")
    host = platform.system()
    machine = platform.machine().lower()
    if host not in VALIDATORS or (machine not in ("x86_64", "amd64") and not
                                  (host == "Darwin" and machine in ("arm64", "aarch64"))):
        raise CandidateError("No verified bundled validator for this host architecture")
    executable, size, expected = VALIDATORS[host]
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            validator = checked_member(z, "Utilities/ocvalidate/" + executable, size, expected)
            hfs = (checked_member(z, "X64/" + OPEN_HFS, 40960, OPEN_HFS_SHA256)
                   if want_open_hfs else None)
    except (OSError, zipfile.BadZipFile, RuntimeError):
        raise CandidateError("Invalid OpenCore archive") from None
    return executable, validator, hfs


def apply_open_hfs(config):
    """Optional known-source HFS driver; no other setting changes."""
    result = deepcopy(config)
    entries = result["UEFI"]["Drivers"]
    legacy = [x for x in entries if x["Path"] == "HfsPlus.efi" and x["Enabled"]]
    if len(legacy) != 1 or any(x["Path"] == "OpenHfsPlus.efi" for x in entries):
        raise CandidateError("Unexpected HFS driver entries; refusing to mix two drivers")
    legacy[0]["Path"] = "OpenHfsPlus.efi"
    legacy[0]["Comment"] = "Verified OpenCore 1.0.8 OpenHfsPlus"
    return result


def write_checked(root, relative, content, expected=None):
    if expected is not None and digest(content) != expected:
        raise CandidateError("Source asset changed while staging")
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return digest(content)


def validate_private_invariants(base, candidate):
    """Assert the security, firmware, identity and NVRAM sections were not touched."""
    for key in ("PlatformInfo", "NVRAM", "Misc", "Booter", "ACPI"):
        if candidate[key] != base[key]:
            raise CandidateError("A protected configuration section changed")
    expected = deepcopy(base["DeviceProperties"])
    expected["Add"][IGPU] = DIRECT_DP
    if candidate["DeviceProperties"] != expected:
        raise CandidateError("Unexpected device-property change")
    for key in ("Quirks", "Patch", "Block", "Force", "Emulate"):
        if candidate["Kernel"].get(key) != base["Kernel"].get(key):
            raise CandidateError("Unexpected kernel/security configuration change")


def stage(root, name, opencore, private_path=None, wifi=None, open_hfs=False):
    root = Path(root).resolve()
    check_name(name)
    if not (root / ".git").exists():
        raise CandidateError("Run this tool from a normal repository checkout, not a live EFI")
    verify(root)
    source_config = plistlib.loads((root / "EFI/OC/config.plist").read_bytes())
    base = private_config(private_path, source_config) if private_path is not None else source_config
    working = apply_direct_dp(base)
    executable, validator, hfs = read_oc_archive(opencore, open_hfs)
    wifi_files = read_official_archive(wifi) if wifi is not None else None
    if wifi_files is not None:
        working = apply_itlwm(working)
    if open_hfs:
        working = apply_open_hfs(working)
    validate_private_invariants(base, working)
    lock = json.loads((root / "docs/efi-assets.json").read_text())
    output_root = root / ".sequoia-candidates"
    if output_root.is_symlink():
        raise CandidateError("Candidate output directory cannot be a symlink")
    output_root.mkdir(mode=0o700, exist_ok=True)
    if not output_root.is_dir():
        raise CandidateError("Candidate output directory is invalid")
    destination = output_root / name
    if destination.exists() or destination.is_symlink():
        raise CandidateError("Candidate name already exists; choose a new name")
    with tempfile.TemporaryDirectory(dir=output_root, prefix=".verify-") as work:
        temp = Path(work)
        staged = temp / "candidate"
        staged.mkdir(mode=0o700)
        for rel, value in list(lock["files"].items()):
            if rel == OLD_HFS and open_hfs:
                continue
            write_checked(staged, rel, local_file(root, rel).read_bytes(), value)
        if open_hfs:
            del lock["files"][OLD_HFS]
            lock["files"][OPEN_HFS] = write_checked(staged, OPEN_HFS, hfs, OPEN_HFS_SHA256)
            lock["staged_hfs"] = "Exact open-source OpenCore 1.0.8 OpenHfsPlus from verified archive"
        else:
            lock["staged_hfs"] = "Original inherited HfsPlus retained; upstream provenance not verified"
        if wifi_files is not None:
            for rel, data in wifi_files.items():
                path = "EFI/OC/Kexts/" + rel
                lock["files"][path] = write_checked(staged, path, data)
            lock["bundles"][BUNDLE] = {
                "identifier": "com.zxystd.itlwm", "version": "2.3.0",
                "source_reference": SOURCE,
                "verification": "Exact official local archive, original executable, local plist without static SSIDs",
                "source_archive_sha256": ARCHIVE_SHA256,
                "source_member_sha256": {k: v[1] for k, v in SOURCE_FILES.items()},
            }
        plist_path = staged / "EFI/OC/config.plist"
        plist_path.write_bytes(plistlib.dumps(working, sort_keys=False))
        os.chmod(plist_path, 0o600)
        lock_path = staged / "docs/efi-assets.json"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
        validator_path = temp / executable
        validator_path.write_bytes(validator)
        os.chmod(validator_path, 0o700)
        result = verify(staged)
        completed = subprocess.run([str(validator_path), str(plist_path)], capture_output=True,
                                   text=True, timeout=30)
        if completed.returncode != 0 or "version 1.0.8!" not in completed.stdout or "No issues found." not in completed.stdout:
            raise CandidateError("Generated configuration failed exact official OpenCore validation")
        note = (
            "STATIC VALIDATION PASSED; NOT BOOT-READY.\n"
            "Graphics: HD530 using documented compatible desktop DP driver selection; physical output untested.\n"
            "Network: " + ("optional itlwm with no static SSIDs; device runtime untested" if wifi_files else "Ethernet fallback") +
            ".\nHFS: " + lock["staged_hfs"] + ".\n"
            "Existing platform identity and security settings unchanged. The platform profile is still an unresolved "
            "macOS 15 eligibility blocker; no hardware boot was performed. Never commit this private candidate.\n"
            + f"Validated {result['assets']} EFI assets and {result['bundles']} bundles; official ocvalidate passed.\n"
        )
        (staged / "CANDIDATE_REPORT.txt").write_text(note)
        # mkdir reserves the final path without overwriting even if another
        # invocation created the same name after the first check.
        destination.mkdir(mode=0o700, exist_ok=False)
        marker = destination / "INCOMPLETE"
        marker.write_text("Candidate has not been fully copied. Do not use.\n")
        for child in staged.iterdir():
            shutil.move(str(child), destination / child.name)
        marker.unlink()
    return destination, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencore-archive", required=True, type=Path,
                        help="local official OpenCore-1.0.8-RELEASE.zip from the pinned release")
    parser.add_argument("--name", default="sequoia-direct-dp", help="new local candidate directory name")
    parser.add_argument("--private-config", type=Path, help="optional local config with only per-device values changed")
    parser.add_argument("--wifi-archive", type=Path, help="optional local official itlwm 2.3.0 stable archive")
    parser.add_argument("--open-hfs", action="store_true", help="optionally replace the inherited HFS driver with verified OpenHfsPlus")
    args = parser.parse_args()
    try:
        destination, result = stage(ROOT, args.name, args.opencore_archive, args.private_config,
                                    args.wifi_archive, args.open_hfs)
        print(f"Created local .sequoia-candidates/{destination.name}/EFI")
        print(f"PASS: {result['assets']} EFI assets, {result['bundles']} bundles; verified OpenCore 1.0.8 ocvalidate")
        print("NOT BOOT-READY: existing unsupported platform profile and real graphics/runtime checks remain.")
        return 0
    except CandidateError as exc:
        print("REFUSED: " + str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, plistlib.InvalidFileException, subprocess.SubprocessError):
        print("REFUSED: local candidate failed validation or could not be staged", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
