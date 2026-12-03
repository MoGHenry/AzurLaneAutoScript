#!/usr/bin/env bash
# Installs the systemd user timer that runs scripts/health-check.sh every 10 minutes, from this checkout. Run it once
# per machine, and again after the checkout moves:
#
#   scripts/install-health-timer.sh
#
# It writes alas-health-check.service and .timer to ~/.config/systemd/user, enables the timer, and turns on lingering
# for this user, so the checks run after a boot with nobody logged in. The first check runs 3 minutes after the timer
# starts, at boot or here, to give Docker and the network time to come up; then every 10 minutes after the last one
# ended.
#
# Check by hand, with the same environment and log; pause the checks while the self-hosted Alas is stopped on purpose:
#   systemctl --user start alas-health-check.service
#   journalctl --user -u alas-health-check.service -n 50
#   systemctl --user stop alas-health-check.timer     and start it again after

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
docker=$(command -v docker) || {
  echo "install-health-timer: docker is not on PATH" >&2
  exit 1
}
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$units"

cat >"$units/alas-health-check.service" <<EOF
# Written by $checkout/scripts/install-health-timer.sh; edit that, not this.
[Unit]
Description=Check the self-hosted Alas, and notify Henry of what changed

[Service]
Type=oneshot
WorkingDirectory=$checkout
Environment=PATH=$(dirname "$docker"):/usr/local/bin:/usr/bin:/bin
ExecStart=$checkout/scripts/health-check.sh
EOF

cat >"$units/alas-health-check.timer" <<EOF
# Written by $checkout/scripts/install-health-timer.sh; edit that, not this.
[Unit]
Description=Check the self-hosted Alas every 10 minutes

[Timer]
OnActiveSec=3min
OnUnitInactiveSec=10min

[Install]
WantedBy=timers.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now alas-health-check.timer
loginctl enable-linger "$USER"
systemctl --user list-timers alas-health-check.timer --no-pager
echo "install-health-timer: lingering is $(loginctl show-user "$USER" -p Linger --value)"
