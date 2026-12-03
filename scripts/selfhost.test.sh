#!/usr/bin/env bash
# Tests for scripts/selfhost.sh, with fake docker and systemctl on PATH and a fake notify command. Needs bash.
#
#   scripts/selfhost.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
selfhost=$here/selfhost.sh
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
#   FAKE_RUNNING    what docker inspect prints for the container's State.Running: true, false, or empty when missing
#   FAKE_PROBE      what the probe inside the container prints: one line per Alas log a process holds open,
#                   "<log>\t<seconds since it last changed>\t<its last scheduler line>"; empty when no Alas runs
#   FAKE_PROBES     a file of probe answers, one per line ("\t" written as \t), used in turn, the last one kept
#   FAKE_EXEC_RC    the exit code of docker exec, the probe; not 0, it prints nothing
#   FAKE_START_RC   the exit code of docker start
#   FAKE_NOTIFY_RC  the fake notify's exit code
# The fake notify appends "<title> | <body>" to $work/sent; docker start, stop and restart and systemctl append their
# arguments to $work/calls; docker stop makes the container stopped, docker start and restart running.
mkdir "$work/bin"
cat >"$work/bin/docker" <<'EOF'
#!/usr/bin/env bash
case $1 in
inspect) [[ -e $FAKE_DIR/running ]] && cat "$FAKE_DIR/running" || echo "$FAKE_RUNNING" ;;
exec)
  [[ ${FAKE_EXEC_RC:-0} == 0 ]] || exit "$FAKE_EXEC_RC"
  if [[ -s $FAKE_DIR/probes ]]; then
    line=$(head -n 1 "$FAKE_DIR/probes")
    (($(wc -l <"$FAKE_DIR/probes") > 1)) && sed -i 1d "$FAKE_DIR/probes"
    [[ -n $line ]] && printf '%b\n' "$line"
  else
    [[ -n $FAKE_PROBE ]] && printf '%s\n' "$FAKE_PROBE"
  fi
  exit 0 ;;
start) echo "docker $*" >>"$FAKE_DIR/calls"; [[ ${FAKE_START_RC:-0} == 0 ]] || exit "$FAKE_START_RC"; echo true >"$FAKE_DIR/running"; echo "$2" ;;
stop) echo "docker $*" >>"$FAKE_DIR/calls"; echo false >"$FAKE_DIR/running"; echo "$2" ;;
restart) echo "docker $*" >>"$FAKE_DIR/calls"; echo true >"$FAKE_DIR/running"; echo "$2" ;;
*) exit 2 ;;
esac
EOF
cat >"$work/bin/systemctl" <<'EOF'
#!/usr/bin/env bash
echo "systemctl $*" >>"$FAKE_DIR/calls"
EOF
cat >"$work/notify" <<'EOF'
#!/usr/bin/env bash
printf '%s | %s\n' "$1" "${2:-}" >>"$FAKE_DIR/sent"
exit "$FAKE_NOTIFY_RC"
EOF
chmod +x "$work/bin/docker" "$work/bin/systemctl" "$work/notify"
export PATH=$work/bin:$PATH FAKE_DIR=$work
export SELFHOST_NOTIFY=$work/notify SELFHOST_STATE=$work/state SELFHOST_DIR=$work/alas SELFHOST_BACKUP=$work/backup
export SELFHOST_POLL=0 SELFHOST_WAIT=0
mkdir -p "$work/alas/config"

LOG=/app/AzurLaneAutoScript/log/2026-12-03_alas.txt
TAB=$'\t'
at() { date -d "$1" '+%F %T.%6N'; } # a time in Alas's log format, relative to now: at '+1 hour'
line() { printf '%s | INFO | %s' "$(at now)" "$1"; }

world() { # <running> [<probe>]: a fresh machine, nothing sent, nothing called
  rm -f "$work/state" "$work/sent" "$work/calls" "$work/running" "$work/probes" "$work/backup"
  printf '    Run: null\n' >"$work/alas/config/deploy.yaml"
  export FAKE_RUNNING=$1 FAKE_PROBE=${2:-} FAKE_NOTIFY_RC=0 FAKE_EXEC_RC=0 FAKE_START_RC=0
}

sent() { # what was sent since the last call, one notification a line; "none" when nothing
  if [[ -s $work/sent ]]; then cat "$work/sent"; else echo none; fi
  rm -f "$work/sent"
}

calls() { if [[ -s $work/calls ]]; then cat "$work/calls"; else echo none; fi; }

# --- status -------------------------------------------------------------------
world false
out=$("$selfhost" status 2>/dev/null)
check "status, container stopped: exits 0" 0 $?
check "status, container stopped: says stopped" "stopped: the container alas-selfhost is not running" "$out"

