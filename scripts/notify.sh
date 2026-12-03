#!/usr/bin/env bash
# Sends Henry a notification on WeChat through Server酱 Turbo, and logs it. Shared by the deploy branch rebuild, the
# health check and scripts/selfhost.sh, which stops and starts the self-hosted Alas around an in-game test.
#
#   scripts/notify.sh <title> [<body>]
#
# The SendKey is SERVERCHAN_SENDKEY= in $NOTIFY_CONFIG, by default .claude/notify.local.env in the shared checkout,
# which .git/info/exclude keeps out of git. Every notification is also logged to $NOTIFY_LOG, by default
# ~/.local/state/alas-fork/notify.log: not the checkout's log/, which Docker test runs leave owned by root. Without a
# SendKey the log is all it goes to, a stand-in until the key is there.
#
# It exits 0 once the notification is logged or, with a SendKey, Server酱 answered code 0; otherwise 1. A log it cannot
# write is reported and does not stop the message.
# The key goes to curl on its standard input, not its command line, where ps would show it.

set -euo pipefail

die() {
  echo "notify: $*" >&2
  exit 1
}

(($# >= 1)) && [[ -n $1 ]] || die "usage: scripts/notify.sh <title> [<body>]"
title=$1
body=${2:-}

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
config=${NOTIFY_CONFIG:-$checkout/.claude/notify.local.env}
log=${NOTIFY_LOG:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/notify.log}

logged=yes
{ mkdir -p "$(dirname "$log")" && printf '%s %s | %s\n' "$(date '+%F %T')" "$title" "${body//$'\n'/ / }" >>"$log"; } 2>/dev/null ||
  { logged=no && echo "notify: cannot write the log, $log" >&2; }

key=
if [[ -f $config ]]; then
  key=$(sed -n 's/^SERVERCHAN_SENDKEY=//p' "$config" | tail -n 1)
fi
if [[ -z $key ]]; then
  [[ $logged == yes ]] || die "no SendKey and no log: the notification went nowhere"
  exit 0
fi

reply=$(printf 'url = "https://sctapi.ftqq.com/%s.send"\n' "$key" |
  curl --silent --show-error --max-time 30 --config - \
    --data-urlencode "title=$title" --data-urlencode "desp=$body") || die "curl failed; the log holds the notification"
[[ $(jq -r '.code' <<<"$reply" 2>/dev/null) == 0 ]] || die "Server酱 answered: $reply"
