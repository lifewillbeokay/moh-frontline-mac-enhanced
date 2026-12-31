#!/bin/bash
# Private Apple silicon build. Prepared data is shared by both local apps.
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
for edition in Enhanced Classic; do
    name="Frontline $edition"
    app=".build/$name.app"
    rm -rf "$app"
    ditto ".build/mac/apps/macos/Frontline Rewritten.app" "$app"
    # The upstream post-build copy runs only if Swift relinks. A change to
    # game code alone can otherwise leave a stale module in both apps.
    module="$app/Contents/Frameworks/FrontlineGame.so"
    cp .build/mac/game/FrontlineGame.so "$module"
    codesign --force --sign - "$module"
    info="$app/Contents/Info.plist"
    cp apple/Frontline.icns "$app/Contents/Resources/AppIcon.icns"
    mv "$app/Contents/MacOS/Frontline Rewritten" "$app/Contents/MacOS/$name"
    plutil -insert PreparedDisc -string "$disc_key" "$info"
    plutil -replace CFBundleExecutable -string "$name" "$info"
    plutil -replace CFBundleName -string "$name" "$info"
    plutil -replace CFBundleIdentifier -string "io.github.lifewillbeokay.Frontline$edition" "$info"
    codesign --force -s - "$app"
    codesign --verify --deep --strict "$app"
    # Replace only our own local build of this edition.
    if [[ -e "$name.app" || -L "$name.app" ]]; then
        prior_id=$(plutil -extract CFBundleIdentifier raw -o - "$name.app/Contents/Info.plist" 2>/dev/null || true)
        if [[ -L "$name.app" || "$prior_id" != "io.github.lifewillbeokay.Frontline$edition" ]]; then
            echo "Move the unrelated $name.app out of this folder and rerun." >&2
            exit 1
        fi
        mv "$name.app" ".build/previous-$edition-$$.app"
    fi
    mv "$app" "$name.app"
    rm -rf ".build/previous-$edition-$$.app"
    echo "Built $name.app"
done
