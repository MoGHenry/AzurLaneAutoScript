#!/usr/bin/env bash
# Tests for .claude/hooks/block-dangerous-git.sh. Needs bash, git, jq, grep, coreutils and node; no gh or network.
#
#   .claude/hooks/block-dangerous-git.test.sh    exit 0 when every case passes, 1 otherwise
#
# A case is a row of a table: the exit code the hook must return (2 = blocked,
# 0 = allowed), a space, then a command line. None of these commands is executed:
# each is only placed in the JSON the hook reads on stdin,
# {"cwd":"...","tool_input":{"command":"..."}}. The cwd is a scratch repo, on a branch
# unless a case says master. No case needs gh: the hook refuses every merge without
# asking GitHub, and a stand-in gh that always fails comes first on PATH to prove it.

set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
hook=$here/block-dangerous-git.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Run from a hook itself, this test would start with git's variables, and the scratch repos' git commands would go to
# the repo being committed to.
unset "${!GIT_@}"

on_branch=$work/on-branch
on_master=$work/on-master
git init -q -b fix/x "$on_branch"
git init -q -b master "$on_master"
cwd=$on_branch

mkdir "$work/fake"
cat >"$work/fake/gh" <<'EOF'
#!/usr/bin/env bash
exit 1
EOF
chmod +x "$work/fake/gh"
export PATH=$work/fake:$PATH work

passed=0
failed=0

check() { # <what> <want> <got>
  if [[ $2 == "$3" ]]; then
    passed=$((passed + 1))
  else
    failed=$((failed + 1))
    echo "FAIL: want $2, got $3: $1"
  fi
}

ask() { # <command>: runs the hook on it, in $cwd
  jq -n --arg c "$1" --arg d "$cwd" '{cwd: $d, tool_input: {command: $c}}' | "$hook"
}

judge() { # <want> <command>
  ask "$2" 2>/dev/null
  check "$2 (in ${cwd##*/})" "$1" "$?"
}

