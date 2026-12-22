#!/usr/bin/env bash
# One-time consolidation of the old optional second Compose pair. No QQ sign-in is performed.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
D=/mnt/user/appdata/neronet
S="$D/secondary"
P=/boot/config/plugins/compose.manager/projects/neronet
I="$D/qqdesk/config/identity.json"
J="$S/qqdesk/config/identity.json"
C="$S/data/bot/config"
main=$(jq -er .bot "$I")
other=$(jq -er .bot "$J")
[[ "$main" =~ ^[1-9][0-9]{4,10}$ && "$other" =~ ^[1-9][0-9]{4,10}$ && "$main" != "$other" ]]
[[ ! -e "$D/control/registry.json" && -d "$S/data" && ! -L "$S/data" ]]
for name in neronet-secondary qqdesk-secondary; do
  [[ $(docker inspect -f '{{.State.Status}}' "$name") == exited ]]
  docker inspect "$name" | jq -e '.[0] | .Config.Labels["com.docker.compose.project"]=="neronet" and
    (.Mounts|all(.Type=="bind" and (.Source|startswith("/mnt/user/appdata/neronet/"))))' >/dev/null
done
for c in "$D/control" "$S/control"; do
  [[ -d "$c" && ! -e "$c/request.json" && ! -e "$c/working.json" && ! -e "$c/running" ]]
done
Q="$C/onebot_$other.json"
jq -e --arg b "$main" '.uin==$b' "$D/data/bot/account-binding.json" >/dev/null
jq -e --arg b "$other" '.uin==$b' "$S/data/bot/account-binding.json" >/dev/null
jq -e --slurpfile id "$J" '(.networks.wsClients|length)==1 and
 .networks.wsClients[0].name=="qqdesk" and .networks.wsClients[0].accessToken==$id[0].token' "$Q" >/dev/null
docker compose config --quiet
docker image inspect local/neronet-slots:2.3.2 local/qqdesk:1 local/qqdesk-panel:2.3.2 >/dev/null
backup=$(mktemp -d "$D/.previous-pair-XXXXXXXX")
echo "backup=$backup"
cp -a "$P/docker-compose.yml" "$D/deploy/runtime" "$Q" "$C/runtime.json" "$S/control" "$backup/"
jq '.networks.wsClients[0].url="ws://172.23.0.3:16312/onebot"' "$Q" > "$Q.new"
jq '.webuiHost="172.23.0.2"|.webuiPort=5101' "$C/runtime.json" > "$C/runtime.json.new"
jq -n --arg n "$main" '{active:$n,bots:[$n]}' > "$D/control/registry.json.new"
chown 1000:1000 "$D/control/registry.json.new"
docker rm neronet-secondary qqdesk-secondary
mv "$Q.new" "$Q"
mv "$C/runtime.json.new" "$C/runtime.json"
chown -hR 1001:1001 "$S/data"
chmod 700 "$S/data"
chown 1000:1001 "$S/control"
chmod 770 "$S/control"
mv "$D/control/registry.json.new" "$D/control/registry.json"
install -m 600 docker-compose.yml "$P/docker-compose.yml"
echo "Both bot profiles retained. Start the three shared services to finish."
