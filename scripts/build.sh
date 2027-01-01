#!/bin/bash
# One Apple silicon app, with Enhanced and Classic profiles.
set -euo pipefail
if [[ $# == 1 && "$1" != /* ]]; then
    set -- "$PWD/$1"
fi
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 ]]; then
    echo "Run on an Apple silicon Mac from a native shell." >&2
    exit 1
fi
if (( $# > 1 )) || [[ $# == 0 && ! -f .build/local/prepared.json ]]; then
    echo "Usage: ./scripts/build.sh /path/to/US-disc.ciso (omit path on rebuild)" >&2
    exit 2
fi
if [[ $# == 1 && ! -f "$1" ]]; then
    echo "Expected a disc image file." >&2
    exit 2
fi
./scripts/bootstrap.sh
if [[ $# == 1 ]]; then
    python3 .build/upstream/tools/tvos/port prepare --platform macos \
        --work-dir "$PWD/.build/local" --disc "$1"
fi
python3 scripts/verify.py
python3 scripts/caption_pack.py
python3 scripts/overlay.py
cmake -S .build/src -B .build/mac -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 \
    -DFRONTLINE_VERSION=0.1.0 -DFRONTLINE_BUNDLE_ID=io.github.lifewillbeokay.FrontlineEnhanced \
    -DFRONTLINE_EXTRACTED_DIR="$PWD/.build/local/include"
cmake --build .build/mac --target FrontlineMac frontline_headless -j "${JOBS:-5}"
disc_key=$(python3 scripts/stage.py)
name="Frontline Enhanced"
output="$name.app"
identifier="io.github.lifewillbeokay.FrontlineEnhanced"
if [[ -e "$output" || -L "$output" ]]; then
    prior_id=$(plutil -extract CFBundleIdentifier raw -o - "$output/Contents/Info.plist" 2>/dev/null || true)
    if [[ -L "$output" || "$prior_id" != "$identifier" ]]; then
        echo "Move the unrelated $output out of this folder and rerun." >&2
        exit 1
    fi
fi

# Finish the entire signed bundle before replacing the installed build.
work=$(mktemp -d .build/package.XXXXXX)
app="$work/$name.app"
ditto ".build/mac/apps/macos/Frontline Rewritten.app" "$app"
# A game-only change does not trigger the upstream Swift post-build copy.
module="$app/Contents/Frameworks/FrontlineGame.so"
cp .build/mac/game/FrontlineGame.so "$module"
codesign --force --sign - "$module"
info="$app/Contents/Info.plist"
cp apple/Frontline.icns "$app/Contents/Resources/AppIcon.icns"
mv "$app/Contents/MacOS/Frontline Rewritten" "$app/Contents/MacOS/$name"
plutil -insert PreparedDisc -string "$disc_key" "$info"
plutil -replace CFBundleExecutable -string "$name" "$info"
plutil -replace CFBundleName -string "$name" "$info"
plutil -replace CFBundleIdentifier -string "$identifier" "$info"
plutil -replace NSDocumentsFolderUsageDescription -string \
    "Frontline needs to open the disc or memory card folder you selected in Documents." "$info"

# Some local builds wrote persistent states tied to the exact executable
# and game module. Preserve that pair for playback, without copying saves.
reader=Contents/PlugIns/Campaign.bundle
if [[ -d "$output/$reader" ]]; then
    codesign --verify --deep --strict "$output/$reader"
    ditto "$output/$reader" "$app/$reader"
elif [[ -d "$output" ]] && [[ $(plutil -extract FEPrivateStates raw -o - "$output/Contents/Info.plist" 2>/dev/null || true) == true ]]; then
    codesign --verify --deep --strict "$output"
    ditto "$output" "$app/$reader"
    plutil -replace CFBundlePackageType -string BNDL "$app/$reader/Contents/Info.plist"
    codesign --force --sign - "$app/$reader"
fi
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
if [[ -d "$output" ]]; then mv "$output" "$work/previous"; fi
if ! mv "$app" "$output"; then
    if [[ -d "$work/previous" ]]; then mv "$work/previous" "$output"; fi
    exit 1
fi
rm -rf "$work"
echo "Built $output"
