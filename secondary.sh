#!/usr/bin/env bash
# Compatibility notice for previously installed Windows shortcuts.
set -eu
echo "Use http://192.0.2.10:5099/ to switch accounts. Secondary services have been retired."
if [[ "${1:-}" == status ]]; then
  jq '{active,bots}' /mnt/user/appdata/neronet/control/registry.json
fi
