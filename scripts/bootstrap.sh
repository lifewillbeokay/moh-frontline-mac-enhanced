#!/bin/bash
# Fetch the reviewed Apple platform and its exact source dependency into a private work tree.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build
base=.build/upstream
ref=5ca3f6afdb80f3cd696253ef735341c981674c01
sub=f26b90ca224cbb20a7f078b446df87c2c283a5ff
if [[ ! -d "$base/.git" ]]; then
  git clone --depth=1 --branch v2.0.0 https://github.com/chocoguy/FrontlineRewritten.git "$base"
fi
test "$(git -C "$base" rev-parse HEAD)" = "$ref" || { echo "Unexpected Apple runtime revision" >&2; exit 1; }
if [[ ! -e "$base/FrontlineDecompiled/.git" ]]; then
  git -C "$base" submodule update --init --depth=1 FrontlineDecompiled
fi
test "$(git -C "$base/FrontlineDecompiled" rev-parse HEAD)" = "$sub" || { echo "Unexpected game code revision" >&2; exit 1; }
