#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
uv tool install --editable . --force
install -Dm644 systemd/user/victor.service "$HOME/.config/systemd/user/victor.service"
systemctl --user daemon-reload
printf 'Installed Victor. Start it with: systemctl --user start victor.service\n'
