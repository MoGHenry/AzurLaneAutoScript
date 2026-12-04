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
# writing p2 differently from PR 2, so 2 and 4 conflict. A bare fork, and a clone with both as remotes, the working
# repository; the case's files sit beside it. Prints the clone's path.
fresh() {
  local dir=$work/$1 n
  mkdir -p "$dir/state" "$dir/seed"
  git init --quiet --bare "$dir/upstream.git"
  git init --quiet --bare "$dir/fork.git"
  (
    cd "$dir/seed" || exit 1
    git init --quiet --initial-branch=master
    echo u >u && git add u && git commit --quiet -m "Upstream: base"
    git push --quiet "$dir/upstream.git" master
    for n in 1 2 3; do
      git switch --quiet -c "pr$n" master
      echo "pr $n" >"p$n" && git add "p$n" && git commit --quiet -m "Add: p$n"
      git push --quiet "$dir/upstream.git" "pr$n:refs/pull/$n/head"
    done
    git switch --quiet -c pr4 master
    echo "pr 4, not 2" >p2 && git add p2 && git commit --quiet -m "Add: p2 another way"
    git push --quiet "$dir/upstream.git" "pr4:refs/pull/4/head"
  )
  git clone --quiet --origin upstream "$dir/upstream.git" "$dir/clone"
  git -C "$dir/clone" remote add origin "$dir/fork.git"
  : >"$dir/open"
  : >"$dir/notified"
  echo "$dir/clone"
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

# upstream_writes <case> <file> <content>: upstream commits <file> on master.
upstream_writes() {
  (cd "$work/$1/seed" && git switch --quiet master && echo "$3" >"$2" && git add "$2" &&
    git commit --quiet -m "Upd: $2" && git push --quiet "$work/$1/upstream.git" master)
}

# run <case>: rebuilds in the case's clone; sets $status and $out. The fork-only list is $work/<case>/fork-only.txt,
# absent until a case writes it.
run() {
  export FAKE_GH_DIR=$work/$1 DEPLOY_KEEP=$work/$1/keep.txt DEPLOY_FORK_ONLY=$work/$1/fork-only.txt
  out=$(cd "$work/$1/clone" && "$rebuild" 2>&1)
  status=$?
}

deploy() { git --git-dir="$work/$1/fork.git" rev-parse --verify --quiet refs/heads/deploy; }
# files <case>: the files on the fork's deploy branch, joined by spaces.
files() { git --git-dir="$work/$1/fork.git" ls-tree --name-only deploy | paste -sd' ' -; }
upstream_master() { git --git-dir="$work/$1/upstream.git" rev-parse master; }
notified() { paste -sd';' - <"$work/$1/notified"; }

# --- A normal rebuild: upstream/master plus each open PR ----------------------
fresh normal >/dev/null
echo "1 2" >"$work/normal/open"
run normal
check "normal: exits 0" 0 "$status"
check "normal: the deploy branch is upstream's files and each open PR's" "p1 p2 u" "$(files normal)"
check "normal: its base is upstream/master" yes \
  "$(git --git-dir="$work/normal/fork.git" merge-base --is-ancestor "$(upstream_master normal)" deploy && echo yes || echo no)"
check "normal: nothing is notified" "" "$(notified normal)"

first=$(deploy normal)
run normal
check "nothing changed: exits 0" 0 "$status"
check "nothing changed: the deploy branch is not pushed again" "$first" "$(deploy normal)"

echo 3 >>"$work/normal/open"
run normal
check "a new open PR: it is merged in" "p1 p2 p3 u" "$(files normal)"

# --- A PR merged upstream is not merged in again, and nobody is told ----------
fresh merged >/dev/null
echo "1 2" >"$work/merged/open"
run merged
upstream_merges merged 1
echo 2 >"$work/merged/open"
echo MERGED >"$work/merged/state/1"
run merged
check "merged: exits 0" 0 "$status"
check "merged: the deploy branch still has its file, from upstream" "p1 p2 u" "$(files merged)"
check "merged: only PR 2 is merged in on top of upstream/master" "Deploy: merge upstream PR 2" \
  "$(git --git-dir="$work/merged/fork.git" log --format=%s --first-parent "$(upstream_master merged)..deploy" | paste -sd';' -)"
check "merged: nothing is notified" "" "$(notified merged)"
check "merged: the keep list is not touched" no "$([[ -s $work/merged/keep.txt ]] && echo yes || echo no)"

# --- A PR closed unmerged stays, goes on the keep list, and Henry is told -----
fresh closed >/dev/null
echo "1 2" >"$work/closed/open"
run closed
echo 2 >"$work/closed/open"
echo CLOSED >"$work/closed/state/1"
run closed
check "closed: exits 0" 0 "$status"
check "closed: its file stays on the deploy branch" "p1 p2 u" "$(files closed)"
check "closed: it is on the keep list" 1 "$(grep -cx 1 "$work/closed/keep.txt")"
check "closed: one notification, naming it" 1 "$(grep -c 'PR 1' "$work/closed/notified")"
check "closed: the notification says how to drop it" 1 "$(grep -c '要去掉：删掉那一行' "$work/closed/notified")"

run closed
check "closed, the next day: it stays" "p1 p2 u" "$(files closed)"
check "closed, the next day: no second notification" 1 "$(wc -l <"$work/closed/notified")"
check "closed, the next day: listed on the keep list once" 1 "$(grep -cx 1 "$work/closed/keep.txt")"

# Henry drops it: the number's line goes from the keep list.
sed -i '/^1$/d' "$work/closed/keep.txt"
run closed
check "dropped from the keep list: exits 0" 0 "$status"
check "dropped from the keep list: it is not merged in" "p2 u" "$(files closed)"
check "dropped from the keep list: nothing more is notified" 1 "$(wc -l <"$work/closed/notified")"

# --- A merge conflict: the whole rebuild is given up --------------------------
fresh conflict >/dev/null
echo "1 2" >"$work/conflict/open"
run conflict
before=$(deploy conflict)
echo "1 2 4" >"$work/conflict/open"
run conflict
check "conflict: exits 1" 1 "$status"
check "conflict: the fork's deploy branch is unchanged" "$before" "$(deploy conflict)"
check "conflict: the notification names the conflicting PR" 1 "$(grep -c 'PR 4' "$work/conflict/notified")"
check "conflict: it says so on stderr too" 1 "$(grep -c 'PR 4' <<<"$out")"

# --- gh fails: nothing is pushed, and Henry is told ---------------------------
fresh ghfail >/dev/null
echo "1" >"$work/ghfail/open"
FAKE_GH_FAIL=1 run ghfail
check "gh fails: exits 1" 1 "$status"
check "gh fails: no deploy branch is pushed" "" "$(deploy ghfail)"
check "gh fails: Henry is told" 1 "$(wc -l <"$work/ghfail/notified")"

# --- The first rebuild, with no deploy branch yet and no open PR --------------
fresh empty >/dev/null
run empty
check "no open PR: exits 0" 0 "$status"
check "no open PR: the deploy branch is upstream/master's content" "u" "$(files empty)"

# --- The fork-only list: fork branches merged in after the PRs ----------------
fresh forkonly >/dev/null
echo 1 >"$work/forkonly/open"
run forkonly
first=$(deploy forkonly)
printf '# comments only\n\n' >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only, only comments: exits 0" 0 "$status"
check "fork-only, only comments: the deploy branch is not pushed again" "$first" "$(deploy forkonly)"
: >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only, empty: the deploy branch is not pushed again" "$first" "$(deploy forkonly)"

fork_branch forkonly rerun r rerun
printf 'rerun  # this rerun\n' >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only: exits 0" 0 "$status"
check "fork-only: the branch's file is on the deploy branch" "p1 r u" "$(files forkonly)"
check "fork-only: merged after the PRs, its subject naming it a fork branch" \
  "Deploy: merge fork branch rerun;Deploy: merge upstream PR 1" \
  "$(git --git-dir="$work/forkonly/fork.git" log --format=%s --first-parent "$(upstream_master forkonly)..deploy" | paste -sd';' -)"
check "fork-only: nothing is notified" "" "$(notified forkonly)"
second=$(deploy forkonly)
run forkonly
check "fork-only, the next day: the deploy branch is not pushed again" "$second" "$(deploy forkonly)"

: >"$work/forkonly/fork-only.txt"
run forkonly
check "fork-only, taken off the list: its file goes" "p1 u" "$(files forkonly)"

# A fork branch that conflicts with upstream gives up the rebuild.
fresh forkclash >/dev/null
fork_branch forkclash clash u "the fork's u"
run forkclash
before=$(deploy forkclash)
upstream_writes forkclash u "upstream's new u"
echo clash >"$work/forkclash/fork-only.txt"
run forkclash
check "fork-only conflict: exits 1" 1 "$status"
check "fork-only conflict: the fork's deploy branch is unchanged" "$before" "$(deploy forkclash)"
check "fork-only conflict: the notification names the branch" 1 "$(grep -c 'clash' "$work/forkclash/notified")"

# A listed branch missing from the fork gives up the rebuild too.
fresh forkgone >/dev/null
run forkgone
before=$(deploy forkgone)
echo gone >"$work/forkgone/fork-only.txt"
run forkgone
check "fork-only, no such branch: exits 1" 1 "$status"
check "fork-only, no such branch: the fork's deploy branch is unchanged" "$before" "$(deploy forkgone)"
check "fork-only, no such branch: the notification names it" 1 "$(grep -c 'gone' "$work/forkgone/notified")"

echo "rebuild-deploy.test.sh: $passed passed, $failed failed"
((failed == 0))
