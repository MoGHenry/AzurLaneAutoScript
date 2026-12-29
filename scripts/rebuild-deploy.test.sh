#!/usr/bin/env bash
# Tests for scripts/rebuild-deploy.sh, in throwaway repositories: a bare upstream with PR heads under refs/pull/<n>/head
# as GitHub keeps them, a bare fork, and a clone of both. A fake gh on PATH answers the PR list and each PR's state;
# a fake notify command writes what it is sent to a file. Needs bash and git 2.38 or later.
#
#   scripts/rebuild-deploy.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
rebuild=$here/rebuild-deploy.sh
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

# The fake gh: `gh pr list` prints the numbers in $work/<case>/open, one per line; `gh pr view <n>` prints the word in
# $work/<case>/state/<n>. $FAKE_GH_FAIL makes it fail.
mkdir "$work/bin"
cat >"$work/bin/gh" <<'EOF'
#!/usr/bin/env bash
[[ -z ${FAKE_GH_FAIL:-} ]] || { echo "gh: HTTP 502" >&2; exit 1; }
case "$1 $2" in
  "pr list") tr ' ' '\n' <"$FAKE_GH_DIR/open" | sed '/^$/d' ;;
  "pr view") cat "$FAKE_GH_DIR/state/$3" ;;
  *) echo "fake gh: unexpected $*" >&2; exit 1 ;;
esac
EOF
cat >"$work/bin/notify" <<'EOF'
#!/usr/bin/env bash
printf '%s | %s\n' "$1" "${2:-}" >>"$FAKE_GH_DIR/notified"
EOF
chmod +x "$work/bin/gh" "$work/bin/notify"
export PATH=$work/bin:$PATH DEPLOY_NOTIFY=$work/bin/notify

# fresh <case>: upstream with one commit on master, PRs 1, 2 and 3 each adding its own file p<n> on top of it, and PR 4
# writing p2 differently from PR 2, so 2 and 4 conflict. A bare fork whose agents branch is upstream's first commit less
# its test, plus CLAUDE.md, scripts/s and a change of the fork's own, f. A clone with both as remotes, the working
# repository; the case's files sit beside it.
fresh() {
  local dir=$work/$1 n
  mkdir -p "$dir/state" "$dir/seed"
  git init --quiet --bare "$dir/upstream.git"
  git init --quiet --bare "$dir/fork.git"
  (
    cd "$dir/seed" || exit 1
    git init --quiet --initial-branch=master
    mkdir tests && echo t >tests/up && echo u >u && git add . && git commit --quiet -m "Upstream: base"
    git push --quiet "$dir/upstream.git" master
    for n in 1 2 3; do
      git switch --quiet -c "pr$n" master
      echo "pr $n" >"p$n" && git add "p$n" && git commit --quiet -m "Add: p$n"
      git push --quiet "$dir/upstream.git" "pr$n:refs/pull/$n/head"
    done
    git switch --quiet -c pr4 master
    echo "pr 4, not 2" >p2 && git add p2 && git commit --quiet -m "Add: p2 another way"
    git push --quiet "$dir/upstream.git" "pr4:refs/pull/4/head"
    git switch --quiet -c agents master
    git rm --quiet tests/up && mkdir scripts && echo c >CLAUDE.md && echo s >scripts/s && echo f >f
    git add . && git commit --quiet -m "Agent config and f"
    git push --quiet "$dir/fork.git" agents
  )
  git clone --quiet --origin upstream "$dir/upstream.git" "$dir/clone"
  git -C "$dir/clone" remote add origin "$dir/fork.git"
  : >"$dir/open"
  : >"$dir/notified"
}

# upstream_merges <case> <n>: upstream merges PR <n> into master.
upstream_merges() {
  (cd "$work/$1/seed" && git switch --quiet master && git merge --quiet --no-ff -m "Merge pull request $2" "pr$2" &&
    git push --quiet "$work/$1/upstream.git" master)
}

