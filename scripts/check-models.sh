#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if command -v sha256sum >/dev/null; then sha256sum -c models.sha256; else shasum -a 256 -c models.sha256; fi
