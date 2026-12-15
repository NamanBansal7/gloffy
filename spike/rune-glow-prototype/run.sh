#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset LC_ALL
export LC_CTYPE=C.UTF-8
exec cargo run --offline --locked --release
