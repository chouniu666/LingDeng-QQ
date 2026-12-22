#!/usr/bin/env bash
# Build locally for personal use. Provide the matching Tencent amd64 DEB.
set -euo pipefail
umask 077
deb=$(realpath "${1:?Pass the official Linux QQ amd64 deb path}")
test -f "$deb"
cd "$(dirname "$0")"
source ./release.conf
[[ "$(uname -m)" == x86_64 ]]
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
echo "$QQ_SHA256  $deb" | sha256sum -c -
base="https://github.com/RinkaSK/NeroNet/releases/download/v$VERSION"
d=$(mktemp -d "${TMPDIR:-/tmp}/neronet.XXXXXXXX")
echo "Private build directory: $d"
cd "$d"
fetch() {
  curl --proto '=https' --connect-timeout 20 --max-time 480 --retry 3 -fsSL "$base/$1" -o "$1"
  echo "$2  $1" | sha256sum -c -
}
zip=NeroNet-$VERSION-docker.zip
tgz=NeroNet-$VERSION-linux-x64-with-node.tar.gz
fetch "$zip" "$DOCKER_SHA256"
fetch "$tgz" "$LINUX_SHA256"
unzip -q "$zip"
tar -xzf "$tgz" --no-same-owner
mv "NeroNet-$VERSION-linux-x64-with-node" "NeroNet-$VERSION-docker/NeroNet"
cd "NeroNet-$VERSION-docker"
# TAR restores directory modes through the caller's umask. The package must be readable by UID 1000.
chmod -R a+rX NeroNet
(cd NeroNet && sha256sum -c --quiet SHA256SUMS.txt)
cp "$deb" qq.deb
docker build -t "neronet:$VERSION" .
docker run --rm --network none --entrypoint dpkg-query "neronet:$VERSION" -W linuxqq | grep -F "$QQ_VERSION"
echo "Image verified. Private staging files: $d"
