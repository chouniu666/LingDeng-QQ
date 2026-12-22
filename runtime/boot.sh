#!/bin/bash
# Only dispatch fixed, unprivileged processes. No profiles, requests or login data read as root.
set -eu
cd /
unset HOME DISPLAY
setpriv --reuid=1000 --regid=1000 --clear-groups --no-new-privs /opt/slots/worker.sh main &
one=$!
setpriv --reuid=1001 --regid=1001 --clear-groups --no-new-privs /opt/slots/worker.sh second &
two=$!
shutdown() {
  trap '' INT TERM
  kill -TERM "$one" "$two" 2>/dev/null || :
  wait "$one" || :
  wait "$two" || :
}
trap 'shutdown; exit 0' TERM INT
wait -n "$one" "$two" || :
shutdown
exit 1
