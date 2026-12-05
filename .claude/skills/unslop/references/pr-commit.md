# PR and commit rules

A maintainer skims an upstream PR between other work. Every line answers: what changed, why, and how you know it works. Rule ids use the `P` prefix.

## Convention first

P1. **Match the upstream's convention.** If `repos/<owner>-<repo>.md` exists for the target upstream, read it; it overrides the rules in this file. Otherwise build one before rewriting, from upstream rather than the fork (`--repo <owner>/<repo>`):
   - `gh pr list --repo <upstream> --state merged --limit 100 --json number,title,author,body,baseRefName,comments` for contributor PRs (exclude the owner's own merges)
   - the same with `--state closed` to see what gets rejected, and the maintainers' words when they reject
   - the PR template and contributing guide, if any

   Record title format, body length (median and p90), language, the evidence contributors attach, the target branch, what reviewers ask for, and how contributors reply, quoting real examples. Save it as `repos/<owner>-<repo>.md`. A PR in the repo's own register beats a better-written one.

P2. **Keep the template.** If the repo has a PR template, keep its headings and checkboxes; edit only the text inside them.

## Body

P3. **Lead with the change.** The first sentence says what the PR does, in the project's terms. Cut openers like "This PR aims to..." and "In this PR, I...".

P4. **State the why with the evidence.** Link the issue (`Fixes #123`), quote the error, or name the server, client, or event involved. "To improve robustness" gets replaced by the failure it prevents, or cut when the source names none.

P5. **Report testing as it happened.** Say what you ran and on what ("ran on JP server, 3 sorties, no stuck screen"). Report only tests the source says were run, and keep untested parts marked untested: an unchecked box stays unchecked, or becomes "X not tested" when the upstream profile drops checklists.

P6. **Scaffolding matches size.** A 3-line change gets 1 to 3 sentences, without headings. Judge each heading on its own: keep it when its section holds more than one item, and fold a one-item section into the prose above it.

P7. **Leave the file list to the diff.** Turn per-file "updated X to do Y" bullets into a sentence or two about the change, keeping every path, asset name, and config key they mention. Keep a note only when a reviewer needs it: a non-obvious file, a generated asset, a migration.

P8. **End on the last fact.** Cut closing recaps, "this ensures a smoother experience", and generic offers ("Let me know if any adjustments are needed!"). A concrete question to the reviewer is P9.

P9. **Questions to the reviewer stay.** Keep open questions and known limitations, phrased plainly ("Not sure whether X should also cover Y").

## Commit messages

P10. **Subject.** Imperative mood in English ("Fix", not "Fixed" or "Fixes"), no trailing period, about 50 characters with 72 as the hard limit, in the repo's prefix style.

P11. **Body.** Blank line after the subject, wrapped at 72 columns. Explain why; the diff already shows what.

## Preserve exactly

Issue and PR references, trailers in commit messages (`Co-Authored-By:`, `Signed-off-by:`), code blocks, logs, screenshots, links, version numbers, asset names, and config keys.

An AI attribution footer or `Co-Authored-By:` line inside a PR body is the author's call: keep it, and list it under judgment calls with the upstream profile's disclosure norm.
