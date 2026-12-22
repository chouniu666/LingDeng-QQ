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
p=pillow-13.0.0-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
if [[ ! -s "$cache/$p" ]]; then
  url=$(curl --proto '=https' --retry 2 -fsSL https://pypi.org/pypi/pillow/13.0.0/json | jq -er --arg p "$p" '.urls[]|select(.filename==$p)|.url')
  curl --proto '=https' --retry 2 -fsSL "$url" -o "$cache/$p"
fi
echo '5f56499c1a74d2b862beb0c33b8016f99d095858455df9d21583bbbc1c15b582'"  $cache/$p" | sha256sum -c -
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp -R panel qqdesk runtime "$cache/$w" "$cache/$p" "$tmp/"
docker build --network none -t local/neronet-slots:2.3.2 -f "$tmp/runtime/Dockerfile" "$tmp"
docker build --network none -t local/qqdesk:1 -f "$tmp/qqdesk/Dockerfile" "$tmp"
docker build --network none -t local/qqdesk-panel:2.3.2 -f "$tmp/panel/Dockerfile" "$tmp"
