#!/bin/sh
set -eu
cd "$(dirname "$0")"
target=vendor/fgo-stat-exporter
rev=39f4e5ff71d63625608b7c6b3745590520063c24
if [ -e "$target" ]; then
    echo "Existing $target left untouched. Check the revision and local changes." >&2
    exit 1
fi
mkdir -p vendor
git init -q "$target"
git -C "$target" fetch --depth 1 https://github.com/ayamedog/fgo-stat-exporter.git "$rev"
git -C "$target" -c core.autocrlf=false checkout --detach "$rev"
# Upstream tracks a mixture of LF and CRLF. Normalize only the five patch targets.
for file in $(sed -n 's|^+++ b/||p' patches/exporter.patch); do
    sed -i 's/\r$//' "$target/$file"
done
git -C "$target" apply --unidiff-zero --check ../../patches/exporter.patch
git -C "$target" apply --unidiff-zero ../../patches/exporter.patch
mkdir -p vendor/fgo-resources/capture-public
cp app/sites/qsnnn-connect/strength/catalog.json vendor/fgo-resources/capture-public/catalog.json
