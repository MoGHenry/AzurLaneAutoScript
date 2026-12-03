#!/usr/bin/env bash
# Record a device's screen on the device during an in-game test, pull it afterwards, and leave nothing behind.
#   SERIAL=<host:port> scripts/devrec.sh start        loop screenrecord (3-minute mp4 segments, 1 Mbps) into /data/local/tmp/devrec
#   SERIAL=<host:port> scripts/devrec.sh stop <dir>   stop it, pull the segments into <dir>, delete them on the device, check nothing is left
# ADB is the adb binary, `adb` on PATH by default. Exits 1 if anything is left on the device after stop.
set -euo pipefail
ADB=${ADB:-adb}
SERIAL=${SERIAL:?set SERIAL to the device, such as host:port}
REMOTE=/data/local/tmp/devrec
a() { "$ADB" -s "$SERIAL" "$@"; }
"$ADB" connect "$SERIAL" >/dev/null

case ${1:-} in
  start)
    # -n -T, setsid and the redirects detach the loop, so that adb returns at once.
    a shell -n -T "mkdir -p $REMOTE && setsid nohup sh -c 'while [ -d $REMOTE ]; do screenrecord --time-limit 180 --bit-rate 1000000 $REMOTE/\$(date +%Y%m%d_%H%M%S).mp4; done' </dev/null >/dev/null 2>&1 &"
    echo "devrec: recording into $REMOTE on $SERIAL"
    ;;
  stop)
    out=${2:?usage: devrec.sh stop <local dir>}
    mkdir -p "$out"
    # Moving the folder away ends the loop; SIGINT lets screenrecord finish the current mp4.
    a shell "mv $REMOTE ${REMOTE}.stop; pkill -INT screenrecord; sleep 2"
    a pull "${REMOTE}.stop/." "$out/"
    a shell "rm -rf ${REMOTE}.stop"
    left=$(a shell "ls -d $REMOTE ${REMOTE}.stop 2>/dev/null; pgrep screenrecord" || true)
    [[ -z $left ]] || { echo "devrec: left on the device: $left" >&2; exit 1; }
    echo "devrec: pulled into $out; nothing left on the device"
    ;;
  *) sed -n '2,5p' "$0"; exit 2 ;;
esac
