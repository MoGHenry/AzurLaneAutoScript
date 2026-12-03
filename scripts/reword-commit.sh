#!/usr/bin/env bash
# Gives an unpushed commit a new message, without `git rebase -i`, which sessions here cannot run.
#
#   scripts/reword-commit.sh <commit> <message file>
#
# The message file holds the whole new message, subject and trailers included. The script makes a `--fixup=reword:`
# commit whose message is `amend! <the commit's subject>`, a blank line and the file, then squashes it with
# `git rebase --autosquash` onto `git merge-base HEAD <base>`, not <base> itself: a base that moved would rebase the
# branch onto it too. <base> is $REWORD_BASE, upstream/master by default, where this fork's work branches start; on the
# agents branch, use REWORD_BASE=origin/agents. The editor route cleans the message with
# `--cleanup=whitespace`, so a line starting with `#` stays (#151).
#
# It exits 0 once the commit at the same place on the branch has exactly the file's message, after git's whitespace
# cleanup, and HEAD's tree is the one it started with; otherwise 1, saying why. It refuses a commit that is not on
# the branch, one a remote branch holds, a branch with a merge on it, which the rebase would drop, and a working tree
# with changes. Why it exists: a pushed commit cannot be fixed without a force push, which the guardrail hook blocks.

set -euo pipefail

die() {
  echo "reword-commit: $*" >&2
  exit 1
}

(($# == 2)) || die "usage: scripts/reword-commit.sh <commit> <message file>"
commit=$(git rev-parse --verify --quiet "$1^{commit}") || die "$1 is not a commit"
message=$2
[[ -f $message ]] || die "no message file at $message"
base_ref=${REWORD_BASE:-upstream/master}
base=$(git merge-base HEAD "$base_ref") || die "HEAD and $base_ref have no merge-base"

git merge-base --is-ancestor "$commit" HEAD || die "$1 is not on HEAD's history"
! git merge-base --is-ancestor "$commit" "$base" || die "$1 is not after the base, $(git rev-parse --short "$base")"
[[ -z $(git rev-list --merges "$base..HEAD") ]] ||
  die "the branch has a merge on it, which the rebase would drop; reword with --rebase-merges by hand"
[[ -z $(git branch --remotes --contains "$commit") ]] || die "a remote branch holds $1; rewording it needs a force push"
git diff --quiet && git diff --cached --quiet || die "the working tree has changes; commit or set them aside first"

old_head=$(git rev-parse HEAD)
old_tree=$(git rev-parse "HEAD^{tree}")
# Where the commit sits on the branch, counted from the base, so its rewritten self can be found after the rebase.
place=$(git rev-list --count "$base..$commit")

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
{
  printf 'amend! %s\n\n' "$(git log -1 --format=%s "$commit")"
  cat "$message"
} >"$work/msg"

GIT_EDITOR="cp $(printf %q "$work/msg")" git commit --quiet --fixup="reword:$commit" --cleanup=whitespace
if ! git rebase --quiet --autosquash "$base" >"$work/rebase.log" 2>&1; then
  cat "$work/rebase.log" >&2
  git rebase --abort 2>/dev/null || true
  git reset --quiet --soft "$old_head"
  die "the rebase failed and was undone; HEAD is $(git rev-parse --short HEAD) again"
fi

rewritten=$(git rev-list --reverse "$base..HEAD" | sed -n "${place}p")
if ! diff <(git stripspace <"$message") <(git log -1 --format=%B "$rewritten" | git stripspace) >"$work/diff"; then
  cat "$work/diff" >&2
  die "$(git rev-parse --short "$rewritten")'s message is not the file's (< file, > commit); the old tip is $old_head"
fi
[[ $(git rev-parse "HEAD^{tree}") == "$old_tree" ]] || die "HEAD's tree changed; the old tip is $old_head"

echo "reword-commit: $(git rev-parse --short "$commit") is now $(git rev-parse --short "$rewritten"); HEAD $(git rev-parse --short "$old_head") -> $(git rev-parse --short HEAD)"
