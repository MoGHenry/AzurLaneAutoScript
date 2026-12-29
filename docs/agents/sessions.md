# Sessions

How a session works on an issue: which one, taking it, its worktree, branch and PR, and the prompts that start a session. Adapted from `MoGHenry/compu21-web` on 2026-12-02, for a fork whose PRs go upstream.

## Branches

| Branch | Where | Holds | Changes by |
| --- | --- | --- | --- |
| `master` | fork | a mirror of upstream's `master` | Henry, with `gh repo sync MoGHenry/AzurLaneAutoScript`; the guardrail hook refuses a push to it |
| `agents` | fork | everything of this fork: upstream's `master`, the fork's own changes to Alas and Henry's open upstream PRs, and the agent config: `CLAUDE.md`, `.claude/`, `.githooks/`, `scripts/`, `selfhost/`, `docs/agents/`, `docs/coding-standards/`, `docs/adr/`, `skills-lock.json`, `CONTEXT.md` | finished work, pushed or merged straight to it; `scripts/rebuild-deploy.sh` daily |
| `deploy` | fork | `agents` without the agent config, with upstream's tests: what the Phone Alas runs | `scripts/rebuild-deploy.sh` alone |
| `<type>/<slug>-<n>` | fork, then a PR to upstream | one issue's change, from upstream's base branch for it, with none of the agent config | the session that took the issue |

The shared checkout stays on `agents`: a session loads `CLAUDE.md`, the skills and the guardrail hook from it. `agents` is never rebased, since it is pushed.

A change for the Phone Alas goes this way (Henry, 2026-12-29; ADR-0002):

1. Bring `agents` level with `deploy` and upstream: run the script (`CONTEXT.md`, "Deploy branch", "Deploy now").
2. Work on `agents`: a small change straight on it; a longer one on a branch cut from it, since whatever is pushed to `agents` goes to Henry's account at the next run.
3. Once it is finished and tested, push it to `agents`, or merge its branch there and push.
4. Run the script again, or leave it to the 17:00 run: it puts `agents` on `deploy`, without the agent config. Never merge `agents` into `deploy` by hand.

## Which issue

Henry names the issue in the prompt, or describes the work; a session does not pick one.

- Given a description and no issue, the session asks whether to open one; a change small enough to need none goes on without.
- Given an issue without `ready-for-agent`, the session does not start: it tells Henry what the issue waits for, and stops.

## Taking an issue

Taking an issue (领) comes before the session's other writes:

1. If it has an assignee, the session does not start: it relays the issue's last 「领了」 comment to Henry, and stops.
2. `gh issue edit <n> -R MoGHenry/AzurLaneAutoScript --add-assignee @me`.
3. A comment, posted without asking Henry:

   ```text
   领了。会话：<session>；分支：`<branch>`
   ```

A session that stops before opening its PR gives the issue back: `--remove-assignee @me`, and a comment that says where it stopped: its branch and what is left to do.

## Worktree and branch

Each session works in a worktree of its own, from the upstream branch its PR will go to, `<base>`: `bug_fix` for a fix, `dev` for anything else (`docs/coding-standards/pull-requests.md`). Upstream's `master` is what users update to, and its maintainers ask a PR made against it to rebase or cherry-pick onto `bug_fix`.

```bash
git fetch upstream
git worktree add -b <branch> <checkout>/.claude/worktrees/<branch> upstream/<base>
```

`<checkout>` is the shared checkout's top directory, the parent of the `.git` that `git rev-parse --path-format=absolute --git-common-dir` prints from any worktree. EnterWorktree enters a path under `<checkout>/.claude/worktrees/` without a prompt, so the worktree goes there; `.git/info/exclude` keeps it out of `git status` (`CLAUDE.md`, "Setup"). Enter it with EnterWorktree's `path`.

A change for the Phone Alas alone, never offered upstream, starts from `agents` instead, as "Branches" says: `git worktree add -b <branch> <checkout>/.claude/worktrees/<branch> origin/agents`. Before cutting any branch, and before writing a spec or tickets, read `CONTEXT.md`, "Fork-only branches". A session that adds such a change, gives one something other work can use, learns a lesson on one, or takes one out, rewrites its entry there before it ends.

A worktree from an upstream branch has none of the agent config, since upstream's branches lack it: the scripts run from the shared checkout, as `<checkout>/scripts/<name>.sh`. Commits there still run the secret scan, since `core.hooksPath` points at the shared checkout's `.githooks`.

- The branch is `<type>/<slug>-<n>`: the change's kind in lower case (`fix`, `add`, `opt`, `refactor`), a short name and the fork issue's number, such as `fix/island-recipe-scroll-12`. Each issue has one branch and one PR.
- A branch that falls behind upstream gets `upstream/<base>` merged in, never a rebase once pushed: the guardrail hook blocks force pushes. Conflicts go through the `resolving-merge-conflicts` skill. A PR merges `upstream/<base>` only when GitHub reports a conflict.
- Commit subjects follow upstream's style, `Fix: …`, `Add: …`, `Opt: …`, `Upd: …`, `Refactor: …`, with `[JP]` or the like when one server changes, as `git log upstream/master` shows, in English, and with no body, as upstream writes none: no `Co-Authored-By` or session line either, since upstream closes PRs that read as a tool's (`docs/coding-standards/pull-requests.md`). Commit messages and texts for GitHub are written to files first and passed with `git commit -F <file>` and `--body-file <file>`: the guardrail hook greps the whole Bash command, so a text that only mentions a command it blocks is blocked too.
- After upstream merges the PR, a session that is still open leaves the worktree with ExitWorktree's `keep` and removes it: `git worktree remove <checkout>/.claude/worktrees/<branch>`.

