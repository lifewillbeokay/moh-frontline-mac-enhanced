#!/bin/bash
# Build the LLVM pass with the very same LLVM used to compile the game.
set -euo pipefail
cd "$(dirname "$0")/.."
ll="${FRONTLINE_LLVM:-/opt/homebrew/opt/llvm}/bin"
if [[ ! -x "$ll/llvm-config" ]]; then
    echo "Install Homebrew LLVM (brew install llvm) for persistent campaign saves." >&2
    exit 1
fi
out=.build/state-compiler.dylib
if [[ ! -f $out || apple/StateCompiler.hpp -nt $out || "$ll/clang++" -nt $out || "$0" -nt $out ]]; then
    "$ll/clang++" $("$ll/llvm-config" --cxxflags) -O2 -std=c++20 -dynamiclib \
        -x c++ apple/StateCompiler.hpp -o "$out.tmp" $("$ll/llvm-config" --ldflags --libs)
    mv "$out.tmp" "$out"
fi
