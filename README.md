# ThinkCentre M910x Tiny · macOS Sequoia compatibility candidate

> **Research / preflight only — not boot-ready.** Target: macOS 15.8.5 (Darwin 24). The existing Monterey EFI is preserved in [main](https://github.com/praveenxsharma/ThinkCenter-M910x-Hackintosh/tree/main). Do not install this candidate over the working EFI or treat a passing static validator as proof of hardware compatibility.

## Exact machine

Lenovo ThinkCentre M910x Tiny · Core i5-6500T (Skylake, 4C/4T) · HD 530 graphics · 8GB DDR4 · Intel I219-LM GbE · Intel AC 8265 Wi-Fi/Bluetooth · Realtek ALC294 · 512GB SSD. These are the owner's documented specs, not an independently recorded hardware probe.

| Area | Sequoia candidate status |
|---|---|
| OpenCore 1.0.8 | Exact upstream binaries; official configuration validator passes |
| USB | Corrected existing 11-port map schema; real port discovery and sleep/wake unverified |
| Ethernet | Existing genuine IntelMausi retained; target OS connectivity not hardware-tested |
| Wi-Fi | Monterey-only AirportItlwm excluded on Darwin 24; Ethernet fallback |
| Bluetooth | Pre-Sequoia Intel Bluetooth stack excluded on Darwin 24; wired fallback |
| Platform identity | Existing iMac17,1 profile remains unsupported by macOS 15 |
| HD 530 Metal acceleration | Native Skylake stack unavailable after Monterey; unresolved |
| Hardware/runtime | No real boot, stability, acceleration, codec or performance checks yet |

## What changed

- Corrected four issues detected by the official OpenCore 1.0.8 validator.
- Restricted incompatible Wi-Fi and earlier Bluetooth drivers without changing the machine identity or boot-security settings.
- Fixed the USBToolBox map's bundle dependency and merge-property shape; all original port indices and types were kept.
- Byte-verified the existing 13 executable kexts against named upstream releases, and recorded the complete EFI asset inventory.
- Added portable static checks and an explicitly blocked readiness gate.

See [compatibility research](docs/SEQUOIA_COMPATIBILITY.md), [maintenance and acceptance](MAINTENANCE.md), and [asset provenance](docs/efi-assets.json).

## Validate offline

Python 3.9+ and Bash. These checks do not download, install, or boot an operating system.

```sh
bash tests/test_task1_binaries.sh
bash tests/test_task2_acpi.sh
bash tests/test_task3_kexts.sh
python3 tests/validate_config.py
python3 -m unittest discover -s tests -p 'test_sequoia*.py'
python3 tests/sequoia_preflight.py
```

For the official schema check, use the checksum-verified 1.0.8 validator from the [OpenCore release](https://github.com/acidanthera/OpenCorePkg/releases/tag/1.0.8):

```sh
python3 tests/sequoia_preflight.py --ocvalidate /path/to/official/ocvalidate
```

Appending `--require-ready` intentionally exits **2** while unresolved compatibility blockers remain. A zero status without that flag means only static checks passed, not that the installer or OS can boot.

## Credits

Existing project contributors, [Acidanthera](https://github.com/acidanthera) (OpenCore, Lilu, VirtualSMC, WhateverGreen, AppleALC, IntelMausi, NVMeFix), [OpenIntelWireless](https://github.com/OpenIntelWireless), [USBToolBox](https://github.com/USBToolBox), and [Dortania](https://dortania.github.io/). No new vendor binaries, Apple system files or third-party premade EFI downloads were added. Their original license terms apply.
