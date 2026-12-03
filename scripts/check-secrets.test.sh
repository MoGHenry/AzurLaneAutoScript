#!/usr/bin/env bash
# Tests for scripts/check-secrets.sh. Needs bash, git, grep, sed and coreutils;
# no Node.
#
#   scripts/check-secrets.test.sh    exit 0 when every case passes, 1 otherwise
#
# Most cases are rows of a table: the verdict the scanner must reach, a space,
# then one line of text. The line is written to a file on its own and the file
# is handed to the scanner. The verdict is 0 (exit code 0, nothing reported) or
# the rules that must report the line, in alphabetical order and joined by +
# (exit code 1). Every value in this file is fake.
#
# A row the scanner would flag in this file ends in "## check-secrets: allow".
# That suffix is not part of the case: it is cut off before the line is written
# out. It is there so that this file passes the scanner when it is committed.

set -uo pipefail

# A git hook exports these; the throwaway repos below must not inherit them.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
scanner=$here/check-secrets.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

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

# verdict <exit code> <stderr> [@]: what the scanner decided, in the form the
# tables use. With @ every rule carries the line it was reported on: rule@line.
verdict() {
  local found
  case $1 in
    0)
      [[ -z $2 ]] && echo 0 || echo "exit 0, but it printed: $2"
      ;;
    1)
      if [[ ${3:-} == @ ]]; then
        found=$(sed -n 's/^check-secrets: .*:\([0-9]*\): \([a-z-]*\)$/\2@\1/p' <<<"$2")
      else
        found=$(sed -n 's/^check-secrets: .*:[0-9]*: \([a-z-]*\)$/\1/p' <<<"$2")
      fi
      found=$(sort -u -t@ -k1,1 -k2,2n <<<"$found" | paste -sd+ -)
      echo "${found:-exit 1 without a hit}"
      ;;
    *)
      echo "exit $1"
      ;;
  esac
}

