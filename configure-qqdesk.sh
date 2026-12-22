#!/usr/bin/env bash
# Run as root on the Unraid host. Doesn't start services or enroll any group.
set -euo pipefail
umask 077
D=/mnt/user/appdata/neronet
H=/mnt/user/appdata/hermes/clean/data
P=/boot/config/plugins/compose.manager/projects/neronet
C="$D/qqdesk/config"
I="$C/identity.json"
L="$H/neronet-local.json"
bot=$(jq -er .bot "$L")
[[ "$bot" =~ ^[1-9][0-9]{4,11}$ ]]
Q="$D/data/bot/config/onebot_$bot.json"
R="$D/data/bot/config/neronet-actions.json"
test -f "$Q"
test -f "$R"
test -f "$P/docker-compose.yml"
jq -e '[.networks.wsClients[] | select(.name=="hermes" and .enabled)] | length==1' "$Q" >/dev/null
docker image inspect local/qqdesk:1 local/qqdesk-panel:2.3.2 >/dev/null
docker compose -f docker-compose.yml config --quiet
backup=$(mktemp -d "$D/.pre-qqdesk-XXXXXXXX")
echo "backup=$backup"
cp -a "$Q" "$R" "$P/docker-compose.yml" "$H/plugins/neronet" "$backup/"
install -d -o 1000 -g 1000 -m 700 "$C" "$D/qqdesk/state"
if [[ ! -f "$I" ]]; then
  [[ ! -e "$H/qqdesk-local.key" ]]
  for i in 1 2; do openssl rand -hex 32; done |
    jq -Rs --slurpfile l "$L" 'split("\n") | {bot:$l[0].bot,owner:$l[0].owner,token:.[0],hermes:.[1]}' > "$I.new"
  mv "$I.new" "$I"
fi
jq -e --arg b "$bot" '.bot==$b and (.bot!=.owner) and ([.hermes,.token]|unique|length==2) and ([.hermes,.token]|all(length==64))' "$I" >/dev/null
docker exec -i -u 99:100 hermes /opt/hermes/.venv/bin/python - <<'PY' > "$C/model.json.new"
from dotenv import dotenv_values
import yaml,pathlib,json
m=yaml.safe_load(pathlib.Path('/opt/data/config.yaml').read_text())['model']
assert m['base_url'].rstrip('/')=='http://192.0.2.10:3000/v1' and m['api_mode']=='chat_completions' and m['default'].startswith('gpt-')
k=dotenv_values('/opt/data/.env')[m['key_env']]
assert k
print(json.dumps(dict(model=m['default'],key=k)))
PY
mv "$C/model.json.new" "$C/model.json"
chown 1000:1000 "$I" "$C/model.json"
chmod 600 "$I" "$C/model.json"
jq -r '.hermes' "$I" > "$H/qqdesk-local.key.new"
chown 99:100 "$H/qqdesk-local.key.new"
mv "$H/qqdesk-local.key.new" "$H/qqdesk-local.key"
jq --slurpfile d "$I" '
 .networks.wsClients |= (map(select(.name!="qqdesk") |
    if .name=="hermes" then del(.actionPolicy.allow.send_group_msg) else . end) +
  [{name:"qqdesk",enabled:true,url:"ws://172.23.0.3:16302/onebot",role:"Universal",
    accessToken:$d[0].token,messageFormat:"array",reportSelfMessage:false,reconnectIntervalMs:5000,
    actionPolicy:{allow:{get_group_list:{},get_group_member_list:{},get_group_share_link:{},get_group_msg_history:{},get_stranger_info:{},qqdesk_recall_ad:{},
      send_group_msg:{},send_private_msg:{},get_image:{},get_record:{},fetch_ptt_text:{},set_group_ban:{},set_group_whole_ban:{},
      set_group_name:{},set_group_admin:{},set_group_card:{},set_group_kick:{},set_group_special_title:{},set_group_leave:{}}}}])' "$Q" > "$Q.new"
jq '.profiles = ((.profiles+["group-admin"])|unique) | .extraActions = ((.extraActions+["get_group_share_link","get_group_msg_history","get_stranger_info","get_image","get_record","fetch_ptt_text","qqdesk_recall_ad"])|unique)' "$R" > "$R.new"
for f in "$Q" "$R"; do
  jq -e 'type=="object"' "$f.new" >/dev/null
  chown 1000:1000 "$f.new"
  chmod 600 "$f.new"
  mv "$f.new" "$f"
done
if [[ ! -d "$D/secondary/data" ]]; then
  install -d -m 700 -o 1001 -g 1001 "$D/secondary/data"
  install -d -m 770 -o 1000 -g 1001 "$D/secondary/control"
  install -d -m 700 -o 1000 -g 1000 "$D/secondary/qqdesk/config" "$D/secondary/qqdesk/state"
fi
if [[ ! -e "$D/control" ]]; then install -d -o 1000 -g 1000 -m 700 "$D/control"; fi
if [[ ! -e "$D/control/registry.json" ]]; then
  jq -n --arg bot "$bot" '{active:$bot,bots:[$bot]}' > "$D/control/registry.json.new"
  chown 1000:1000 "$D/control/registry.json.new"
  mv "$D/control/registry.json.new" "$D/control/registry.json"
fi
install -m 600 docker-compose.yml "$P/docker-compose.yml"
