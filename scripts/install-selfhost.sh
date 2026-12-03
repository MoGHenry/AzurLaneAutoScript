#!/usr/bin/env bash
# Sets up and starts the self-hosted Alas (CONTEXT.md, "Self-hosted Alas"), from the shared checkout:
#
#   scripts/install-selfhost.sh
#
# Run it once per machine, and again to restore its deploy settings; Alas updates its own code after that. It:
#
#   1. reads the GUI's password from the local env file: Henry's own, ALAS_PASSWORD_HENRY, when he has set one, or
#      else ALAS_PASSWORD, which it makes there the first time, 24 letters and digits, and makes the file mode 600;
#   2. clones the fork's deploy branch into the Alas checkout, unless that is there already: a checkout of its own,
#      never this one, since Alas resets it hard on each update;
#   3. writes the checkout's config/deploy.yaml, from upstream's docker template the first time: the fork's
#      repository and deploy branch, AutoUpdate on, the password, the GUI on 0.0.0.0 inside the container (compose
#      publishes it on 127.0.0.1 only), in Chinese, restarting for updates at 05:30, after the 05:00 deploy
#      rebuild, and running the instance alas whenever the GUI starts, after a boot too: Run names alas alone, so an
#      instance added there in the GUI goes on a rerun. The GUI reads Run when it starts, and again when it restarts
#      itself after an update, so a change to it waits for one of those. Its other settings are left as they are.
#      Alas runs as root and rewrites the file on startup, so config/ is chowned back from the image first when this
#      user cannot write it or the file;
#   4. starts selfhost/compose.yaml on the checkout, which needs the alas:py37 image (CONTEXT.md, "pytest"); with
#      TUNNEL_TOKEN= in the local env file, its tunnel profile too: cloudflared, carrying alas.moghenry.com to the GUI
#      (CONTEXT.md, "Self-hosted Alas"). While the hosted Alas runs, the tunnel alone: the Alas container stays
#      stopped until scripts/selfhost.sh resume.
#
# Alas's updater fetches the branch and resets hard onto it, so it follows the daily force push (ADR-0001).
#
# Settings, by environment:
#   SELFHOST_DIR     the Alas checkout, ~/alas-selfhost
#   SELFHOST_REPO    the repository Alas clones and updates from, https://github.com/MoGHenry/AzurLaneAutoScript
#   SELFHOST_BRANCH  its branch, deploy
#   SELFHOST_ENV     the local env file holding ALAS_PASSWORD=, ALAS_PASSWORD_HENRY= and TUNNEL_TOKEN=:
#                    .claude/selfhost.local.env in the shared checkout, which .git/info/exclude keeps out of git
#   SELFHOST_BACKUP  present while the hosted Alas runs, ~/.local/state/alas-fork/selfhost.backup, which
#                    scripts/selfhost.sh backup makes and resume drops

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
dir=${SELFHOST_DIR:-$HOME/alas-selfhost}
repo=${SELFHOST_REPO:-https://github.com/MoGHenry/AzurLaneAutoScript}
branch=${SELFHOST_BRANCH:-deploy}
env_file=${SELFHOST_ENV:-$checkout/.claude/selfhost.local.env}
backup_file=${SELFHOST_BACKUP:-${XDG_STATE_HOME:-$HOME/.local/state}/alas-fork/selfhost.backup}

say() { echo "install-selfhost: $*" >&2; }

password=$(sed -nE 's/^ALAS_PASSWORD=//p' "$env_file" 2>/dev/null || true)
if [[ -z $password ]]; then
  # head closes the pipe once it has its 24, so tr's SIGPIPE is expected here.
  password=$(set +o pipefail; head -c 1024 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 24)
  echo "ALAS_PASSWORD=$password" >>"$env_file"
  chmod 600 "$env_file"
  say "made a GUI password, in $env_file"
fi

henry=$(sed -nE 's/^ALAS_PASSWORD_HENRY=//p' "$env_file")

if [[ ! -d $dir/.git ]]; then
  git clone --quiet --branch "$branch" "$repo" "$dir"
  say "cloned $branch of $repo into $dir"
fi

yaml=$dir/config/deploy.yaml
[[ -f $yaml ]] || cp "$dir/config/deploy.template-docker.yaml" "$yaml"
if [[ ! -w $yaml || ! -w $dir/config ]]; then
  # Alas's container runs as root and rewrites deploy.yaml on startup: hand config/ back from the same image.
  docker run --rm -v "$dir":/w alas:py37 chown -R "$(id -u):$(id -g)" /w/config
fi
set_key() { # <key> <value>: the first line setting <key>, its value as it is
  KEY=$1 VALUE=$2 awk '!done && match($0, "^ *" ENVIRON["KEY"] ":") {
    $0 = substr($0, 1, RLENGTH) " " ENVIRON["VALUE"]; done = 1
  } 1' "$yaml" >"$yaml.new"
  cat "$yaml.new" >"$yaml" && rm "$yaml.new"
}
yaml_quote() { # <text>: single-quoted, for YAML
  printf "'%s'" "${1//\'/\'\'}"
}
set_key Repository "$repo"
set_key Branch "$branch"
set_key AutoUpdate true
set_key Password "$(yaml_quote "${henry:-$password}")"
set_key WebuiHost 0.0.0.0
set_key Language zh-CN
set_key AutoRestartTime 05:30
set_key Run "'[\"alas\"]'"

tunnel=$(sed -nE 's/^TUNNEL_TOKEN=//p' "$env_file")
profile=()
[[ -z $tunnel ]] || profile=(--profile tunnel)
if [[ -e $backup_file ]]; then
  # The hosted Alas runs: leave the Alas container stopped.
  [[ -z $tunnel ]] ||
    ALAS_DIR=$dir TUNNEL_TOKEN=$tunnel docker compose -f "$checkout/selfhost/compose.yaml" "${profile[@]}" up -d tunnel
  say "the hosted Alas runs (scripts/selfhost.sh backup): the self-hosted one is left stopped"
  exit 0
fi
ALAS_DIR=$dir TUNNEL_TOKEN=$tunnel docker compose -f "$checkout/selfhost/compose.yaml" "${profile[@]}" up -d
say "Alas is at http://127.0.0.1:22267${tunnel:+, and outside through the tunnel}"
