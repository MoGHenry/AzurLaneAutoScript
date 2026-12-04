#!/usr/bin/env bash
# Rebuilds the fork's deploy branch, which the self-hosted Alas updates from: upstream/master with each of Henry's
# open upstream PRs merged in, in PR number order, then each branch on the fork-only list, in the list's order
# (ADR-0001). A systemd timer runs it daily; run it by hand from the shared checkout so a PR just opened need not wait
# a day:
#
#   scripts/rebuild-deploy.sh
#
# The merges are made with `git merge-tree` and `git commit-tree`, on objects only: no working tree is touched, so it
# runs safely in the shared checkout while sessions work there. Each merge's subject records why it is in: "Deploy:
# merge upstream PR <n>" for a PR open at the time, "Deploy: keep closed upstream PR <n>" for one on the keep list,
# "Deploy: merge fork branch <name>" for a branch on the fork-only list. The next rebuild reads the first back from the
# fork's deploy branch, to tell which PRs were in as open last time; the keep list, a local file this script appends
# to, says which closed ones stay:
#
#   - a PR merged last time as open and now not open: if upstream merged it, it drops out silently; if upstream closed
#     it unmerged, its number goes on the keep list, Henry is notified to keep or drop it, and it stays in.
#   - a PR on the keep list stays in until Henry deletes its line there.
#
# The fork-only list, a local file this script only reads, names the fork branches that carry a change Henry keeps
# for himself and never offers upstream, such as one for a selectable rerun: one branch name a line, # comments. Each
# rebuild merges what it lists then, after the PRs, fetched from the fork's refs/heads/<name>; nothing is read back
# from the deploy branch. A branch leaves when Henry deletes its line, and no file, or one of comments only, merges
# none. A listed branch the fork lacks fails the rebuild, rather than dropping out unseen.
#
# A merge conflict, or any step that fails, gives up the whole rebuild: nothing is pushed, the fork's deploy branch
# stays as it was, and Henry is notified, a conflict naming its PR or fork branch. When the new tree and the merges'
# subjects are the deploy branch's, nothing is pushed either, so Alas sees no update.
#
# Settings, by environment:
#   DEPLOY_BRANCH         the fork's branch, deploy
#   DEPLOY_UPSTREAM       the upstream remote, upstream; its PR heads are fetched from refs/pull/<n>/head
#   DEPLOY_FORK           the fork remote, origin
#   DEPLOY_UPSTREAM_REPO  the upstream repository for gh, LmeSzinc/AzurLaneAutoScript
#   DEPLOY_KEEP           the keep list, one PR number a line, # comments: .claude/deploy-keep.local.txt in the
#                         shared checkout, which .git/info/exclude keeps out of git
#   DEPLOY_FORK_ONLY      the fork-only list, one branch name a line, # comments: .claude/deploy-fork-only.local.txt
#                         in the shared checkout, which .git/info/exclude keeps out of git
#   DEPLOY_NOTIFY         the notify command, scripts/notify.sh beside this one
#
# It exits 0 once the fork's deploy branch is the rebuilt one, or already had its tree and merges; otherwise 1.

set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checkout=$(cd "$here/.." && pwd)
branch=${DEPLOY_BRANCH:-deploy}
upstream=${DEPLOY_UPSTREAM:-upstream}
fork=${DEPLOY_FORK:-origin}
upstream_repo=${DEPLOY_UPSTREAM_REPO:-LmeSzinc/AzurLaneAutoScript}
keep=${DEPLOY_KEEP:-$checkout/.claude/deploy-keep.local.txt}
fork_only=${DEPLOY_FORK_ONLY:-$checkout/.claude/deploy-fork-only.local.txt}
notify=${DEPLOY_NOTIFY:-$here/notify.sh}

MERGE_SUBJECT='Deploy: merge upstream PR'
KEEP_SUBJECT='Deploy: keep closed upstream PR'
FORK_SUBJECT='Deploy: merge fork branch'

say() { echo "rebuild-deploy: $*" >&2; }

notify_henry() { # <title> <body>: a failed notification is reported, never fatal
  "$notify" "$1" "$2" || say "the notification failed: $1"
}

