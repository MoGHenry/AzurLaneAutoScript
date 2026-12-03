#!/bin/bash
# PreToolUse 钩子：拦危险的 git 和 gh 命令。退出码 2 = 拦下。
#
# 起点是 mattpocock/skills 的 git-guardrails-claude-code，改了两处：
# - 原版按子串匹配 "git clean -fd" 这类，git -C <路径> clean -fd 就绕过去了。
#   这里把每条 git 命令整条取出来（认 git 和子命令之间的全局参数、引号、$(…)），
#   再看子命令后面带着哪些词。
# - 普通 git push 放行（Henry 2026-09-26 定的），只拦强推和推 master。
# 本文件从 MoGHenry/compu21-web 搬来（2026-12-02），按这个 fork 改了：主干叫 master，
# 会话从不合并 PR（PR 开到上游 LmeSzinc/AzurLaneAutoScript，由上游维护者合并）。
#
# 拦六类丢东西的：强推、reset --hard、clean -f、强删分支、checkout / restore 整个工作区。
# 同一个子命令里不丢东西的写法放行：git restore --staged（只动暂存区）、
# git clean -n（只列不删）。
# 再拦一类跳过密钥扫描的（Henry 2026-10-13 定的）：git commit --no-verify / -n，
# 以及让 core.hooksPath 不再指着 .githooks（相对路径，或共享 checkout 里 .githooks 的绝对路径）。
# 扫描是 pre-commit 跑的 scripts/check-secrets.sh。
# 钩子分不出引号里是一句话还是一条命令：命令里只要写着上面这几类，就会被拦。
#
# The fork's master mirrors upstream's and takes no commits of its own, so a push to master is refused. A session never
# merges a pull request: its PRs go to LmeSzinc/AzurLaneAutoScript, whose maintainers merge them. So it refuses gh pr
# merge in every form, a merge that goes around it, gh repo sync --force, and gh repo edit, PATCH on this repo and gh
# secret set and delete, the usual ways to change the repo's settings and secrets. These stop slips, not intent: gh is
# logged in as the fork's admin, and a command a script puts together is not seen here.
#
# 改了规则就跑 .claude/hooks/block-dangerous-git.test.sh。

# 按字节匹配：结果不随语言环境变，很长的命令匹配起来也不会慢。
export LC_ALL=C

# This fork, whose settings the rules below guard.
REPO=MoGHenry/AzurLaneAutoScript

MAIN_HINT='master mirrors upstream and takes no commits: work goes on a branch from upstream/master, and agent config on agents (docs/agents/sessions.md). To bring master level with upstream, Henry runs gh repo sync MoGHenry/AzurLaneAutoScript.'
MERGE_HINT='A session never merges a pull request: upstream maintainers merge PRs to LmeSzinc/AzurLaneAutoScript, and Henry merges anything on the fork by hand (docs/agents/sessions.md, "The PR").'
HENRY_HINT="The repo's settings and secrets are Henry's to change."

