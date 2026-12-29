This checkout is Henry's fork of AzurLaneAutoScript (Alas), `MoGHenry/AzurLaneAutoScript`. Its work goes upstream as pull requests to `LmeSzinc/AzurLaneAutoScript`. This file and the rest of the agent config live only on the fork's `agents` branch, which the shared checkout stays on. A change for Henry's own Alas is made on `agents`, brought level with `deploy` and upstream first, and goes from there to `deploy` through `scripts/rebuild-deploy.sh`, never by a merge by hand; branches for an upstream PR start from upstream's and carry none of the agent config (`docs/agents/sessions.md`, "Branches").

End every reply with the Agent Skills used, including any whose SKILL.md you followed, one sentence of purpose each; if none, say so.

## Setup

On a fresh clone, once:

- `git remote add upstream https://github.com/LmeSzinc/AzurLaneAutoScript.git`, then `git fetch upstream`, and `git switch agents`.
- `git config core.hooksPath <checkout>/.githooks`, with `<checkout>` the clone's absolute path: the pre-commit secret scan then runs in every worktree, including those from `upstream/master`, which have no `.githooks` of their own.
- Add `.claude/worktrees/`, `.claude/settings.local.json`, `.claude/notify.local.env`, `.claude/deploy-keep.local.txt`, `.claude/deploy-fork-only.local.txt` and `.claude/selfhost.local.env` to `.git/info/exclude`: `agents` keeps upstream's `.gitignore` as it is, so that merging upstream never conflicts on it.
- Install `gh` and log in with `gh auth login`, and install `jq` and `pandoc`: the skills reach the tracker through `gh`, `scripts/check-gh-text.sh` uses all three, and without `jq` the guardrail hook (`.claude/hooks/block-dangerous-git.sh`) blocks every command that mentions git or runs `gh pr`, `gh api`, `gh repo` or `gh secret`. The hook's test also needs `node`.
- For tests, Docker and the `alas:py37` image, built from upstream's `deploy/docker/Dockerfile`: uv offers no Python 3.7. For in-game tests, `.claude/device.local.md` (in `.git/info/exclude`) holds the cloud phone's adb address, which this public fork does not commit.
- For the self-hosted Alas, Docker Compose v2 (`docker compose`; on Ubuntu, `sudo apt install docker-compose-v2`), then `scripts/install-selfhost.sh` (`CONTEXT.md`, "Self-hosted Alas").

## Rules

- Language: in repo files, new text is English; Chinese text stays Chinese, edits inside it too. Issues on the fork, PR bodies and review pages are in Chinese; commit subjects and PR titles are in English, in upstream's style (`Fix: …`, `Add: …`).
- A PR to upstream carries only the change: no file of the agent config, and nothing about this fork's process in its body.
- Anything posted on upstream, a PR, a comment or an issue, reads as Henry wrote it, since upstream closes PRs that read as a tool's: it goes through the `unslop` steps against upstream's profile, `.claude/skills/unslop/references/repos/LmeSzinc-AzurLaneAutoScript.md`, and is shown to Henry first and posted on his 「对」. No session merges a pull request.
- Human review: use the `show-me` skill.
- The cloud phone is Henry's game account: a session drives it only while no Alas runs on it, the self-hosted one stopped with `scripts/selfhost.sh stop` and the hosted one by Henry, and hands the game back at 主界面 (`CONTEXT.md`, "In-game testing").

## Code

Upstream documents no standards of its own. `docs/coding-standards/` holds what its reviewers asked for in pull requests, and its maintainers did in their own commits, each entry with its links. Before changing code, read the file for each part it touches:

- Any code: `docs/coding-standards/all-code.md`
- Code that taps, swipes or waits on the game: `docs/coding-standards/game-interaction.md`
- OCR, templates, colour checks and asset images: `docs/coding-standards/recognition.md`
- The PR: its base, commits, title, body and tests: `docs/coding-standards/pull-requests.md`

Where those files say nothing, follow the surrounding module's style. A rule a reviewer gave in a review of this fork's PR goes into the file it belongs to, with the comment's link.

Review code with `/code-review`, this repo's skill, before the PR. It reads these files.

## Agent skills

- Issue tracker: `docs/agents/issue-tracker.md`
- Triage labels: `docs/agents/triage-labels.md`
- Glossary and ADRs: `docs/agents/domain.md`
- Sessions (which issue, taking it, its worktree, branch, testing and upstream PR, agent config changes, prompts): `docs/agents/sessions.md`
- Testing: which tests to write and run, in-game tests, the cloud phone and the hosted Alas: `CONTEXT.md`
- Fork-only branches: what each one adds, what new work should come from, their lessons, and what `deploy` carries: `CONTEXT.md`, "Fork-only branches"
