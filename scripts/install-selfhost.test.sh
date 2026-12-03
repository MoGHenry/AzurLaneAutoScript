#!/usr/bin/env bash
# Tests for scripts/install-selfhost.sh, against a throwaway bare fork whose deploy branch carries upstream's
# config/deploy.template-docker.yaml, and a fake docker on PATH that writes the command it was given to a file.
#
#   scripts/install-selfhost.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
install=$here/install-selfhost.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Run from a hook itself, this test would send its git commands to the repository being committed to.
unset "${!GIT_@}"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null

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

# The fake docker: appends "ALAS_DIR=<its value> TUNNEL_TOKEN=<its value> <its arguments>" to $FAKE_DOCKER_LOG.
# Given `run ... -v <dir>:/w ... chown`, it plays the root container handing <dir>'s config back: makes it writable
# again.
mkdir "$work/bin"
cat >"$work/bin/docker" <<'EOF'
#!/usr/bin/env bash
echo "ALAS_DIR=${ALAS_DIR:-} TUNNEL_TOKEN=${TUNNEL_TOKEN:-} $*" >>"$FAKE_DOCKER_LOG"
if [[ $1 == run && $* == *chown* ]]; then
  for a; do [[ $a != *:/w ]] || chmod -R u+w "${a%:/w}/config"; done
fi
EOF
chmod +x "$work/bin/docker"
export PATH=$work/bin:$PATH

# fresh <case>: a bare fork whose deploy branch holds upstream's docker template, and the case's settings: where the
# Alas checkout goes and the local env file, both not there yet.
fresh() {
  local dir=$work/$1
  mkdir -p "$dir/seed/config"
  git init --quiet --bare "$dir/fork.git"
  (
    cd "$dir/seed" || exit 1
    git init --quiet --initial-branch=deploy
    cp "$checkout/config/deploy.template-docker.yaml" config/
    git add config && git commit --quiet -m "Deploy: base"
    git push --quiet "$dir/fork.git" deploy
  )
  export SELFHOST_REPO=$dir/fork.git SELFHOST_DIR=$dir/alas SELFHOST_ENV=$dir/selfhost.local.env
  export FAKE_DOCKER_LOG=$dir/docker.log SELFHOST_BACKUP=$dir/backup
}

# setting <key>: the value of <key> in the Alas checkout's config/deploy.yaml.
setting() {
  sed -nE "s/^ *$1: *//p" "$SELFHOST_DIR/config/deploy.yaml"
}

# A first run clones the deploy branch, makes a password, writes the deploy settings and starts the compose file.
fresh first
"$install" >/dev/null 2>&1
check "first run: the checkout is on deploy" "deploy" "$(git -C "$SELFHOST_DIR" branch --show-current)"
check "first run: the checkout's origin is the fork" "$SELFHOST_REPO" "$(git -C "$SELFHOST_DIR" remote get-url origin)"
password=$(sed -nE 's/^ALAS_PASSWORD=//p' "$SELFHOST_ENV")
check "first run: a password of 24 letters and digits goes in the env file" "24 24" \
  "${#password} $(printf %s "$password" | tr -cd 'A-Za-z0-9' | wc -c | tr -d ' ')"
check "first run: the env file is readable by its owner only" "600" "$(stat -c %a "$SELFHOST_ENV")"
check "first run: Repository is the fork" "$SELFHOST_REPO" "$(setting Repository)"
check "first run: Branch is deploy" "deploy" "$(setting Branch)"
check "first run: AutoUpdate is on" "true" "$(setting AutoUpdate)"
check "first run: the GUI's password is the env file's" "'$password'" "$(setting Password)"
check "first run: the GUI listens on every address inside the container" "0.0.0.0" "$(setting WebuiHost)"
check "first run: the GUI is in Chinese" "zh-CN" "$(setting Language)"
check "first run: Alas restarts for updates at 05:30, after the deploy rebuild" "05:30" "$(setting AutoRestartTime)"
check "first run: the GUI starts the instance alas when it starts, after a boot too" "'[\"alas\"]'" "$(setting Run)"
check "first run: the compose file is started on the checkout, without the tunnel" \
  "ALAS_DIR=$SELFHOST_DIR TUNNEL_TOKEN= compose -f $checkout/selfhost/compose.yaml up -d" "$(cat "$FAKE_DOCKER_LOG")"

