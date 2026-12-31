#!/bin/sh
# Builds the browser version into web/site/, ready to upload as it is.
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH" BLOOD_CC="${BLOOD_CC:-clang-21}"
blood build umoria_web --target wasm32-unknown-unknown --emit cdylib -o web/site/umoria.wasm
cp assets/*.rgba web/site/
git ls-files -co --exclude-standard | tar -czf web/site/source.tar.gz -T -
