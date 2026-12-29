#!/usr/bin/env bash
# Updates the fork's two long-lived branches (ADR-0002): agents, where all of the fork's work is done, and deploy, which
# the Phone Alas updates from. A systemd timer runs it daily; run it by hand from the shared checkout to put finished
# work on deploy at once:
#
#   scripts/rebuild-deploy.sh
#
# 1. agents takes in, by merge and on top of what it holds: commits made straight on deploy, if any; upstream/master;
#    each of Henry's open upstream PRs, in number order; each branch on the fork-only list, in its order. What agents
#    already holds is skipped, so nothing of the fork's own is ever rebuilt or lost.
# 2. deploy gets one new commit whose tree is agents' without the agent config ($CONFIG below), and with upstream's
#    tests, which agents leaves out. Its message ends with "Agents: <commit>", the agents commit it was made from. Its
#    parents are the last deploy and, when upstream moved, upstream/master; never agents, or merging deploy back into
#    agents would delete the agent config there.
#
# Both are pushed in one atomic push and never forced. When neither changed, nothing is pushed, so Alas sees no update.
# A checkout that is on agents is then fast-forwarded, when that touches no uncommitted work.
#
# The merges are made with `git merge-tree` and `git commit-tree`, on objects only, so it runs safely in the shared
# checkout while sessions work there. A merge conflict, or any step that fails, gives up the whole run: nothing is
# pushed, and Henry is notified, a conflict naming its PR or branch. Resolve it by making that merge on agents by hand.
# One conflict it settles itself: a test that agents left out and upstream changed stays out.
#
# Taking something out again is a revert on agents. A PR closed upstream unmerged stays in; Henry is told once, and its
# number goes on the keep list, which only records that. A line deleted from the fork-only list only stops new commits
# of that branch from coming in.
#
# Settings, by environment:
#   DEPLOY_BRANCH         the fork's branch Alas runs, deploy
#   DEPLOY_AGENTS         the fork's branch work is done on, agents
#   DEPLOY_UPSTREAM       the upstream remote, upstream; its PR heads are fetched from refs/pull/<n>/head
#   DEPLOY_FORK           the fork remote, origin
#   DEPLOY_UPSTREAM_REPO  the upstream repository for gh, LmeSzinc/AzurLaneAutoScript
#   DEPLOY_KEEP           the keep list, one PR number a line, # comments: .claude/deploy-keep.local.txt in the
#                         shared checkout, which .git/info/exclude keeps out of git
#   DEPLOY_FORK_ONLY      the fork-only list, one branch name a line, # comments: .claude/deploy-fork-only.local.txt
#                         in the shared checkout, which .git/info/exclude keeps out of git
#   DEPLOY_NOTIFY         the notify command, scripts/notify.sh beside this one
#
# It exits 0 once both branches on the fork are up to date; otherwise 1.

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
branch=${DEPLOY_BRANCH:-deploy}
agents=${DEPLOY_AGENTS:-agents}
upstream=${DEPLOY_UPSTREAM:-upstream}
fork=${DEPLOY_FORK:-origin}
upstream_repo=${DEPLOY_UPSTREAM_REPO:-LmeSzinc/AzurLaneAutoScript}
keep=${DEPLOY_KEEP:-$checkout/.claude/deploy-keep.local.txt}
fork_only=${DEPLOY_FORK_ONLY:-$checkout/.claude/deploy-fork-only.local.txt}
notify=${DEPLOY_NOTIFY:-$here/notify.sh}

MERGE_SUBJECT='Deploy: merge upstream PR'
FORK_SUBJECT='Deploy: merge fork branch'

# The agent config: what agents holds and deploy must not. A path of upstream's own under one of these stays on deploy.
CONFIG=(.claude .githooks CLAUDE.md CONTEXT.md docs/adr docs/agents docs/coding-standards scripts selfhost
  skills-lock.json)

say() { echo "rebuild-deploy: $*" >&2; }

notify_henry() { # <title> <body>: a failed notification is reported, never fatal
  "$notify" "$1" "$2" || say "the notification failed: $1"
}

fail() { # <body>: gives up the run
  say "$1"
  notify_henry "部署分支更新失败" "$1 fork 上的 $agents 和 $branch 分支保持上一版。"
  exit 1
}

trap 'fail "第 $LINENO 行出错，没有推送。"' ERR