# rows: runs the table on stdin, one row per hook run.
rows() {
  local row
  while IFS= read -r row; do
    [[ -z $row || $row == \#* ]] && continue
    judge "${row%% *}" "${row#* }"
  done
}

# --- Issue #9, done-criterion 3 ---------------------------------------------

rows <<'EOF'
2 git push --mirror
2 git checkout -- ./
2 /usr/bin/git reset --hard
EOF

# --- git reached by a path, or written as a quoted word ---------------------

rows <<'EOF'
2 /usr/local/bin/git clean -fd
2 ~/bin/git push --force
2 sudo /usr/bin/git reset --hard
2 "/usr/bin/git" reset --hard
2 "git" reset --hard
2 'git' reset --hard
0 /usr/bin/git status
2 /usr/bin/git push origin master
0 /usr/bin/git push origin fix/x
0 cat .git/config
0 ls ~/src/git
EOF

# --- Only the word git starts a git command ---------------------------------

rows <<'EOF'
0 my-git reset --hard
0 foo.git checkout .
0 legit reset --hard
0 ls /srv/my_git clean -f
2 echo 再git reset --hard
EOF

# --- A command that ends at a bracket, a quote, a redirect or an operator ---

rows <<'EOF'
2 (cd /tmp/x && git reset --hard)
2 bash -c "git reset --hard"
2 sh -c 'git clean -fd'
2 out=$(git checkout .)
2 x=`git reset --hard`
2 {git reset --hard}
2 git reset --hard>/dev/null
2 git reset --hard</dev/null
2 git reset --hard&>/dev/null
2 git reset --hard""
2 git reset --hard''
2 git reset --hard`true`
2 git clean -fd; echo done
2 git clean -fd|cat
2 git checkout .&&git status
EOF

# --- Quoted twice, as when a command goes through ssh, su or sudo -----------

rows <<'EOF'
2 bash -c "bash -c \"git reset --hard\""
2 ssh host "sudo -u app bash -c \"cd /srv/app && git reset --hard\""
2 su - henry -c "bash -lc \"git clean -fd\""
2 printf 'git reset --hard\n' | bash
EOF

# --- Options between git and the subcommand ---------------------------------

rows <<'EOF'
2 git -C /tmp/x clean -fd
2 git -C /tmp/x checkout .
2 git -C /tmp/x branch -D foo
2 git -C "/tmp/a b" reset --hard
2 git -C '/tmp/a b' reset --hard
2 git -C /tmp/a\ b reset --hard
2 git -C $(git rev-parse --show-toplevel) reset --hard
2 git -C "$(dirname "$f")" reset --hard
2 git -c core.editor=true reset --hard
2 git -c user.name="Henry M" -c user.email=h@example.invalid reset --hard
2 git -c user.name='Henry M' reset --hard
2 git --no-pager -C /tmp/x reset --hard
2 git -P reset --hard
2 git --git-dir /tmp/x/.git --work-tree /tmp/x reset --hard
2 git --git-dir=/tmp/x/.git --work-tree=/tmp/x reset --hard
2 git --namespace foo push --force
2 git --config-env http.extraHeader=AUTH push --force
2 git --attr-source HEAD checkout .
0 git -C /nonexistent/x push
0 git -C "$D" push
0 git -C . checkout master
0 git -C . status
EOF

# --- The flag may come after other arguments, quoted or computed ------------

rows <<'EOF'
2 git reset HEAD~1 --hard
2 git clean -d -f
2 git branch foo -D
2 git push origin "$(git branch --show-current | tr -d ' ')" --force
2 git push origin $(git branch | grep '*' | cut -c3-) --force
2 git push origin `git branch --show-current` --force
2 git push origin $(basename $(git symbolic-ref HEAD)) --force
2 git push origin "feat/a&b" --force
2 git reset "$(git log --format=%H -1 | head -1)" --hard
2 git checkout "feat/R&D" -- .
2 git branch -d "feat/a&b" -f
2 git clean -e "a|b" -f
2 git reset 2>&1 --hard
2 git clean -fd 2>&1 | tail -3
0 git push origin fix/x 2>&1 | tail -3
0 git push origin fix/x | grep -f /tmp/patterns.txt
0 git push origin "$(git branch --show-current | cut -d/ -f2)"
EOF

# --- Every spelling of the whole working tree -------------------------------

rows <<'EOF'
2 git checkout ./
2 git checkout -- ./.
2 git restore ./
2 git restore -- ./
2 git checkout -- "."
2 git checkout -- '.'
2 git checkout -- :/
2 git restore :/
2 git checkout -- ':/*'
2 git checkout -- ':(top)'
2 git checkout HEAD -- .
2 git checkout HEAD~2 -- ./
2 git restore --source=HEAD --staged --worktree -- .
2 git checkout -- *
2 git restore '*'
2 git checkout -- ./*
2 git checkout -- */
2 git checkout -- '**/*'
2 git checkout -- \*
2 cd src && git checkout -- ..
2 git restore -- ..
2 git checkout -- ../..
2 git checkout --theirs .
0 git checkout .gitignore
0 git checkout -- .github/workflows/ci.yml
0 git restore .env.example
0 git restore ./src/app.tsx
0 git checkout ../sibling/file.txt
0 git restore -- ../README.md
0 git checkout -- *.md
0 git checkout :/docs/adr
0 git checkout -- ':(top)docs/adr'
0 git checkout -b fix/v1.2
0 git checkout master && ls .
0 git checkout master; ls .
0 git add . && git status
EOF

# --- Everything except one path is the whole working tree too ---------------
# A pathspec that only excludes is blocked wherever it stands, so the last row
# is blocked although it names a directory.

rows <<'EOF'
2 git restore -- ':!bun.lock'
2 git checkout -- ':^docs'
2 git restore ':(exclude)bun.lock'
2 git restore -- . ':!bun.lock'
2 git restore -- src ':!src/gen'
EOF

# --- Unstaging is not discarding --------------------------------------------
# git restore --staged touches the index only. With --worktree it is blocked.

rows <<'EOF'
0 git restore --staged .
0 git restore --staged -- .
0 git restore -S .
0 git restore --staged :/
0 git restore . --staged
0 git restore --staged . && git status
0 out=$(git restore --staged . 2>&1)
2 git restore --staged --worktree .
2 git restore -SW .
2 git restore --staged . --worktree
2 git restore --staged . && git restore .
2 bash -c "git restore ." && echo --staged "x"
2 bash -c "git restore ." && grep " --staged " notes.txt
EOF

# --- Every spelling of a forced push ----------------------------------------

rows <<'EOF'
2 git push --mirror origin
2 git push origin --mirror
2 git push origin "+master"
2 git push origin '+refs/heads/master:refs/heads/master'
2 git push --force-if-includes origin master
2 git push --dry-run --force
0 git push origin fix/add-f-flag
0 git push origin fix/a+b
0 git push --set-upstream origin fix/secret-defences-gaps
0 git clone --mirror https://example.invalid/repo.git
EOF

# --- Every spelling of a forced branch delete -------------------------------

rows <<'EOF'
2 git branch -d -f foo
2 git branch -f -d foo
2 git branch -d foo -f
2 git branch -f foo -d
2 git branch -df foo
2 git branch -fd foo
2 git branch --delete -f foo
2 git branch --force --delete foo
2 git branch -rD origin/foo
0 git branch -d feature-f
0 git branch -f backup HEAD~1
0 git branch --show-current
0 git branch -a --sort=-committerdate
EOF

# --- A clean that deletes nothing -------------------------------------------
# With -n or --dry-run, git clean only lists. The flag must stand before any
# quote: text after a quote may belong to another command.

rows <<'EOF'
0 git clean -nfd
0 git clean -fdn
0 git clean -n -f
0 git clean -fd --dry-run
0 git clean --dry-run --force -d
0 git clean -nfdx -e node_modules
0 git clean -nd | grep -f /tmp/patterns.txt
0 bash -c "git clean -nfd"
2 git clean -fd -e node_modules
2 git clean -fd && git clean -n
2 bash -c "git clean -fd" && head -n "5" notes.txt
2 bash -c "git clean -fd" && grep " -n " notes.txt
EOF

# --- A commit that skips the secret scan ------------------------------------
# The pre-commit hook runs scripts/check-secrets.sh. A commit that skips its
# hooks, or a hooks path that points anywhere but .githooks, skips the scan.
# Reading the hooks path, and setting it to .githooks (a new clone has to), pass.
# On the commit itself, -c core.hooksPath=... is refused whatever the value:
# git config sets it once, and the hook does not weigh one -c against another.

rows <<'EOF'
2 git commit --no-verify -m "wip"
2 git commit -m "wip" --no-verify
2 git commit -n -m "wip"
2 git commit -nm "wip"
2 git commit -anm "wip"
2 git commit -a -n
2 git commit -pn
2 git commit -sn -m "wip"
2 git commit -vn -m "wip"
2 git commit -qn -m "wip"
2 git commit -en -m "wip"
2 git commit -in notes.md -m "wip"
2 git commit -on notes.md -m "wip"
2 git -C /tmp/x commit --no-verify -F /tmp/message.txt
2 git -C /tmp/x -c core.hooksPath=/dev/null commit -m "wip"
2 git -c core.hooksPath=/dev/null commit -m "wip"
2 git -c core.hooksPath=.githooks -c core.hooksPath=/dev/null commit -m "wip"
2 git -c core.hooksPath=.githooks commit -m "wip"
2 git -c core.hookspath=/dev/null commit -m "wip"
2 git -c "core.hooksPath=/dev/null" commit -m "wip"
2 git --config-env=core.hooksPath=EMPTY commit -m "wip"
2 git --config-env core.hooksPath=EMPTY commit -m "wip"
2 git config core.hooksPath /dev/null
2 git config --local core.hooksPath .git/hooks
2 git config core.hooksPath ""
2 git config core.hooksPath .githooks-off
2 git config core.hooksPath _githooks
2 git config core.hooksPath /tmp/hooks
2 git config core.hooksPath /home/u/AzurLaneAutoScript/.githooks-off
2 git config core.hooksPath "/home/u/x/.githooks/../elsewhere"
2 git config core.hooksPath 0
2 git config core.hooksPath /dev/null .githooks
2 git config --unset core.hooksPath
2 git config --unset-all core.hooksPath
2 git config unset core.hooksPath
2 git config set core.hooksPath /tmp/hooks
2 git config --global core.hooksPath ~/.git-hooks
2 git config "core.hooksPath" /dev/null
2 git -C /tmp/x config core.hookspath /dev/null
2 cd /tmp/x && git config core.hooksPath /dev/null && git commit -m "wip"
2 echo "to skip the scan: git commit --no-verify"
0 git config core.hooksPath .githooks
0 git config core.hooksPath /home/u/repos/AzurLaneAutoScript/.githooks
0 git config --local core.hooksPath .githooks
0 git config set core.hooksPath .githooks
0 git config core.hooksPath ".githooks"
0 git config core.hooksPath
0 git config --get core.hooksPath
0 git config get core.hooksPath
0 git config core.hooksPath 2>/dev/null
0 git config core.hooksPath >/dev/null
0 git config core.hooksPath </dev/null
0 git config core.hooksPath &>/dev/null
0 git config core.hooksPath || echo "not set"
0 git config --get core.hooksPath # prints .githooks
0 git config core.hooksPath .githooks && git config core.hooksPath
0 git config --list --show-origin
0 git config user.name "Henry M"
0 git config --unset user.signingkey
0 git commit -m "docs: say why --no-verify is refused"
0 git commit -m "docs: -c core.hooksPath=/dev/null is refused too"
0 git commit -F /tmp/message.txt
0 git commit -am "fix(nav): close the menu"
0 git commit --amend --no-edit
0 git commit -uno -m "wip"
0 git commit -m note
0 git commit -mnote
0 git commit -m "n"
0 git commit -s -q -m "wip"
0 git commit --dry-run
0 git -c user.name="Henry M" commit -m "wip"
0 git merge --no-verify feature/x
0 git push --no-verify origin fix/x
0 git log --oneline -n 5
EOF

# --- master mirrors upstream and takes no push --------------------------------
# By name, by refspec, as a delete, or with every branch. A mention is blocked like
# the real command. Other branches pass, and so does master as the source of another.

rows <<'EOF'
2 git push origin master
2 git push origin master 2>&1 | tail -3
2 git push origin master | grep -f /tmp/patterns.txt
2 git push --no-verify origin master
2 git push origin fix/x master
2 git push origin HEAD:master
2 git push origin fix/x:master
2 git push origin refs/heads/master
2 git push origin HEAD:refs/heads/master
2 git push origin :master
2 git push origin :refs/heads/master
2 git push origin --delete master
2 git push origin -d master
2 git push --delete origin master
2 git push origin "master"
2 git push origin 'HEAD:master'
2 git push origin "$(git rev-parse HEAD):master"
2 git push origin $(git rev-parse HEAD):master
2 git push https://example.invalid/repo.git master
2 git push --all
2 git push origin --all
2 git push --branches origin
2 git push origin '*:*'
2 git push origin "*:*"
2 git push origin 'refs/heads/*:refs/heads/*'
2 git push origin 'refs/heads/*'
2 git push origin :
2 git push origin : 2>&1
2 git -C /nonexistent/x push origin master
2 cd /nonexistent/x && git push origin master
2 bash -c "git push origin master"
2 echo "git push origin master"
2 git commit -m "docs: git push origin master is refused"
0 git push origin fix/master
0 git push origin master-fixes
0 git push origin master:fix/x
0 git push origin HEAD:fix/master
0 git push origin origin/master:fix/x
0 git push origin refs/tags/master
0 git push origin --delete fix/x
0 git push origin 'fix/*:fix/*'
0 git push origin :fix/x
0 git push origin "$b"
0 git push -u origin HEAD
0 git push origin @
0 git push --tags
0 git fetch origin master
0 git pull origin master
0 git merge origin/master
0 git switch master
EOF

judge 2 'git push \
  origin master'

# --- A push that names no branch pushes the one it runs on --------------------
# On master that is master. The call may say where it runs: its -C, or the last cd before it.
# A remote alone, HEAD, @ and a branch worked out at run time all mean the current branch;
# --tags alone pushes only tags.

cwd=$on_master
rows <<'EOF'
2 git push
2 git push origin
2 git push -u origin
2 git push origin HEAD
2 git push -u origin HEAD
2 git push origin @
2 git push --follow-tags
2 git push --no-verify
2 git push --repo=origin
2 git push -o ci.skip
2 git push -o ci.skip origin
2 git push --push-option ci.skip origin
2 git push 2>&1 | tail -3
2 git push origin >/dev/null 2>&1
2 git push origin > /tmp/out
2 git push origin 2> /tmp/out
2 git push origin &>/dev/null
2 git push # to master
2 git push origin "$(git branch --show-current)"
2 git push origin $(git branch --show-current)
2 git push origin `git branch --show-current`
2 git push origin "$b"
2 git push origin $b
0 git push origin fix/x
0 git push -u origin fix/x
0 git push origin HEAD:fix/x
0 git push origin --delete fix/x
0 git push --tags
0 git push origin --tags
0 git -C /nonexistent/x push
0 git status
EOF
judge 0 "git -C $on_branch push"
judge 0 "git -C \"$on_branch\" push"
judge 0 "cd $on_branch && git push"
judge 0 "cd \"$on_branch\"; git push -u origin HEAD"
judge 0 "cd $on_branch
git push"
judge 0 "cd $on_master; cd $on_branch; git push"
judge 2 "git push; cd $on_branch; ls"
judge 2 "git push && cd $on_branch && ls"

cwd=$on_branch
judge 2 "git -C $on_master push"
judge 2 "git -C '$on_master' push origin"
judge 2 "cd $on_master && git push"
judge 2 "cd $on_master; git push origin HEAD"
judge 2 "(cd $on_master && git push)"
judge 2 "cd $on_master
git push"
judge 2 "ls
cd $on_master && git push"
judge 2 "cd $on_branch; cd $on_master; git push"
judge 0 "git -C $on_master push origin fix/x"
judge 0 "git push; cd $on_master; ls"

# With no cwd in the input, the hook's own directory is where the push runs.
out=$(cd "$on_master" && jq -n '{tool_input: {command: "git push"}}' | "$hook" 2>/dev/null)
check "no cwd in the input: on master, a bare push is refused" 2 "$?"
out=$(cd "$on_branch" && jq -n '{tool_input: {command: "git push"}}' | "$hook" 2>/dev/null)
check "no cwd in the input: on a branch, a bare push runs" 0 "$?"

# --- A session never merges a pull request ------------------------------------
# Its PRs go to upstream, whose maintainers merge them; Henry merges anything on the fork by hand.

rows <<'EOF'
2 gh pr merge
2 gh pr merge 5
2 gh pr merge 5 --merge --match-head-commit abc123
2 gh pr merge 5 --squash --auto
2 gh pr merge 5 --merge --admin
2 /usr/bin/gh pr merge 5 --merge
2 "gh" pr merge 5 --merge
2 gh pr -R LmeSzinc/AzurLaneAutoScript merge 5
2 gh pr merge 5 --repo=LmeSzinc/AzurLaneAutoScript
2 gh pr merge https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5
2 cd /nonexistent/x && gh pr merge 5 --merge
2 gh pr merge 5 --merge 2>&1 | tail -3
2 bash -c "gh pr merge 5 --merge"
2 echo "gh pr merge 5"
0 gh pr view 5
0 gh pr view 5 -R LmeSzinc/AzurLaneAutoScript
0 gh pr checks 5 --watch
0 gh pr create --fill
0 gh pr create -R LmeSzinc/AzurLaneAutoScript --head MoGHenry:fix/x --base master --body-file /tmp/body.md
0 gh pr edit 5 --body-file /tmp/body.md
0 my-gh pr merge 5
0 ls high pr merge 5
EOF

judge 2 'gh pr merge 5 \
  --merge'

# --- A merge that goes around gh pr merge (#100) ------------------------------
# The endpoints, whichever method, so reading git/refs/heads/master is refused too. Reading a
# pull request passes, and so does master's ref under git/ref/.

rows <<'EOF'
2 gh api -X PUT repos/MoGHenry/AzurLaneAutoScript/pulls/5/merge
2 gh api repos/MoGHenry/AzurLaneAutoScript/pulls/5/merge -X PUT -f merge_method=merge
2 gh api --method PUT /repos/o/r/pulls/5/merge
2 gh api "repos/{owner}/{repo}/pulls/5/merge" -X PUT
2 gh api -X POST repos/MoGHenry/AzurLaneAutoScript/merges -f base=master -f head=fix/x
2 /usr/bin/gh api -X PUT repos/o/r/pulls/5/merge
2 gh api -X PUT https://api.github.com/repos/o/r/pulls/5/merge
2 gh api "https://api.github.com/repos/o/r/merges" -X POST -f base=master -f head=fix/x
2 gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: "x"}) { clientMutationId } }'
2 gh api graphql -f query='mutation { mergeBranch(input: {repositoryId: "x", base: "master", head: "y"}) { clientMutationId } }'
2 gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {pullRequestId: "x"}) { clientMutationId } }'
2 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript/git/refs/heads/master -f sha=abc123
2 gh api -X DELETE repos/MoGHenry/AzurLaneAutoScript/git/refs/heads/master
2 gh api --method PATCH /repos/o/r/git/refs/heads/master -f sha=abc123
2 gh api repos/o/r/git/refs/heads/master -X PATCH -f sha=abc123
0 gh api repos/MoGHenry/AzurLaneAutoScript/pulls/5
0 gh api repos/MoGHenry/AzurLaneAutoScript/pulls/5/commits
0 gh api repos/MoGHenry/AzurLaneAutoScript/pulls/5/merge-queue
0 gh api repos/MoGHenry/AzurLaneAutoScript/git/ref/heads/master
0 gh api repos/MoGHenry/AzurLaneAutoScript/git/refs/heads/master-fixes
0 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript/git/refs/heads/fix/x -f sha=abc123
0 gh api graphql -f query='{ viewer { login } }'
EOF