# A rerun keeps the password, the checkout as Alas left it, and the settings changed in the GUI; it puts back the deploy
# settings and starts the compose file again.
fresh rerun
"$install" >/dev/null 2>&1
password=$(sed -nE 's/^ALAS_PASSWORD=//p' "$SELFHOST_ENV")
echo "left by Alas" >"$SELFHOST_DIR/config/alas.json"
sed -i -E 's/^( *Theme:).*/\1 dark/; s/^( *Branch:).*/\1 master/; s/^( *Run:).*/\1 null/' "$SELFHOST_DIR/config/deploy.yaml"
"$install" >/dev/null 2>&1
check "rerun: the password stays" "$password" "$(sed -nE 's/^ALAS_PASSWORD=//p' "$SELFHOST_ENV")"
check "rerun: the GUI's password stays" "'$password'" "$(setting Password)"
check "rerun: the checkout's files stay" "left by Alas" "$(cat "$SELFHOST_DIR/config/alas.json")"
check "rerun: a setting changed in the GUI stays" "dark" "$(setting Theme)"
check "rerun: Branch goes back to deploy" "deploy" "$(setting Branch)"
check "rerun: Run goes back to alas" "'[\"alas\"]'" "$(setting Run)"
check "rerun: the compose file is started each time" "2" "$(grep -c ' compose ' "$FAKE_DOCKER_LOG")"

# A password already in the env file is the GUI's.
fresh given
echo "ALAS_PASSWORD=Given1password" >"$SELFHOST_ENV"
chmod 644 "$SELFHOST_ENV"
"$install" >/dev/null 2>&1
check "given: the env file's password is the GUI's" "'Given1password'" "$(setting Password)"

# A rerun after Alas's root container rewrote deploy.yaml, which this user cannot write, hands it back and writes it.
fresh root
"$install" >/dev/null 2>&1
sed -i -E 's/^( *Branch:).*/\1 master/' "$SELFHOST_DIR/config/deploy.yaml"
chmod a-w "$SELFHOST_DIR/config/deploy.yaml"
"$install" >/dev/null 2>&1
check "root: Branch goes back to deploy" "deploy" "$(setting Branch)"

# Henry's own password, when he sets one, is the GUI's in place of the one made for it, and quoted for YAML.
fresh henry
"$install" >/dev/null 2>&1
made=$(sed -nE 's/^ALAS_PASSWORD=//p' "$SELFHOST_ENV")
echo "ALAS_PASSWORD_HENRY=his #1: p&w'd" >>"$SELFHOST_ENV"
"$install" >/dev/null 2>&1
check "henry: his password is the GUI's, quoted" "'his #1: p&w''d'" "$(setting Password)"
check "henry: the env file is readable by its owner only" "600" "$(stat -c %a "$SELFHOST_ENV")"
check "henry: the made one stays in the env file" "$made" "$(sed -nE 's/^ALAS_PASSWORD=//p' "$SELFHOST_ENV")"

# A tunnel token in the env file starts the compose file's tunnel profile too, with the token.
fresh tunnel
echo "TUNNEL_TOKEN=fake-tunnel-token" >"$SELFHOST_ENV"
"$install" >/dev/null 2>&1
check "tunnel: the compose file is started with the tunnel, given the token" \
  "ALAS_DIR=$SELFHOST_DIR TUNNEL_TOKEN=fake-tunnel-token compose -f $checkout/selfhost/compose.yaml"\
" --profile tunnel up -d" \
  "$(grep ' compose ' "$FAKE_DOCKER_LOG")"

# While the hosted Alas runs (scripts/selfhost.sh backup), the Alas container stays stopped; the tunnel still starts.
fresh backup
echo "TUNNEL_TOKEN=fake-tunnel-token" >"$SELFHOST_ENV"
echo "2026-12-03 17:00:00" >"$SELFHOST_BACKUP"
"$install" >/dev/null 2>&1
check "backup: only the tunnel is started" \
  "ALAS_DIR=$SELFHOST_DIR TUNNEL_TOKEN=fake-tunnel-token compose -f $checkout/selfhost/compose.yaml"\
" --profile tunnel up -d tunnel" \
  "$(grep ' compose ' "$FAKE_DOCKER_LOG")"
check "backup: the deploy settings are written all the same" "deploy" "$(setting Branch)"

fresh backup-no-tunnel
echo "2026-12-03 17:00:00" >"$SELFHOST_BACKUP"
"$install" >/dev/null 2>&1
check "backup, no tunnel: nothing is started" 0 "$(cat "$FAKE_DOCKER_LOG" 2>/dev/null | grep -c ' compose ')"

echo "install-selfhost.test: $passed passed, $failed failed"
[[ $failed == 0 ]]