world ''
check "status, container missing: counts as stopped" stopped "$("$selfhost" status 2>/dev/null | cut -d: -f1)"

world true
check "status, GUI up and no Alas running: says idle" \
  "idle: the GUI is up, no Alas instance is running" "$("$selfhost" status 2>/dev/null)"

world true "$LOG${TAB}2${TAB}$(line 'Scheduler: Start task `Commission`')"
check "status, Alas in a task: says busy, naming the instance and task" \
  "busy: alas is running the task Commission" "$("$selfhost" status 2>/dev/null)"

next=$(at '+1 hour')
world true "$LOG${TAB}90${TAB}$(line "Wait until $next for task \`Commission\`")"
check "status, Alas waiting, its log quiet: says waiting, naming the next task and when" \
  "waiting: alas waits for the task Commission at ${next%.*}" "$("$selfhost" status 2>/dev/null)"

world true "$LOG${TAB}3${TAB}$(line "Wait until $next for task \`Commission\`")"
check "status, Alas waiting but its log just changed, still going to the main page: busy" \
  "busy: alas is going to wait for the task Commission" "$("$selfhost" status 2>/dev/null)"

soon=$(at '+60 seconds')
world true "$LOG${TAB}90${TAB}$(line "Wait until $soon for task \`Commission\`")"
check "status, Alas waiting, its task due in a minute: still waiting, however soon" \
  "waiting: alas waits for the task Commission at ${soon%.*}" "$("$selfhost" status 2>/dev/null)"

world true "$LOG${TAB}90${TAB}$(line 'Scheduler: End task `Commission`')"
check "status, Alas between a task's end and the next: busy" \
  "busy: alas has just ended the task Commission" "$("$selfhost" status 2>/dev/null)"

world true "$LOG${TAB}90${TAB}"
check "status, Alas running with no scheduler line yet: busy, starting" \
  "busy: alas is starting" "$("$selfhost" status 2>/dev/null)"

world true
export FAKE_EXEC_RC=1
check "status, the probe fails: busy, since it cannot tell" \
  "busy: cannot look inside the container alas-selfhost" "$("$selfhost" status 2>/dev/null)"

# --- stop ---------------------------------------------------------------------
STOPPED=$'systemctl --user stop alas-health-check.timer\ndocker stop alas-selfhost'
WAITING="$LOG${TAB}90${TAB}$(line "Wait until $next for task \`Commission\`")"

world true
"$selfhost" stop >/dev/null 2>&1
check "stop, idle: exits 0" 0 $?
check "stop, idle: stops the health check, then the container" "$STOPPED" "$(calls)"
want="自建 Alas 停了：session 在测试 | session 要在云手机上做游戏内测试，停了容器 alas-selfhost 和健康检查。"
want+="停之前：idle: the GUI is up, no Alas instance is running。测完会在主界面重启它。"
check "stop, idle: one notification, saying what ran before" "$want" "$(sent)"
check "stop: status then says stopped" stopped "$("$selfhost" status 2>/dev/null | cut -d: -f1)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
check "stop, Alas waiting for its next task: stops at once" "$STOPPED" "$(calls)"
check "stop, Alas waiting: the notification names its next task" 1 "$(sent | grep -c '停之前：waiting: alas waits for the task Commission')"

world true
printf '%s\n' "$LOG\t2\t$(line 'Scheduler: Start task `Commission`')" "$LOG\t5\t$(line "Wait until $next for task \`Commission\`")" \
  "${WAITING//$TAB/\\t}" >"$work/probes"
SELFHOST_WAIT=60 "$selfhost" stop >/dev/null 2>&1
check "stop, Alas in a task: waits until it waits for the next, then stops" "$STOPPED" "$(calls)"
check "stop, Alas was in a task: one notification" 1 "$(sent | grep -c .)"

world true "$LOG${TAB}2${TAB}$(line 'Scheduler: Start task `Commission`')"
out=$("$selfhost" stop 2>&1 >/dev/null)
check "stop, Alas still in a task when the wait runs out: exits 1" 1 $?
check "stop, wait run out: nothing stopped" none "$(calls)"
check "stop, wait run out: nothing sent" none "$(sent)"
check "stop, wait run out: says what it is still doing" 1 \
  "$(grep -c 'not stopped: busy: alas is running the task Commission' <<<"$out")"

world true
export FAKE_EXEC_RC=1
"$selfhost" stop >/dev/null 2>&1
check "stop, the probe fails: exits 1" 1 $?
check "stop, the probe fails: nothing stopped" none "$(calls)"

world false
"$selfhost" stop >/dev/null 2>&1
check "stop, already stopped: exits 0" 0 $?
check "stop, already stopped: nothing called" none "$(calls)"
check "stop, already stopped: nothing sent" none "$(sent)"

world true
export FAKE_NOTIFY_RC=1
"$selfhost" stop >/dev/null 2>&1
check "stop, the notification fails: exits 1" 1 $?
check "stop, the notification fails: the container is stopped all the same" "$STOPPED" "$(calls)"

# --- start --------------------------------------------------------------------
STARTED=$'docker start alas-selfhost\nsystemctl --user start alas-health-check.timer'
BACK="自建 Alas 重启了 | session 测完了，游戏在主界面；容器 alas-selfhost 和健康检查又在跑了。"

world true
"$selfhost" stop >/dev/null 2>&1
rm -f "$work/calls" "$work/sent"
"$selfhost" start >/dev/null 2>&1
check "start, after stop from idle: exits 0" 0 $?
check "start: starts the container, then the health check" "$STARTED" "$(calls)"
check "start, Alas was idle before: one notification, no reminder" "$BACK" "$(sent)"
check "start: status then no longer says stopped" idle "$("$selfhost" status 2>/dev/null | cut -d: -f1)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
rm -f "$work/sent"
"$selfhost" start >/dev/null 2>&1
want="$BACK停之前 alas 在跑，但 deploy.yaml 的 Run 没写它，调度器不会自己起来：去 GUI 点启动。"
check "start, Alas ran before and Run is null: the notification says to start it in the GUI" "$want" "$(sent)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
rm -f "$work/sent"
printf "    Run: '[\"alas\"]'\n" >"$work/alas/config/deploy.yaml"
"$selfhost" start >/dev/null 2>&1
check "start, Alas ran before and Run starts it: no reminder" "$BACK" "$(sent)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
rm -f "$work/sent"
printf "    Run: '[\"other\"]'\n" >"$work/alas/config/deploy.yaml"
"$selfhost" start >/dev/null 2>&1
check "start, Alas ran before and Run names another instance: the reminder" "$want" "$(sent)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
rm -f "$work/sent"
printf "    Run: '[\"other\", \"alas\"]'\n" >"$work/alas/config/deploy.yaml"
"$selfhost" start >/dev/null 2>&1
check "start, Alas ran before and Run names it among others: no reminder" "$BACK" "$(sent)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
"$selfhost" start >/dev/null 2>&1
rm -f "$work/sent"
"$selfhost" start >/dev/null 2>&1
check "start, twice: the second sends nothing" none "$(sent)"

world false
"$selfhost" start >/dev/null 2>&1
check "start, not stopped by stop (no record): starts it all the same" "$STARTED" "$(calls)"
check "start, no record: one notification, no reminder" "$BACK" "$(sent)"

world true
rm -f "$work/calls"
"$selfhost" start >/dev/null 2>&1
check "start, already running: exits 0" 0 $?
check "start, already running: makes sure the health check runs, nothing else" \
  "systemctl --user start alas-health-check.timer" "$(calls)"
check "start, already running: nothing sent" none "$(sent)"

world true "$WAITING"
"$selfhost" stop >/dev/null 2>&1
echo true >"$work/running"
"$selfhost" start >/dev/null 2>&1
echo false >"$work/running"
rm -f "$work/sent"
"$selfhost" start >/dev/null 2>&1
check "start, the container started by hand after a stop: the old record is dropped, no reminder later" "$BACK" "$(sent)"

# --- backup: the hosted Alas takes over ---------------------------------------
BACKED=$'systemctl --user disable --now alas-health-check.timer\ndocker stop alas-selfhost'

world true "$WAITING"
"$selfhost" backup >/dev/null 2>&1
check "backup, Alas waiting: exits 0" 0 $?
check "backup: disables the health check, then stops the container" "$BACKED" "$(calls)"
want="切回托管 Alas | 自建 Alas 停了：容器 alas-selfhost 和健康检查都停着，开机也不会起来。现在去托管 Alas 的 GUI 启动它。"
want+="切回自建时让 session 跑 scripts/selfhost.sh resume。"
check "backup: one notification, telling Henry to start the hosted Alas" "$want" "$(sent)"
check "backup: status says stopped, and that the hosted Alas runs" \
  $'stopped: the container alas-selfhost is not running\nbackup: the hosted Alas runs instead' "$("$selfhost" status 2>/dev/null)"

world true "$LOG${TAB}2${TAB}$(line 'Scheduler: Start task `Commission`')"
"$selfhost" backup >/dev/null 2>&1
check "backup, Alas still in a task when the wait runs out: exits 1" 1 $?
check "backup, wait run out: nothing stopped" none "$(calls)"
check "backup, wait run out: status does not say backup" 0 "$("$selfhost" status 2>/dev/null | grep -c '^backup:')"

world true
"$selfhost" backup >/dev/null 2>&1
rm -f "$work/calls" "$work/sent"
"$selfhost" start >/dev/null 2>&1
check "start, in backup: starts nothing, the hosted Alas runs" none "$(calls)"
check "start, in backup: sends nothing" none "$(sent)"
"$selfhost" backup >/dev/null 2>&1
check "backup, twice: exits 0" 0 $?
check "backup, twice: the second does nothing" none "$(calls)"

world true
export FAKE_NOTIFY_RC=1
"$selfhost" backup >/dev/null 2>&1
check "backup, the notification fails: exits 1" 1 $?
check "backup, the notification fails: the record stays, the hosted Alas may run" 1 \
  "$("$selfhost" status 2>/dev/null | grep -c '^backup:')"

# The desktop rebooted while the hosted Alas ran: Docker brought the container back, both Alas run.
world true "$WAITING"
echo "2026-12-03 17:00:00" >"$work/backup"
check "status, in backup with the container running: says both run" \
  "backup: the hosted Alas runs, and the self-hosted container is running too: scripts/selfhost.sh backup stops it" \
  "$("$selfhost" status 2>/dev/null | grep '^backup:')"
export FAKE_PROBE="$LOG${TAB}2${TAB}$(line 'Scheduler: Start task `Commission`')"
"$selfhost" backup >/dev/null 2>&1
check "backup, in backup with the container running: stops it at once, without waiting for the task" \
  "$BACKED" "$(calls)"
check "backup, in backup with the container running: tells Henry" 1 "$(sent | grep -c '^切回托管 Alas')"

world false
echo "2026-12-03 17:00:00" >"$work/backup"
"$selfhost" stop >/dev/null 2>&1
check "stop, in backup: finds the container stopped, does nothing" none "$(calls)"

world false
"$selfhost" backup >/dev/null 2>&1
check "backup, the container stopped already: disables the health check, keeps it stopped" \
  "systemctl --user disable --now alas-health-check.timer" "$(calls)"

# --- resume: the self-hosted Alas takes over again ----------------------------
RESUMED=$'docker start alas-selfhost\nsystemctl --user enable --now alas-health-check.timer'

world true
"$selfhost" backup >/dev/null 2>&1
rm -f "$work/calls" "$work/sent"
"$selfhost" resume >/dev/null 2>&1
check "resume, after backup: exits 0" 0 $?
check "resume: starts the container, then enables the health check" "$RESUMED" "$(calls)"
check "resume: one notification" "自建 Alas 接手 | 容器 alas-selfhost 和健康检查又在跑了，调度器跟着 deploy.yaml 的 Run 起来。托管 Alas 应已停着。" "$(sent)"
check "resume: status no longer says backup" 0 "$("$selfhost" status 2>/dev/null | grep -c '^backup:')"
rm -f "$work/calls"
"$selfhost" start >/dev/null 2>&1
check "start, after resume, the container running: no longer refused, makes sure the health check runs" \
  "systemctl --user start alas-health-check.timer" "$(calls)"

world true
echo "2026-12-03 17:00:00" >"$work/backup"
"$selfhost" resume >/dev/null 2>&1
check "resume, in backup with the container running (a reboot): restarts it, so the GUI reads Run again" \
  $'docker restart alas-selfhost\nsystemctl --user enable --now alas-health-check.timer' "$(calls)"

world true "$WAITING"
"$selfhost" resume >/dev/null 2>&1
check "resume, not in backup: exits 1" 1 $?
check "resume, not in backup: touches nothing, Alas keeps its task" none "$(calls)"

world false
echo "2026-12-03 17:00:00" >"$work/backup"
export FAKE_START_RC=1
"$selfhost" resume >/dev/null 2>&1
check "resume, docker start fails: exits 1" 1 $?
check "resume, docker start fails: the record stays" 1 "$("$selfhost" status 2>/dev/null | grep -c '^backup:')"
check "resume, docker start fails: nothing sent" none "$(sent)"

world false
echo "2026-12-03 17:00:00" >"$work/backup"
export FAKE_NOTIFY_RC=1
"$selfhost" resume >/dev/null 2>&1
check "resume, the notification fails: exits 1" 1 $?

# --- usage --------------------------------------------------------------------
"$selfhost" restart >/dev/null 2>&1
check "an unknown action: exits 2" 2 $?

echo "selfhost.test.sh: $passed passed, $failed failed"
((failed == 0))
