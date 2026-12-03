#!/usr/bin/env bash
# 提交前扫描密钥。只用 bash + git + grep，不依赖 Node。
#
# 用法：
#   scripts/check-secrets.sh            扫暂存区（pre-commit 调这个）
#   scripts/check-secrets.sh <文件>...  扫指定文件的工作区内容
#
# 命中就把「文件:行号: 规则」打到 stderr，退出码 1；没命中退出码 0；没扫成退出码 2。
# 某一行确实不是密钥：在那一行写上 check-secrets: allow。
#
# .githooks/pre-commit 调它。
# 改了规则就跑 scripts/check-secrets.test.sh。

set -euo pipefail

# 按字节匹配，结果不随语言环境变，也快一倍。在 UTF-8 环境下，不是 UTF-8 的字节
# 对不上 [^…]，紧挨着它的 key 就漏了。
export LC_ALL=C

S='[[:space:]]*'
# 引号。前面可以带反斜杠：写在字符串里的 JSON 是 \"key\": \"…\"
Q="\\\\*['\"\`]"

# 一串 $1 里的字符（$2 是 $1 去掉数字），至少 $3 位，并且带数字。ERE 写不出
# 「够长」和「带数字」同时成立，所以按第一个数字在第几位，一种一种列出来。
with_digit() { # 字符集 不含数字的字符集 最少位数
  local re="$2{$3,}[0-9]$1*" i
  for ((i = 0; i < $3; i++)); do
    re+="|$2{$i}[0-9]$1{$(($3 - 1 - i)),}"
  done
  echo "($re)"
}

# 靠名字认的规则，值都要带数字才算。这一条放过 key="navigation-item-header"、
# 'X-Api-Key': 'test-api-key' 这类写给人看的名字和占位符。只有请求头多认一种不带
# 数字的值，见 HEADER_LETTERS。
#
# 带引号的值：字母、数字和 _ + / = . -，16 位以上。
VALUE=$(with_digit '[A-Za-z0-9_+/=.-]' '[A-Za-z_+/=.-]' 16)
# 不带引号、直接跟在 name= 后面的值：不含 . 和 =，不然 key=settings.api_key_v2 这种
# 代码也算进来了。
BARE_VALUE=$(with_digit '[A-Za-z0-9_+/-]' '[A-Za-z_+/-]' 16)
# 头名和值各带引号的写法（'X-Api-Key': '<值>'、set("x-api-key", "<值>")）里的头名，
# 和它后面的冒号或逗号。
HEADER_PAIR_NAME='(x-)?api[-_]?key'
HEADER_PAIR_SEP="${S}[:,]${S}"
# 请求头的值里不会有的字符：引号、空白，还有 $ { } < >（带这些的是占位符）。
NOT_IN_HEADER="[:space:]'\"\`\\\\\${}<>"
# 请求头的值要像一把 key 才算，占位符放过（Henry 2026-10-13 定的；在这以前，头名和
# 值各带引号的写法值 8 位以上就拦，占位符也拦）。像 key 的一种是 8 位以上并且带数字。
HEADER_VALUE=$(with_digit "[^${NOT_IN_HEADER}]" "[^${NOT_IN_HEADER}0-9]" 8)

# 一串字母，至少 $1 位，大小写都有。和 with_digit 一样的写法：按大小写在第几位变，
# 一种一种列出来。
mixed_case() { # 最少位数
  local l='[A-Za-z]' turn='([a-z][A-Z]|[A-Z][a-z])' re i
  re="$l{$(($1 - 1)),}$turn$l*"
  for ((i = 0; i <= $1 - 2; i++)); do
    re+="|$l{$i}$turn$l{$(($1 - 2 - i)),}"
  done
  echo "($re)"
}
# 另一种是 16 位以上、全是字母、大小写都有：随机的 key 碰巧没有数字时长这样（24 位的
# key 大约 1.5%）。占位符只有一种大小写，或者带 - _（test-api-key、
# INSERT_YOUR_API_KEY_HERE）。
HEADER_LETTERS=$(mixed_case 16)
# 这种值要分大小写地看，所以请求头名字的大小写在这里一个一个写出来：HEADER_API_KEY
# 就是 HEADER_PAIR_NAME。
HEADER_API_KEY='([xX]-)?[aA][pP][iI][-_]?[kK][eE][yY]'
HEADER_X_NAME='[xX]-[A-Za-z0-9-]*([kK][eE][yY]|[tT][oO][kK][eE][nN])'

