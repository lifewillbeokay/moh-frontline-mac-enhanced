#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
    --classic) app="Frontline Classic.app" ;;
    "") app="Frontline Enhanced.app" ;;
    *) echo "Usage: ./scripts/run.sh [--classic]" >&2; exit 2 ;;
esac
if [[ ! -d "$app" ]]; then
    echo "First build from your own disc with ./scripts/build.sh /path/to/disc.ciso" >&2
    exit 1
fi
open "$PWD/$app"
