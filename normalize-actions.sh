#!/usr/bin/env bash
# NeroNet 2.3.2 accepts these three actions only through group-notice.
set -euo pipefail
umask 077
D=/mnt/user/appdata/neronet
for base in "$D/data" "$D/secondary/data" "$D/data/profiles"/*; do
    f="$base/bot/config/neronet-actions.json"
    [[ -f "$f" && ! -L "$f" ]] || continue
    jq -e '(.extraActions // []) | type=="array"' "$f" >/dev/null
    if jq -e '(.extraActions // []) | any(.=="_del_group_notice" or .=="_get_group_notice" or .=="_send_group_notice")' "$f" >/dev/null; then
        save=$(mktemp "$base/.action-policy-XXXXXXXX")
        cp "$f" "$save"
        tmp=$(mktemp "$f.XXXXXXXX")
        jq '.extraActions -= ["_del_group_notice","_get_group_notice","_send_group_notice"]' "$save" > "$tmp"
        chown --reference="$f" "$tmp"
        chmod 600 "$tmp"
        cmp -s "$save" "$f" || { echo "Concurrent policy change, aborting"; exit 1; }
        mv -f "$tmp" "$f"
        echo "Normalized $f"
    fi
done
