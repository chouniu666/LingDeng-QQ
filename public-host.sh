#!/usr/bin/env bash
# Run once on a clean source tree before building the local images.
set -euo pipefail
cd "$(dirname "$0")"
ip=$1
if [[ ! "$ip" =~ ^(10\.[0-9]{1,3}|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}$ ]]; then
    echo "请输入 Unraid 的局域网 IPv4 地址。" >&2
    exit 1
fi
IFS=. read -r -a parts <<< "$ip"
for n in "${parts[@]}"; do
    [[ "$n" =~ ^(0|[1-9][0-9]{0,2})$ ]] && ((10#$n <= 255)) || exit 1
done
grep -qF '192.0.2.10' docker-compose.yml || {
    echo "请在全新的公开版源码目录运行。" >&2
    exit 1
}
# Only the distributed source paths. Leave runtime files and login state alone.
escaped=$(printf '%s' "$ip" | sed 's/\./\\\\./g')
for f in docker-compose.yml configure-qqdesk.sh *.cmd secondary.sh neronet/__init__.py neronet/skills/qq-bot/SKILL.md panel/nginx.conf qqdesk/*.py test_companion.py README.md QQ群管理.md; do
    sed -i -e "s/192\\.0\\.2\\.10/$ip/g" -e "s/192\\\\\\.0\\\\\\.2\\\\\\.10/$escaped/g" "$f"
done
grep -Fq "$(printf '%s' "$ip" | sed 's/\./\\./g')" panel/nginx.conf
printf '已写入 %s。请核对模型服务、Hermes 路径与网段，再进行本机构建。\n' "$ip"
