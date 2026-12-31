#!/usr/bin/env bash
# Usage: bash deploy/neon.sh [check | moderator YOUR_USERNAME]
set -euo pipefail
cd "$(dirname "$0")/.."
if (( EUID == 0 )); then
  echo "Run this script as your normal user. It will request sudo for Docker if needed." >&2
  exit 1
fi
if [[ ! -t 0 || ! -t 1 ]]; then
  echo "Use an interactive terminal for the hidden database prompt." >&2
  exit 1
fi
umask 077
settings="$HOME/.config/wordlings"
mkdir -p "$settings"
chmod 700 "$settings"
engine=(docker)
if ! docker info >/dev/null 2>&1; then engine=(sudo docker); fi
"${engine[@]}" build --target base --tag wordlings-neon-setup:local .
"${engine[@]}" run --rm -it --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$PWD/backend,target=/app/backend,readonly" \
  --mount "type=bind,source=$settings,target=/settings" \
  wordlings-neon-setup:local python -m wordlings.neon "$@"