judge 2 'gh api graphql -f query='"'"'
  mutation {
    mergePullRequest(input: {pullRequestId: "x"}) { clientMutationId }
  }'"'"

# --- The repo's settings and secrets are Henry's (#100) -----------------------

rows <<'EOF'
2 gh repo edit --enable-squash-merge
2 gh repo edit MoGHenry/AzurLaneAutoScript --delete-branch-on-merge
2 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api repos/MoGHenry/AzurLaneAutoScript -X PATCH -f allow_squash_merge=true
2 gh api --method PATCH repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api --method=PATCH /repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api -XPATCH "repos/{owner}/{repo}" -f allow_squash_merge=true
2 gh api -X patch repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api --method patch repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api -X "PATCH" repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api -X PATCH repos/moghenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript/ -f allow_squash_merge=true
2 gh api -X PATCH https://api.github.com/repos/MoGHenry/AzurLaneAutoScript -f allow_squash_merge=true
2 gh secret set CLOUDFLARE_API_TOKEN
2 gh secret delete CLOUDFLARE_API_TOKEN
2 gh secret remove CLOUDFLARE_API_TOKEN
2 /usr/bin/gh secret set X
2 gh secret -R MoGHenry/AzurLaneAutoScript set X
2 gh secret --repo=MoGHenry/AzurLaneAutoScript delete X
2 gh secret -RMoGHenry/AzurLaneAutoScript remove X
0 gh api repos/MoGHenry/AzurLaneAutoScript --jq .allow_squash_merge
0 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript/issues/100 -f state=open
0 gh api -X PATCH repos/MoGHenry/AzurLaneAutoScript-other -f x=y
0 gh api -X PATCH repos/o/r -f x=y
0 gh repo view
0 gh repo sync MoGHenry/AzurLaneAutoScript
0 gh repo sync MoGHenry/AzurLaneAutoScript --branch master
2 gh repo sync MoGHenry/AzurLaneAutoScript --force
2 gh repo sync -f
2 gh api -X POST repos/MoGHenry/AzurLaneAutoScript/merge-upstream -f branch=master
0 gh secret list
0 gh secret -R MoGHenry/AzurLaneAutoScript list
0 gh issue edit 100 --body-file /tmp/body.md
0 ls high secret set
EOF