# 名字以 key / secret / token / password / passwd 结尾（REMOVE_BG_API_KEY、addCourseKey、
# DB_PASSWORD 都算），可以是复数，后面可以带环境或编号（API_KEY_DEV、apiKey2）。
NAME='(key|secret|token|password|passwd)s?(_?(dev|test|prod|live|staging|local|preview|old|new|v?[0-9]+))?'
ENV_NAME='([A-Z][A-Z0-9_]*)?(KEY|SECRET|TOKEN|PASSWORD|PASSWD)S?(_(DEV|TEST|PROD|LIVE|STAGING|LOCAL|PREVIEW|OLD|NEW|V?[0-9]+))?'

# 名字和带引号的值之间认这几种写法，值可以折到下一行：
#   name = <值>    name: <值>    name := <值>    name: string = <值>    赋值
#   name === <值>    name != <值>                                       比较
#   env.NAME || <值>    env["NAME"] ?? <值>    get("NAME") or <值>      兜底值
#   set("name", <值>)    add_argument("--name", default=<值>)           带引号的名字，后一个参数是值
#   names: [<值>, …]    name={<值>}                                     值在括号里
#   "key": "NAME", "value": <值>                                        Postman、HAR 里的一对
OP="(:=?|!?={1,3}|[|][|]=?|[?][?]=?|[[:space:]]or[[:space:]])"
TYPE='[[:alpha:]_][[:alnum:]_.]*'
PAIR="(${Q}?value${Q}?${S}:${S})?"
LINK="(${Q}?[])]*${S}(${OP}|:${S}${TYPE}${S}=)|${Q}${S},${S}((default|fallback)${S}=)?)${S}([[({]${S})?${PAIR}"
STATIC_KEY_OPEN_RE="${NAME}${LINK}\$"
STATIC_KEY_NEXT_RE="^${S}${PAIR}${Q}${VALUE}${Q}"

# 规则表每行：名字、一个空格、ERE。

# 区分大小写的规则。
# 前缀规则：值自己带着认得出的前缀。不区分大小写的话，.asiaPacificHeadquarters
# 这样的类名会被当成 AWS key。
# static-key 的这一行是环境变量式的写法，名字全大写、值不带引号：
#   NAME=<值>    NAME = <值>    NAME: <值>    独占一行
#   NAME:<值>                                 写在行里哪儿都算（wrangler --var）
# api-key-header 的这两行是值全是字母的那一种（HEADER_LETTERS），写法和下面不区分
# 大小写的那两行一一对应。值要整个是字母：带引号的到引号为止，不带引号的后面不能
# 接着 _ . -（YourApiKeyHere-or-leave-empty 是一句话，不是 key）。
CASE_RULES=(
  "google-api-key AIza[0-9A-Za-z_-]{35}"
  "stripe-key (^|[^0-9A-Za-z])(sk|rk)_(live|test)_[0-9A-Za-z]{16,}"
  "stripe-webhook-secret (^|[^0-9A-Za-z])whsec_[0-9A-Za-z+/]{16,}"
  "aws-access-key (^|[^0-9A-Z])(AKIA|ASIA)[0-9A-Z]{16}([^0-9A-Z]|\$)"
  "github-token (ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{40,}"
  "private-key -----BEGIN [A-Z ]*PRIVATE KEY( BLOCK)?-----"
  # Server酱 的 SendKey：Turbo 版 SCT<uid>T…，旧版 SCU<uid>T…，Server酱³ sctp<uid>t…
  "serverchan-sendkey (^|[^0-9A-Za-z])(SC[TU][0-9]+T|sctp[0-9]+t)[0-9A-Za-z]{16,}"
  # Cloudflare Tunnel 的 token：{"a":"<账号>","t":"<tunnel>","s":"<密钥>"} 的 base64，所以总以 eyJhIjoi 开头。
  "cloudflare-tunnel-token eyJhIjoi[0-9A-Za-z+/_-]{32,}"
  "static-key ^${S}${ENV_NAME}${S}[:=]${S}${VALUE}${S}\$|${ENV_NAME}:${VALUE}"
  "api-key-header ${Q}${HEADER_API_KEY}${Q}${HEADER_PAIR_SEP}${Q}${HEADER_LETTERS}${Q}"
  "api-key-header (^|[^A-Za-z0-9])${HEADER_X_NAME}${S}:${S}${Q}?${HEADER_LETTERS}([^A-Za-z_.-]|\$)"
)

