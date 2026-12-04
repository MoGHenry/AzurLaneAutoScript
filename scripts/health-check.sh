#!/usr/bin/env bash
# Checks the self-hosted Alas (CONTEXT.md, "Self-hosted Alas") and tells Henry on WeChat when something goes wrong, and
# again when it comes right. A systemd timer runs it every 10 minutes; scripts/install-health-timer.sh installs it.
#
#   scripts/health-check.sh
#
# Four checks, in order:
#
#   ip         this desktop's public IP is the one on the cloud phone's adb whitelist, WHITELIST_IP=; a lookup that
#              fails, or answers anything but an IP, is skipped, since the IP is not known to be wrong
#   container  the Alas container is running
#   adb        the container's own adb, the one Alas uses, connects to the cloud phone, ADB_SERIAL=, and sees it as a
#              device: skipped while the IP is wrong, since adb is then refused anyway
#   gui        the GUI's port answers
#
# adb and the GUI are skipped while the container is not running, and the GUI in the check that finds it back, so one
# cause sends one message. Each check notifies only when its result differs from what Henry was last told, kept in
# $HEALTH_STATE: a problem once when it starts, and once when it ends; a skipped check keeps what it had. A public IP
# that changes again, to another, notifies again. A notification that fails is not recorded, so the next run sends it
# again.
#
# Settings, by environment:
#   HEALTH_ENV        the local env file holding WHITELIST_IP= and ADB_SERIAL=: .claude/selfhost.local.env in the
#                     shared checkout, which .git/info/exclude keeps out of git
#   HEALTH_STATE      what Henry was last told, ~/.local/state/alas-fork/health.state
#   HEALTH_NOTIFY     the notify command, scripts/notify.sh beside this one
#   HEALTH_CONTAINER  the Alas container, alas-selfhost
#   HEALTH_GUI_URL    the GUI, http://127.0.0.1:22267/
#   HEALTH_IP_URL     what prints this desktop's public IP, https://api.ipify.org
#
# It exits 0 once every check that could run has run and Henry has been told what changed; 1 when a setting is missing
# or a notification failed.

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
env_file=${HEALTH_ENV:-$checkout/.claude/selfhost.local.env}
state_file=${HEALTH_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/health.state}
notify=${HEALTH_NOTIFY:-$here/notify.sh}
ip_url=${HEALTH_IP_URL:-https://api.ipify.org}
container=${HEALTH_CONTAINER:-alas-selfhost}
gui_url=${HEALTH_GUI_URL:-http://127.0.0.1:22267/}

say() { echo "health-check: $*" >&2; }

whitelist_ip=$(sed -n 's/^WHITELIST_IP=//p' "$env_file" 2>/dev/null | tail -n 1) || true
serial=$(sed -n 's/^ADB_SERIAL=//p' "$env_file" 2>/dev/null | tail -n 1) || true
[[ -n $whitelist_ip && -n $serial ]] || {
  say "set WHITELIST_IP and ADB_SERIAL in $env_file"
  exit 1
}

# The state: one line a check, "<check> <value>", the value "ok" or what was wrong when Henry was last told.
declare -A state=()
if [[ -f $state_file ]]; then
  while read -r name value; do
    [[ -n $name ]] && state[$name]=$value
  done <"$state_file"
fi

notify_failed=no
# <check> <now> <title> <body>: tells Henry when <now>, "ok" or what is wrong, differs from what he was last told, and
# records it once he has been. A failed notification is tried again on the next run.
report() {
  local was=${state[$1]:-ok}
  [[ $2 == "$was" ]] && return 0
  if "$notify" "$3" "$4"; then
    state[$1]=$2
  else
    say "the notification failed, to be tried again: $3"
    notify_failed=yes
  fi
}

# --- The public IP ------------------------------------------------------------
# An error page is not an IP: only digits and dots count, or the lookup is taken as failed.
ip=$(curl --silent --fail --max-time 15 "$ip_url" 2>/dev/null) || ip=
[[ $ip =~ ^[0-9.]+$ ]] || ip=
if [[ -z $ip ]]; then
  ip_is=unknown
  say "cannot look up the public IP; skipped"
elif [[ $ip == "$whitelist_ip" ]]; then
  ip_is=right
  report ip ok "公网 IP 恢复" "又是白名单里的 $whitelist_ip。"
else
  ip_is=wrong
  report ip "$ip" "公网 IP 变了" \
    "台式机的公网 IP 现在是 $ip，不是云手机白名单里的 $whitelist_ip：adb 会被拒。去星界云把白名单改成 $ip，再改 selfhost.local.env 的 WHITELIST_IP。"
fi

# --- The container ------------------------------------------------------------
container_was=${state[container]:-ok}
running=$(docker inspect --format '{{.State.Running}}' "$container" 2>/dev/null) || running=
if [[ $running == true ]]; then
  report container ok "本地 Alas 容器恢复" "容器 $container 又在跑了。"
else
  report container stopped "本地 Alas 容器没在跑" \
    "容器 $container 停了：Alas 没在跑。查 docker ps -a 和 docker logs $container。"
fi

# --- adb, inside the container ------------------------------------------------
if [[ $running != true ]]; then
  say "the container is not running; adb and the GUI skipped"
elif [[ $ip_is == wrong ]]; then
  say "the public IP is not the whitelisted one; adb skipped"
else
  adb=$(timeout 60 docker exec "$container" bash -c 'adb connect "$0" 2>&1; adb -s "$0" get-state 2>&1' "$serial") ||
    true
  adb=${adb:-没有输出}
  if [[ ${adb##*$'\n'} == device ]]; then
    report adb ok "adb 恢复" "又连上云手机了。"
  else
    if [[ $ip_is == right ]]; then
      hint="公网 IP 没变：云手机可能关机或在维护。"
    else
      hint="查不到公网 IP：台式机可能断网了。"
    fi
    report adb refused "adb 连不上云手机" "容器里的 adb 连 $serial：${adb//$'\n'/ / }。$hint"
  fi
fi

# --- The GUI ------------------------------------------------------------------
# Not in the check that finds the container back, while the GUI inside may still be starting.
if [[ $running == true && $container_was != ok ]]; then
  say "the container is just back; the GUI is checked next time"
elif [[ $running == true ]]; then
  if curl --silent --output /dev/null --max-time 15 "$gui_url" 2>/dev/null; then
    report gui ok "Alas GUI 恢复" "$gui_url 又有应答了。"
  else
    report gui silent "Alas GUI 没有应答" \
      "容器 $container 在跑，但 $gui_url 没有应答：网页和 alas.moghenry.com 都打不开。查 docker logs $container。"
  fi
fi

mkdir -p "$(dirname "$state_file")"
for name in "${!state[@]}"; do
  printf '%s %s\n' "$name" "${state[$name]}"
done >"$state_file.new"
mv "$state_file.new" "$state_file"

[[ $notify_failed == no ]]
