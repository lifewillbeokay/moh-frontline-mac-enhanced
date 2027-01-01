#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="Frontline Enhanced.app"
if (( $# > 1 )) || [[ $# == 1 && "$1" != --classic ]]; then
    echo "Usage: ./scripts/run.sh [--classic]" >&2
    exit 2
fi
if [[ ! -d "$app" ]]; then
    echo "First build from your own disc with ./scripts/build.sh /path/to/disc.ciso" >&2
    exit 1
fi
if (( $# )); then
    open "$PWD/$app" --args "$@"
else
    open "$PWD/$app"
fi