# fork_branch <case> <name> <file> <content>: a branch on the fork, from upstream's first commit, writing <file>.
fork_branch() {
  (cd "$work/$1/seed" && git switch --quiet -c "$2" "$(git rev-list --max-parents=0 master)" &&
    echo "$4" >"$3" && git add "$3" && git commit --quiet -m "Add: $3 on $2" &&
    git push --quiet "$work/$1/fork.git" "$2:refs/heads/$2")
}

# writes <case> <remote> <branch> <file> <content>: a commit on a remote's branch, writing <file>, or deleting it when
# <content> is empty.
writes() {
  (cd "$work/$1/seed" && git fetch --quiet "$work/$1/$2.git" "$3" && git switch --quiet --detach FETCH_HEAD &&
    if [[ -n $5 ]]; then mkdir -p "$(dirname "$4")" && echo "$5" >"$4" && git add "$4"; else git rm --quiet "$4"; fi &&
    git commit --quiet -m "Upd: $4" && git push --quiet "$work/$1/$2.git" "HEAD:refs/heads/$3")
}

# run <case>: runs the script in the case's clone; sets $status and $out. The fork-only list is
# $work/<case>/fork-only.txt, absent until a case writes it.
run() {
  export FAKE_GH_DIR=$work/$1 DEPLOY_KEEP=$work/$1/keep.txt DEPLOY_FORK_ONLY=$work/$1/fork-only.txt
  out=$(cd "$work/$1/clone" && "$rebuild" 2>&1)
  status=$?
}

fork() { git --git-dir="$work/$1/fork.git" "${@:2}"; }
# both <case>: the commits of the fork's agents and deploy branches.
both() { fork "$1" for-each-ref --format='%(refname:short) %(objectname)' refs/heads/agents refs/heads/deploy; }
# files <case> <branch>: the files on a branch of the fork, joined by spaces.
files() { fork "$1" ls-tree -r --name-only "$2" | paste -sd' ' -; }
ancestor() { fork "$1" merge-base --is-ancestor "$2" "$3" && echo yes || echo no; }
upstream_master() { git --git-dir="$work/$1/upstream.git" rev-parse master; }
notified() { paste -sd';' - <"$work/$1/notified"; }

# --- A normal run: agents takes in upstream and the open PRs, deploy is agents without the agent config ------------
fresh normal
writes normal upstream master u "upstream's new u"
echo "1 2" >"$work/normal/open"
before=$(fork normal rev-parse agents)
run normal
check "normal: exits 0" 0 "$status"
check "normal: agents holds its own files, and each open PR's" "CLAUDE.md f p1 p2 scripts/s u" "$(files normal agents)"
check "normal: deploy has no agent config, and has upstream's tests" "f p1 p2 tests/up u" "$(files normal deploy)"
check "normal: deploy has upstream's new content" "upstream's new u" "$(fork normal show deploy:u)"
check "normal: agents holds upstream/master" yes "$(ancestor normal "$(upstream_master normal)" agents)"
check "normal: deploy holds upstream/master" yes "$(ancestor normal "$(upstream_master normal)" deploy)"
check "normal: agents moved forward" yes "$(ancestor normal "$before" agents)"
check "normal: deploy does not hold the agents commit" no "$(ancestor normal agents deploy)"
check "normal: nothing is notified" "" "$(notified normal)"

first=$(both normal)
run normal
check "nothing changed: exits 0" 0 "$status"
check "nothing changed: nothing is pushed" "$first" "$(both normal)"

# --- Work pushed to agents reaches deploy, and survives the next day's upstream ------------------------------------
last=$(fork normal rev-parse deploy)
writes normal fork agents f "f, changed on agents"
run normal
check "work on agents: it is on deploy" "f, changed on agents" "$(fork normal show deploy:f)"
check "work on agents: deploy moved forward, not forced" yes "$(ancestor normal "$last" deploy)"
writes normal upstream master u2 u2
run normal
check "the next day: the work stays, with upstream's new file" "f, changed on agents u2" \
  "$(fork normal show deploy:f) $(fork normal show deploy:u2)"