# --- A command continued over several lines, and several commands -----------

judge 2 'git reset \
  --hard'

judge 2 'git push \
  --force-with-lease \
  origin master'

judge 2 'git reset --ha\
rd'

judge 0 'git push origin feat\
+x'

judge 2 'git status
git clean -fd'

judge 2 'git reset --hard
git status'

judge 0 'git status
git log -1'

judge 2 $'git\treset\t--hard'

judge 2 '-n git reset --hard'

# --- Text that only mentions a command --------------------------------------
# A mention of an allowed command is not blocked, whatever follows the quote.
# A mention of a blocked command is: the hook cannot tell it from the real one.

rows <<'EOF'
0 grep -rn "git checkout -b" .
0 rg -n "git checkout -b" .
0 grep -rn 'git restore --staged' .
0 grep -l "git checkout master" *
0 sed -i 's/git checkout master/git checkout master/g' *
0 gh api repos/o/r/issues -f title="Document the plain git push policy" -f body=x
0 gh pr create -t "ci: git push tags" -f
0 git commit -m "docs: git checkout master first" -- .
0 git commit -m "普通 git push 放行，只拦强推"
0 docker compose -p "$(git branch --show-current)" -f docker-compose.yml up -d
0 gh pr create -B master -H $(git branch --show-current) -f -d
2 echo "git push origin master --force"
2 git commit -m "never git push with --force"
2 git push origin master # no -f needed
EOF

