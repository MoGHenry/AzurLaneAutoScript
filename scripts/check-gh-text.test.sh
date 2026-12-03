#!/usr/bin/env bash
# Tests for scripts/check-gh-text.sh. Needs bash, perl, jq, diff, sed and coreutils; no pandoc, gh or network.
#
#   scripts/check-gh-text.test.sh    exit 0 when every case passes, 1 otherwise
#
# Stand-ins come first on PATH, and each writes down its arguments. pandoc prints the HTML a case wrote: what pandoc 3.10
# renders from the case's text. gh prints the answer a case wrote: a body, and a rendering in the form GitHub gives it.
# Each fails when its case's file is missing.
set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
checker=$here/check-gh-text.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir "$work/bin"
cat >"$work/bin/pandoc" <<'EOF'
#!/usr/bin/env bash
echo "$*" >"$PANDOC_ARGS"
cat "$PANDOC_HTML" 2>/dev/null
EOF
cat >"$work/bin/gh" <<'EOF'
#!/usr/bin/env bash
echo "$*" >"$GH_ARGS"
cat "$GH_ANSWER" 2>/dev/null
EOF
chmod +x "$work/bin/pandoc" "$work/bin/gh"
export PATH=$work/bin:$PATH PANDOC_HTML=$work/page.html PANDOC_ARGS=$work/pandoc-args GH_ANSWER=$work/answer.json \
  GH_ARGS=$work/gh-args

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

# verdict <argument...>: runs the checker in $work and prints its exit code, a colon, then each line it printed on
# stderr, each ending in ";".
verdict() {
  local out code
  out=$(cd "$work" && "$checker" "$@" 2>&1 >/dev/null)
  code=$?
  printf '%s:%s' "$code" "$(printf '%s' "$out" | sed 's/$/;/' | tr -d '\n')"
}

# draft <text> <html>: checks d.md, holding the text, with pandoc rendering it as the html.
draft() {
  printf '%s' "$1" >"$work/d.md"
  printf '%s' "$2" >"$PANDOC_HTML"
  verdict draft d.md
}

# posted <text> <body> <body_html> <kind> <id>: checks p.md, holding the text, against GitHub's body and rendering.
posted() {
  printf '%s' "$1" >"$work/p.md"
  jq -n --arg body "$2" --arg html "$3" '{body: $body, body_html: $html}' >"$GH_ANSWER"
  : >"$GH_ARGS"
  verdict posted p.md "$4" "$5"
}

text=$'**Door:** two-way\n\n`<N>` in code\n'
html=$'<p><strong>Door:</strong> two-way</p>\n<p><code>&lt;N&gt;</code> in code</p>\n'
check "a draft that shows as written reports nothing" "0:" "$(draft "$text" "$html")"
check "pandoc reads the file as GitHub does a body: no YAML block, no task-list boxes, a line break for each newline" \
  "-f gfm-yaml_metadata_block-task_lists+hard_line_breaks -t html --wrap=none d.md" \
  "$(draft "$text" "$html" >/dev/null && cat "$PANDOC_ARGS")"

text=$'# Evidence\n\nAfter: @@AFTER@@\n'
html=$'<h1 id="evidence">Evidence</h1>\n<p>After: @@AFTER@@</p>\n'
check "a placeholder left in is reported with its line" "1:d.md:3: @@AFTER@@ is not filled in;" "$(draft "$text" "$html")"

text=$'# Evidence\n\nAfter: @@header-shut@@\n'
html=$'<h1 id="evidence">Evidence</h1>\n<p>After: @@header-shut@@</p>\n'
check "a placeholder whose name has a hyphen is reported too" "1:d.md:3: @@header-shut@@ is not filled in;" \
  "$(draft "$text" "$html")"

text=$'close <N> tickets, then <N> more <label>\n\n`<N>` and ``<id>``\n\n```\n<id>\n```\n'
html=$'<p>close <N> tickets, then <N> more <label></p>\n<p><code>&lt;N&gt;</code> and <code>&lt;id&gt;</code></p>\n'
html+=$'<pre><code>&lt;id&gt;</code></pre>\n'
check "each tag GitHub does not keep is reported once; in code it is not" \
  "1:d.md: <N> is not a tag GitHub keeps; put it in backticks;d.md: <label> is not a tag GitHub keeps; put it in backticks;" \
  "$(draft "$text" "$html")"

