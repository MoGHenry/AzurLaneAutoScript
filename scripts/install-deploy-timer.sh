#!/usr/bin/env bash
# Installs the systemd user timer that runs scripts/rebuild-deploy.sh daily, from this checkout. Run it once per
# machine, and again after the checkout moves:
#
#   scripts/install-deploy-timer.sh
#
# It writes alas-deploy-rebuild.service and .timer to ~/.config/systemd/user, enables the timer, and turns on lingering
# for this user, so the timer runs after a boot with nobody logged in. The timer fires at 05:00, or at the next boot
# when the machine was off then (Persistent=). The service waits up to five minutes for github.com to resolve, since
# after a boot the network may not be up yet, and runs the rebuild either way: its failure then notifies Henry.
#
# Rebuild by hand, with the same environment and log:
#   systemctl --user start alas-deploy-rebuild.service
#   journalctl --user -u alas-deploy-rebuild.service -n 50

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
gh=$(command -v gh) || {
  echo "install-deploy-timer: gh is not on PATH" >&2
  exit 1
}
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$units"

cat >"$units/alas-deploy-rebuild.service" <<EOF
# Written by $checkout/scripts/install-deploy-timer.sh; edit that, not this.
[Unit]
Description=Rebuild the fork's deploy branch for the self-hosted Alas

[Service]
Type=oneshot
WorkingDirectory=$checkout
Environment=PATH=$(dirname "$gh"):/usr/local/bin:/usr/bin:/bin
ExecStartPre=-/bin/sh -c 'for i in \$(seq 30); do getent hosts github.com >/dev/null && exit 0; sleep 10; done; exit 1'
ExecStart=$checkout/scripts/rebuild-deploy.sh
EOF

cat >"$units/alas-deploy-rebuild.timer" <<EOF
# Written by $checkout/scripts/install-deploy-timer.sh; edit that, not this.
[Unit]
Description=Rebuild the fork's deploy branch daily

[Timer]
OnCalendar=*-*-* 05:00:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now alas-deploy-rebuild.timer
loginctl enable-linger "$USER"
systemctl --user list-timers alas-deploy-rebuild.timer --no-pager
echo "install-deploy-timer: lingering is $(loginctl show-user "$USER" -p Linger --value)"