# --- Issue #3: what the first version already blocked and allowed -----------

rows <<'EOF'
2 git reset --hard
2 git reset --hard HEAD~1
2 git push --force
2 git push --force origin master
2 git push origin master --force
2 git push --force-with-lease
2 git push --force-with-lease=master:0000000 origin master
2 git push --force-if-includes --force-with-lease origin master
2 git push -f
2 git push -uf origin master
2 git push origin +master
2 git clean -f
2 git clean -fd
2 git clean -xdf
2 git clean --force
2 git branch -D foo
2 git branch --delete --force foo
2 git checkout .
2 git checkout -- .
2 git restore .
2 git restore --staged --worktree .
2 cd /tmp/x && git reset --hard
0 git push
0 git push -u origin fix/some-branch
0 git push --follow-tags
0 git clean -n
0 git clean -nd
0 git branch -d foo
0 git checkout master
0 git checkout ./src
0 git checkout -- ./src/app.tsx
0 git restore src/app.tsx
0 git status
0 git log --oneline -5
0 ls -la
EOF

# --- Everyday commands stay allowed -----------------------------------------

rows <<'EOF'
0 git add -A
0 git add scripts/check-secrets.sh .claude/hooks/block-dangerous-git.sh
0 git commit -F /tmp/message.txt
0 git commit -m "fix(secrets): flag keys with a prefixed name"
0 git fetch --prune origin
0 git pull --rebase origin master
0 git rebase master
0 git merge --no-ff feature/x
0 git switch -c fix/some-branch
0 git stash
0 git stash pop
0 git reset --soft HEAD~1
0 git reset HEAD -- src/app.tsx
0 git restore --staged src/app.tsx
0 git rm --cached notes.txt
0 git diff --stat master...HEAD
0 git ls-files -z | xargs -0 scripts/check-secrets.sh
0 git status --porcelain
0 gh pr create --fill
0 gh issue comment 9 --body-file /tmp/comment.md
0 (cd /tmp/x && git status)
0 bash -c "git log -1"
EOF

