#!/bin/sh
# Build Paper OTP's page, which .github/workflows/site.yml puts on GitHub Pages.
#   sh site/build.sh <out dir> [site url]
set -eu
out=${1:?usage: build.sh <out dir> [site url]}
url=${2:-https://natethesage.github.io/Paper}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
for f in style.css copy.js pattern.svg jetbrains-mono.woff2 JetBrainsMono-OFL.txt; do
  cp "$here/$f" "$out/$f"
done
cp "$here/../assets/logo.svg" "$here/../assets/social-preview.png" "$out/"
sed "s#@URL@#${url%/}#g" "$here/index.html" > "$out/index.html"