last=$(fork normal rev-parse deploy)
writes normal fork agents CLAUDE.md "new config"
run normal
check "only agent config changed: deploy is not pushed" "$last" "$(fork normal rev-parse deploy)"

writes normal fork agents f ""
run normal
check "deleted on agents: gone from deploy" "p1 p2 tests/up u u2" "$(files normal deploy)"

# --- Commits made straight on deploy go to agents, and do not take the agent config away ---------------------------
writes normal fork deploy d "made on deploy"
run normal
check "commit on deploy: exits 0" 0 "$status"
check "commit on deploy: agents takes it in and keeps its config" "CLAUDE.md d p1 p2 scripts/s u u2" "$(files normal agents)"
check "commit on deploy: it stays on deploy" "d p1 p2 tests/up u u2" "$(files normal deploy)"
first=$(both normal)
run normal
check "commit on deploy, the next day: nothing is pushed" "$first" "$(both normal)"

# --- The move from the rebuilt deploy branch: upstream plus the fork's merges, with no Agents trailer --------------
fresh move
fork_branch move old g "a fork feature"
fork move branch deploy old
run move
check "move: exits 0" 0 "$status"
check "move: agents takes in what deploy had" "CLAUDE.md f g scripts/s u" "$(files move agents)"
check "move: deploy keeps it" "f g tests/up u" "$(files move deploy)"
check "move: deploy is not forced" yes "$(ancestor move old deploy)"

# --- Tests: upstream's stay off agents and on deploy, the fork's own are on both -----------------------------------
fresh tests
writes tests upstream master tests/up "changed upstream"
writes tests upstream master tests/new new
writes tests fork agents tests/own own
run tests
check "tests: a changed upstream test is no conflict" 0 "$status"
check "tests: agents has the fork's own only" "CLAUDE.md f scripts/s tests/own u" "$(files tests agents)"
check "tests: deploy has all" "f tests/new tests/own tests/up u" "$(files tests deploy)"
check "tests: deploy has upstream's new version" "changed upstream" "$(fork tests show deploy:tests/up)"

# --- A PR merged upstream: nobody is told -------------------------------------------------------------------------
fresh merged
echo "1 2" >"$work/merged/open"
run merged
upstream_merges merged 1
echo 2 >"$work/merged/open"
echo MERGED >"$work/merged/state/1"
run merged
check "merged: exits 0" 0 "$status"
check "merged: deploy still has its file" "f p1 p2 tests/up u" "$(files merged deploy)"
check "merged: nothing is notified" "" "$(notified merged)"
check "merged: the keep list is not touched" no "$([[ -s $work/merged/keep.txt ]] && echo yes || echo no)"

# --- A PR closed unmerged stays, and Henry is told once ------------------------------------------------------------
fresh closed
echo "1 2" >"$work/closed/open"
run closed
echo 2 >"$work/closed/open"
echo CLOSED >"$work/closed/state/1"
run closed
check "closed: exits 0" 0 "$status"
check "closed: its file stays on deploy" "f p1 p2 tests/up u" "$(files closed deploy)"
check "closed: one notification, naming it" 1 "$(grep -c 'PR 1' "$work/closed/notified")"
run closed
check "closed, the next day: no second notification" 1 "$(wc -l <"$work/closed/notified")"
check "closed, the next day: listed on the keep list once" 1 "$(grep -cx 1 "$work/closed/keep.txt")"

