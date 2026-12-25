# Local-only Sequoia test candidate

This adds a deterministic, offline staging tool for the documented Intel Core i5-6500T / HD530 / AC8265 / I219-LM ThinkCentre M910x. Unlike downloading another person's EFI, it starts from this repository's verified files. **It writes only into a fresh ignored checkout-local directory, does not install macOS, and does not edit the checked-in or live EFI.** The generated result is a static validation candidate, not a proven bootable release.

There is an explicit remaining platform decision: the existing iMac17,1 profile predates Sequoia support and is intentionally not replaced. The compatibility gate is still closed. The owner can evaluate real hardware and any further authorized repairs independently, keeping the known Monterey EFI and recovery path separate.

## Generate the private candidate

Use Python 3.9+ on an ordinary repository checkout, not a mounted EFI/system partition. Obtain the official, fixed [OpenCore 1.0.8 RELEASE ZIP](https://github.com/acidanthera/OpenCorePkg/releases/tag/1.0.8) locally. The script does not fetch anything and rejects any other archive SHA-256 before reading it. It extracts only the verified matching host validator and, if explicitly chosen, the open-source HFS driver into a private staging directory.

```sh
python3 scripts/prepare_sequoia_candidate.py --opencore-archive /path/to/OpenCore-1.0.8-RELEASE.zip
```

The output is in `.sequoia-candidates/sequoia-direct-dp/EFI`. That directory is ignored by Git and contains the existing per-device configuration locally. Never force-add or share this directory. `CANDIDATE_REPORT.txt` is a non-sensitive summary. A directory carrying an `INCOMPLETE` marker must not be used. Choose a different `--name` for another candidate; no existing candidate is overwritten. If you need to use a private local copy of your configuration, `--private-config /path/to/private.plist` accepts a copy only if it matches this branch's baseline except for the four per-device values. It does not generate, change, or transfer your existing machine identity.

The optional `--wifi-archive /path/to/itlwm_v2.3.0_stable.kext.zip` uses the original [OpenIntelWireless 2.3.0 release](https://github.com/OpenIntelWireless/itlwm/releases/tag/v2.3.0), not an unofficial kext. Use Ethernet first if possible. The optional `--open-hfs` replaces the inherited, unverified-provenance HFS driver only in the generated copy with the exact open-source OpenHfsPlus from the verified OpenCore archive. The default keeps the original local HFS driver. OpenHfsPlus is known to be slower and has some documented fragmented-file limitations; it is not automatically better for every recovery image. See [Dortania's notes](https://dortania.github.io/OpenCore-Install-Guide/installer-guide/opencore-efi.html) and [upstream OpenHfsPlus issue](https://github.com/acidanthera/OpenCorePkg/pull/674).

The release validator is run automatically on the complete generated configuration. For another check using a locally extracted official validator:

```sh
python3 tests/sequoia_preflight.py --root .sequoia-candidates/sequoia-direct-dp --ocvalidate /path/to/ocvalidate
```

The static pass differs from boot readiness: the same invocation with `--require-ready` still returns 2.

## What the profile changes and why

### HD530 graphics

The exact bundled WhateverGreen release already includes its [Skylake-to-Kaby-Lake compatibility path](https://github.com/acidanthera/WhateverGreen/blob/1.7.1/WhateverGreen/kern_igfx.cpp), enabled on macOS 13 and newer. Its matching [Intel graphics manual](https://github.com/acidanthera/WhateverGreen/blob/1.7.1/Manual/FAQ.IntelHD.en.md#intel-uhd-graphics-610-650-kaby-lake-and-amber-lake-y-processors) documents the recommended desktop DisplayPort framebuffer (three DP connectors, 39MB total stolen memory) and matching desktop device selection. The target's original instructions specify at least 64MB pre-allocated graphics memory. The stage removes the previous Monterey-specific HDMI, obsolete HDMI2.0 userspace and manually reduced memory properties and retains the existing display/audio association. The official documentation states the old userspace HDMI timing patch is not implemented on macOS 11+. No new guessed connector bus IDs or security modifications are used.

This is a practical initial **direct DisplayPort** candidate; it is not laboratory proof that both physical ports, any particular DP-to-HDMI adapter, Metal, hardware decode or 4K/60 will work. Test direct DP first; verify the actual firmware memory prior to using the profile. Keep original Monterey display settings in main. The script rejects unknown/custom graphics entries rather than overwrite them.

### AC8265

The [official driver documentation](https://openintelwireless.github.io/itlwm/Installation.html) identifies `itlwm.kext` as an IOEthernet-based driver. The [hardware list](https://openintelwireless.github.io/itlwm/Compat.html) and exact [v2.3.0 source](https://github.com/OpenIntelWireless/itlwm/blob/4ac4c79bc7e34f8764038fc382630a29eb46213d/itlwm/hal_iwm/mac80211.cpp) include PCI 8086:24fd and AC8265 firmware selection. The stable release asset's metadata and x86-64 binary were independently inspected; dependencies are Apple IONetworkingFamily/IOPCIFamily/kernel APIs, not the incompatible AirportItlwm private wireless family. No post-release binary or proprietary OS system component is imported.

The optional stage validates its precise archive SHA-256 and the two expected members, preserves the executable exactly, and removes its original example network entries from the local plist (the [exact source](https://github.com/OpenIntelWireless/itlwm/blob/4ac4c79bc7e34f8764038fc382630a29eb46213d/itlwm/itlwm.cpp) explicitly permits absent WiFiConfig). It adds a Darwin 24-only configuration with the old AirportItlwm still bounded to Darwin 21. No saved SSID/password is requested, inherited from the examples, embedded, or exported. Use the upstream [HeliPort](https://github.com/OpenIntelWireless/HeliPort) as the intended client for explicitly chosen networks if testing the optional driver; no native macOS Wi-Fi menu, AirDrop, or Find My equivalence is promised. User reports about Sequoia are encouraging but not measurements on this exact unit. Keep Ethernet as the first test path.

The old Intel Bluetooth stack remains outside Darwin 24 because its official release predates the Sequoia source fix. No unofficial kernel extension or security relaxation is included.

### Platform and security boundary

Apple's [Sequoia support list](https://support.apple.com/en-in/120282) excludes the current iMac17,1 profile and this Lenovo. Comparing [Dortania's model table](https://dortania.github.io/OpenCore-Install-Guide/extras/smbios-support.html), the late-2018 Mac mini (Macmini8,1) has an integrated GPU and similar compact form factor, but its Coffee Lake CPU/GPU and power management differ; 2019 iMac models have different discrete graphics and display expectations. These are comparative references, not substitutable machine identities or validated profiles for this PC.

Changing a declared platform can alter power management, graphics behavior, Apple-account service association, updates and device identity. The four existing per-device values must not be reused as if they were a different Mac or copied from another system. This stage cannot decide that issue or make an unsupported Lenovo an Apple-supported device. It also does not change the baseline configured SIP value, SecureBootModel, or DmgLoading. The latter two are already non-hardened choices (Disabled / Any) in the inherited config; preserving them is not an endorsement of their security. No additional boot check bypass, disabling SIP, root-volume patch, or proprietary-OS modification is added.

## Exact validation scope

Both the default graphics + Ethernet candidate and the optional graphics + itlwm + verified OpenHfsPlus candidate were assembled on the host using the actual local matching release archives, then independently checked with the official OpenCore 1.0.8 validator. They had 34 / 36 EFI files, 14 / 15 kext bundles respectively, and both schemas passed. The original PlatformInfo, NVRAM, security, Booter, ACPI, all non-graphics properties and the USB map remain unchanged. The tool never writes to OS/firmware or makes network calls. No physical boot, sleep, video, USB, sound, actual Wi-Fi connection or performance benchmark was performed.

For any independently authorized real-device testing, retain the separate working copy and backup; do not use the source EFI as a first test target. Record symptoms without serials, UUIDs or account details. Follow the [hardware acceptance checklist](../MAINTENANCE.md) and keep the readiness status separate until those checks actually pass.
