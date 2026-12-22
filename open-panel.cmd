@echo off
title NeroNet - private tunnel
echo Use your Unraid SSH password. Keep this window open for http://127.0.0.1:5099/
echo The first login password is printed here by the server if it has not been changed.
ssh.exe -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:5099:127.0.0.1:5099 -t root@192.0.2.10 "docker exec neronet sh -c 'if test -s /data/bot/webui-initial-password.txt; then cat /data/bot/webui-initial-password.txt; echo; fi'; echo 'Open http://127.0.0.1:5099/ in your web browser. Ctrl+C to close.'; sleep 14400"
pause