block() { # 规则名 命中的那条命令 [再说一句]
  local call=$2
  ((${#call} > 200)) && call="${call:0:200}..."
  {
    echo "BLOCKED: '$call' matches a dangerous git or gh pattern ($1). The user has prevented you from doing this."
    [[ -n ${3:-} ]] && echo "$3"
    echo "If the command only mentions it (a commit message, an issue body), write that text to a file with the Write tool and pass the file: git commit -F <file>, gh ... --body-file <file>."
  } >&2
  exit 2
}

# gh, with a path before it or in quotes, and the gh commands the rules below read, as one regex: the early exits let the
# rest pass.
GH="(^|[^[:alnum:]_.-])gh[\"']?[[:space:]]+"
GUARDED_GH="${GH}(pr|api|repo|secret)([[:space:]]|\$)"

cannot_judge() { # what went wrong
  echo "BLOCKED: block-dangerous-git.sh $1, so it cannot judge this command and refuses it. The fault is in the hook or how it is run, not in the command: tell Henry." >&2
  exit 2
}

# A session's stdin is a socket. $(</dev/stdin) opens it, and opening /dev/stdin on a socket fails: from 2026-10-13 until this
# line replaced it, the input came out empty in every session, and the hook let every command through. read takes the open
# file as it is. So would $(cat), but it hangs on a closed stdin.
IFS= read -r -d '' INPUT
[[ -n $INPUT ]] || cannot_judge "read nothing on stdin"
if ! COMMAND=$(jq -r '.tool_input.command // empty' <<<"$INPUT" 2>/dev/null); then
  command -v jq >/dev/null && cannot_judge "cannot read its input as JSON"
  # 没装 jq：提到 git 或上面这几条 gh 的拦下，别的放行，这样还能装 jq。
  # Only from tool_input on: a session's input also holds cwd and transcript_path, and here those hold the word git.
  FROM_TOOL_INPUT=${INPUT#*\"tool_input\"}
  # JSON writes a new line as \n and a tab as \t, and that letter would keep a gh after it from reading as a word.
  FROM_TOOL_INPUT=${FROM_TOOL_INPUT//\\[bfnrt\"\\]/ }
  [[ $FROM_TOOL_INPUT == *git* || $FROM_TOOL_INPUT =~ $GUARDED_GH ]] || exit 0
  echo "BLOCKED: block-dangerous-git.sh cannot read the tool input (is jq installed?), so it refuses a command that mentions git or gh." >&2
  exit 2
fi
if [[ -z $COMMAND ]]; then
  # A Monitor that opens a WebSocket has no command. Any other call without one is input this hook does not know how to read.
  [[ -n $(jq -r 'select(.tool_name == "Monitor") | .tool_input.ws.url // empty' <<<"$INPUT" 2>/dev/null) ]] && exit 0
  cannot_judge "found no command in its input"
fi
[[ $COMMAND == *git* || $COMMAND =~ $GUARDED_GH ]] || exit 0
CWD=$(jq -r '.cwd // empty' <<<"$INPUT")

# 行尾的 \ 把一条命令接到下一行，bash 把这两个字符直接去掉。照着接回一行，
# 不然「git reset \」换行「--hard」就漏了。
COMMAND=${COMMAND//$'\\\n'/}

# 下面四段是 ERE，原样写在 heredoc 里，不用再套一层转义。

# 一个词：普通字符、\x、"…"、'…'、$(…) 可以连着写（-C "$(pwd)"、-c user.name="A B"）
IFS= read -r WORD <<'EOF'
(([^[:space:]"'\$]|\\.|"[^"]*"|'[^']*'|\$\([^)]*\)|\$)+|[^[:space:]]+)
EOF
# 一条命令里子命令后面的部分。成对的引号、括号、反引号整段跨过去；停在 ; & | 和
# 没配对的引号、括号上，那后面是另一条命令，或者是引号外面的字。2>&1、&> 是重定向，不算停。
IFS= read -r ARGS <<'EOF'
([^;&|"'()`\]|[<>]&|&>|\\.|"([^"\]|\\.)*"|'[^']*'|\(([^()]|\([^()]*\))*\)|`[^`]*`)*
EOF
# 一个词到此为止：空白、行尾，或者紧跟着重定向、引号、反引号、}、反斜杠。
# 所以 git reset --hard>/dev/null 和 bash -c "bash -c \"git reset --hard\"" 也认得出。
# ; | ) 不用列：取出来的那条命令到它们前面就停了。
IFS= read -r END <<'EOF'
([[:space:]<>&}"'`\]|$)
EOF
# 指整个工作区的路径：.  ./  ./.  ..  ../..  *  ./*  */  **/*  :/  :/*  :(top)  \*
# 前面可以带引号，收尾的引号归 END 认。
# 只排除不指定的也算（:!x  :^x  :(exclude)x 是「除了 x 以外的全部」）。
# ./src、.gitignore、*.md、:/docs 不算。
IFS= read -r ALL <<'EOF'
["']?(\.\.?(/+\.\.?)*/*|(\./)?[*]+(/[*]*)?|:/[.*]?|:\(top\)[.*]?|:[!^][^[:space:]"']*|:\(exclude\)[^[:space:]"']*|\\[*.])
EOF

# 一个全局参数：值是下一个词的那几个，或者 -x、--x、--x=值
OPT="([[:space:]]+(-C|-c|--git-dir|--work-tree|--namespace|--config-env|--attr-source)[[:space:]]+${WORD}|[[:space:]]+--?[[:alnum:]][[:alnum:]-]*(=${WORD})?)"
# git 加任意个全局参数，再跟子命令。git 前面可以带路径（/usr/bin/git），整个词可以带引号。
GIT="(^|[^[:alnum:]_.-])git[\"']?${OPT}*[[:space:]]+"
# 短参数可以连写：-uf、-fd、-xdf
A='[[:alnum:]]*'
FORCE="--force|-${A}f${A}"
DELETE="--delete|-${A}d${A}"
# core.hooksPath 这个名字，git 不分大小写，可以带引号
HOOKS_PATH="[\"']?[cC][oO][rR][eE]\\.[hH][oO][oO][kK][sS][pP][aA][tT][hH][\"']?"
# 名字后面跟着值。重定向（2>…、>…、&>…）和注释（#…）不是值。
VALUE="[[:space:]]+([^[:space:]#<>&0-9]|[0-9]+([^0-9<>]|\$))"

match() { # 文本 ERE。grep 自己出错（规则写坏了）不能当成没对上。
  grep -qE -- "$2" <<<"$1"
  case $? in
    0) return 0 ;;
    1) return 1 ;;
    *) block "grep failed" "$1" ;;
  esac
}

# 这条命令的子命令后面，有没有哪个词是这样开头的
has_start() { match "$call" "^${CMD}[[:space:]]+(${ARGS}[[:space:]])?($1)"; }
# 这条命令的子命令后面带着这个词吗
has() { has_start "($1)${END}"; }
# 这条命令在 git 和子命令之间带着这个全局参数吗
has_global() { match "$call" "^git[\"']?${OPT}*[[:space:]]+($1)"; }
# 同上，但只看第一个引号、括号之前的部分。放行用的标志只认这一段：
# 引号后面的字可能是别的命令的（bash -c "git clean -fd" && head -n "5" x）。
has_plain() { match "${call%%[\"\'\`\(]*}" "^${CMD}[[:space:]]+(${ARGS}[[:space:]])?($1)([[:space:]]|\$)"; }

# What a call says after its command: the part of $call past $CMD.
args_of_call() {
  local prefix
  prefix=$(grep -oE -- "^${CMD}" <<<"$call")
  printf '%s' "${call#"$prefix"}"
}

# for_each_call <judge>: runs the judge once per $CMD call in the command, with that call in $call.
for_each_call() {
  local calls
  calls=$(grep -oE -- "${CMD}([[:space:]]+${ARGS})?" <<<"$COMMAND")
  (($? > 1)) && block "grep failed" "$COMMAND"
  [[ -n $calls ]] || return 0

  while IFS= read -r call; do
    call=${call#[!g]} # git 前面那一个字符不属于这条命令
    "$1"
  done <<<"$calls"
}

# A push that names no branch, or names HEAD, @ or one worked out at run time, pushes the branch it runs on. --tags with
# no branch named pushes only tags.
pushes_current_branch() {
  local words word i count=0 tags=0
  read -ra words <<<"$(args_of_call)"
  for ((i = 0; i < ${#words[@]}; i++)); do
    word=${words[i]//[\"\']/}
    case $word in
      \#*) break ;;
      -o | --push-option | [\<\>] | [0-9][\<\>] | \&\>) i=$((i + 1)) ;; # its value is the next word
      --tags) tags=1 ;;
      -* | [0-9]*[\<\>]* | [\<\>]* | \&\>*) ;;
      HEAD | @ | *\$* | *\`*) return 0 ;;
      *) count=$((count + 1)) ;;
    esac
  done
  ((count < 2 && !tags))
}

# A directory a command names, in quotes or not.
IFS= read -r DIR_WORD <<'EOF'
("[^"]*"|'[^']*'|[^[:space:];&|]+)
EOF
NL=$'\n'
A_CD="(^|[;&|(${NL}])[[:space:]]*cd[[:space:]]+${DIR_WORD}[[:space:]]*(&&|;|${NL})"

# Is the directory this call runs in on master? That is its -C, else the last cd before it, else the session's. A
# directory git cannot read, such as one held in a variable, is not on master.
runs_on_master() {
  local dir=. before=${COMMAND%%"$call"*}
  if [[ $call =~ [[:space:]]-C[[:space:]]+$DIR_WORD ]]; then
    dir=${BASH_REMATCH[1]}
  else
    while [[ $before =~ $A_CD ]]; do
      dir=${BASH_REMATCH[2]}
      before=${before#*"${BASH_REMATCH[0]}"}
    done
  fi
  [[ $(git -C "${CWD:-.}" -C "${dir//[\"\']/}" symbolic-ref --short -q HEAD 2>/dev/null) == master ]]
}

judge_git() {
  case $sub in
    push)
      # --mirror 会强制覆盖并删除远端 ref，和 --force 一样拦；+<ref> 是强推的另一种写法
      has "${FORCE}|--force-with-lease(=${WORD})?|--force-if-includes|--mirror|[\"']?\\+[^[:space:]]+" &&
        block force-push "$call"
      # master as a word or a refspec's destination, deleted too. --all, --branches, a wildcard and : (each branch the
      # remote also has) take it with the others.
      has "[\"']?((${WORD})?:)?(refs/heads/|heads/)?(master|[*])|[\"']?:|--all|--branches" &&
        block push-master "$call" "$MAIN_HINT"
      pushes_current_branch && runs_on_master && block push-master "$call" "$MAIN_HINT"
      ;;
    reset)
      has '--hard' && block hard-reset "$call"
      ;;
    clean)
      has "$FORCE" && ! has_plain "--dry-run|-${A}n${A}" && block clean "$call"
      ;;
    branch)
      # -D，或者 -d / --delete 配上 -f / --force，先后都算
      { has "-${A}D${A}" || { has "$DELETE" && has "$FORCE"; }; } && block forced-branch-delete "$call"
      ;;
    checkout)
      has "$ALL" && block checkout-all "$call"
      ;;
    restore)
      if has "$ALL"; then
        # 只带 --staged、不带 --worktree：只把暂存区改回去，工作区的改动还在
        has_plain "--staged|-${A}S${A}" && ! has "--worktree|-${A}W${A}" || block restore-all "$call"
      fi
      ;;
    commit)
      # --no-verify / -n 不跑 pre-commit；-c core.hooksPath=… 让 git 这一次去别处找钩子，
      # 不看它的值，-c 可以写好几个，后一个盖前一个。
      # -n 可以和别的不带值的短参数连写（-an、-nm）；-uno、-mn 里的 n 是别的参数的值。
      { has "--no-verify|-[apsvqeio]*n${A}" ||
        has_global "(-c|--config-env)[[:space:]=]+${HOOKS_PATH}"; } &&
        block skip-secret-scan "$call"
      ;;
    config)
      # 读 core.hooksPath 放行；设成 .githooks，或以 /.githooks 结尾的绝对路径，也放行，新 clone 要跑这一条。
      # 设成别的值、或者删掉它，pre-commit 就不跑了。
      has_start "${HOOKS_PATH}${VALUE}" && ! has "${HOOKS_PATH}[[:space:]]+[\"']?(/[^[:space:]\"']*/)?\\.githooks" &&
        block skip-secret-scan "$call"
      has "$HOOKS_PATH" && has "--unset(-all)?|unset" && block skip-secret-scan "$call"
      ;;
  esac
}

for sub in push reset clean branch checkout restore commit config; do
  [[ $COMMAND == *"$sub"* ]] || continue # 命令里没有这个词，不用 grep
  CMD=${GIT}${sub}
  for_each_call judge_git
done

judge_merge() { block merge "$call" "$MERGE_HINT"; }

# A path after gh api, with or without its leading / or a whole URL's host, and gh's placeholders for this repo.
API_PATH="[\"']?(https?://[^/[:space:]\"']+/)?/?repos/"
ANY_REPO="${API_PATH}[^/[:space:]\"']+/[^/[:space:]\"']+"
THIS_REPO="${API_PATH}(${REPO,,}|\\{owner\\}/\\{repo\\})/?"

# In lower case: gh reads a method, and GitHub an owner's or a repo's name, in any case.
patches_this_repo() {
  local call=${call,,}
  has "$THIS_REPO" && has_start "-x[[:space:]]*[\"']?patch|--method([[:space:]]+|=)[\"']?patch"
}

judge_api() {
  has "${ANY_REPO}/(pulls/[^/[:space:]\"']+/merge|merges|merge-upstream)|${ANY_REPO}/git/refs/heads/master" &&
    block merge-around "$call" "$MERGE_HINT"
  # A GraphQL query may run over several lines, past the end of $call.
  has graphql && [[ $COMMAND == *mergePullRequest* || $COMMAND == *mergeBranch* || $COMMAND == *enablePullRequestAutoMerge* ]] &&
    block merge-around "$call" "$MERGE_HINT"
  patches_this_repo && block repo-settings "$call" "$HENRY_HINT"
}

judge_repo_edit() { block repo-settings "$call" "$HENRY_HINT"; }
# gh repo sync fast-forwards the fork's master to upstream's and stops on a conflict; --force overwrites it.
judge_repo_sync() { has "$FORCE" && block force-sync "$call" "$MAIN_HINT"; }
judge_secret() { block secrets "$call" "$HENRY_HINT"; }

# -R or --repo, which gh pr and gh secret also take before the command.
REPO_FLAG="([[:space:]]+(-R|--repo)([[:space:]]+|=)?${WORD})*"
if [[ $COMMAND =~ $GUARDED_GH ]]; then
  CMD="${GH}pr${REPO_FLAG}[[:space:]]+merge"
  for_each_call judge_merge
  CMD="${GH}api"
  for_each_call judge_api
  CMD="${GH}repo[[:space:]]+edit"
  for_each_call judge_repo_edit
  CMD="${GH}repo[[:space:]]+sync"
  for_each_call judge_repo_sync
  CMD="${GH}secret${REPO_FLAG}[[:space:]]+(set|delete|remove)"
  for_each_call judge_secret
fi

exit 0
