"""Narrow graphics-only candidate for the documented M910x desktop HD530.

This module never calls a network service, opens a device or changes a platform
profile. It returns a new dictionary; caller is responsible for private staging.
"""
from copy import deepcopy

IGPU = "PciRoot(0x0)/Pci(0x2,0x0)"
SKYLAKE_PLATFORM = bytes.fromhex("00001219")
SKYLAKE_DEVICE = bytes.fromhex("12190000")
KABYLAKE_DP_PLATFORM = bytes.fromhex("00001259")
KABYLAKE_DEVICE = bytes.fromhex("12590000")


class CandidateError(ValueError):
    """A fixed, non-sensitive explanation of why staging was refused."""


# The legacy profile on this branch has a Monterey-specific HDMI/memory
# configuration. Only those exact known properties may be replaced.
LEGACY = {
    "AAPL,ig-platform-id": SKYLAKE_PLATFORM,
    "device-id": SKYLAKE_DEVICE,
    "enable-hdmi20": bytes.fromhex("01000000"),
    "framebuffer-con0-enable": bytes.fromhex("01000000"),
    "framebuffer-con0-type": bytes.fromhex("00080000"),
    "framebuffer-con1-enable": bytes.fromhex("01000000"),
    "framebuffer-con1-type": bytes.fromhex("00080000"),
    "framebuffer-con2-enable": bytes.fromhex("01000000"),
    "framebuffer-con2-type": bytes.fromhex("00080000"),
    "framebuffer-fbmem": bytes.fromhex("00009000"),
    "framebuffer-patch-enable": bytes.fromhex("01000000"),
    "framebuffer-stolenmem": bytes.fromhex("00003001"),
    "hda-gfx": "onboard-1",
}

# WEG 1.7.1 uses the KBL driver on Skylake on macOS 13+. Its desktop
# framebuffer 0x59120000 provides a three-DP default with 39MB total
# stolen memory. Existing instructions record at least 64MB DVMT.
# Preserve the audio association but avoid guessing physical port overrides.
DIRECT_DP = {
    "AAPL,ig-platform-id": KABYLAKE_DP_PLATFORM,
    "device-id": KABYLAKE_DEVICE,
    "hda-gfx": "onboard-1",
}


def apply_direct_dp(config):
    """Copy the exact baseline profile, replacing only the reviewed iGPU entry."""
    try:
        old_gpu = config["DeviceProperties"]["Add"][IGPU]
    except (KeyError, TypeError):
        raise CandidateError("Expected M910x graphics property entry missing") from None
    if old_gpu != LEGACY and old_gpu != DIRECT_DP:
        raise CandidateError("Unrecognized graphics mapping; refusing to overwrite custom properties")
    result = deepcopy(config)
    result["DeviceProperties"]["Add"][IGPU] = deepcopy(DIRECT_DP)
    return result
