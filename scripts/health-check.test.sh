#!/usr/bin/env bash
# Tests for scripts/health-check.sh, with fake curl and docker on PATH and a fake notify command. Needs bash.
#
#   scripts/health-check.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
check_health=$here/health-check.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

passed=0
failed=0

check() { # <what> <want> <got>
  if [[ $2 == "$3" ]]; then
    passed=$((passed + 1))
  else
    failed=$((failed + 1))
    printf 'FAIL: %s\n  want: %s\n  got:  %s\n' "$1" "$2" "$3"
  fi
}

# The fakes answer from the world the test sets up:
#   FAKE_IP         what the public IP lookup prints; empty, the lookup fails
#   FAKE_RUNNING    what docker inspect prints for the container's State.Running: true or false
#   FAKE_ADB        what adb prints inside the container, connect then get-state
#   FAKE_GUI        up: the GUI answers; down: curl cannot connect
#   FAKE_NOTIFY_RC  the fake notify's exit code
# The fake notify appends "<title> | <body>" to $work/sent; the fake docker logs each exec to $work/exec.
mkdir "$work/bin"
cat >"$work/bin/curl" <<'EOF'
#!/usr/bin/env bash
if [[ " $* " == *" http://127.0.0.1:22267/ "* ]]; then
  [[ $FAKE_GUI == up ]] && { [[ " $* " == *" /dev/null "* ]] || echo '<html>'; exit 0; }
  exit 7