work=$(mktemp -d)
# PR heads are fetched into refs of this run's own, not FETCH_HEAD, which a session's fetch in the shared checkout
# could overwrite meanwhile.
refs=refs/deploy-rebuild/$$
cleanup() {
  rm -rf "$work"
  git for-each-ref --format='delete %(refname)' "$refs/" | git update-ref --stdin || true
}
trap cleanup EXIT

# --- What is wanted --------------------------------------------------------

cd "$(git rev-parse --show-toplevel)"
git fetch --quiet "$upstream" master || fail "fetch $upstream master 失败。"
upstream_master=$(git rev-parse --verify "refs/remotes/$upstream/master^{commit}")
git fetch --quiet "$fork" "+refs/heads/$agents:refs/remotes/$fork/$agents" || fail "fetch $fork $agents 失败。"
old_agents=$(git rev-parse --verify "refs/remotes/$fork/$agents^{commit}")
old=
if git ls-remote --exit-code --heads "$fork" "$branch" >/dev/null 2>&1; then
  git fetch --quiet "$fork" "+refs/heads/$branch:refs/remotes/$fork/$branch" || fail "fetch $fork $branch 失败。"
  old=$(git rev-parse --verify "refs/remotes/$fork/$branch^{commit}")
fi

gh pr list -R "$upstream_repo" --author @me --state open --limit 200 --json number --jq '.[].number' \
  >"$work/open" || fail "gh 读不出 $upstream_repo 上开着的 PR。"

# A local list's lines, without comments and blank ones; no file is an empty list.
entries() { [[ ! -e $1 ]] || sed -e 's/#.*//' -e 's/[[:space:]]//g' -e '/^$/d' "$1"; }
entries "$keep" >"$work/keep"
entries "$fork_only" >"$work/fork-only"

listed() { grep -qx "$1" "$2"; }

# --- agents ----------------------------------------------------------------

# paths <tree-ish> <file> <path...>: the files under the paths, one a line, sorted, into <file>.
paths() { git -c core.quotePath=false ls-tree -r --name-only "$1" -- "${@:3}" | LC_ALL=C sort >"$2"; }
minus() { LC_ALL=C comm -23 "$1" "$2"; }

paths "$upstream_master" "$work/upstream-tests" tests

# merge_in <head> <subject> <what> [<link>]: merges <head> onto $tip; <what> names it when it fails.
merge_in() {
  local merged=0 tree conflicts
  if git merge-base --is-ancestor "$1" "$tip"; then return 0; fi
  # merge-tree exits 1 on a conflict, and above 1 when it could not merge at all. It prints the tree, then the
  # conflicted files' names.
  git -c core.quotePath=false merge-tree --write-tree --name-only --no-messages "$tip" "$1" >"$work/merge" || merged=$?
  ((merged <= 1)) || fail "git merge-tree 合不了 $3（退出码 $merged）。"
  tree=$(head -n 1 "$work/merge")
  sed 1d "$work/merge" | LC_ALL=C sort -u >"$work/conflicts"

  # Tests that agents left out stay out: those upstream has and $tip lacks, and the conflicts on such files.
  paths "$tip" "$work/tip-tests" tests
  paths "$tree" "$work/tree-tests" tests
  { grep '^tests/' "$work/conflicts" || true; } >"$work/test-conflicts"
  LC_ALL=C sort -u "$work/upstream-tests" "$work/test-conflicts" >"$work/droppable"
  minus "$work/droppable" "$work/tip-tests" >"$work/left-out"
  conflicts=$(minus "$work/conflicts" "$work/left-out" | sed -n 1,5p | paste -sd' ' -)
  [[ -z $conflicts ]] || fail "把 $3 合进 $agents 时冲突，放弃这次更新：$conflicts。在 $agents 上手动合并它并解决冲突，再重跑。${4:-}"
  LC_ALL=C comm -12 "$work/left-out" "$work/tree-tests" >"$work/drop"
  if [[ -s $work/drop ]]; then
    GIT_INDEX_FILE=$work/index git read-tree "$tree"
    GIT_INDEX_FILE=$work/index git update-index --force-remove --stdin <"$work/drop"
    tree=$(GIT_INDEX_FILE=$work/index git write-tree)
  fi

  tip=$(git commit-tree "$tree" -p "$tip" -p "$1" -m "$2" -m "Head: $1")
  say "merged $3 into $agents"
}

tip=$old_agents

