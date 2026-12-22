#!/usr/bin/env bash
# Fresh installations only, after configure-qqdesk.sh and setting the primary dashboard password.
set -euo pipefail
umask 077
D=/mnt/user/appdata/neronet
S="$D/secondary"
I="$D/qqdesk/config/identity.json"
J="$S/qqdesk/config/identity.json"
C="$S/data/bot/config"
main=$(jq -er .bot "$I")
other=$1
[[ "$main" =~ ^[1-9][0-9]{4,10}$ && "$other" =~ ^[1-9][0-9]{4,10}$ && "$main" != "$other" ]]
[[ ! -e "$J" && ! -e "$S/data/bot" && ! -e "$S/qqdesk/state/desk.db" ]]
jq -e --arg n "$other" '.owner!=$n' "$I" >/dev/null
jq -e --arg n "$other" '.bots|index($n)==null' "$D/control/registry.json" >/dev/null
[[ -s "$D/data/bot/config/webui.json" && -s "$D/data/bot/config/consent.json" ]]
install -d -o 1001 -g 1001 -m 700 "$S/data" "$S/data/bot" "$C" "$S/data/home"
install -d -o 1000 -g 1001 -m 770 "$S/control"
install -d -o 1000 -g 1000 -m 700 "$S/qqdesk/config" "$S/qqdesk/state"
for f in consent.json webui.json; do
  install -o 1001 -g 1001 -m 600 "$D/data/bot/config/$f" "$C/$f"
done
jq -n --arg n "$other" '{uin:$n,enrolledPid:null}' > "$S/data/bot/account-binding.json"
jq '.webuiHost="172.23.0.2"|.webuiPort=5101' "$D/data/bot/config/runtime.json" > "$C/runtime.json"
echo '{"profiles":["group-admin"],"extraActions":["get_group_share_link","get_group_msg_history","get_stranger_info","qqdesk_recall_ad"]}' > "$C/neronet-actions.json"
openssl rand -hex 32 |jq -R --slurpfile i "$I" --arg n "$other" '{owner:$i[0].owner,bot:$n,token:.,hermes:"disabled"}' > "$J"
jq --slurpfile j "$J" '.networks.wsClients |= map(select(.name=="qqdesk") | .url="ws://172.23.0.3:16312/onebot" | .accessToken=$j[0].token)' \
  "$D/data/bot/config/onebot_$main.json" > "$C/onebot_$other.json"
chown 1000:1000 "$J"
chown 1001:1001 "$S/data/bot/account-binding.json" "$C/"*.json
echo "Secondary account registered, client stays off."