# 不区分大小写的规则，靠名字认。
# static-key：带引号的值挨着名字（写法见上），或者 name=<值> 中间什么都不隔
#   （api_key=…、--token=…、?key=…）。
# api-key-header：名字和值各带引号，中间是冒号或逗号（引号可以是反引号，Markdown 里
#   这么写）；或者 X-Api-Key: <值> 写在同一个字符串里、没有引号（curl -H、原始请求头），
#   X-Auth-Token 这类也算。
# bearer-token：Authorization: Bearer <值>。
NOCASE_RULES=(
  "static-key ${NAME}${LINK}${Q}${VALUE}${Q}|${NAME}=${BARE_VALUE}"
  "api-key-header ${Q}${HEADER_PAIR_NAME}${Q}${HEADER_PAIR_SEP}${Q}${HEADER_VALUE}${Q}"
  "api-key-header (^|[^a-z0-9])x-[a-z0-9-]*(key|token)${S}:${S}${Q}?${HEADER_VALUE}"
  "bearer-token bearer[[:space:]]+${VALUE}"
)

# 粗筛：上面所有规则并在一起，不区分大小写。绝大多数文件一次 grep 就排除了。
ANY_RE=$STATIC_KEY_OPEN_RE
for row in "${CASE_RULES[@]}" "${NOCASE_RULES[@]}"; do
  ANY_RE+="|${row#* }"
done

# JSX 的 key 属性不是密钥，放过（Henry 2026-10-13 定的）。只在 .jsx / .tsx 里，只认标签
# 里的 key="…"：同一行前面有 <标签，或者这个属性独占一行（长标签折成一行一个属性）。
JSX_KEY="key=(\"[^\"]*\"|'[^']*'|[{]${S}(\"[^\"]*\"|'[^']*')${S}[}])"
JSX_KEY_SED="s/(<[[:alpha:]][^<]*[[:space:]])${JSX_KEY}/\\1/g; s/^(${S})${JSX_KEY}(${S})\$/\\1/"

# 这些文件名本身就不该进仓
FORBIDDEN_NAME_RE='(^|/)(\.dev\.vars(\.[^/]*)?|\.env(\.[^/]*)?|\.envrc|[^/]*\.(pem|key|p12|pfx)|id_(rsa|dsa|ed25519|ecdsa)|playwright/\.auth/.+)$'
FORBIDDEN_NAME_ALLOW_RE='(^|/)\.(dev\.vars|env)\.example$'

hits=0
forbidden=0
reported=$'\n'

report() { # 文件 行号 规则。同一行被同一条规则命中两次只报一次。
  local hit="$1:$2: $3"
  if [[ $reported != *$'\n'"$hit"$'\n'* ]]; then
    reported+=$hit$'\n'
    echo "check-secrets: $hit" >&2
    hits=$((hits + 1))
  fi
}

allowed() { # 一行文本
  [[ $1 == *check-secrets:\ allow* ]]
}

if ! tmp=$(mktemp -d); then
  echo "check-secrets: 建不了临时目录，没扫成" >&2
  exit 2
fi
trap 'rm -rf "$tmp"' EXIT

# 要扫的文件：names 是报告里用的名字，paths 是内容所在的文件。
names=()
paths=()