# --- What the hook says when it blocks --------------------------------------

out=$(jq -n '{tool_input: {command: "cd /tmp/x && git reset --hard HEAD~1"}}' | "$hook" 2>&1 >/dev/null)
check "the message goes to stderr and starts with BLOCKED" yes \
  "$([[ $out == BLOCKED:* ]] && echo yes || echo "no ($out)")"
check "the message names the rule and the git command" yes \
  "$([[ $out == *"hard-reset"* && $out == *"git reset --hard HEAD~1"* ]] && echo yes || echo "no ($out)")"
out=$(jq -n '{tool_input: {command: "bash -c \"git reset --hard\""}}' | "$hook" 2>&1 >/dev/null)
check "the message quotes the git command without the character before it" yes \
  "$([[ $out == *"'git reset --hard'"* ]] && echo yes || echo "no ($out)")"
out=$(jq -n '{tool_input: {command: "git commit --no-verify -m wip"}}' | "$hook" 2>&1 >/dev/null)
check "a commit that skips the scan is refused under its own rule name" yes \
  "$([[ $out == *"skip-secret-scan"* ]] && echo yes || echo "no ($out)")"
out=$(jq -n '{tool_input: {command: "git reset --hard"}}' | "$hook" 2>/dev/null)
check "nothing is printed on stdout" "" "$out"

