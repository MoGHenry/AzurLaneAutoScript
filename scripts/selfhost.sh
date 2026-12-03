#!/usr/bin/env bash
# Stops, starts and shows the self-hosted Alas (CONTEXT.md, "Self-hosted Alas"), for a session's in-game test
# (CONTEXT.md, "In-game testing"):
#
#   scripts/selfhost.sh status   prints its state, a line each:
#                                  stopped: the container is not running
#                                  idle:    the GUI is up, no Alas instance runs
#                                  busy:    an instance runs a task, or is on its way to waiting for the next;
#                                           or the probe below failed, so it cannot tell
#                                  waiting: an instance waits for its next task, the game left as WhenTaskQueueEmpty
#                                           says, at the main page by default
#                                The GUI shows idle as 闲置, and an instance busy or waiting as 运行中; not so a busy
#                                from a failed probe, or from a log a smoke test holds open, instance "-".
#   scripts/selfhost.sh stop     waits, up to an hour, until no instance is busy, then stops the health check's timer
#                                and the container, and tells Henry on WeChat; an instance still busy then stops
#                                nothing and exits 1
#   scripts/selfhost.sh start    starts the container and the health check's timer, and tells Henry; whether the
#                                scheduler runs again follows deploy.yaml's Run, and the message says to start it in
#                                the GUI when it ran before the stop and Run does not name it
#
# An instance is a process in the container holding a log open, log/<date>_<instance>.txt, the GUI's own aside; its
# last scheduler line says what it does. Waiting counts only once its log has been still for 30 seconds, after the
# move to the main page (a step of that move silent for as long would pass for it), and only while the task is more than 2 minutes off, so that the stop does not land in the
# next task. What ran before the stop is kept in $SELFHOST_STATE for start. stop and start do nothing, and send
# nothing, when the container is stopped or running already; start still makes sure the health check runs, and drops the record.
#
# Settings, by environment:
#   SELFHOST_CONTAINER  the Alas container, alas-selfhost
#   SELFHOST_DIR        the Alas checkout, ~/alas-selfhost, for config/deploy.yaml
#   SELFHOST_NOTIFY     the notify command, scripts/notify.sh beside this one
#   SELFHOST_STATE      what ran before the stop, ~/.local/state/alas-fork/selfhost.stopped
#   SELFHOST_WAIT       how long stop waits for a busy instance, in seconds: 3600
#   SELFHOST_POLL       how often it looks again, in seconds: 30
#
# It exits 0 once done and Henry told; 1 when stop gave up waiting or a notification failed, 2 on a wrong action.

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
container=${SELFHOST_CONTAINER:-alas-selfhost}
dir=${SELFHOST_DIR:-$HOME/alas-selfhost}
notify=${SELFHOST_NOTIFY:-$here/notify.sh}
state_file=${SELFHOST_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/selfhost.stopped}
wait_for=${SELFHOST_WAIT:-3600}
poll=${SELFHOST_POLL:-30}
health_timer=alas-health-check.timer
quiet=30       # seconds a waiting Alas's log stays unchanged once it has reached the main page
due_margin=120 # a task due sooner than this counts as running already

say() { echo "selfhost: $*" >&2; }

