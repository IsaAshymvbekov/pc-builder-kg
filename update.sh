#!/usr/bin/env bash
# Свежая версия с GitHub поверх этой папки. Git не нужен, .env и база не затрагиваются.
set -euo pipefail
cd "$(dirname "$0")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
curl -fL https://github.com/IsaAshymvbekov/pc-builder-kg/archive/refs/heads/main.tar.gz -o "$tmp/new.tar.gz"
mkdir "$tmp/new"
tar xzf "$tmp/new.tar.gz" -C "$tmp/new" --strip-components=1
cp -R "$tmp/new/." .
exec bash start.sh