# A deploy tip that this script did not make holds commits made straight on it.
if [[ -n $old && -z $(git log -1 --format='%(trailers:key=Agents,valueonly)' "$old") ]]; then
  merge_in "$old" "Merge $branch into $agents" "$branch 分支"
fi

merge_in "$upstream_master" "Merge upstream/master into $agents" "upstream/master"

while read -r n; do
  git fetch --quiet "$upstream" "+refs/pull/$n/head:$refs/$n" || fail "fetch PR $n 的头失败。"
  merge_in "$(git rev-parse --verify "$refs/$n^{commit}")" "$MERGE_SUBJECT $n" "PR $n" \
    "https://github.com/$upstream_repo/pull/$n"
done < <(sort -nu "$work/open")

# A branch missing from the fork fails the run rather than dropping out unseen.
while read -r name; do
  git fetch --quiet "$fork" "+refs/heads/$name:$refs/fork/$name" ||
    fail "fork 上找不到自用分支 $name，或 fetch 失败，放弃这次更新。"
  merge_in "$(git rev-parse --verify "$refs/fork/$name^{commit}")" "$FORK_SUBJECT $name" "自用分支 $name"
done <"$work/fork-only"

# A merge that takes agent config away is a mistake somewhere, such as agents merged into deploy by hand.
paths "$old_agents" "$work/config-before" "${CONFIG[@]}"
paths "$tip" "$work/config-after" "${CONFIG[@]}"
lost=$(minus "$work/config-before" "$work/config-after" | sed -n 1,5p | paste -sd' ' -)
[[ -z $lost ]] || fail "合并会删掉 $agents 上的协作文件，放弃这次更新：$lost。"

# --- deploy ----------------------------------------------------------------

export GIT_INDEX_FILE=$work/deploy-index
git read-tree "$tip"
git update-index --force-remove --stdin <"$work/config-after"
paths "$tip" "$work/tip-tests" tests
paths "$upstream_master" "$work/restore" "${CONFIG[@]}"
minus "$work/upstream-tests" "$work/tip-tests" >>"$work/restore"
while IFS= read -r file; do
  git ls-tree "$upstream_master" -- "$file"
done <"$work/restore" | git update-index --index-info
tree=$(git write-tree)
unset GIT_INDEX_FILE

new=$old
if [[ -z $old || $tree != $(git rev-parse "$old^{tree}") ]]; then
  parents=()
  [[ -z $old ]] || parents+=(-p "$old")
  if [[ -z $old ]] || ! git merge-base --is-ancestor "$upstream_master" "$old"; then
    parents+=(-p "$upstream_master")
  fi
  new=$(git commit-tree "$tree" "${parents[@]}" -m "Deploy: update from $agents $(git rev-parse --short "$tip")" \
    -m "Agents: $tip")
fi

# --- The push --------------------------------------------------------------

if [[ $tip == "$old_agents" && $new == "$old" ]]; then
  say "$agents and $branch are up to date; nothing pushed"
else
  # Not forced: a branch that moved since it was read above refuses the push, and --atomic then keeps the other as it was.
  git push --quiet --atomic "$fork" "$tip:refs/heads/$agents" "$new:refs/heads/$branch" ||
    fail "push 到 $fork 失败，$agents 或 $branch 可能刚被别人更新过，重跑一次即可。"
  say "pushed $agents $(git rev-parse --short "$tip") and $branch $(git rev-parse --short "$new")"
fi

if [[ $(git symbolic-ref --quiet HEAD) == "refs/heads/$agents" ]]; then
  git merge --quiet --ff-only "$tip" >&2 || say "this checkout's $agents was not fast-forwarded; pull it by hand"
fi

# --- PRs closed unmerged ---------------------------------------------------

# Told after the push, so a run that fails says nothing about them yet.
while read -r n; do
  if listed "$n" "$work/open" || listed "$n" "$work/keep"; then continue; fi
  state=$(gh pr view "$n" -R "$upstream_repo" --json state --jq .state) || {
    say "gh could not read PR $n's state"
    continue
  }
  [[ $state == CLOSED ]] || continue
  echo "$n" >>"$keep"
  notify_henry "PR $n 被 upstream 关闭、未合并" "它的改动还在 $agents 和 $branch 里。要去掉：在 $agents 上撤销（git revert）它的合并。https://github.com/$upstream_repo/pull/$n"
done < <(git log --format=%s "$upstream_master..$tip" | sed -n "s/^$MERGE_SUBJECT \([0-9][0-9]*\)\$/\1/p" | sort -nu)