fail() { # <body>: gives up the rebuild
  say "$1"
  notify_henry "部署分支重建失败" "$1 fork 上的 $branch 分支保持上一版。"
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

# The merges' subjects on top of upstream's history: the record the next rebuild reads.
record() { git log --first-parent --format=%s "$(git merge-base "$1" "$upstream_master")..$1"; }

# --- What is wanted --------------------------------------------------------

git fetch --quiet "$upstream" master || fail "fetch $upstream master 失败。"
upstream_master=$(git rev-parse --verify "refs/remotes/$upstream/master^{commit}")
old=
if git ls-remote --exit-code --heads "$fork" "$branch" >/dev/null 2>&1; then
  git fetch --quiet "$fork" "+refs/heads/$branch:refs/remotes/$fork/$branch" || fail "fetch $fork $branch 失败。"
  old=$(git rev-parse --verify "refs/remotes/$fork/$branch^{commit}")
fi

gh pr list -R "$upstream_repo" --author @me --state open --limit 200 --json number --jq '.[].number' \
  >"$work/open" || fail "gh 读不出 $upstream_repo 上开着的 PR。"

# The keep list's numbers, without comments and blank lines.
touch "$keep"
sed -e 's/#.*//' -e 's/[[:space:]]//g' -e '/^$/d' "$keep" >"$work/keep"

# What the deploy branch held last time: the PRs merged in as open.
: >"$work/last-open"
if [[ -n $old ]]; then
  record "$old" | sed -n "s/^$MERGE_SUBJECT \([0-9][0-9]*\)\$/\1/p" >"$work/last-open"
fi

# The fork-only list's branch names, in its order; no file is an empty list.
: >"$work/fork-only"
[[ ! -e $fork_only ]] || sed -e 's/#.*//' -e 's/[[:space:]]//g' -e '/^$/d' "$fork_only" >"$work/fork-only"

listed() { grep -qx "$1" "$2"; }

while read -r n; do
  listed "$n" "$work/open" && continue
  state=$(gh pr view "$n" -R "$upstream_repo" --json state --jq .state) || fail "gh 读不出 PR $n 的状态。"
  case $state in
    MERGED) say "PR $n was merged upstream; it drops out" ;;
    CLOSED)
      listed "$n" "$work/keep" && continue
      echo "$n" >>"$keep"
      echo "$n" >>"$work/keep"
      say "PR $n was closed unmerged; it goes on the keep list"
      notify_henry "PR $n 被 upstream 关闭、未合并" "它还在部署分支里，号码已写进保留清单 $keep。要去掉：删掉那一行，下次重建就不再合入。https://github.com/$upstream_repo/pull/$n"
      ;;
    *) fail "PR $n 不在开着的 PR 里，状态却是 $state。" ;;
  esac
done <"$work/last-open"

# --- The rebuild -----------------------------------------------------------

# merge_in <head> <subject> <what> [<link>]: merges <head> onto $tip; <what> names it when it fails.
merge_in() {
  local merged=0 tree
  # merge-tree exits 1 on a conflict, and above 1 when it could not merge at all.
  tree=$(git merge-tree --write-tree --no-messages "$tip" "$1") || merged=$?
  ((merged != 1)) || fail "合入 $3 时冲突，放弃整次重建。${4:-}"
  ((merged == 0)) || fail "git merge-tree 合不了 $3（退出码 $merged）。"
  tip=$(git commit-tree "${tree%%$'\n'*}" -p "$tip" -p "$1" -m "$2" -m "Head: $1")
}

tip=$upstream_master
while read -r n; do
  if listed "$n" "$work/open"; then subject="$MERGE_SUBJECT $n"; else subject="$KEEP_SUBJECT $n"; fi
  git fetch --quiet "$upstream" "+refs/pull/$n/head:$refs/$n" || fail "fetch PR $n 的头失败。"
  merge_in "$(git rev-parse --verify "$refs/$n^{commit}")" "$subject" "PR $n" \
    "https://github.com/$upstream_repo/pull/$n"
  say "merged PR $n"
done < <(sort -nu "$work/open" "$work/keep")

# The fork-only list's branches, after the PRs, in the list's order. A branch missing from the fork fails the rebuild
# rather than dropping out unseen.
while read -r name; do
  git fetch --quiet "$fork" "+refs/heads/$name:$refs/fork/$name" ||
    fail "fork 上找不到自用分支 $name，或 fetch 失败，放弃整次重建。"
  merge_in "$(git rev-parse --verify "$refs/fork/$name^{commit}")" "$FORK_SUBJECT $name" "自用分支 $name"
  say "merged fork branch $name"
done <"$work/fork-only"

if [[ -n $old && $(git rev-parse "$tip^{tree}") == $(git rev-parse "$old^{tree}") &&
  $(record "$tip") == $(record "$old") ]]; then
  say "the deploy branch already has this tree and these merges; nothing pushed"
  exit 0
fi

# The lease: the push goes through only if the fork's branch is still the one read above.
git push --quiet --force-with-lease="refs/heads/$branch:$old" "$fork" "$tip:refs/heads/$branch" ||
  fail "push 到 $fork $branch 失败。"
say "pushed $branch: $(git rev-parse --short "$tip")"