if (($# > 0)); then
  for f in "$@"; do
    if [[ ! -f $f ]]; then
      echo "check-secrets: $f: 不是文件，跳过" >&2
      continue
    fi
    [[ $f == - ]] && f=./- # grep 把 - 当成标准输入
    names+=("$f")
    paths+=("$f")
  done
else
  # 子模块在暂存区里是一个提交号，不是文件内容，不扫。
  if ! git diff --cached --name-only --diff-filter=ACMRT --ignore-submodules=all -z >"$tmp/staged"; then
    echo "check-secrets: git 读不出暂存区，没扫成" >&2
    exit 2
  fi
  mkdir "$tmp/content"
  while IFS= read -r -d '' f; do
    # :0: 指明暂存区，不然 1:notes.ts 这样的文件名会被读成「第 1 阶段的 notes.ts」
    if ! git show ":0:$f" >"$tmp/content/${#names[@]}"; then
      echo "check-secrets: $f: 读不出暂存的内容，没扫成" >&2
      exit 2
    fi
    paths+=("$tmp/content/${#names[@]}")
    names+=("$f")
  done <"$tmp/staged"
fi

# 暂存区的内容放在 $tmp/content/<序号>，报告时按序号找回文件名
name_of() { # 内容文件
  name=$1
  if [[ $1 == "$tmp/content/"* ]]; then
    name=${names[${1##*/}]}
  fi
}

# 这一行是不是只因为 JSX 的 key 属性才中的：去掉 key 属性以后，同一条规则不再中。
jsx_key_only() { # 文件名 行内容 grep选项 ERE
  local rest status=0
  [[ $1 == *.[jt]sx ]] || return 1
  rest=$(sed -E "$JSX_KEY_SED" <<<"$2") || return 1
  [[ $rest != "$2" ]] || return 1
  grep -q "${3//[Hn]/}" -- "$4" <<<"$rest" || status=$?
  ((status == 1))
}

# 下面每个 grep 都一次看所有文件，输出是「文件 NUL 行号:内容」。
grep_rules() { # grep选项 规则...
  local flags=$1 row path n text
  shift
  for row in "$@"; do
    while IFS= read -r -d '' path && IFS=: read -r n text; do
      allowed "$text" && continue
      name_of "$path"
      [[ ${row%% *} == static-key ]] && jsx_key_only "$name" "$text" "$flags" "${row#* }" && continue
      report "$name" "$n" "${row%% *}"
    done < <(grep "$flags" --null -- "${row#* }" "${candidates[@]}" || true)
  done
}

# 静态 key，值折到了下一行。grep -A1 的输出：命中行「行号:内容」，紧跟着它的后一行
# 「行号-内容」，不相邻的两段之间隔一行 --。
folded_values() {
  local path row text open_path=''
  while IFS= read -r -d '' path && IFS= read -r row; do
    path=${path#--$'\n'}
    text=${row#*[:-]}
    # 上一行是同一个文件里以名字结尾的行，这一行就该是它的值
    if [[ $path == "$open_path" ]] && ! allowed "$text" &&
      grep -aqE -- "$STATIC_KEY_NEXT_RE" <<<"$text"; then
      name_of "$path"
      report "$name" "${row%%[:-]*}" "static-key"
    fi
    open_path=''
    if [[ $row =~ ^[0-9]+: ]]; then
      open_path=$path
    fi
  done < <(grep -aiHnE -A1 --null -- "$STATIC_KEY_OPEN_RE" "${candidates[@]}" || true)
}

if ((${#names[@]} > 0)); then
  for name in "${names[@]}"; do
    if [[ $name =~ $FORBIDDEN_NAME_RE && ! $name =~ $FORBIDDEN_NAME_ALLOW_RE ]]; then
      report "$name" 0 "forbidden-file"
      forbidden=$((forbidden + 1))
    fi
  done

  # 粗筛：列出对得上任何一条规则的文件，绝大多数文件到此为止。-a：带 NUL 字节的文件
  # 也当文本扫。grep 自己出错（读不了文件、规则写坏了）不能当成没中。
  status=0
  grep -ailE --null -- "$ANY_RE" "${paths[@]}" >"$tmp/candidates" || status=$?
  if ((status > 1)); then
    echo "check-secrets: grep 出错，没扫成" >&2
    exit 2
  fi
  candidates=()
  while IFS= read -r -d '' path; do
    candidates+=("$path")
  done <"$tmp/candidates"

  if ((${#candidates[@]} > 0)); then
    grep_rules -aHnE "${CASE_RULES[@]}"
    grep_rules -aiHnE "${NOCASE_RULES[@]}"
    folded_values
  fi
fi

if ((hits > 0)); then
  if ((hits > forbidden)); then
    echo "check-secrets: $hits hit(s). 换成环境变量；确实不是密钥就在那一行写 check-secrets: allow。" >&2
  else
    echo "check-secrets: $hits hit(s)." >&2
  fi
  if ((forbidden > 0)); then
    echo "check-secrets: forbidden-file：这种文件不进仓，把它从这次提交里拿掉（git rm --cached <文件>）。" >&2
  fi
  exit 1
fi
exit 0
