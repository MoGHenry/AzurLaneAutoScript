---
name: pr
description: "Use when writing a PR body."
---

This repo's PRs go to upstream, `LmeSzinc/AzurLaneAutoScript`, whose maintainers close a PR that reads as a tool's with two words, "ai slop" (`docs/coding-standards/pull-requests.md`). The body reads as Henry's: a player who hit a bug in his game and fixed it. The review reports go on the fork's issue instead ([评审](#评审)).

## Steps

1. **Read the profile**: `.claude/skills/unslop/references/repos/LmeSzinc-AzurLaneAutoScript.md`, all of it. Its "Title", "Body" and "Henry's voice" sections set the title format, the length, the register and the order; where this skill and the profile differ, the profile wins.
2. **Draft** the title and body to a file in the session scratchpad, in Chinese, in the order "Henry's voice" gives: the symptom in game words, with a bare `#n` for an earlier issue or PR; the failing log in a `Text` block or `<details>`; the 1280×720 screenshots; at most one plain sentence of what changed; the testing as one sentence about his own setup; the fixed log or screenshot; the server and environment, with "别的服没测" when the others were not run. A one-function or asset fix is zero to three lines. The title is the commit subject, `Fix: [JP] …`, as `git log upstream/master` shows.
3. **Unslop** it: follow `.claude/skills/unslop/SKILL.md` on the file (it is invoked by Henry only, so read it and run its steps yourself). Done when its validation passes and its self-audit, "what still marks this as AI-written?", finds nothing.
4. **Check** that every sentence is one Henry can explain in review: each claim traces to the diff, a log or a run on the branch.

What the body holds is only what a maintainer who knows the codebase needs: the profile's "Cut, even when true and verified" list goes. The body ends on its last fact, with no attribution line: no "Generated with Claude Code", no `Co-Authored-By`, no mention of this fork, its issues or its process.

Who sees the body before the PR opens, and what the session asks, are in `docs/agents/sessions.md`, "The PR". The rendering Henry reviews may carry diagrams of the change (the `show-me` skill); the posted body stays as above.

## 评审

Not in the body. The `/code-review` reports, a one-line summary of each, and what changed after them go in a comment on the fork's issue, posted when the PR opens; a PR whose issue lacks that comment has not been reviewed.

## Closing line

None in the body: a `Closes` line in an upstream PR cannot close an issue on the fork. Instead, the fork's issue gets 「已提交上游」, with no link, when it opens, and is closed once upstream merges the PR (`docs/agents/sessions.md`, "No link from the fork to upstream").
