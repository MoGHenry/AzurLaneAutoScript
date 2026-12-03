#!/usr/bin/env bash
# Wrap a body fragment in the show-me page shell and inline base.css.
# Output is one self-contained HTML file with no external requests.
#
# usage: bash build.sh <body.html> <out.html> --title "<title>" [--desc "<one sentence>"] [--lang <code>] [--open]
#   body.html  everything that goes inside <body>; may contain one <style> block for page-only rules
#   --lang     html lang attribute, default en
#   --open     open the result with xdg-open / open after writing
set -euo pipefail

usage() { sed -n '5,8p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }

[ $# -ge 2 ] || usage
body=$1 out=$2; shift 2
title="" desc="" lang="en" open=0
while [ $# -gt 0 ]; do
  case $1 in
    --title) title=${2-}; shift 2 ;;
    --desc)  desc=${2-};  shift 2 ;;
    --lang)  lang=${2-};  shift 2 ;;
    --open)  open=1;      shift ;;
    *) usage ;;
  esac
done
[ -n "$title" ] || { echo "build.sh: --title is required" >&2; exit 2; }
[ -f "$body" ] || { echo "build.sh: no such file: $body" >&2; exit 1; }

css="$(dirname "$0")/base.css"
esc() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' -e 's/"/\&quot;/g'; }

{
  printf '<!doctype html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n' "$(esc "$lang")"
  printf '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
  printf '<title>%s</title>\n' "$(esc "$title")"
  [ -z "$desc" ] || printf '<meta name="description" content="%s">\n' "$(esc "$desc")"
  printf '<style>\n'
  cat "$css"
  printf '</style>\n</head>\n<body>\n'
  cat "$body"
  printf '\n</body>\n</html>\n'
} > "$out"

echo "$out ($(wc -c < "$out") bytes; body $(wc -c < "$body") bytes)"

if [ "$open" = 1 ]; then
  if command -v xdg-open >/dev/null 2>&1; then xdg-open "$out" >/dev/null 2>&1 &
  elif command -v open >/dev/null 2>&1; then open "$out"
  fi
fi