# rows <file name>: runs the table on stdin, one row per scanner run.
rows() {
  local file=$work/$1 row want text out
  mkdir -p "$(dirname "$file")"
  while IFS= read -r row; do
    [[ -z $row || $row == \#* ]] && continue
    want=${row%% *}
    text=${row#* }
    if [[ $text =~ ^(.*[^[:space:]])[[:space:]]+'## check-secrets: allow'$ ]]; then
      text=${BASH_REMATCH[1]}
    fi
    printf '%s\n' "$text" >"$file"
    out=$("$scanner" "$file" 2>&1 </dev/null)
    check "$1: $text" "$want" "$(verdict $? "$out")"
  done
}

# whole <verdict> <file name>: stdin is one file of several lines. The verdict
# names the line of each hit: rule@line.
whole() {
  local file=$work/$2 out
  sed -E 's/[[:space:]]+## check-secrets: allow$//' >"$file"
  out=$("$scanner" "$file" 2>&1 </dev/null)
  check "$2 (several lines)" "$1" "$(verdict $? "$out" @)"
}

# named <verdict> <path>: a file with harmless content, judged by its name alone.
named() {
  local file=$work/names/$2 out
  mkdir -p "$(dirname "$file")"
  echo "nothing to see" >"$file"
  out=$("$scanner" "$file" 2>&1 </dev/null)
  check "file name $2" "$1" "$(verdict $? "$out")"
}

# says <what> <text> <part>: the text contains the part.
says() {
  check "$1" yes "$([[ $2 == *"$3"* ]] && echo yes || echo "no ($2)")"
}

# --- Issue #9, done-criterion 1: these six lines are flagged ----------------

rows case.txt <<'EOF'
static-key const REMOVE_BG_API_KEY = "FAKE0000fake1111ab";      ## check-secrets: allow
static-key const addCourseKey = "FAKE0000fake1111ab";           ## check-secrets: allow
static-key const DB_PASSWORD = "FAKE0000fake1111ab";            ## check-secrets: allow
static-key const opts = { headers: { removeBgApiKey: 'FAKE0000fake1111ab' } }   ## check-secrets: allow
api-key-header curl -H "X-Api-Key: FAKEfake0123456789abcdEF" https://api.example.invalid   ## check-secrets: allow
static-key+stripe-webhook-secret STRIPE_WEBHOOK_SECRET="whsec_FAKE0000fake1111ab"   ## check-secrets: allow
EOF

# --- Issue #9, done-criterion 2: a CSS class is not an AWS key --------------

rows case.css <<'EOF'
0 .asiaPacificHeadquarters { color: red }
EOF

# --- Issue #9, done-criterion 5: a JSX key attribute is not a key -----------
# Henry's decision (2026-10-13): let it through. In a .jsx or .tsx file, a
# key="..." attribute inside a tag is not reported: on the line of the tag, or
# alone on its line, which is how a formatter lays out a long tag. The rest of
# the line is still judged, and so is the same text in any other kind of file.

rows case.tsx <<'EOF'
0 <Item key="event-2026-spring-open" />                           ## check-secrets: allow
0 <Item key='event-2026-spring-open' />                           ## check-secrets: allow
0 <Item key={"event-2026-spring-open"} />                         ## check-secrets: allow
0 <li key="event-2026-spring-open" className="row">               ## check-secrets: allow
0     key="event-2026-spring-open"                                ## check-secrets: allow
0 <ul><Item key="event-2026-spring-open" /><Item key="event-2026-autumn-open" /></ul>   ## check-secrets: allow
0 <Item onClick={() => open(2026)} key="event-2026-spring-open" />   ## check-secrets: allow
static-key <Uploader apiKey="FAKE0000fake1111ab" />               ## check-secrets: allow
static-key <Uploader apikey="FAKE0000fake1111ab" />               ## check-secrets: allow
static-key <Item data-key="event-2026-spring-open" />             ## check-secrets: allow
static-key <Item key="event-2026-spring-open" token="FAKE0000fake1111ab" />   ## check-secrets: allow
static-key const key="FAKE0000fake1111ab";                        ## check-secrets: allow
static-key const key = "FAKE0000fake1111ab";                      ## check-secrets: allow
static-key const item = { key: "event-2026-spring-open" };        ## check-secrets: allow
stripe-key <Item key="sk_live_FAKE0000fake1111" />                ## check-secrets: allow
EOF

rows case.jsx <<'EOF'
0 <Item key="event-2026-spring-open" />                           ## check-secrets: allow
EOF

rows case.ts <<'EOF'
static-key <Item key="event-2026-spring-open" />                  ## check-secrets: allow
EOF

rows case.md <<'EOF'
static-key <Item key="event-2026-spring-open" />                  ## check-secrets: allow
EOF

# --- A key sent in a request header -----------------------------------------
# Two spellings: the name and the value each in quotes with a colon or a comma
# between them, or "X-Api-Key: value" in one string or with no quotes at all.
# The quotes may be backticks, which is how Markdown writes a header name.
#
# In both spellings the value has to look like a key:
#
# - 8 characters or more with a digit, or
# - 16 letters or more in both cases and nothing else, which is a random key
#   that happens to have no digit.
#
# A placeholder passes (Henry, 2026-10-13): it is in one case, or has - or _ in
# it and no digit ('test-api-key', 'INSERT_YOUR_API_KEY_HERE'). A value with
# $ { } < or > in it is a placeholder whatever else it has.

rows case.txt <<'EOF'
api-key-header headers: { 'X-Api-Key': 'FAKE0123' },            ## check-secrets: allow
api-key-header headers: { "api-key": "FAKE0123" },              ## check-secrets: allow
api-key-header headers: { "api_key": "FAKE0123" },              ## check-secrets: allow
api-key-header headers: { "apikey": "FAKE0123" },               ## check-secrets: allow
api-key-header headers.set("x-api-key", "FAKE0123");            ## check-secrets: allow
api-key-header req.add_header('X-Api-Key', 'FAKE0123')          ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': `FAKE0123` },            ## check-secrets: allow
api-key-header const body = "{\"X-Api-Key\": \"FAKE0123\"}";    ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': 'FAKE!0123#@%' },        ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': 'FAKEfakeFAKEfakeFAKEfake' },   ## check-secrets: allow
api-key-header headers.set("x-api-key", "FAKEfakeFAKEfakeFAKEfake");   ## check-secrets: allow
api-key-header headers: { "API_KEY": "fakefakefakefakE" },      ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': 'Fakefakefakefake' },    ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': 'fakefakefakefakefakefakefakE' },   ## check-secrets: allow
api-key-header headers: { 'X-Api-Key': 'YourRemoveBgApiKeyHere' },   ## check-secrets: allow
0 headers: { 'X-Api-Key': 'FAKEfakeFAKEfak' },
0 headers: { 'X-Api-Key': 'fakefakefakefakefakefake' },
0 headers: { 'X-Api-Key': 'FAKEFAKEFAKEFAKEFAKEFAKE' },
0 headers: { 'X-Api-Key': 'fake_fake-fake_fake-fake_fake' },
0 headers: { 'X-Api-Key': 'FAKEfake-FAKEfake-FAKEfake' },
0 headers: { 'X-Api-Key': 'YourRemoveBgApiKeyHere-or-leave-it-empty' },
0 headers: { 'X-Api-Key': 'INSERT_YOUR_API_KEY_HERE' },
0 headers: { 'X-Api-Key': 'test-api-key' },
0 headers: { 'X-Api-Key': 'REDACTED' },
0 headers.set("x-api-key", "your-remove-bg-api-key");
0 req.add_header('X-Api-Key', 'your-remove-bg-api-key')
0 headers: { 'X-Api-Key': `your-remove-bg-api-key` },
0 { "apiKey": "REMOVE_BG_API_KEY", "endpoint": "https://api.example.invalid" }
0 const allowed = ['Content-Type', 'X-Api-Key', 'Authorization'];
0 headers: { 'X-Api-Key': 'FAKE012' },
0 headers: { "X-Api-Key": "$REMOVE_BG_API_KEY" },
0 headers: { "X-Api-Key": "${REMOVE_BG_API_KEY_2026}" },
0 headers: { 'X-Api-Key': '{{removeBgApiKeyV2}}' },
0 headers: { 'X-Api-Key': '<your-remove-bg-key-2026>' },
0 headers: { 'X-Api-Key': `${env.REMOVE_BG_API_KEY}` },
0 const h={'X-Api-Key':'k1','X-Trace':'t2'};
0 headers: { "X-Api-Key": env.REMOVE_BG_API_KEY },
0 headers.set("X-Api-Key", apiKey);
0 apiKey: 'FAKE0123',
0 const apiKey = 'FAKEfakeFAKEfakeFAKEfake';
EOF

rows case.md <<'EOF'
api-key-header `X-Api-Key`: `FAKE0123`                           ## check-secrets: allow
api-key-header `X-Api-Key`: `FAKEfakeFAKEfakeFAKEfake`           ## check-secrets: allow
api-key-header `api_key`, `FAKEfakeFAKEfakeFAKEfake`             ## check-secrets: allow
0 `X-Api-Key`: `version2 of the remove.bg key`
0 `X-Api-Key`: `FAKEfakeFAKEfakeFAKEfake is not the key`
0 Allowed headers: `Content-Type`, `X-Api-Key`, `Authorization`.
0 The Worker sends `X-Api-Key`: `REMOVE_BG_API_KEY`, read from its secrets.
0 `X-Api-Key`: `fake_fake-fake_fake-fake_fake`
0 `X-Api-Key`: `FAKEfakeFAKEfak`
EOF

rows case.txt <<'EOF'
api-key-header curl -H 'X-Api-Key: FAKE0123' https://api.example.invalid        ## check-secrets: allow
api-key-header curl -H X-Api-Key:FAKE0123 https://api.example.invalid           ## check-secrets: allow
api-key-header X-Api-Key: FAKE0123                               ## check-secrets: allow
api-key-header x-api-key: "FAKE0123"                             ## check-secrets: allow
api-key-header curl -H "X-Auth-Key: FAKE0123" https://api.example.invalid       ## check-secrets: allow
api-key-header curl -H "X-Auth-Token: FAKE0123" https://api.example.invalid     ## check-secrets: allow
api-key-header X-Goog-Api-Key: FAKE0123                          ## check-secrets: allow
api-key-header curl -H "X-Api-Key: FAKEfakeFAKEfakeFAKEfake" https://api.example.invalid   ## check-secrets: allow
api-key-header curl -H X-Api-Key:FAKEfakeFAKEfakeFAKEfake https://api.example.invalid      ## check-secrets: allow
api-key-header x-api-key: "FAKEfakeFAKEfakeFAKEfake"             ## check-secrets: allow
api-key-header X-AUTH-TOKEN: FAKEfakeFAKEfake                    ## check-secrets: allow
api-key-header X-Goog-Api-Key: FAKEfakeFAKEfakeFAKEfake;         ## check-secrets: allow
api-key-header X-Api-Key: fakefakefakefakE                       ## check-secrets: allow
api-key-header X-Api-Key: Fakefakefakefake                       ## check-secrets: allow
api-key-header X-Api-Key: fakefakefakefakefakefakefakE           ## check-secrets: allow
0 X-Api-Key: FAKEfakeFAKEfak
0 X-Api-Key: fakefakefakefakefakefake
0 X-Api-Key: FAKEFAKEFAKEFAKEFAKEFAKE
0 X-Api-Key: FAKEfake_FAKEfake_FAKEfake
0 X-Api-Key: YourRemoveBgApiKeyHere-or-leave-it-empty
0 X-Api-Key: YourRemoveBgApiKeyHere_or_leave_it_empty
0 X-Api-Key: authenticationRequired.md says where the key comes from
0 Linux-arm-key: FAKEfakeFAKEfakeFAKEfake
0 X-Api-Key: FAKE012
0 Linux-arm-key: FAKE0123
0 curl -H "X-Api-Key: INSERT_YOUR_API_KEY_HERE" https://api.example.invalid
0 | `X-Api-Key: required` | the remove.bg key |
0 curl -H "X-Api-Key: $REMOVE_BG_API_KEY" https://api.example.invalid
0 curl -H "X-Api-Key: ${REMOVE_BG_API_KEY}" https://api.example.invalid
0 curl -H "X-Api-Key: $REMOVE_BG_API_KEY_V2" https://api.example.invalid
0 curl -H 'X-Api-Key: <your-remove-bg-key-2026>' https://api.example.invalid
0 const header = "X-Api-Key: " + apiKey;
0 Send the key in the `X-Api-Key` header: it comes from the environment.
EOF

# --- A bearer token ---------------------------------------------------------

rows case.txt <<'EOF'
bearer-token curl -H "Authorization: Bearer FAKEfake0123456789abcdEF" https://api.example.invalid   ## check-secrets: allow
bearer-token   headers: { Authorization: 'Bearer FAKEfake0123456789abcdEF' },   ## check-secrets: allow
0 curl -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" https://api.example.invalid
0   headers: { Authorization: `Bearer ${token2026}` },
0 curl -H "Authorization: Bearer <token-from-the-2026-dashboard>" https://api.example.invalid
0 Bearer authentication is described in RFC 6750.
EOF

# --- A literal next to a name that ends in key, secret, token or password ----
# Assigned (with or without a type), compared, used as a fallback, passed as
# the argument after the quoted name, or the first item of a list. The name may
# be plural and may end in an environment or a number.

rows case.ts <<'EOF'
static-key key = "FAKE0000fake1111ab"                           ## check-secrets: allow
static-key const config = { api_key: "FAKE0000fake1111ab" }     ## check-secrets: allow
static-key apiKey: 'FAKE0000fake1111ab',                        ## check-secrets: allow
static-key secret = "FAKE0000fake1111ab"                        ## check-secrets: allow
static-key token: "FAKE0000fake1111ab"                          ## check-secrets: allow
static-key password = 'FAKE0000fake1111ab'                      ## check-secrets: allow
static-key passwd = 'FAKE0000fake1111ab'                        ## check-secrets: allow
static-key const key = `FAKE0000fake1111ab`;                    ## check-secrets: allow
static-key const apiKey: string = "FAKE0000fake1111ab";         ## check-secrets: allow
static-key API_KEY: str = "FAKE0000fake1111ab"                  ## check-secrets: allow
static-key apiKey := "FAKE0000fake1111ab"                       ## check-secrets: allow
static-key if (req.query.key !== "FAKE0000fake1111ab") return deny();   ## check-secrets: allow
static-key if (key === 'FAKE0000fake1111ab') {                  ## check-secrets: allow
static-key if body.get("key") != "FAKE0000fake1111ab":          ## check-secrets: allow
static-key const apiKey = env.REMOVE_BG_API_KEY || "FAKE0000fake1111ab";   ## check-secrets: allow
static-key const apiKey = process.env["REMOVE_BG_API_KEY"] ?? "FAKE0000fake1111ab";   ## check-secrets: allow
static-key api_key = os.environ.get("ADD_COURSE_KEY") or "FAKE0000fake1111ab"   ## check-secrets: allow
static-key url.searchParams.set("key", "FAKE0000fake1111ab");   ## check-secrets: allow
static-key api_key = os.environ.get("ADD_COURSE_KEY", "FAKE0000fake1111ab")   ## check-secrets: allow
static-key parser.add_argument("--key", default="FAKE0000fake1111ab")   ## check-secrets: allow
static-key KEY = config.get("auth", "key", fallback="FAKE0000fake1111ab")   ## check-secrets: allow
static-key setEnv("key", "REMOVE_BG_API_KEY", "FAKE0000fake1111ab")     ## check-secrets: allow
static-key     secrets: ['FAKE0000fake1111ab'],                 ## check-secrets: allow
static-key const VALID_KEYS = ['FAKE0000fake1111ab', 'FAKE2222fake3333cd'];   ## check-secrets: allow
static-key <Uploader apiKey={"FAKE0000fake1111ab"} />           ## check-secrets: allow
static-key const REMOVE_BG_API_KEY_DEV = "FAKE0000fake1111ab";  ## check-secrets: allow
static-key const apiKey2 = "FAKE0000fake1111ab";                ## check-secrets: allow
static-key const allowedKey = "FAKE0000fake1111ab";             ## check-secrets: allow
static-key curl -d "{\"key\": \"FAKE0000fake1111ab\"}" https://api.example.invalid/addCourse   ## check-secrets: allow
static-key     "api_key = \"FAKE0000fake1111ab\"\n",            ## check-secrets: allow
0 const apiKey: string = env.REMOVE_BG_API_KEY;
0 const apiKey = env.REMOVE_BG_API_KEY ?? "";
0 api_key = os.environ.get("ADD_COURSE_KEY") or ""
0 parser.add_argument("--key", default=os.environ.get("ADD_COURSE_KEY_2026"))
0 if (event.key === "ArrowDown") {
0 url.searchParams.set("key", apiKey);
0 localStorage.setItem("authToken", token);
0 const key = `${prefix}-${id}-0123456789`;
0 const key = "${API_KEY_FROM_2026}"
0 const key = process.env.REMOVE_BG_API_KEY
0 const monkey = "banana";
0 const tokens = text.split(" ");
0 Object.keys(coursesFrom2026).forEach((id) => {
0 const REQUIRED = ['REMOVE_BG_API_KEY', 'STRIPE_SECRET_KEY', 'SESSION_SECRET'];
0 <input type="password" name="password" autoComplete="current-password" />
0 password: "Contraseña",
0 <Trans i18nKey="courses.title" />
0 <li key="item">
0 <Row key={item.id} />
0 <Nav key="navigation-item-header" />
EOF

# --- A name and its value as a pair -----------------------------------------
# What a Postman environment, a Postman collection and a HAR file hold:
# { "key": "<name>", "value": "<value>" }, on one line or on two.

rows case.json <<'EOF'
static-key { "key": "ADD_COURSE_KEY", "value": "FAKE0000fake1111ab", "enabled": true }   ## check-secrets: allow
static-key { "name": "x-api-key", "value": "FAKEfake0123456789abcdEF" }   ## check-secrets: allow
static-key fireEvent.change(input, { target: { name: 'password', value: 'FAKE0000fake1111ab' } });   ## check-secrets: allow
0 { "key": "ADD_COURSE_KEY", "value": "{{addCourseKey2026}}", "enabled": true }
0 { "key": "ADD_COURSE_KEY", "value": "", "enabled": true }
0 { "key": "Content-Type", "value": "application/x-www-form-urlencoded-2026" }
EOF

whole static-key@5+static-key@11 postman_environment.json <<'EOF'
{
	"values": [
		{
			"key": "REMOVE_BG_API_KEY",
			"value": "FAKEfake0123456789abcdEF",   ## check-secrets: allow
			"type": "secret",
			"enabled": true
		},
		{
			"key": "X-Api-Key",
			"value": "FAKEfake0123456789abcdEF",   ## check-secrets: allow
			"type": "text"
		},
		{
			"key": "baseUrl",
			"value": "https://api.example.invalid/v1/courses/2026",
			"type": "default"
		}
	]
}
EOF

# --- What counts as a value -------------------------------------------------
# 16 characters or more out of letters, digits and _ + / = . - and at least
# one digit, wherever the digit stands.

rows case.ts <<'EOF'
static-key key = "FAKE0000fake1111"                             ## check-secrets: allow
static-key key = "0FAKEfakeFAKEfak"                             ## check-secrets: allow
static-key key = "FAKEfak0FAKEfake"                             ## check-secrets: allow
static-key key = "FAKEfakeFAKEfak0"                             ## check-secrets: allow
static-key key = "FAKEfakeFAKEfake0"                            ## check-secrets: allow
static-key key = "FAKEfakeFAKEfakeFAKEfakeFAKEfake0"            ## check-secrets: allow
static-key key = "FAKE_0000+fake/1111=ab.cd-ef"                 ## check-secrets: allow
0 key = "FAKE0000fake111"
0 key = "0FAKEfakeFAKEfa"
0 key = "FAKEfakeFAKEfa0"
0 key = "FAKEfakeFAKEfakeFAKEfake"
0 key = "FAKE0000 fake1111 ab"
EOF

# --- The same, with the value on the next line (a formatter folds long ones) -

whole static-key@2 folded-assignment.ts <<'EOF'
export const REMOVE_BG_API_KEY =
  "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab";   ## check-secrets: allow
EOF

whole static-key@3 folded-property.ts <<'EOF'
const config = {
  addCourseKey:
    "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab",   ## check-secrets: allow
};
EOF

whole static-key@3 folded-argument.ts <<'EOF'
url.searchParams.set(
  "key",
  "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab",   ## check-secrets: allow
);
EOF

whole static-key@3 folded-list.ts <<'EOF'
  cookie: {
    secrets: [
      "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab",   ## check-secrets: allow
    ],
  },
EOF

whole static-key@2+static-key@4 folded-twice.ts <<'EOF'
export const REMOVE_BG_API_KEY =
  "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab";   ## check-secrets: allow
export const ADD_COURSE_KEY =
  "FAKE2222fake3333cdFAKE2222fake3333cdFAKE2222fake3333cd";   ## check-secrets: allow
EOF

whole 0 folded-allowed.ts <<'EOF'
export const REMOVE_BG_API_KEY =
  "FAKE0000fake1111abFAKE0000fake1111abFAKE0000fake1111ab"; // check-secrets: allow
EOF

whole 0 folded-harmless.ts <<'EOF'
export const REMOVE_BG_API_KEY =
  env.REMOVE_BG_API_KEY_2026;
export const ADD_COURSE_KEY =
  requireEnv("ADD_COURSE_KEY_2026");
const cacheKey = makeKey("courses",
  "courses-2026-spring-term");
const label = {
  password:
    "Enter the password you chose in 2026",
  token:
    "FAKEfakeFAKEfakeFAKEfakeFAKEfake",
};
export const REQUIRED_SECRETS = [
  // Cloudflare R2
  'R2_SECRET_ACCESS_KEY',
];
EOF

printf 'export const REMOVE_BG_API_KEY =\n' >"$work/ends-with-a-name.ts"
printf "// names\n'R2_SECRET_ACCESS_KEY',\n" >"$work/starts-with-a-value.ts"
out=$("$scanner" "$work/ends-with-a-name.ts" "$work/starts-with-a-value.ts" 2>&1)
check "a name that ends one file and the next file's second line are not a pair" 0 "$(verdict $? "$out")"

# --- A value without quotes -------------------------------------------------
# NAME=value with nothing between them, wherever it stands on the line; or an
# upper-case name alone on its line (NAME = value, NAME: value); or NAME:value.

rows case.env <<'EOF'
static-key REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF           ## check-secrets: allow
static-key export ADD_COURSE_KEY=FAKEfake0123456789abcdEF       ## check-secrets: allow
static-key   REMOVE_BG_API_KEY: FAKEfake0123456789abcdEF        ## check-secrets: allow
static-key REMOVE_BG_API_KEY = FAKEfake0123456789abcdEF         ## check-secrets: allow
static-key SESSION_SECRET=FAKEfake0123456789abcdEF              ## check-secrets: allow
static-key CLOUDFLARE_API_TOKEN=FAKEfake0123456789abcdEF        ## check-secrets: allow
static-key DB_PASSWORD=FAKEfake0123456789abcdEF                 ## check-secrets: allow
static-key DB_PASSWD=FAKEfake0123456789abcdEF                   ## check-secrets: allow
static-key PASSWORD=FAKEfake0123456789abcdEF                    ## check-secrets: allow
static-key   PASSWORD: FAKEfake0123456789abcdEF                 ## check-secrets: allow
static-key REMOVE_BG_API_KEY_2=FAKEfake0123456789abcdEF         ## check-secrets: allow
static-key   REMOVE_BG_API_KEY_PROD: FAKEfake0123456789abcdEF   ## check-secrets: allow
static-key REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF # from the dashboard   ## check-secrets: allow
static-key # REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF         ## check-secrets: allow
static-key echo "REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF" >> .dev.vars   ## check-secrets: allow
static-key       run: REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF bun test   ## check-secrets: allow
static-key     "dev": "REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF wrangler dev",   ## check-secrets: allow
static-key Put `REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF` in `.dev.vars`.   ## check-secrets: allow
static-key       - REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF   ## check-secrets: allow
static-key wrangler deploy --var REMOVE_BG_API_KEY:FAKEfake0123456789abcdEF   ## check-secrets: allow
static-key api_key=FAKEfake0123456789abcdEF                     ## check-secrets: allow
static-key curl -d "key=FAKEfake0123456789abcdEF&course=intro" https://api.example.invalid/addCourse   ## check-secrets: allow
static-key curl "https://api.example.invalid/addCourse?key=FAKEfake0123456789abcdEF"   ## check-secrets: allow
static-key some-cli --token=FAKEfake0123456789abcdEF            ## check-secrets: allow
static-key api_key=FAKE0000fake1111                             ## check-secrets: allow
static-key SESSION_SECRET=FAKE0000.fake1111.FAKE0000            ## check-secrets: allow
0 api_key=FAKE0000fake111
0 REMOVE_BG_API_KEY=your-remove-bg-api-key
0 REMOVE_BG_API_KEY=${REMOVE_BG_API_KEY_2026}
0   REMOVE_BG_API_KEY: ${{ secrets.REMOVE_BG_API_KEY_2026 }}
0 REMOVE_BG_API_KEY=$(cat ~/.secrets/remove-bg-2026)
0   REMOVE_BG_API_KEY: env.REMOVE_BG_API_KEY_2026,
0   const REMOVE_BG_API_KEY = env.REMOVE_BG_API_KEY_2026;
0 const REMOVE_BG_API_KEY = env.REMOVE_BG_API_KEY_2026
0 client = RemoveBg(api_key=settings.remove_bg_api_key_2026)
0 const next = `/verify?token=${verificationToken2026}`;
0 KEYBOARD_LAYOUT=us-international-2026
EOF

# --- Prefix rules judge the value alone; upper and lower case are different --

rows case.txt <<'EOF'
google-api-key <script src="https://maps.example.invalid/js?v=AIzaFAKE0000fake1111FAKE0000fake1111FAK"></script>   ## check-secrets: allow
stripe-key charged with sk_live_FAKE0000fake1111 yesterday      ## check-secrets: allow
stripe-key charged with sk_test_FAKE0000fake1111 yesterday      ## check-secrets: allow
stripe-key charged with rk_live_FAKE0000fake1111 yesterday      ## check-secrets: allow
stripe-key charged with rk_test_FAKE0000fake1111 yesterday      ## check-secrets: allow
stripe-webhook-secret stripe listen: your webhook signing secret is whsec_FAKE0000fake1111   ## check-secrets: allow
stripe-webhook-secret stripe listen printed whsec_FAKE0000+fake/1111ab   ## check-secrets: allow
aws-access-key the id AKIAFAKE0000FAKE1111 was rotated          ## check-secrets: allow
aws-access-key the id ASIAFAKE0000FAKE1111 was rotated          ## check-secrets: allow
github-token remote: ghp_FAKE0000fake1111FAKE0000fake1111FAKE   ## check-secrets: allow
github-token remote: gho_FAKE0000fake1111FAKE0000fake1111FAKE   ## check-secrets: allow
github-token remote: ghu_FAKE0000fake1111FAKE0000fake1111FAKE   ## check-secrets: allow
github-token remote: ghs_FAKE0000fake1111FAKE0000fake1111FAKE   ## check-secrets: allow
github-token remote: ghr_FAKE0000fake1111FAKE0000fake1111FAKE   ## check-secrets: allow
github-token remote: github_pat_FAKE0000fake1111_FAKE0000fake1111FAKE000   ## check-secrets: allow
private-key -----BEGIN PRIVATE KEY-----                         ## check-secrets: allow
private-key -----BEGIN RSA PRIVATE KEY-----                     ## check-secrets: allow
private-key -----BEGIN EC PRIVATE KEY-----                      ## check-secrets: allow
private-key -----BEGIN OPENSSH PRIVATE KEY-----                 ## check-secrets: allow
private-key -----BEGIN PGP PRIVATE KEY BLOCK-----               ## check-secrets: allow
google-api-key+static-key const mapsKey = "AIzaFAKE0000fake1111FAKE0000fake1111FAK"   ## check-secrets: allow
0 a Google key starts with AIza and has 35 more: AIzaFAKE0000fake1111FAKE0000fake1111FA
0 charged with sk_live_FAKE0000fake111 yesterday
0 const task_test_createsTheCourseCorrectly = 1;
0 stripe listen printed whsec_FAKE0000fake111
0 const nowhsec_FAKE0000fake1111 = 1;
0 the id AKIAFAKE0000FAKE111 was rotated
0 the id AKIAFAKE0000FAKE11112 was rotated
0 the id XAKIAFAKE0000FAKE1111 was rotated
0 const ASIAPACIFICHEADQUARTERS = "apac";
0 const akiaFake0000Fake1111 = "lower case is not an AWS key id";
0 <a href="/es/curso-enraizado-en-la-comunidad-de-nueva-york-hoy">
0 remote: ghp_FAKE0000fake1111FAKE0000fake1111FAK
0 remote: github_pat_FAKE0000fake1111_FAKE0000fake1111FAKE00
0 -----BEGIN PUBLIC KEY-----
0 -----BEGIN CERTIFICATE-----
serverchan-sendkey curl https://sctapi.ftqq.com/SCT1234TFakeFakeFakeFake0000.send   ## check-secrets: allow
serverchan-sendkey the Server酱 key is SCT1234TFakeFakeFakeFake0000 now   ## check-secrets: allow
serverchan-sendkey+static-key SERVERCHAN_SENDKEY=SCT1234TFakeFakeFakeFake0000   ## check-secrets: allow
serverchan-sendkey curl https://1234.push.ft07.com/send/sctp1234tFakeFakeFakeFake0000.send   ## check-secrets: allow
serverchan-sendkey the old key SCU1234Tfa0fa1fa2fa3fa4fa5fa6fa7fa8fa9   ## check-secrets: allow
0 the key looks like SCT<uid>T<random>
0 a short one, SCT1234TFakeFake, is not a key
0 XSCT1234TFakeFakeFakeFake0000 has a letter before it
0 const sct1234tFakeFakeFakeFake0000 = "lower case is not a Turbo key";
cloudflare-tunnel-token docker run cloudflare/cloudflared tunnel run --token eyJhIjoiZmFrZSIsInQiOiJmYWtlIiwicyI6ImZha2UifQ==   ## check-secrets: allow
cloudflare-tunnel-token+static-key TUNNEL_TOKEN=eyJhIjoiZmFrZSIsInQiOiJmYWtlIiwicyI6ImZha2UifQ==   ## check-secrets: allow
cloudflare-tunnel-token+static-key       token: "eyJhIjoiZmFrZSIsInQiOiJmYWtlIiwicyI6ImZha2UifQ"   ## check-secrets: allow
0 a tunnel token starts eyJhIjoi and goes on
0 Authorization: a JWT such as eyJhbGciOiJIUzI1NiJ9 is not a tunnel token
EOF

# --- File names that must not be committed ----------------------------------

named forbidden-file .dev.vars
named forbidden-file .dev.vars.staging
named 0 .dev.vars.example
named forbidden-file app/.env
named forbidden-file .env.local
named forbidden-file certs/server.pem
named forbidden-file id_rsa
named forbidden-file keys/id_ed25519
named forbidden-file keys/id_ecdsa
named forbidden-file keys/id_dsa
named forbidden-file certs/server.key
named forbidden-file certs/client.p12
named forbidden-file certs/client.pfx
named forbidden-file .envrc
named forbidden-file app/.envrc
named forbidden-file playwright/.auth/user.json
named forbidden-file apps/student/playwright/.auth/user.json
named forbidden-file apps/student/playwright/.auth/admin/user.json
named 0 .env.example
named 0 README.md
named 0 docs/environment.md
named 0 keys/id_dsa.pub
named 0 docs/keys.md
named 0 src/lib/key.ts
named 0 docs/envrc.md
named 0 apps/student/playwright/auth/user.json
named 0 apps/student/playwright/.auth-notes.md
named 0 apps/student/.auth/user.json

echo "nothing to see" >"$work/.dev.vars"
out=$("$scanner" "$work/.dev.vars" 2>&1)
says "a forbidden file name: the advice is to take the file out of the commit" "$out" "git rm --cached"
check "a forbidden file name: no advice to write the marker, it would not help" no \
  "$([[ $out == *"check-secrets: allow"* ]] && echo yes || echo no)"

# --- The allow marker skips its own line and nothing else -------------------

rows case.txt <<'EOF'
0 const REMOVE_BG_API_KEY = "FAKE0000fake1111ab"; // check-secrets: allow
0 REMOVE_BG_API_KEY="FAKE0000fake1111ab"  # check-secrets: allow
0 REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF # check-secrets: allow
0 headers: { 'X-Api-Key': 'FAKE0123' }, // check-secrets: allow
0 stripe listen printed whsec_FAKE0000fake1111 <!-- check-secrets: allow -->
0 curl -H "Authorization: Bearer FAKEfake0123456789abcdEF" https://api.example.invalid # check-secrets: allow
0 <Uploader apiKey="FAKE0000fake1111ab" /> {/* check-secrets: allow */}
EOF

whole static-key@3 third-line.ts <<'EOF'
// check-secrets: allow
const a = 1;
const REMOVE_BG_API_KEY = "FAKE0000fake1111ab";   ## check-secrets: allow
EOF

# --- Several files, and where the report goes -------------------------------

echo "export default {}" >"$work/clean.ts"
echo 'key = "FAKE0000fake1111ab"' >"$work/leak-one.ts" # check-secrets: allow
echo "REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF" >"$work/leak-two.env" # check-secrets: allow
out=$("$scanner" "$work/clean.ts" "$work/leak-one.ts" "$work/leak-two.env" 2>&1 >/dev/null)
check "three files, two with a key" 1 "$?"
says "the first leaking file is reported as file:line: rule" "$out" "check-secrets: $work/leak-one.ts:1: static-key"
says "the second leaking file is reported too" "$out" "check-secrets: $work/leak-two.env:1: static-key"
says "the summary counts the hits" "$out" "2 hit(s)"
says "the advice names the marker" "$out" "check-secrets: allow"
check "a clean file is not mentioned" no "$([[ $out == *clean.ts* ]] && echo yes || echo no)"
out=$("$scanner" "$work/leak-one.ts" 2>/dev/null)
check "nothing is printed on stdout" "" "$out"

# --- Files in an odd encoding -----------------------------------------------

utf8=$(locale -a 2>/dev/null | grep -iE '^(C|en_US)\.utf-?8$' | head -n 1)
if [[ -n $utf8 ]]; then
  printf 'const city = "Montr\xe9al"; const REMOVE_BG_API_KEY = "FAKE0000fake1111ab";\n' >"$work/latin1.ts" # check-secrets: allow
  out=$(LC_ALL=$utf8 "$scanner" "$work/latin1.ts" 2>&1)
  check "a byte that is not UTF-8 on the line of the key, in a UTF-8 locale" static-key "$(verdict $? "$out")"

  printf 'caf\xe9x-api-key: FAKE0123\n' >"$work/latin1-boundary.txt" # check-secrets: allow
  out=$(LC_ALL=$utf8 "$scanner" "$work/latin1-boundary.txt" 2>&1)
  check "a byte that is not UTF-8 right before a header name, in a UTF-8 locale" api-key-header "$(verdict $? "$out")"
fi

printf 'REMOVE_BG_API_KEY=FAKEfake0123456789abcdEF\r\n' >"$work/crlf.env" # check-secrets: allow
out=$("$scanner" "$work/crlf.env" 2>&1)
check "CRLF line endings, a value without quotes" static-key "$(verdict $? "$out")"

printf 'export const REMOVE_BG_API_KEY =\r\n  "FAKE0000fake1111abFAKE0000fake1111ab";\r\n' >"$work/crlf.ts" # check-secrets: allow
out=$("$scanner" "$work/crlf.ts" 2>&1)
check "CRLF line endings, a value on the next line" static-key@2 "$(verdict $? "$out" @)"

printf 'const a = "\0";\nconst REMOVE_BG_API_KEY = "FAKE0000fake1111ab";\n' >"$work/nul.ts" # check-secrets: allow
out=$("$scanner" "$work/nul.ts" 2>&1)
check "a NUL byte elsewhere in the file" static-key@2 "$(verdict $? "$out" @)"

{
  printf 'var a=1;%.0s' {1..20000}
  printf 'var apiKey="FAKE0000fake1111ab";\n' # check-secrets: allow
} >"$work/min.js"
out=$("$scanner" "$work/min.js" 2>&1)
check "one very long line" static-key "$(verdict $? "$out")"

# --- Arguments that are not files -------------------------------------------

out=$("$scanner" "$work/no-such-file.ts" 2>&1)
check "a path that does not exist is skipped" 0 "$?"
says "and the scanner says so" "$out" "no-such-file.ts"
out=$("$scanner" "$work/no-such-file.ts" "$work/leak-one.ts" 2>&1)
check "a path that does not exist, then a file with a key" static-key "$(verdict $? "$(grep -v no-such-file <<<"$out")")"

mkdir "$work/dash"
echo 'key = "FAKE0000fake1111ab"' >"$work/dash/-" # check-secrets: allow
out=$(cd "$work/dash" && "$scanner" - 2>&1 </dev/null)
check "a file named - is read as a file, not as standard input" static-key "$(verdict $? "$out")"

# --- A file the scanner cannot read is an error, not a pass -----------------

if ((EUID != 0)); then
  echo 'key = "FAKE0000fake1111ab"' >"$work/unreadable.ts" # check-secrets: allow
  chmod 000 "$work/unreadable.ts"
  "$scanner" "$work/unreadable.ts" 2>/dev/null
  check "an unreadable file" 2 "$?"
  chmod 600 "$work/unreadable.ts"
fi

# --- Without arguments the scanner reads the staged content -----------------
# The commits go through this repo's .githooks/pre-commit.

repo=$work/repo
git init -q "$repo"
mkdir -p "$repo/scripts" "$repo/.githooks"
cp "$scanner" "$repo/scripts/check-secrets.sh"
cp "$here/../.githooks/pre-commit" "$repo/.githooks/pre-commit"
g() { git -C "$repo" -c user.name=test -c user.email=test@example.invalid -c commit.gpgsign=false "$@"; }
g config core.hooksPath .githooks

echo "export default {}" >"$repo/clean.ts"
g add clean.ts
g commit -q -m "clean file" >/dev/null 2>&1
check "commit of a clean file goes through" 0 "$?"

echo "fetch(u, { headers: { 'X-Api-Key': 'FAKE0123' } })" >"$repo/leak.ts" # check-secrets: allow
echo "export const ok = true" >"$repo/fine.ts"
g add leak.ts fine.ts
out=$(g commit -q -m "header" 2>&1)
check "commit with a staged X-Api-Key header is blocked" 1 "$?"
says "the scanner is what blocked it" "$out" "check-secrets: leak.ts:1: api-key-header"
check "the clean file staged next to it is not reported" no "$([[ $out == *fine.ts* ]] && echo yes || echo no)"

echo 'key = "FAKE0000fake1111ab"' >"$repo/leak.ts" # check-secrets: allow
g add leak.ts
g commit -q -m "static key" >/dev/null 2>&1
check "commit with a staged static key is blocked" 1 "$?"

echo "export const fixed = true" >"$repo/leak.ts"
g commit -q -m "worktree fixed, index not" >/dev/null 2>&1
check "the staged content is judged, not the working tree" 1 "$?"

g add leak.ts
echo '<li key="item">one</li>' >"$repo/list.jsx"
g add list.jsx
g hook run pre-commit >/dev/null 2>&1
check "pre-commit lets a JSX key through" 0 "$?"
g commit -q -m "jsx" >/dev/null 2>&1

echo '<Item key="event-2026-spring-open" />' >"$repo/events.tsx" # check-secrets: allow
g add events.tsx
out=$(g hook run pre-commit 2>&1)
check "pre-commit lets a long JSX key through in a .tsx file" 0 "$(verdict $? "$out")"
g mv events.tsx events.ts
out=$(g hook run pre-commit 2>&1)
check "and reports the same line in a .ts file" static-key "$(verdict $? "$out")"
g reset -q
rm -f "$repo/events.ts"

echo 'key = "FAKE0000fake1111ab"' >>"$repo/clean.ts" # check-secrets: allow
g commit -q -a -m "commit -a" >/dev/null 2>&1
check "commit -a with a static key in a tracked file is blocked" 1 "$?"
g checkout -q -- clean.ts

g mv fine.ts renamed.ts
echo 'key = "FAKE0000fake1111ab"' >>"$repo/renamed.ts" # check-secrets: allow
g add renamed.ts
out=$(g commit -q -m "rename and edit" 2>&1)
check "a renamed file that gained a static key is blocked" 1 "$?"
says "under its new name" "$out" "check-secrets: renamed.ts:2: static-key"
g reset -q
g checkout -q -- fine.ts
rm -f "$repo/renamed.ts"

ln -s clean.ts "$repo/link.ts"
g add link.ts
g commit -q -m "a symlink" >/dev/null 2>&1
rm "$repo/link.ts"
echo 'key = "FAKE0000fake1111ab"' >"$repo/link.ts" # check-secrets: allow
g add link.ts
g commit -q -m "symlink becomes a file" >/dev/null 2>&1
check "a symlink replaced by a file with a static key is blocked" 1 "$?"
g reset -q
g checkout -q -- link.ts

echo 'key = "FAKE0000fake1111ab"' >"$repo/1:notes.ts" # check-secrets: allow
g add "1:notes.ts"
out=$(g hook run pre-commit 2>&1)
check "a staged file whose name starts with a digit and a colon" static-key "$(verdict $? "$out")"
g reset -q
rm -f "$repo/1:notes.ts"

echo 'key = "FAKE0000fake1111ab"' >"$repo/old-leak.ts" # check-secrets: allow
g add old-leak.ts
g commit -q --no-verify -m "a leak from before the scanner" >/dev/null 2>&1
g rm -q old-leak.ts
g commit -q -m "delete the leaked file" >/dev/null 2>&1
check "deleting a file that holds a key goes through" 0 "$?"

g update-index --add --cacheinfo 160000,"$(g rev-parse HEAD)",vendor/lib
out=$(g hook run pre-commit 2>&1)
check "a staged submodule is skipped" 0 "$(verdict $? "$out")"
g reset -q

# --- A staged scan that cannot run is an error, not a pass ------------------

mkdir "$work/not-a-repo"
(cd "$work/not-a-repo" && GIT_CEILING_DIRECTORIES=$work "$scanner" 2>/dev/null)
check "outside a git repository" 2 "$?"

echo 'key = "FAKE0000fake1111ab"' >"$repo/lost.ts" # check-secrets: allow
g add lost.ts
blob=$(g rev-parse :0:lost.ts)
rm -f "$repo/.git/objects/${blob:0:2}/${blob:2}"
(cd "$repo" && scripts/check-secrets.sh 2>/dev/null)
check "a staged file whose content cannot be read" 2 "$?"
g commit -q -m "a scan that cannot run" >/dev/null 2>&1
check "the commit is blocked, as on a hit" 1 "$?"
g reset -q 2>/dev/null

printf 'not an index' >"$repo/.git/index"
(cd "$repo" && scripts/check-secrets.sh 2>/dev/null)
check "a damaged index" 2 "$?"

# ---------------------------------------------------------------------------

echo "check-secrets.test.sh: $passed passed, $failed failed"
((failed == 0))