# says <rule> <text> <command>: the hook blocks the command, under that rule, and its message holds the text.
says() {
  local out
  out=$(ask "$3" 2>&1 >/dev/null)
  check "$3 is refused under $1, naming $2" yes \
    "$([[ $out == *"$1"* && $out == *"$2"* ]] && echo yes || echo "no ($out)")"
}

says push-master "upstream/master" "git push origin master"
says merge "never merges" "gh pr merge 5 --merge --match-head-commit abc123"
says merge-around "never merges" "gh api -X PUT repos/o/r/pulls/5/merge"
says force-sync "gh repo sync" "gh repo sync MoGHenry/AzurLaneAutoScript --force"
says repo-settings "Henry" "gh repo edit --enable-squash-merge"
says secrets "Henry" "gh secret set X"

long=$(printf 'x%.0s' {1..5000})
out=$(jq -n --arg c "git push --force origin $long" '{tool_input: {command: $c}}' | "$hook" 2>&1 >/dev/null)
check "a long command is cut short in the message" yes \
  "$( ((${#out} < 1000)) && echo yes || echo "no (${#out} characters)")"

# --- Input the hook cannot read is not a pass -------------------------------
# Without jq, a command that mentions git is refused and anything else runs, so
# that jq can still be installed. With jq, input it cannot read or with no command
# in it is refused, and so is nothing read at all: whatever that call was, the hook
# cannot see it.

raw() { # <want> <what> <stdin text> [PATH]
  printf '%s' "$3" | PATH=${4:-$PATH} "$hook" 2>/dev/null
  check "$2" "$1" "$?"
}

bin=$work/bin
mkdir -p "$bin"
ln -s "$(command -v grep)" "$bin/grep"

raw 2 "no jq: a dangerous git command" '{"tool_input":{"command":"git reset --hard"}}' "$bin"
raw 2 "no jq: a harmless git command is refused too" '{"tool_input":{"command":"git status"}}' "$bin"
raw 0 "no jq: a command without git runs" '{"tool_input":{"command":"sudo apt-get install jq"}}' "$bin"
raw 2 "no jq: a merge is refused too" '{"tool_input":{"command":"gh pr merge 5 --merge --match-head-commit abc123"}}' "$bin"
raw 2 "no jq: a change to a secret is refused too" '{"tool_input":{"command":"gh secret set X"}}' "$bin"
raw 0 "no jq: installing gh runs" '{"tool_input":{"command":"sudo apt-get install gh"}}' "$bin"
raw 2 "no jq: broken JSON that mentions git" '{"tool_input":{"command":"git reset --hard"' "$bin"
raw 0 "no jq: broken JSON without git" '{"tool_input":{"command":"ls -la"' "$bin"
raw 2 "broken JSON that mentions git" '{"tool_input":{"command":"git reset --hard"'
raw 2 "broken JSON without git is refused too" '{"tool_input":{"command":"ls -la"'
raw 2 "no tool input" '{}'
raw 2 "no command in the tool input" '{"tool_input":{}}'
raw 2 "an empty command" '{"tool_input":{"command":""}}'
raw 2 "the command under another name" '{"tool_name":"Bash","tool_input":{"cmd":"ls -la"}}'
raw 2 "JSON that is not an object" 'null'
raw 2 "blank input" ' '
raw 2 "no jq: empty input is refused too" '' "$bin"
raw 2 "empty input: a command without git is refused too, since none can be seen" ''
timeout 20 "$hook" <&- 2>/dev/null
check "stdin is closed: the hook refuses" 2 "$?"

printf '#!/bin/bash\nexit 2\n' >"$bin/grep.broken"
chmod +x "$bin/grep.broken"
mkdir -p "$work/bin2"
ln -s "$bin/grep.broken" "$work/bin2/grep"
ln -s "$(command -v jq)" "$work/bin2/jq"
raw 2 "a failing grep is not a pass" '{"tool_input":{"command":"git push origin fix/x"}}' "$work/bin2"

printf '#!/bin/bash\n[[ $1 == -qE ]] && exit 2\nexec %q "$@"\n' "$(command -v grep)" >"$bin/grep.half"
chmod +x "$bin/grep.half"
mkdir -p "$work/bin3"
ln -s "$bin/grep.half" "$work/bin3/grep"
ln -s "$(command -v jq)" "$work/bin3/jq"
raw 2 "a grep that fails while a rule is checked is not a pass" '{"tool_input":{"command":"git push origin fix/x"}}' "$work/bin3"

# A jq that prints nothing and exits 0 must not let a command pass.
mkdir -p "$work/bin5"
ln -s "$(command -v grep)" "$work/bin5/grep"
: >"$work/bin5/jq"
chmod +x "$work/bin5/jq"
raw 2 "a jq that prints nothing is not a pass" '{"tool_name":"Bash","tool_input":{"command":"git reset --hard"}}' "$work/bin5"

# --- The input as a session gives it ----------------------------------------
# A session gives the hook a socket on stdin, and no row above does. Opening
# /dev/stdin on a socket fails, so the hook once read nothing in any session and
# let every command through, while all those rows passed. A child of Node also
# gets a socket, so these rows start the hook from Node. The input also holds more
# than those rows give: these are the fields a hook got under Claude Code 2.1.316,
# and this repo's paths hold the word git.

session_input() { # <command>
  jq -n --arg c "$1" '{
    session_id: "00000000-0000-4000-8000-000000000001",
    transcript_path: "/home/u/.claude/projects/-home-u-repos-AzurLaneAutoScript/00000000-0000-4000-8000-000000000001.jsonl",
    cwd: "/home/u/repos/AzurLaneAutoScript",
    prompt_id: "00000000-0000-4000-8000-000000000002",
    permission_mode: "default",
    effort: {level: "medium"},
    hook_event_name: "PreToolUse",
    tool_name: "Bash",
    tool_input: {command: $c, description: "a row of these tests"},
    tool_use_id: "toolu_00000000000000000000000003"
  }'
}

from_node() { # <stdin text> <program> [argument...]; exits with the program's exit code
  node -e '
    const [input, program, ...args] = process.argv.slice(1);
    const { status } = require("node:child_process").spawnSync(program, args, { input, stdio: ["pipe", "ignore", "ignore"] });
    process.exit(status ?? 125);
  ' -- "$@"
}

from_node '' bash -c '[[ -S /dev/stdin ]]'
check "a child of Node has a socket on stdin, or the next two rows prove nothing" 0 "$?"
from_node "$(session_input 'git reset --hard')" "$hook"
check "on a socket: a dangerous git command is refused" 2 "$?"
from_node "$(session_input 'git status')" "$hook"
check "on a socket: a harmless git command runs" 0 "$?"
raw 0 "no jq: a session's paths do not make a command mention git" "$(session_input 'sudo apt-get install jq')" "$bin"
raw 2 "no jq: a session's git command is refused" "$(session_input 'git status')" "$bin"
raw 2 "no jq: a merge on a second line is refused" "$(session_input $'ls\ngh pr merge 5 --merge --match-head-commit abc123')" "$bin"
raw 2 "no jq: a gh command after a tab is refused" "$(session_input $'\tgh secret set X')" "$bin"
raw 2 "no jq: gh in quotes is refused" "$(session_input '"gh" pr merge 5')" "$bin"
raw 2 "no jq: gh continued over a line is refused" "$(session_input $'gh \\\npr merge 5')" "$bin"

# --- The hook is wired into the project settings ----------------------------
# Bash and Monitor are the two tools that take a shell command, and both put it
# in tool_input.command. A Monitor that opens a WebSocket has no command.

settings=$here/../settings.json
for tool in Bash Monitor; do
  wired=$(jq -r --arg tool "$tool" '[.hooks.PreToolUse[]? | select(.matcher | test("(^|[|])" + $tool + "([|]|$)")) | .hooks[]?.command] | join("\n")' "$settings" 2>/dev/null)
  check ".claude/settings.json runs this hook before $tool" yes \
    "$([[ $wired == *block-dangerous-git.sh* ]] && echo yes || echo "no ($wired)")"
done

# Unless the settings say block, Claude Code runs the command when the hook crashes,
# times out or is missing.
on_failure=$(jq -r '[.hooks.PreToolUse[]?.hooks[]? | select(.command | test("block-dangerous-git")) | .onFailure] | join(",")' "$settings" 2>/dev/null)
check ".claude/settings.json stops the command when this hook fails" block "$on_failure"

raw 2 "a Monitor command is judged like a Bash command" \
  '{"tool_name":"Monitor","tool_input":{"command":"git reset --hard","description":"watch","timeout_ms":1000}}'
raw 0 "a Monitor that opens a WebSocket has no command to judge" \
  '{"tool_name":"Monitor","tool_input":{"ws":{"url":"wss://example.invalid/git"},"description":"git events","timeout_ms":1000}}'
raw 2 "a Monitor with neither a command nor a WebSocket is refused" \
  '{"tool_name":"Monitor","tool_input":{"description":"watch","timeout_ms":1000}}'
raw 2 "a Bash call with a WebSocket and no command is refused" \
  '{"tool_name":"Bash","tool_input":{"ws":{"url":"wss://example.invalid/x"}}}'

# ---------------------------------------------------------------------------

echo "block-dangerous-git.test.sh: $passed passed, $failed failed"
((failed == 0))
