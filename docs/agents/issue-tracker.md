# Issue tracker: GitHub, on the fork

Issues and specs for this work live as GitHub issues on the fork, `MoGHenry/AzurLaneAutoScript`. Pull requests go to upstream, `LmeSzinc/AzurLaneAutoScript` (`docs/agents/sessions.md`). Use the `gh` CLI for all operations.

`gh` in this checkout may resolve to either repo, since the fork has a parent: pass `-R MoGHenry/AzurLaneAutoScript` on every issue command, and `-R LmeSzinc/AzurLaneAutoScript` on every PR command.

## Conventions

- **Create an issue**: `gh issue create -R MoGHenry/AzurLaneAutoScript --title "..." --body-file <file>`, the body written to the file and checked first (below).
- **Read an issue**: `gh issue view <number> -R MoGHenry/AzurLaneAutoScript --comments`, filtering comments by `jq` and also fetching labels.
- **List issues**: `gh issue list -R MoGHenry/AzurLaneAutoScript --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Comment on an issue**: `gh issue comment <number> -R MoGHenry/AzurLaneAutoScript --body-file <file>`, written and checked the same way.
- **Apply / remove labels**: `gh issue edit <number> -R MoGHenry/AzurLaneAutoScript --add-label "..."` / `--remove-label "..."`
- **Close**: `gh issue close <number> -R MoGHenry/AzurLaneAutoScript --comment "..."`
- **Check a text for GitHub**: write the issue body, PR body or comment to a file and run `scripts/check-gh-text.sh draft <file>` before posting it with `--body-file <file>`; after posting, run `GH_REPO=<the repo it went to> scripts/check-gh-text.sh posted <file> issue <number>` (a PR's number too) or `posted <file> comment <id>`.
- **Review a comment that reports results**: a comment saying what was done, run or proved goes first to a read-only sub-agent with the `code-review` skill's Standards brief, which checks it sentence by sentence against the evidence, since `/code-review` sees only the drafts that exist when it runs.

Upstream's own issues (`LmeSzinc/AzurLaneAutoScript`) are read-only for sessions: read them with `gh issue view <n> -R LmeSzinc/AzurLaneAutoScript`; a comment or an issue there is posted only once Henry has seen its text and said yes.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

GitHub shares one number space across issues and PRs within a repo, but the fork's issues and upstream's PRs are numbered apart: always write `MoGHenry/AzurLaneAutoScript#<n>` or `LmeSzinc/AzurLaneAutoScript#<n>` in full outside the fork.

## When a skill says "publish to the issue tracker"

Create a GitHub issue on the fork.

## When a skill says "fetch the relevant ticket"

Run `gh issue view <number> -R MoGHenry/AzurLaneAutoScript --comments`.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create -R MoGHenry/AzurLaneAutoScript --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (`gh api` on the sub-issues endpoint). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: GitHub's **native issue dependencies**. Add an edge with `gh api --method POST repos/MoGHenry/AzurLaneAutoScript/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's numeric **database id** (`gh api repos/MoGHenry/AzurLaneAutoScript/issues/<n> --jq .id`, _not_ the `#number` or `node_id`). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Frontier query**: list the map's open children, drop any with an open blocker or an assignee; first in map order wins.
- **Claim**: `gh issue edit <n> -R MoGHenry/AzurLaneAutoScript --add-assignee @me`, the session's first write.
- **Resolve**: comment the answer, close the ticket, then append a context pointer (gist + link) to the map's Decisions-so-far.
- **A ticket's PR**: the `pr` skill writes its body, and it opens as `docs/agents/sessions.md` says under "The PR".
