# Coding standards: the pull request

How a PR to upstream is shaped: its base, commits, title, body and tests. `docs/agents/sessions.md` says how a session opens it; this file says what upstream expects to find.

### A fix goes to `bug_fix`, a feature to `dev`, nothing to `master`

`master` is what users update to; the maintainers merge `bug_fix` and `dev` into it after running them. The wiki says "Commit to the `dev` branch, not to the `master` branch!", and since 2026-07, 25 of the outside PRs merged went to `bug_fix`, 17 to `dev` and 2 to `master`. A PR on the wrong base is asked to rebase or cherry-pick: "需要 rebase 到 bug_fix 分支".

Source: [PR steps (wiki)](https://github.com/LmeSzinc/AzurLaneAutoScript/wiki/Pull-Request(PR)-steps-%5BEN%5D); [#6025](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6025#issuecomment-5936779400), [#4927](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4927#issuecomment-3036673584), [#4823](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4823), [#4369](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4369#issuecomment-2467434224).

### One PR does one thing

Separate changes go in separate PRs, so that one under discussion does not hold the others back and a revert takes out only what broke: "一个 PR 做一件事". A cleanup noticed on the way is its own PR.

Source: [#3867](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3867), [#3763](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3763), [#4478](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4478#issuecomment-2571331090), [#5694](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5694), [#4278](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4278).

### Commits: `Type: [SERVER] summary`, no body, few and meaningful

The subject is `Fix:`, `Upd:`, `Add:`, `Opt:`, `Refactor:` or `Del:`, then the server in brackets when one server changes (`[JP]`, `[CN, JP]`), then a short English phrase: `Upd: [JP] _lv_grid origin`. Not Conventional Commits. The body stays empty, as in about 9 of 10 upstream commits: "你的提交得尊重现有风格，我们一般不写提交的注释" ("your commits must respect the existing style; we generally don't write commit bodies"); the reasoning goes in the PR. A PR carries a few commits that each mean something, with no merge commits or stray submodules; the maintainers squash otherwise.

Source: [#6094](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6094); `git log upstream/master`; [#3144](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3144#issuecomment-1735503035), [#3563](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3563#issuecomment-2064666838), [#2804](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/2804), [#5230](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5230#issuecomment-3416630636).

### The title is the commit subject; the body is short and shows the evidence

Of 274 outside PRs merged since 2025, the median body is 20 characters and 95 have none. A longer body is accepted (#6039, #6179) when it carries what reviewers would otherwise ask for: the log that shows the failure, a 1280×720 screenshot of the screen misread, and what was run to check the fix. Reviewers ask for exactly these before they judge a recognition change.

Source: [#4947](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4947#issuecomment-3062518846), [#5854](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5854#issuecomment-5178245120), [#6039](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6039#issuecomment-6079861412), [#5936](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5936#issuecomment-5583207796), [#6139](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6139#issuecomment-6881193308), [#6179](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6179).

### Every line was read and understood by the person submitting it

The maintainers close unreviewed generated PRs, often with two words, "ai slop": the twelve PRs below, from 2025 and 2026. The signs they name: unrelated changes bundled in, text in a tool's voice, a fix that dodges the problem, and code that ignores what the original did: "不读规范，不看模板；不审改动，不加核对". Using AI is not the problem; LmeSzinc told a contributor to "let AI do the job" for tests. So the PR reads like a contributor wrote it: the existing style, a body in the voice of someone who ran the game, no tool attribution, and nothing the author could not explain in review.

Source: [#6184](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6184), [#6185](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6185), [#6016](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6016), [#6001](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6001), [#6005](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6005), [#6191](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6191), [#5973](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5973), [#6198](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6198), [#5433](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5433), [#5388](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5388), [#6084](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6084#discussion_r4403673934).

### Tests go with a PR only when they run without local files

Upstream's `tests/` is new (2026-08) and almost all written by guoh064. LmeSzinc asked an outside contributor for a test of pure logic with the OCR mocked, and merged it (#6084); he told another to delete a bundled harness and its screenshots (#6179: "测试图片和测试代码删掉"). `collection/` is gitignored, so an `@image(...)` test fails anywhere its screenshot is missing. Screenshot tests stay on the branch for the session's own runs; the screenshots go in the PR thread, where maintainers can use them for tests later ([#5936](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5936#issuecomment-5718177680)), and the PR body says what was run. Whether a test goes with a given PR is Henry's call (`CONTEXT.md`, "pytest").

Source: [#6084](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6084#discussion_r4403673934), [#6179](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6179#issuecomment-7070008305), [#5936](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5936#issuecomment-5718177680); `.gitignore` L15.
