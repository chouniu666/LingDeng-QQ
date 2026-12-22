#!/usr/bin/env bash
# First install only. Fail closed on any existing account settings.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
bot=${1:?supply the bot QQ number}
owner=${2:?supply the single authorized sender}
[[ "$bot" =~ ^[1-9][0-9]{4,11}$ && "$owner" =~ ^[1-9][0-9]{4,11}$ && "$bot" != "$owner" ]]
data=/mnt/user/appdata/neronet/data
hermes=/mnt/user/appdata/hermes/clean/data
config="$data/bot/config/onebot_$bot.json"
secret="$hermes/neronet-local.json"
binding="$data/bot/account-binding.json"
actions="$data/bot/config/neronet-actions.json"
[[ ! -e "$binding" && ! -e "$actions" ]]
[[ -d "$hermes/plugins" && ! -e "$config" && ! -e "$secret" && ! -e "$hermes/plugins/neronet" ]]
mkdir -p "$data/bot/config"
jq -n --arg b "$bot" '{uin:$b,enrolledPid:null}' > "$binding"
printf '%s\n' '{"profiles":["group-admin","group-dismiss"],"extraActions":[]}' > "$actions"
chown 1000:1000 "$binding" "$actions"
head -c 32 /dev/urandom | sha256sum | cut -d' ' -f1 | jq -R --arg bot "$bot" --arg owner "$owner" \
  '{token:.,bind:"172.23.0.1",peer:"172.23.0.2",port:16301,bot:$bot,owner:$owner}' > "$secret"
jq '{mode:"snapshot",networks:{httpServers:[],httpClients:[],wsServers:[],wsClients:[
  {name:"hermes",enabled:true,url:("ws://"+.bind+":"+(.port|tostring)+"/onebot"),
   role:"Universal",accessToken:.token,messageFormat:"array",reportSelfMessage:false,reconnectIntervalMs:5000,
   actionPolicy:{allow:{get_group_list:{params:"none"},get_group_member_list:{},send_private_msg:{userIds:[(.owner|tonumber)],textOnly:true}}}}
  ]},statusCommand:{enabled:false,swallow:true,cooldownSeconds:5,trigger:"#status"},notifications:{channelIds:[]}}' "$secret" > "$config"
chown 1000:1000 "$data" "$data/bot" "$data/bot/config" "$config"
chmod 700 "$data" "$data/bot" "$data/bot/config"
cp -R neronet "$hermes/plugins/"
chown -R 99:100 "$hermes/plugins/neronet" "$secret"
docker exec -u 99:100 -e HOME=/opt/data -w /opt/hermes hermes hermes plugins enable neronet
