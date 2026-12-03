#!/usr/bin/env bash
# Run Alas from a worktree against a real device, in the alas:py37 container (CONTEXT.md, "In-game testing").
#   SERIAL=<host:port> scripts/smoke-ingame.sh <worktree> [goto_page]
# Without goto_page it only reads: times 5 screenshots and lists the known pages on screen.
# With one (such as page_reward) it also taps there and back to page_main.
# METHOD (default uiautomator2) is the screenshot method; PACKAGE (default the JP client) the game package.
# Leaves config/smoke.json, config/deploy.yaml and log/ in the worktree, all gitignored.
set -euo pipefail
SERIAL=${SERIAL:?set SERIAL to the device, such as host:port}
wt=$(cd "${1:?usage: smoke-ingame.sh <worktree> [goto_page]}" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
[[ -f $wt/config/deploy.yaml ]] || cp "$wt/config/deploy.template-docker.yaml" "$wt/config/deploy.yaml"
docker run --rm \
  -v "$wt":/app/AzurLaneAutoScript -v "$here/smoke_ingame.py":/smoke_ingame.py:ro \
  -w /app/AzurLaneAutoScript -e PACKAGE="${PACKAGE:-com.YoStarJP.AzurLane}" alas:py37 \
  bash -c 'adb connect "$0" >/dev/null && python /smoke_ingame.py "$0" "$1" 5 "$2"' \
  "$SERIAL" "${METHOD:-uiautomator2}" "${2:-}"
