#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
w=websockets-15.0.1-py3-none-any.whl
cache=/mnt/user/appdata/neronet/.qqdeps
mkdir -p "$cache"
if [[ ! -s "$cache/$w" ]]; then
  url=$(curl -fsSL https://pypi.org/pypi/websockets/15.0.1/json | jq -er --arg w "$w" '.urls[]|select(.filename==$w)|.url')
  curl --proto '=https' -fsSL "$url" -o "$cache/$w"
fi
echo 'f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f'"  $cache/$w" | sha256sum -c -
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp -R panel qqdesk runtime "$cache/$w" "$tmp/"
docker build --network none -t local/neronet-slots:2.3.2 -f "$tmp/runtime/Dockerfile" "$tmp"
docker build --network none -t local/qqdesk:1 -f "$tmp/qqdesk/Dockerfile" "$tmp"
docker build --network none -t local/qqdesk-panel:2.3.2 -f "$tmp/panel/Dockerfile" "$tmp"
