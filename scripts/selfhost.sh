#!/usr/bin/env bash
# Stops, starts and shows the self-hosted Alas (CONTEXT.md, "Self-hosted Alas"), for a session's in-game test
# (CONTEXT.md, "In-game testing"), and hands the game to the hosted Alas and back (CONTEXT.md, "Switching"):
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
#                                the GUI when it ran before the stop and Run does not name it; while the hosted Alas
#                                runs, it starts nothing
#   scripts/selfhost.sh backup   for the hosted Alas: waits as stop does, then disables the health check's timer and
#                                stops the container, so that a boot does not bring either back, records that the
#                                hosted Alas runs, in $SELFHOST_BACKUP, first, and tells Henry to start it. While
#                                that record is there, status adds "backup: …", saying too when the container runs
#                                anyway, as after a reboot; backup then stops it at once, mid-task or not; start and
#                                scripts/install-selfhost.sh leave the container stopped
#   scripts/selfhost.sh resume   the self-hosted Alas again, once Henry has stopped the hosted one: starts the
#                                container, or restarts it so that the GUI reads Run again, enables the timer, drops
#                                the record, and tells Henry; without the record it does nothing and exits 1
#
# An instance is a process in the container holding a log open, log/<date>_<instance>.txt, the GUI's own aside; its
# last scheduler line says what it does. Waiting counts only once its log has been still for 30 seconds, after the
# move to the main page; a step of that move silent for as long would pass for it. What ran before the stop is kept in
# $SELFHOST_STATE for start. stop and start do nothing, and send nothing, when the container is stopped or running
# already; start still makes sure the health check runs, and drops the record.
#
# Settings, by environment:
#   SELFHOST_CONTAINER  the Alas container, alas-selfhost
#   SELFHOST_DIR        the Alas checkout, ~/alas-selfhost, for config/deploy.yaml
#   SELFHOST_NOTIFY     the notify command, scripts/notify.sh beside this one
#   SELFHOST_STATE      what ran before the stop, ~/.local/state/alas-fork/selfhost.stopped
#   SELFHOST_BACKUP     present while the hosted Alas runs, ~/.local/state/alas-fork/selfhost.backup; holds when
#                       backup made it
#   SELFHOST_WAIT       how long stop waits for a busy instance, in seconds: 3600
#   SELFHOST_POLL       how often it looks again, in seconds: 30
#
# It exits 0 once done and Henry told, or when there was nothing to do; 1 when stop or backup gave up waiting, resume
# found no record, or a notification or docker failed; 2 on a wrong action.

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
container=${SELFHOST_CONTAINER:-alas-selfhost}
dir=${SELFHOST_DIR:-$HOME/alas-selfhost}
notify=${SELFHOST_NOTIFY:-$here/notify.sh}
state_file=${SELFHOST_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/selfhost.stopped}
wait_for=${SELFHOST_WAIT:-3600}
poll=${SELFHOST_POLL:-30}
backup_file=${SELFHOST_BACKUP:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/selfhost.backup}
health_timer=alas-health-check.timer
quiet=30 # seconds a waiting Alas's log stays unchanged once it has reached the main page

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
  local name=$1 age=$2 line=$3
  if [[ $line =~ Scheduler:\ Start\ task\ \`([^\`]+)\` ]]; then
    echo "busy: $name is running the task ${BASH_REMATCH[1]}"
  elif [[ $line =~ Scheduler:\ End\ task\ \`([^\`]+)\` ]]; then
    echo "busy: $name has just ended the task ${BASH_REMATCH[1]}"
  elif [[ $line =~ Wait\ until\ ([0-9-]+\ [0-9:]+)[.0-9]*\ for\ task\ \`([^\`]+)\` ]]; then
    if ((age < quiet)); then
      echo "busy: $name is going to wait for the task ${BASH_REMATCH[2]}"
    else
      echo "waiting: $name waits for the task ${BASH_REMATCH[2]} at ${BASH_REMATCH[1]}"
    fi
  else
    echo "busy: $name is starting"
  fi
}

# Prints the self-hosted Alas's state, one line each: "stopped: …", "idle: …", or per running instance "busy: …" or
# "waiting: …"; then "backup: …" while the hosted Alas is recorded as running.
state() {
  local running probed log age line name
  running=$(docker inspect --format '{{.State.Running}}' "$container" 2>/dev/null) || running=
  if [[ $running != true ]]; then
    echo "stopped: the container $container is not running"
    [[ ! -e $backup_file ]] || echo "backup: the hosted Alas runs instead"
    return
  fi
  if ! probed=$(docker exec "$container" bash -c "$probe" 2>/dev/null); then
    echo "busy: cannot look inside the container $container"
  elif [[ -z $probed ]]; then
    echo "idle: the GUI is up, no Alas instance is running"
  else
    while IFS=$'\t' read -r log age line; do
      name=${log##*/}
      name=${name#*_}
      instance_state "${name%.txt}" "$age" "$line"
    done <<<"$probed"
  fi
  [[ ! -e $backup_file ]] ||
    echo "backup: the hosted Alas runs, and the self-hosted container is running too:" \
      "scripts/selfhost.sh backup stops it"
}

oneline() { echo "${1//$'\n'/; }"; }

# <title> <body> <what was done>: tells Henry, or says he was not told and exits 1.
tell() { "$notify" "$1" "$2" || { say "$3, but the notification failed: tell Henry" && exit 1; }; }

# <what is not done>: waits until no instance is busy, leaving the state in now; exits 1 when the wait runs out.
wait_between_tasks() {
  local deadline=$((SECONDS + wait_for))
  while now=$(state) && grep -q '^busy:' <<<"$now"; do
    if ((SECONDS >= deadline)); then
      say "$1: $(oneline "$now") still, after $((wait_for / 60)) minutes"
      exit 1
    fi
    say "$(oneline "$now"); checking again in $poll seconds"
    sleep "$poll"
  done
}

stop() {
  local now
  wait_between_tasks "not stopped"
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
  if [[ -e $backup_file ]]; then
    say "not started: the hosted Alas runs instead; scripts/selfhost.sh resume switches back"
    return
  fi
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

backup() {
  local now
  if [[ ! -e $backup_file ]]; then
    wait_between_tasks "not switched"
  else
    # The hosted Alas runs already: a self-hosted one running too, after a reboot, is stopped at once, mid-task or not.
    now=$(state)
    if [[ $now == stopped:* ]]; then
      say "the hosted Alas runs already"
      return
    fi
  fi
  # The record first, so that a stop that fails half way still keeps start from starting the container.
  mkdir -p "$(dirname "$backup_file")"
  [[ -e $backup_file ]] || date '+%F %T' >"$backup_file"
  systemctl --user disable --now "$health_timer" || say "could not disable $health_timer"
  [[ $now == stopped:* ]] || docker stop "$container" >/dev/null
  rm -f "$state_file"
  echo "stopped $container for the hosted Alas"
  tell "切回托管 Alas" \
    "自建 Alas 停了：容器 $container 和健康检查都停着，开机也不会起来。现在去托管 Alas 的 GUI 启动它。切回自建时让 session 跑 scripts/selfhost.sh resume。" \
    "$container is stopped for the hosted Alas"
}

resume() {
  if [[ ! -e $backup_file ]]; then
    say "not resumed: the hosted Alas is not recorded as running;" \
      "scripts/selfhost.sh start starts the container after a stop"
    exit 1
  fi
  if [[ $(state) == stopped:* ]]; then
    docker start "$container" >/dev/null
  else
    docker restart "$container" >/dev/null
  fi
  systemctl --user enable --now "$health_timer" || say "could not enable $health_timer"
  rm -f "$backup_file" "$state_file"
  echo "started $container"
  tell "自建 Alas 接手" "容器 $container 和健康检查又在跑了，调度器跟着 deploy.yaml 的 Run 起来。托管 Alas 应已停着。" \
    "$container is started"
}

case ${1:-} in
status) state ;;
stop) stop ;;
start) start ;;
backup) backup ;;
resume) resume ;;
*) say "usage: scripts/selfhost.sh status|stop|start|backup|resume" && exit 2 ;;
esac
