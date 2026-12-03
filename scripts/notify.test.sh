#!/usr/bin/env bash
# Tests for scripts/notify.sh, with a fake curl on PATH. Needs bash and jq.
#
#   scripts/notify.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
notify=$here/notify.sh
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

# The fake curl writes its arguments, one per line, to $work/curl.args and its standard input to $work/curl.stdin,
# then prints $FAKE_CURL_REPLY.
mkdir "$work/bin"
cat >"$work/bin/curl" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" >"$FAKE_CURL_DIR/curl.args"
cat >"$FAKE_CURL_DIR/curl.stdin"
printf '%s\n' "$FAKE_CURL_REPLY"
EOF
chmod +x "$work/bin/curl"
export PATH=$work/bin:$PATH FAKE_CURL_DIR=$work
export NOTIFY_LOG=$work/notify.log NOTIFY_CONFIG=$work/notify.env
key=SCT1234TFakeFakeFakeFakeFake12 # check-secrets: allow

reset() { rm -f "$work/curl.args" "$work/curl.stdin" "$NOTIFY_LOG" "$NOTIFY_CONFIG"; }

# --- Without a SendKey, a notification only goes to the log -------------------
reset
"$notify" "Deploy rebuild failed" "PR 12 conflicts" 2>/dev/null
check "no SendKey: exits 0" 0 $?
check "no SendKey: curl is not called" no "$([[ -e $work/curl.args ]] && echo yes || echo no)"
check "no SendKey: the log holds the title and the body" 1 \
  "$(grep -c 'Deploy rebuild failed | PR 12 conflicts' "$NOTIFY_LOG")"

reset
printf '# a comment\nSERVERCHAN_SENDKEY=\n' >"$NOTIFY_CONFIG"
"$notify" "Empty key" 2>/dev/null
check "an empty SendKey counts as none" no "$([[ -e $work/curl.args ]] && echo yes || echo no)"

# --- With a SendKey, it goes to Server酱 Turbo as well ------------------------
reset
printf '# a comment\nSERVERCHAN_SENDKEY=%s\n' "$key" >"$NOTIFY_CONFIG"
export FAKE_CURL_REPLY='{"code":0,"message":"","data":{}}'
"$notify" "Deploy rebuild failed" "PR 12 & 13 conflict" 2>/dev/null
check "SendKey: exits 0 when Server酱 answers code 0" 0 $?
check "SendKey: posts to the key's Turbo URL" "url = \"https://sctapi.ftqq.com/$key.send\"" \
  "$(grep '^url' "$work/curl.stdin")"
check "SendKey: the key is not on curl's command line, where ps shows it" no \
  "$(grep -q "$key" "$work/curl.args" && echo yes || echo no)"
check "SendKey: sends the title" yes "$(grep -qx 'title=Deploy rebuild failed' "$work/curl.args" && echo yes || echo no)"
check "SendKey: sends the body as desp" yes "$(grep -qx 'desp=PR 12 & 13 conflict' "$work/curl.args" && echo yes || echo no)"
check "SendKey: the log still holds it" 1 "$(grep -c 'Deploy rebuild failed' "$NOTIFY_LOG")"
check "SendKey: the log does not hold the key" 0 "$(grep -c "$key" "$NOTIFY_LOG")"

reset
printf 'SERVERCHAN_SENDKEY=%s\n' "$key" >"$NOTIFY_CONFIG"
export FAKE_CURL_REPLY='{"code":40001,"message":"bad pushkey"}'
out=$("$notify" "Title" 2>&1)
check "Server酱 answers an error code: exits 1" 1 $?
check "Server酱 answers an error code: says what it answered" 1 "$(grep -c 'bad pushkey' <<<"$out")"

# --- A log it cannot write does not stop the message ---------------------------
mkdir -p "$work/ro" && chmod a-w "$work/ro"
reset
printf 'SERVERCHAN_SENDKEY=%s\n' "$key" >"$NOTIFY_CONFIG"
export FAKE_CURL_REPLY='{"code":0}'
out=$(NOTIFY_LOG=$work/ro/sub/notify.log "$notify" "Title" 2>&1)
check "an unwritable log, SendKey: exits 0" 0 $?
check "an unwritable log, SendKey: the message is still sent" yes \
  "$(grep -qx 'title=Title' "$work/curl.args" && echo yes || echo no)"
check "an unwritable log, SendKey: says the log failed" 1 "$(grep -c 'cannot write the log' <<<"$out")"
reset
NOTIFY_LOG=$work/ro/sub/notify.log "$notify" "Title" 2>/dev/null
check "an unwritable log, no SendKey: exits 1, the notification went nowhere" 1 $?
chmod u+w "$work/ro"

reset
"$notify" 2>/dev/null
check "no title: exits 1" 1 $?

echo "notify.test.sh: $passed passed, $failed failed"
((failed == 0))