# --- A merge conflict gives up the whole run ----------------------------------------------------------------------
fresh conflict
echo "1 2" >"$work/conflict/open"
run conflict
before=$(both conflict)
echo "1 2 4" >"$work/conflict/open"
run conflict
check "conflict: exits 1" 1 "$status"
check "conflict: both branches are unchanged" "$before" "$(both conflict)"
check "conflict: the notification names the PR and the file" 1 "$(grep -c 'PR 4.*p2' "$work/conflict/notified")"
check "conflict: it says so on stderr too" 1 "$(grep -c 'PR 4' <<<"$out")"

fresh upclash
writes upclash fork agents u "the fork's u"
writes upclash upstream master u "upstream's new u"
before=$(both upclash)
run upclash
check "conflict with upstream: exits 1" 1 "$status"
check "conflict with upstream: both branches are unchanged" "$before" "$(both upclash)"
check "conflict with upstream: the notification names it" 1 "$(grep -c 'upstream/master' "$work/upclash/notified")"

# --- Agents merged into deploy by hand, then a commit on deploy: the agent config is not lost ----------------------
fresh byhand
run byhand
(cd "$work/byhand/seed" && git fetch --quiet "$work/byhand/fork.git" agents:a deploy:d && git switch --quiet d &&
  git merge --quiet -m "Merge agents" a && git push --quiet "$work/byhand/fork.git" d:deploy)
run byhand
check "agents merged into deploy by hand: the config is taken off deploy again" "f tests/up u" "$(files byhand deploy)"
check "agents merged into deploy by hand: agents keeps it" "CLAUDE.md f scripts/s u" "$(files byhand agents)"
writes byhand fork deploy d2 d2
before=$(both byhand)
run byhand
check "a merge that would delete the agent config: exits 1" 1 "$status"
check "a merge that would delete the agent config: nothing is pushed" "$before" "$(both byhand)"

# --- gh fails: nothing is pushed, and Henry is told ---------------------------------------------------------------
fresh ghfail
before=$(both ghfail)
FAKE_GH_FAIL=1 run ghfail
check "gh fails: exits 1" 1 "$status"
check "gh fails: nothing is pushed" "$before" "$(both ghfail)"
check "gh fails: Henry is told" 1 "$(wc -l <"$work/ghfail/notified")"

# --- The fork-only list -------------------------------------------------------------------------------------------
fresh forkonly
fork_branch forkonly rerun r rerun
printf '# a comment\n\nrerun  # this rerun\n' >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only: exits 0" 0 "$status"
check "fork-only: the branch's file is on deploy" "f r tests/up u" "$(files forkonly deploy)"
: >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only, taken off the list: its file stays" "f r tests/up u" "$(files forkonly deploy)"
before=$(both forkonly)
echo gone >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only, no such branch: exits 1" 1 "$status"
check "fork-only, no such branch: nothing is pushed" "$before" "$(both forkonly)"
check "fork-only, no such branch: the notification names it" 1 "$(grep -c 'gone' "$work/forkonly/notified")"

# --- A checkout on agents follows -----------------------------------------------------------------------------------
fresh follow
git -C "$work/follow/clone" fetch --quiet origin agents
git -C "$work/follow/clone" switch --quiet -c agents FETCH_HEAD
writes follow upstream master u "upstream's new u"
echo "unsaved" >"$work/follow/clone/f"
run follow
check "checkout: it is on the new agents" "$(fork follow rev-parse agents)" "$(git -C "$work/follow/clone" rev-parse HEAD)"
check "checkout: uncommitted work elsewhere stays" unsaved "$(cat "$work/follow/clone/f")"
writes follow fork agents u3 u3
echo "unsaved" >"$work/follow/clone/u3"
at=$(git -C "$work/follow/clone" rev-parse HEAD)
writes follow upstream master u4 u4
run follow
check "checkout: one it would overwrite does not stop the run" 0 "$status"
check "checkout: one it would overwrite is left alone" "$at" "$(git -C "$work/follow/clone" rev-parse HEAD)"

echo "rebuild-deploy.test.sh: $passed passed, $failed failed"
((failed == 0))