# Inside the container: one line per Alas log a process holds open, the GUI's own aside, as
# "<log>\t<seconds since it last changed>\t<its last scheduler line>".
probe='now=$(date +%s)
for fd in /proc/[0-9]*/fd/*; do readlink "$fd"; done 2>/dev/null |
  grep -E "/log/[0-9]{4}-[0-9]{2}-[0-9]{2}_.+\.txt$" | grep -v "_gui\.txt$" | sort -u |
  while read -r log; do
    printf "%s\t%s\t%s\n" "$log" "$((now - $(stat -c %Y "$log")))" \
      "$(grep -E "Scheduler: (Start|End) task|Wait until .* for task" "$log" | tail -n 1)"
  done'

# <instance> <age> <line>: one Alas instance's state, "busy: …" or "waiting: …".
instance_state() {
  local name=$1 age=$2 line=$3 due
  if [[ $line =~ Scheduler:\ Start\ task\ \`([^\`]+)\` ]]; then
    echo "busy: $name is running the task ${BASH_REMATCH[1]}"
  elif [[ $line =~ Scheduler:\ End\ task\ \`([^\`]+)\` ]]; then
    echo "busy: $name has just ended the task ${BASH_REMATCH[1]}"
  elif [[ $line =~ Wait\ until\ ([0-9-]+\ [0-9:]+)[.0-9]*\ for\ task\ \`([^\`]+)\` ]]; then
    # Alas logs its container's local time, which compose mounts from this desktop's /etc/localtime.
    due=$(date -d "${BASH_REMATCH[1]}" +%s 2>/dev/null) || due=0
    if ((due - $(date +%s) < due_margin)); then
      echo "busy: $name is about to run the task ${BASH_REMATCH[2]}"
    elif ((age < quiet)); then
      echo "busy: $name is going to wait for the task ${BASH_REMATCH[2]}"
    else
      echo "waiting: $name waits for the task ${BASH_REMATCH[2]} at ${BASH_REMATCH[1]}"
    fi
  else
    echo "busy: $name is starting"
  fi
}

# Prints the self-hosted Alas's state, one line each: "stopped: …", "idle: …", or per running instance "busy: …" or
# "waiting: …".
state() {
  local running probed log age line name
  running=$(docker inspect --format '{{.State.Running}}' "$container" 2>/dev/null) || running=
  [[ $running == true ]] || { echo "stopped: the container $container is not running"; return; }
  probed=$(docker exec "$container" bash -c "$probe" 2>/dev/null) ||
    { echo "busy: cannot look inside the container $container"; return; }
  [[ -n $probed ]] || { echo "idle: the GUI is up, no Alas instance is running"; return; }
  while IFS=$'\t' read -r log age line; do
    name=${log##*/}
    name=${name#*_}
    instance_state "${name%.txt}" "$age" "$line"
  done <<<"$probed"
}

oneline() { echo "${1//$'\n'/; }"; }

# <title> <body> <what was done>: tells Henry, or says he was not told and exits 1.
tell() { "$notify" "$1" "$2" || { say "$3, but the notification failed: tell Henry" && exit 1; }; }

stop() {
  local now deadline=$((SECONDS + wait_for))
  while now=$(state) && grep -q '^busy:' <<<"$now"; do
    if ((SECONDS >= deadline)); then
      say "not stopped: $(oneline "$now") still, after $((wait_for / 60)) minutes"
      exit 1
    fi
    say "$(oneline "$now"); checking again in $poll seconds"
    sleep "$poll"
  done
  if [[ $now == stopped:* ]]; then
    say "already $now"
    return
  fi
  mkdir -p "$(dirname "$state_file")"
  printf '%s\n' "$now" >"$state_file"
  systemctl --user stop "$health_timer" || say "could not stop $health_timer; it will report the container stopped"
  docker stop "$container" >/dev/null
  echo "stopped $container; it was $(oneline "$now")"
  tell "自建 Alas 停了：session 在测试" \
    "session 要在云手机上做游戏内测试，停了容器 $container 和健康检查。停之前：${now//$'\n'/；}。测完会在主界面重启它。" \
    "$container is stopped"
}

start() {
  local was= run name unnamed= body
  if [[ $(state) != stopped:* ]]; then
    rm -f "$state_file"
    systemctl --user start "$health_timer" || say "could not start $health_timer"
    say "$container is running already"
    return
  fi
  [[ -f $state_file ]] && was=$(<"$state_file")
  docker start "$container" >/dev/null
  systemctl --user start "$health_timer" || say "could not start $health_timer"
  rm -f "$state_file"
  echo "started $container"
  # An instance comes back by itself only if deploy.yaml's Run names it: Alas splits Run on commas and strips spaces,
  # brackets and quotes from each name (module/webui/app.py). stop records only waiting instances, never busy ones.
  run=$(sed -nE "s/^ *Run: *//p" "$dir/config/deploy.yaml" 2>/dev/null | tail -n 1) || run=
  run=",$(tr -d " []'\"" <<<"$run"),"
  for name in $(sed -n 's/^waiting: \([^ ]*\) .*/\1/p' <<<"$was"); do
    [[ $run == *",$name,"* ]] || unnamed+=${unnamed:+、}$name
  done
  body="session 测完了，游戏在主界面；容器 $container 和健康检查又在跑了。"
  [[ -z $unnamed ]] || body+="停之前 $unnamed 在跑，但 deploy.yaml 的 Run 没写它，调度器不会自己起来：去 GUI 点启动。"
  tell "自建 Alas 重启了" "$body" "$container is started"
}

case ${1:-} in
status) state ;;
stop) stop ;;
start) start ;;
*) say "usage: scripts/selfhost.sh stop|start|status" && exit 2 ;;
esac
