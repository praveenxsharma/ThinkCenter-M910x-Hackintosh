#!/usr/bin/env python3
"""This Sequoia research branch intentionally provides no installer/generator.

The historical Monterey implementation remains on main. Use the read-only
checks in README.md and MAINTENANCE.md; this entry point never writes an EFI.
"""
if __name__ == "__main__":
    import sys
    print("Sequoia preflight only; no generator is enabled. See MAINTENANCE.md.", file=sys.stderr)
    sys.exit(2)