text=$'<details>\n<summary>more</summary>\n\n- [x] line<BR>\n<https://example.com> <!-- note <N> -->\n\n</details>\n'
html=$'<details>\n<summary>more</summary>\n\n<ul>\n<li>[x] line<BR><br />\n'
html+=$'<a href="https://example.com">https://example.com</a> <!-- note <N> --></li>\n</ul>\n</details>\n'
check "the tags GitHub keeps, in capitals too, and the ones in comments are not reported" "0:" "$(draft "$text" "$html")"

text=$'**「接」：**检查表\n\n```\n**x**\n```\n\n`**y**`\n\n<!-- a -> b: **todo** -->\n'
html=$'<p>**「接」：**检查表</p>\n<pre><code>**x**</code></pre>\n<p><code>**y**</code></p>\n<!-- a -> b: **todo** -->\n'
check "a literal ** in the rendering is reported with its line; in code and comments it is not" \
  "1:d.md: a literal ** shows in pandoc's rendering: **「接」：**检查表;" "$(draft "$text" "$html")"

check "a body like the file, trailing newlines aside, reports nothing" "0:" \
  "$(posted $'a\n\nb\n\n' $'a\n\nb' $'<p dir="auto">a</p>\n<p dir="auto">b</p>' issue 12)"
check "an issue's body comes from its endpoint, with GitHub's rendering" \
  "api repos/{owner}/{repo}/issues/12 -H Accept: application/vnd.github.full+json" \
  "$(posted a a '<p dir="auto">a</p>' issue 12 >/dev/null && cat "$GH_ARGS")"
check "a comment comes from the comments endpoint" \
  "api repos/{owner}/{repo}/issues/comments/34 -H Accept: application/vnd.github.full+json" \
  "$(posted a a '<p dir="auto">a</p>' comment 34 >/dev/null && cat "$GH_ARGS")"
check "a body other than the file is reported with the difference" \
  "1:p.md: GitHub's body differs from the file:;2c2;< b;---;> c;" \
  "$(posted $'a\nb\n' $'a\nc' $'<p dir="auto">a<br>\nc</p>' issue 12)"
text=$'**ok** and **「接」：**检查表\n\n```sh\necho **x**\n```'
html=$'<p dir="auto"><strong>ok</strong> and **「接」：**检查表</p>\n<div class="highlight highlight-source-shell">'
html+='<pre class="notranslate"><span class="pl-c1">echo</span> <span class="pl-k">**</span>x<span class="pl-k">**</span></pre></div>'
check "a literal ** in GitHub's rendering is reported with its line of text; in code it is not" \
  "1:p.md: a literal ** shows in GitHub's rendering: ok and **「接」：**检查表;" "$(posted "$text" "$text" "$html" issue 12)"

check "no mode is a usage error" 2 "$(verdict | cut -d: -f1)"
check "draft takes a file" 2 "$(verdict draft | cut -d: -f1)"
check "a draft that is not there is an error" "2:check-gh-text: missing.md is not a file;" "$(verdict draft missing.md)"
check "posted takes a file, issue or comment, and a number" 2 "$(verdict posted p.md issue | cut -d: -f1)"
check "posted takes issue or comment" 2 "$(posted a a '<p dir="auto">a</p>' pr 12 | cut -d: -f1)"
check "posted takes a number" 2 "$(posted a a '<p dir="auto">a</p>' issue twelve | cut -d: -f1)"
rm "$PANDOC_HTML"
check "a rendering that fails is an error" "2:check-gh-text: pandoc could not render d.md;" "$(verdict draft d.md)"
rm "$GH_ANSWER"
check "a fetch that fails is an error, not a difference" "2:check-gh-text: gh could not fetch issue 12;" \
  "$(verdict posted p.md issue 12)"

echo "check-gh-text.test.sh: $passed passed, $failed failed"
((failed == 0))
