---
name: unslop
description: Cut AI tells from a PR description, commit message, review reply, or other prose before it goes upstream.
disable-model-invocation: true
argument-hint: "[text | file | PR number/URL] [--report]"
---

# Unslop

Edit the input so it reads like a maintainer wrote it, and change nothing else. The source is the only evidence: every fact, number, identifier, link, and hedge in it survives the edit. Paths below are relative to this skill's directory.

## Input

- Pasted text or a file: use it as is.
- A PR number or URL: `gh pr view <n> --json title,body`.
- A review reply: also fetch the comment it answers (`gh pr view <n> --comments`, or `gh api repos/<owner>/<repo>/pulls/<n>/comments` for inline review comments). Without a PR number, ask which comment it answers; if there is no answer, skip quote-replies and mentions.
- No argument: the PR description or commit message drafted most recently in this conversation. If there is none, ask for the text.

Write the source to `original.txt` in the session scratchpad.

## Steps

1. **Read** the whole source, headings and endings included. Name its genre (PR title + body, commit message, PR comment or review reply, other prose), its language (English, Chinese, mixed), and the target upstream (`owner/repo`; for a local fork, the `upstream` remote). In a PR draft, a leading heading or first line that names the change is the title.
2. **Check facts.** For a PR, commit, or reply, verify every concrete claim (file paths, event and asset ids, what was tested, actions said to be done such as "rebased" or "re-cropped") against the branch: `git log --oneline <upstream>/<base>..HEAD`, `git diff --stat <upstream>/<base>...HEAD`, and `git show` on the relevant commits. Done when each claim is marked confirmed, contradicted (with the commit or file), or unverifiable.
3. **Scan.** For English, run the scanners on the source (`banned_phrase_scan.py` exits 1 when it finds hits, so run each command separately):
   ```bash
   python3 scripts/banned_phrase_scan.py < original.txt
   python3 scripts/structure_scan.py < original.txt
   python3 scripts/silhouette_scan.py < original.txt
   ```
   The scanners miss most of the examples in rules.md and return nothing for Chinese; a clean scan proves nothing. Then check the source against every rule in [rules.md](references/rules.md), plus [pr-commit.md](references/pr-commit.md) for a PR, commit, or review reply (its P1 brings in the upstream's profile) and [chinese.md](references/chinese.md) for Chinese text. Done when every rule in each applicable file has been checked and each hit is a span tagged with its rule id.
4. **Confirm or protect** each hit by [the core contract](references/core-contract.md#findings). Code, quotes, identifiers, and terms native to the project are protected.
5. **Rewrite** confirmed spans only and copy every other sentence byte-for-byte. Structural rules (16, P6, P7, and the upstream profile's title format, length, and register) may rebuild the title and reshape or delete whole sections; every identifier, issue link, and piece of evidence still survives. With no confirmed defect, return the source unchanged and say so.
6. **Validate.** Write the result to `transformed.txt`, then:
   ```bash
   python3 scripts/validate_preservation.py original.txt transformed.txt
   python3 scripts/banned_phrase_scan.py < transformed.txt
   python3 scripts/diff_check.py original.txt transformed.txt
   ```
   For Chinese, check preservation by hand against [fact-preservation.md](references/fact-preservation.md). Ask: what still marks this as AI-written? Fix and re-run. Done when:
   - every `missing` item is restored or shown to be a false positive (heading words that changed case, or a heading fused with the next sentence's first word),
   - every negation, conditional, or scope warning traces to a span cut under a rule that removes it whole (20, 22, 25, P8) or to a fact that still survives,
   - no hit is new, and the self-audit finds nothing.

   The diff_check over-40% flag is advisory: filler-heavy PRs exceed it.

## Output

1. **Facts to check**, first, when step 2 found contradicted claims: each claim, what the repo shows, and the commit or file. The rewrite keeps the claim as written; say the text is not ready to post until the author fixes these.
2. **Rewrite** (default): for a PR, the title on its own line, then the body in one fenced block, ready to paste. Otherwise, the cleaned text in one fenced block. After it, a change list of `span → rule id → reason`.
   **`--report`** instead: leave the source intact. List each issue by span, rule id, and reason, with confirmed defects separate from judgment calls.
3. **Judgment calls** left to the author: an AI attribution footer or `Co-Authored-By:` in a PR body (cite the upstream profile's disclosure norm), and soft-rule hits.

When the input was a PR number, offer `gh pr edit <n> --title "<title>" --body-file transformed.txt` (body only, without the title line); run it only after the user says yes.

## References

- [taboo-phrases.md](references/taboo-phrases.md): the full phrase library, by category. Read when a span smells like a tell and no rule names it.
- [fact-preservation.md](references/fact-preservation.md): what must survive and how. Read when the source carries numbers, versions, benchmarks, or security, legal, or licensing claims.
