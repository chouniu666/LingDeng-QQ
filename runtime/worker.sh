#!/bin/bash
set -eu
umask 077
ctl=/control
if [[ $1 == second ]]; then
  ctl=/control2
  # A request from before this container boot cannot opt in the second client.
  rm -f "$ctl/running" "$ctl/request.json" "$ctl/working.json"
fi
child=''
finish() {
  trap '' INT TERM
  if [[ -n "$child" ]]; then
    kill -TERM "$child" 2>/dev/null || :
    wait "$child" || :
  fi
  if [[ $1 == second ]]; then rm -f "$ctl/running"; fi
  exit 0
}
trap 'finish "$1"' TERM INT
while :; do
  if [[ $1 == second && ! -f "$ctl/request.json" ]]; then
    sleep 2
    continue
  fi
  /opt/neronet/NeroNet/node /opt/slots/account.mjs "$1" &
  child=$!
  status=0
  wait "$child" || status=$?
  child=''
  if [[ $1 == second ]]; then rm -f "$ctl/running"; fi
  if [[ $status != 0 ]]; then
    echo "QQ slot $1 stopped with status $status" >&2
    sleep 4
  fi
done
