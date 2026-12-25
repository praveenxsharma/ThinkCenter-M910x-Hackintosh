# Maintenance · Sequoia preflight branch

## Status and safety

This branch houses compatibility research, concrete static EFI corrections, and an isolated [local candidate generator](docs/LOCAL_CANDIDATE.md), not a bootable macOS 15 release. Keep the known Monterey configuration on `main` intact. The original user-provided serial, ROM, UUID and board values are deliberately unchanged and are not included in logs, research documents, or copied from community projects. Treat such values as sensitive, even if they already appear in the existing public history. Do not share a personal EFI configuration as a generic download.

The source of truth is the checked-in EFI and `docs/efi-assets.json`. The historical Monterey-specific download/build scripts remain on main. The corresponding Sequoia entry points intentionally stop without writing, downloading or generating anything; this branch is preflight-only. The inherited installation guide describes Monterey, not this candidate. No dependency update should silently overwrite the curated map, identity, or security settings.

## Reproduce static validation

1. Use a clean checkout of the exact candidate. Run all four baseline checks and the new unittest suite listed in [README](README.md).
2. The upstream OpenCore 1.0.8 release ZIP SHA-256 is recorded in `docs/efi-assets.json`; verify that the matching release's validator is in use. Run the preflight with `--ocvalidate`. It must succeed without config/schema warnings.
3. The preflight checks the hashes, paths, PE x86-64/Mach-O architecture, ACPI checksums, kernel bounds and load ordering of dependencies, and map schema. Use the local candidate guide for the direct-DP and optional Intel Wi-Fi variants; the original EFI never needs editing by that tool. It is read-only. `--require-ready` still exits 2 because required hardware checks are unresolved.
4. If a future upstream driver changes, review its release source, license and OS/API compatibility; compare the new archive files to their published digest where available. Review its added dependencies and load order, change only the intended pinned files and manifest, rerun the validation suite and record exact file provenance. Avoid unofficial builds.
5. For an OpenCore update, schema and validator must match the exact bootloader version. Review the official reference and diff before changing keys; no broad regeneration or changes to personal identifiers.

## Hardware acceptance criteria (not performed)

If a supported, authorized compatibility route becomes available, verify it using a separately backed-up test environment before replacing anything. Do not use the working main disk as a first test target.

- Repeatable boot and shutdown; no crashes or stalled startup; recovery and rollback remain available.
- Metal hardware acceleration, stable DisplayPort outputs, resolution and refresh rate, hardware video decode, no black screen or corruption.
- Ethernet connectivity and sleep/wake reconnect; if Wi-Fi/Bluetooth later have verified compatible builds, confirm reconnect, throughput and pairing on the exact AC8265 device.
- Test USB 2 and 3 devices across every physical port; confirm the internal Bluetooth connector and all paired port positions against observed hardware (not generic mappings).
- Test onboard speaker, front analog jack and display audio separately; SSD health and disk I/O; power management, idle temperatures and sleep/wake.
- Measure boot time, idle RAM and swap, browser scrolling responsiveness, video playback CPU/frame drops, and power/sleep behavior against the user's Monterey baseline. Test after background indexing settles. 8GB and a 4C/4T low-power CPU may have less multitasking headroom; 16GB is preferable, not mandatory or proof of speed.
- Keep a clear observed/pass/fail record of the exact machine, firmware, source and OS revision without exposing private identifiers. Only remove the readiness blocker based on confirmed evidence, not another person's screenshot.

## Rollback

No live system or `main` change was made. The original firmware, recovery path and disk remain untouched. Preserve a separate backup of the working EFI and data outside this repository; the base revision `bba6687a5c98d5060793a8d2be72f87efe9d6f24` is the known repository recovery reference. Never overwrite the working EFI with this candidate. If already assessing another configuration and it fails, use your existing known-working recovery method; avoid changes that cannot be recovered. OS downgrade is not a simple in-place operation, as noted in the [OCLP FAQ](https://dortania.github.io/OpenCore-Legacy-Patcher/FAQ.html).
