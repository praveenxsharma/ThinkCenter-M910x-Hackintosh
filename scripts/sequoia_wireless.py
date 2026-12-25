"""Optional AC8265 IOEthernet driver input, pinned to the official itlwm release.

No download, general archive extraction, credentials, native Wi-Fi patching or
runtime network operations. Only the user's exact local archive is accepted.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import plistlib
import zipfile

from sequoia_graphics import CandidateError

SOURCE = "https://github.com/OpenIntelWireless/itlwm/releases/tag/v2.3.0"
ARCHIVE_NAME = "itlwm_v2.3.0_stable.kext.zip"
ARCHIVE_SHA256 = "31ed2e5b4bca92645bfab0a397a1f50212c72a04ea15591c061fe74233e4f82b"
ARCHIVE_SIZE = 15094333
BUNDLE = "itlwm.kext"
INFO = "itlwm.kext/Contents/Info.plist"
EXECUTABLE = "itlwm.kext/Contents/MacOS/itlwm"
SOURCE_FILES = {
    INFO: (3006, "f874b4091abdb54bb45e37d4822808e72dbc2438f7132effb210c2e85862339c"),
    EXECUTABLE: (16038752, "63952b0b7373e6a7e75a9a4f8ab0789a52a48ceb99bb0c8d0f387004d487690b"),
}


def digest(data):
    return sha256(data).hexdigest()


def clear_sample_networks(info):
    """Remove static example SSIDs from local plist; keep all other fields."""
    try:
        if (info["CFBundleIdentifier"] != "com.zxystd.itlwm" or
                info["CFBundleVersion"] != "2.3.0" or
                info["CFBundleExecutable"] != "itlwm"):
            raise CandidateError("Unexpected itlwm release metadata")
        deps = info["OSBundleLibraries"]
        if ("com.apple.iokit.IONetworkingFamily" not in deps or
                any("IO80211" in key or not key.startswith("com.apple.") for key in deps)):
            raise CandidateError("itlwm dependency set differs from the expected IOEthernet variant")
        result = deepcopy(info)
        # Source at v2.3.0, itlwm/itlwm.cpp around line 376, explicitly
        # allows the WiFiConfig property to be absent; no configured joins.
        result["IOKitPersonalities"]["itlwm"].pop("WiFiConfig", None)
        return result
    except (KeyError, TypeError):
        raise CandidateError("Malformed itlwm metadata") from None


def read_official_archive(path):
    """Check the downloaded bytes before reading only the two approved members."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != ARCHIVE_SIZE:
        raise CandidateError("Not the exact pinned itlwm release archive")
    raw = path.read_bytes()
    if digest(raw) != ARCHIVE_SHA256:
        raise CandidateError("itlwm archive SHA-256 mismatch")
    files = {}
    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            names = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
            if sorted(names) != sorted(SOURCE_FILES):
                raise CandidateError("Unexpected itlwm archive file inventory")
            for name, (size, expected) in SOURCE_FILES.items():
                if archive.getinfo(name).file_size != size:
                    raise CandidateError("itlwm member size mismatch")
                content = archive.read(name)
                if len(content) != size or digest(content) != expected:
                    raise CandidateError("itlwm member checksum mismatch")
                files[name] = content
    except (zipfile.BadZipFile, OSError, KeyError, RuntimeError):
        raise CandidateError("Invalid itlwm archive") from None
    # The official binary is a thin x86_64 Mach-O. Reject any other format.
    if files[EXECUTABLE][:8] != bytes.fromhex("cffaedfe07000001"):
        raise CandidateError("itlwm binary architecture mismatch")
    info = plistlib.loads(files[INFO])
    cleaned = clear_sample_networks(info)
    files[INFO] = plistlib.dumps(cleaned, sort_keys=False)
    return files


def apply_itlwm(config):
    """Add a Sequoia-only itlwm entry in a local copy, never overlap AirportItlwm."""
    result = deepcopy(config)
    entries = result["Kernel"]["Add"]
    names = [entry["BundlePath"] for entry in entries]
    if BUNDLE in names or names.count("AirportItlwm.kext") != 1:
        raise CandidateError("Unexpected existing wireless bundles")
    airport = entries[names.index("AirportItlwm.kext")]
    if airport["MinKernel"] != "21.0.0" or airport["MaxKernel"] != "21.99.99":
        raise CandidateError("Cannot safely add itlwm next to an unbounded AirportItlwm")
    # Never load two wireless choices on Darwin 24. The existing Ethernet
    # and older Bluetooth controls are retained unchanged.
    entries.insert(names.index("AirportItlwm.kext") + 1, {
        "Arch": "x86_64",
        "BundlePath": BUNDLE,
        "Comment": "Optional AC8265 IOEthernet Wi-Fi; Sequoia only",
        "Enabled": True,
        "ExecutablePath": "Contents/MacOS/itlwm",
        "MaxKernel": "24.99.99",
        "MinKernel": "24.0.0",
        "PlistPath": "Contents/Info.plist",
    })
    return result