fi
[[ -n $FAKE_IP ]] || exit 6
printf '%s' "$FAKE_IP"
EOF
cat >"$work/bin/docker" <<'EOF'
#!/usr/bin/env bash
case $1 in
inspect) echo "$FAKE_RUNNING" ;;
exec) echo "$*" >>"$FAKE_DIR/exec"; printf '%s\n' "$FAKE_ADB"; [[ ${FAKE_ADB##*$'\n'} == device ]] ;;
*) exit 2 ;;
esac
EOF
cat >"$work/notify" <<'EOF'
#!/usr/bin/env bash
printf '%s | %s\n' "$1" "${2:-}" >>"$FAKE_DIR/sent"
exit "$FAKE_NOTIFY_RC"
EOF
chmod +x "$work/bin/curl" "$work/bin/docker" "$work/notify"
export PATH=$work/bin:$PATH FAKE_DIR=$work
export HEALTH_NOTIFY=$work/notify HEALTH_STATE=$work/state HEALTH_ENV=$work/selfhost.env

WHITELISTED=203.0.113.7
SERIAL=198.51.100.9:5555
ADB_OK=$'connected to '$SERIAL$'\ndevice'
ADB_REFUSED=$'failed to connect to \''$SERIAL$'\': Connection refused\nerror: device \''$SERIAL$'\' not found'

healthy() { # the world where everything is fine
  export FAKE_IP=$WHITELISTED FAKE_RUNNING=true FAKE_ADB=$ADB_OK FAKE_GUI=up FAKE_NOTIFY_RC=0
}

reset() { # a fresh machine: no state, nothing sent, everything fine
  rm -f "$work/state" "$work/sent" "$work/exec"
  printf 'ALAS_PASSWORD=x\nWHITELIST_IP=%s\nADB_SERIAL=%s\n' "$WHITELISTED" "$SERIAL" >"$HEALTH_ENV"
  healthy
}

sent() { # what was sent since the last call, one notification a line; "none" when nothing
  if [[ -s $work/sent ]]; then cat "$work/sent"; else echo none; fi
  rm -f "$work/sent"
}

run() { "$check_health" 2>/dev/null; }

adb_tried() { [[ -e $work/exec ]] && echo yes || echo no; }

# --- Everything fine ----------------------------------------------------------
reset
run
check "all fine: exits 0" 0 $?
check "all fine: sends nothing" none "$(sent)"
run
check "all fine, twice: sends nothing" none "$(sent)"

# --- The public IP ------------------------------------------------------------
reset
export FAKE_IP=192.0.2.44
run
check "IP changed: exits 0" 0 $?
want="公网 IP 变了 | 台式机的公网 IP 现在是 192.0.2.44，不是云手机白名单里的 $WHITELISTED：adb 会被拒。"
want+="去星界云把白名单改成 192.0.2.44，再改 selfhost.local.env 的 WHITELIST_IP。"
check "IP changed: one notification naming both IPs" "$want" "$(sent)"
run
check "IP still changed, next check: sends nothing" none "$(sent)"
export FAKE_IP=192.0.2.45
run
check "IP changed again, to another: notifies again" 1 "$(sent | grep -c '现在是 192.0.2.45')"
export FAKE_IP=$WHITELISTED
run
check "IP back to the whitelisted one: one recovery" "公网 IP 恢复 | 又是白名单里的 $WHITELISTED。" "$(sent)"
run
check "IP recovered, next check: sends nothing" none "$(sent)"

reset
export FAKE_IP=
run
check "IP lookup fails: exits 0" 0 $?
check "IP lookup fails: sends nothing, the IP is not known to be wrong" none "$(sent)"

reset
export FAKE_IP=$'<html>\n<body>503 Service Unavailable</body>'
run
check "IP lookup answers an error page: sends nothing, the IP is not known to be wrong" none "$(sent)"
healthy
run
check "IP lookup answered an error page: nothing later either" none "$(sent)"

# --- The container ------------------------------------------------------------
reset
export FAKE_RUNNING=false FAKE_GUI=down FAKE_ADB=$ADB_REFUSED
run
check "container stopped: one notification, not one each for adb and the GUI too" \
  "本地 Alas 容器没在跑 | 容器 alas-selfhost 停了：Alas 没在跑。查 docker ps -a 和 docker logs alas-selfhost。" "$(sent)"
check "container stopped: adb is not tried in it" no "$(adb_tried)"
run
check "container still stopped, next check: sends nothing" none "$(sent)"
export FAKE_RUNNING=true FAKE_ADB=$ADB_OK
run
check "container back, its GUI still starting: only the container's recovery, the GUI waits a check" \
  "本地 Alas 容器恢复 | 容器 alas-selfhost 又在跑了。" "$(sent)"
run
check "container back, GUI still silent a check later: notified then" 1 "$(sent | grep -c '^Alas GUI 没有应答')"

reset
export FAKE_RUNNING=
run
check "container missing, docker inspect prints nothing: counts as stopped" 1 "$(sent | grep -c '^本地 Alas 容器没在跑')"

# --- adb ----------------------------------------------------------------------
reset
run
check "all fine: adb is tried inside the container, on the serial" 1 \
  "$(grep -c "^exec alas-selfhost .*$SERIAL" "$work/exec")"

reset
export FAKE_ADB=$ADB_REFUSED
run
want="adb 连不上云手机 | 容器里的 adb 连 $SERIAL：failed to connect to '$SERIAL': Connection refused / "
want+="error: device '$SERIAL' not found。公网 IP 没变：云手机可能关机或在维护。"
check "adb refused: one notification, quoting adb" "$want" "$(sent)"
run
check "adb still refused, next check: sends nothing" none "$(sent)"
healthy
run
check "adb back: one recovery" "adb 恢复 | 又连上云手机了。" "$(sent)"

reset
export FAKE_IP=192.0.2.44 FAKE_ADB=$ADB_REFUSED
run
check "IP changed and adb refused: only the IP is notified" 1 "$(sent | grep -c .)"
check "IP changed: adb is not tried, it is refused anyway" no "$(adb_tried)"

reset
export FAKE_IP= FAKE_ADB=$ADB_REFUSED
run
check "IP lookup fails and adb refused: adb is still notified" 1 "$(sent | grep -c '^adb 连不上云手机')"

# --- The GUI ------------------------------------------------------------------
reset
export FAKE_GUI=down
run
want="Alas GUI 没有应答 | 容器 alas-selfhost 在跑，但 http://127.0.0.1:22267/ 没有应答："
want+="网页和 alas.moghenry.com 都打不开。查 docker logs alas-selfhost。"
check "GUI silent, container running: one notification" "$want" "$(sent)"
run
check "GUI still silent, next check: sends nothing" none "$(sent)"
healthy
run
check "GUI back: one recovery" "Alas GUI 恢复 | http://127.0.0.1:22267/ 又有应答了。" "$(sent)"

# --- A notification that fails is tried again ---------------------------------
reset
export FAKE_RUNNING=false FAKE_NOTIFY_RC=1
run
check "the notification fails: exits 1" 1 $?
sent >/dev/null
export FAKE_NOTIFY_RC=0
run
check "the notification failed last time: sent again" 1 "$(sent | grep -c '^本地 Alas 容器没在跑')"
run
check "then sent: not again" none "$(sent)"

# --- Settings missing ---------------------------------------------------------
reset
printf 'ALAS_PASSWORD=x\n' >"$HEALTH_ENV"
out=$("$check_health" 2>&1)
check "no WHITELIST_IP or ADB_SERIAL: exits 1" 1 $?
check "no WHITELIST_IP or ADB_SERIAL: says which file" 1 \
  "$(grep -c "WHITELIST_IP and ADB_SERIAL.*$HEALTH_ENV" <<<"$out")"
check "no WHITELIST_IP or ADB_SERIAL: sends nothing" none "$(sent)"

echo "health-check.test.sh: $passed passed, $failed failed"
((failed == 0))
