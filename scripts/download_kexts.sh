#!/bin/bash
# This Sequoia research branch is explicitly not a boot-ready release.
# The original Monterey downloader remains in the main branch.
printf '%s\n' 'Sequoia preflight only; no downloader is enabled. See MAINTENANCE.md.' >&2
exit 2