## Testing

Most of Alas reads and taps a live game: pytest covers only what has a seam, such as a parser, a screenshot fixture or a config generator. A change to how Alas reads a screen or taps it is checked on the cloud phone too, before the PR. Both are in `CONTEXT.md`: which tests to run, and the in-game run.

A change to `module/config/argument/*.yaml` regenerates the config with `python -m module.config.config_updater`; a change to `assets/` regenerates `assets.py` with `python -m dev_tools.button_extract`. Both outputs are committed with the change, as upstream does.

## The PR

The session opens its PR once the work is done and `/code-review` has run. It goes to upstream, from the fork's branch:

```bash
git push -u origin <branch>
gh pr create -R LmeSzinc/AzurLaneAutoScript --draft --base <base> --head MoGHenry:<branch> --title "<subject>" --body-file <file>
```

Opening it is outward-facing, under Henry's name, so Henry sees the body first:

1. The session writes the title and body with the `pr` skill, which ends with the `unslop` steps, checks it with `scripts/check-gh-text.sh draft <file>`, renders it with the `show-me` skill, and asks one question, 「这份 PR 正文对吗？确认后我就 push、给上游开草稿 PR。」, with two options: 「对，开草稿 PR」 and 「先改几处」.
2. On 「对」, it pushes the branch, opens the PR as a draft, and runs `GH_REPO=LmeSzinc/AzurLaneAutoScript scripts/check-gh-text.sh posted <file> issue <PR number>`. Screenshots go into the body with Claude in Chrome: edit the description, `file_upload` to its hidden file input, and check where they landed. Then it comments on the fork's issue with 「已提交上游」 and the `/code-review` reports, as the `pr` skill's "评审" says, and swaps the issue's `ready-for-agent` for `upstream-pr`.
3. Henry reviews the draft on GitHub. On his 「对」, `gh pr ready`. No `--add-reviewer`: an outside contributor lacks the permission, and the maintainers read new PRs anyway.
4. On 「先改几处」, at either question, Henry says what to change. The session changes it, sends it again with a 「这次改了什么」 section on top, and asks again; that section is not posted.

**No link from the fork to upstream.** A fork issue, comment or commit, on `agents` too, never holds `LmeSzinc/AzurLaneAutoScript#<n>`, an upstream URL, or a bare `#<n>` that the fork has no issue for, as GitHub resolves that one to upstream's. Any of these puts a "MoGHenry referenced this" event on the upstream PR, which shows the fork's issue and its agent labels, and editing the text does not remove it (the JP LevelOcr PR, 2026-12-05: undoing it meant deleting the fork issue). Name an upstream PR in words, such as "the JP LevelOcr PR". After pushing, `gh api repos/LmeSzinc/AzurLaneAutoScript/issues/<n>/timeline` shows any `referenced` or `cross-referenced` event.

Once the PR is open, pushes to its branch need no question; a change to its body and a comment on it, or a reply to an upstream reviewer, go through the `unslop` steps (`.claude/skills/unslop/SKILL.md`) and are shown to Henry first, the same way. A commit message that review finds wrong is fixed before the push with `scripts/reword-commit.sh <commit> <message file>`.

No session merges a pull request: upstream's maintainers merge, and the guardrail hook refuses `gh pr merge` in every form. When upstream merges the PR, the session that is still open, or the next one Henry points at it, closes the fork's issue with 「上游已合并」 and removes the worktree. When upstream closes it unmerged, the issue goes back to Henry with what the reviewer said.

An issue whose work ends on `agents` has no PR: once every acceptance item is met, the session posts the results on it and closes it, `gh issue close <n> -R MoGHenry/AzurLaneAutoScript --reason completed`.

## Agent config changes

A change to the agent config (this file, a skill, the hook, `CLAUDE.md`) is committed on `agents` in the shared checkout, with a Conventional Commits subject (`docs(agents): …`, `chore(skills): …`), and pushed straight to `origin agents`. It never goes into a branch for an upstream PR. After a change to `.claude/hooks/` run `.claude/hooks/block-dangerous-git.test.sh`; after one to `scripts/`, that script's `.test.sh`.

## Prompts

| Work | Prompt |
| --- | --- |
| Sharpen an idea into a spec | `/grill-with-docs <idea>`, then `/to-spec` in the same session |
| Cut a spec into tickets | `/to-tickets <issue link>` |
| Implement | `/implement <issue link>` |
| Fix a bug | `/triage <issue link or description>` |
| Plan something bigger than one session | `/wayfinder <goal>` |
