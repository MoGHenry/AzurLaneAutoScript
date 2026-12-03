#!/usr/bin/env bash
# Checks a text written for GitHub, before it is posted and after, for what would show there other than as written.
#
# Usage:
#   scripts/check-gh-text.sh draft <file>                  before posting the file
#   scripts/check-gh-text.sh posted <file> issue <number>  after posting it as an issue's or a PR's body
#   scripts/check-gh-text.sh posted <file> comment <id>    after posting it as a comment
#
# draft renders the file with pandoc's GitHub Markdown reader and reports a literal ** in the rendering, such as a bold
# leaves when punctuation sits inside a ** and a letter outside it; a tag GitHub does not keep, such as the <N> it drops
# from "close <N> tickets"; and an @@NAME@@ placeholder still in the file, in code too. posted fetches the text from
# GitHub and reports a body other than the file, trailing newlines aside, and a literal ** in GitHub's rendering.
#
# It prints what it finds on stderr. Exit 0 when there is nothing to report, 1 when there is, 2 on a usage error or when
# pandoc or gh fails. Tests: scripts/check-gh-text.test.sh.

set -euo pipefail

# The tags GitHub kept when its Markdown API rendered one of each (2026-10-28).
KEPT='a b blockquote br code dd del details div dl dt em h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p picture pre q
rp rt ruby s samp section source span strike strong sub summary sup table tbody td tfoot th thead tr tt ul var video'

usage() {
  sed -n 's/^#   //p' "$0" >&2
  exit 2
}

fail() { # <message>
  echo "check-gh-text: $1" >&2
  exit 2
}

# placeholders <file>: each @@NAME@@ in the file, with its line.
placeholders() {
  perl -ne 'print "$ARGV:$.: $1 is not filled in\n" while /(\@\@[A-Za-z0-9_-]+\@\@)/g' "$1"
}

# tags_not_kept <file> <html>: each tag in the HTML that GitHub does not keep, once, in the order they come.
tags_not_kept() {
  FILE=$1 KEPT=$KEPT perl -0777 -ne '
    my %kept = map { $_ => 1 } split " ", $ENV{KEPT};
    my %seen;
    s/<!--.*?-->//gs;
    while (m{(</?([A-Za-z][A-Za-z0-9-]*)[^>]*>)}g) {
      print "$ENV{FILE}: $1 is not a tag GitHub keeps; put it in backticks\n" unless $kept{lc $2} || $seen{$1}++;
    }' <<<"$2"
}

# literal_asterisks <file> <whose> <html>: each line of the HTML's text, code aside, that shows a literal **.
literal_asterisks() {
  FILE=$1 WHOSE=$2 perl -0777 -ne '
    s/<!--.*?-->//gs;
    s{<pre\b.*?</pre>}{}gis;
    s{<code\b.*?</code>}{}gis;
    s/<[^>]*>//g;
    print "$ENV{FILE}: a literal ** shows in $ENV{WHOSE} rendering: $_\n" for grep /\*\*/, split /\n/;' <<<"$3"
}

case ${1-} in
  draft)
    (($# == 2)) || usage
    [[ -f $2 ]] || fail "$2 is not a file"
    # Read as GitHub reads a body: a leading --- is a rule, not YAML, and a newline is a line break. Task lists stay
    # text, so that every input or label tag in the rendering was written in the file: GitHub drops those.
    html=$(pandoc -f gfm-yaml_metadata_block-task_lists+hard_line_breaks -t html --wrap=none "$2") ||
      fail "pandoc could not render $2"
    findings=$(placeholders "$2"; tags_not_kept "$2" "$html"; literal_asterisks "$2" "pandoc's" "$html")
    ;;
  posted)
    (($# == 4)) && [[ $4 =~ ^[0-9]+$ ]] || usage
    [[ -f $2 ]] || fail "$2 is not a file"
    case $3 in
      issue) endpoint=issues/$4 ;;
      comment) endpoint=issues/comments/$4 ;;
      *) usage ;;
    esac
    json=$(gh api "repos/{owner}/{repo}/$endpoint" -H 'Accept: application/vnd.github.full+json') ||
      fail "gh could not fetch $3 $4"
    findings=$(
      if ! changes=$(diff <(printf '%s\n' "$(<"$2")") <(printf '%s\n' "$(jq -r .body <<<"$json")")); then
        echo "$2: GitHub's body differs from the file:"
        printf '%s\n' "$changes"
      fi
      literal_asterisks "$2" "GitHub's" "$(jq -r .body_html <<<"$json")"
    )
    ;;
  *) usage ;;
esac

[[ -z $findings ]] || { printf '%s\n' "$findings" >&2; exit 1; }
