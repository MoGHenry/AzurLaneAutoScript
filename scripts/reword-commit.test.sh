#!/usr/bin/env bash
# Tests for scripts/reword-commit.sh, in throwaway repositories. Needs bash and git 2.44 or later.
#
#   scripts/reword-commit.test.sh    exit 0 when every case passes, 1 otherwise

set -uo pipefail
# The scratch repos' remote is origin, and their base origin/main.
export REWORD_BASE=origin/main

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
reword=$here/reword-commit.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Run from a hook itself, this test would send its git commands to the repository being committed to.
unset "${!GIT_@}"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid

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

# fresh <name>: a repository at $work/<name> with a base commit, then feat, test and docs commits, each adding a file,
# a bare remote holding the base as origin/main, and the branch checked out. Prints its path.
fresh() {
  local repo=$work/$1
  git init --quiet --bare "$work/$1.remote"
  git init --quiet --initial-branch=main "$repo"
  (
    cd "$repo" || exit 1
    git remote add origin "$work/$1.remote"
    echo base >base && git add base && git commit --quiet -m "chore: base"
    git push --quiet origin main
    git switch --quiet -c branch
    printf 'feat(x): a\n\nThe old body.\n\nRefs: #1\n' >msg
    echo a >a && git add a && git commit --quiet -F msg
    echo b >b && git add b && git commit --quiet -m "test(x): b"
    echo c >c && git add c && git commit --quiet -m "docs: c"
    rm msg
  )
  echo "$repo"
}

# main_moves <name>: another clone of <name>'s remote adds a commit to main, and <name> fetches it.
main_moves() {
  (cd "$work" && git clone --quiet "$work/$1.remote" "$1.other" && cd "$1.other" &&
    echo later >later && git add later && git commit --quiet -m "chore: later" && git push --quiet origin main)
  git -C "$work/$1" fetch --quiet
}

subjects() { git -C "$1" log --format=%s origin/main..HEAD | tr '\n' ';'; }

new=$work/new.txt
printf 'feat(x): a, reworded\n\nThe new body.\n# A line starting with a hash stays.\n\nRefs: #1\n' >"$new"

repo=$(fresh ok)
tree=$(git -C "$repo" rev-parse 'HEAD^{tree}')
out=$(cd "$repo" && "$reword" HEAD~2 "$new" 2>&1)
check "it exits 0 on a commit after the base" 0 $?
check "the branch keeps its three commits, the first with the new subject" \
  "docs: c;test(x): b;feat(x): a, reworded;" "$(subjects "$repo")"
check "the commit's message is the file's, its # line and trailer included" \
  "$(cat "$new")" "$(git -C "$repo" log -1 --format=%B HEAD~2 | git stripspace)"
check "the tree is the one it started with" "$tree" "$(git -C "$repo" rev-parse 'HEAD^{tree}')"
check "the later commits keep their messages" "test(x): b" "$(git -C "$repo" log -1 --format=%B HEAD~1 | git stripspace)"
check "it names the new SHA" 1 "$(grep -c 'is now' <<<"$out")"

repo=$(fresh tip)
out=$(cd "$repo" && "$reword" HEAD "$new" 2>&1)
check "it rewords the tip too" "0 feat(x): a, reworded;" "$? $(git -C "$repo" log -1 --format=%s | tr '\n' ';')"

repo=$(fresh moved)
# main moves after the branch point; the default base is still the merge-base, so the branch is not rebased onto it.
main_moves moved
point=$(git -C "$repo" merge-base HEAD origin/main)
(cd "$repo" && "$reword" HEAD~2 "$new" >/dev/null 2>&1)
check "with main moved on, it exits 0 and keeps the branch point" "0 $point" \
  "$? $(git -C "$repo" rev-parse HEAD~3)"

refused() { # <what> <repo> <arguments...>: the script exits 1, prints its reason, and leaves HEAD as it was
  local head out
  head=$(git -C "$2" rev-parse HEAD)
  out=$(cd "$2" && "$reword" "${@:3}" 2>&1)
  check "$1: exits 1" 1 $?
  check "$1: says why" 1 "$(grep -c '^reword-commit: ' <<<"$out")"
  check "$1: leaves HEAD" "$head" "$(git -C "$2" rev-parse HEAD)"
}

repo=$(fresh refuse)
refused "the base commit itself" "$repo" origin/main "$new"
refused "a commit that is not one" "$repo" nothing-here "$new"
refused "a missing message file" "$repo" HEAD~2 "$work/no-such-file"
echo dirty >>"$repo/a"
refused "a working tree with changes" "$repo" HEAD~2 "$new"
git -C "$repo" checkout --quiet -- a
git -C "$repo" push --quiet origin branch
refused "a commit a remote branch holds" "$repo" HEAD~2 "$new"

repo=$(fresh merged)
# A merge of main on the branch, as sessions.md has a branch catch up: a rebase without --rebase-merges would drop it.
main_moves merged
git -C "$repo" merge --quiet --no-edit origin/main
refused "a branch with a merge on it" "$repo" HEAD~3 "$new"

echo "reword-commit.test.sh: $passed passed, $failed failed"
((failed == 0))
