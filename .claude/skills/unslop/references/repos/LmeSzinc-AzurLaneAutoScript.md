# Upstream profile: LmeSzinc/AzurLaneAutoScript (Alas)

Built 2026-12-04 from the last 300 merged and 60 closed-unmerged PRs and their review threads. Maintainers: LmeSzinc (owner) and guoh064 (main collaborator); both read every line. Where this file and pr-commit.md disagree, this file wins.

## The one thing that matters

Alas maintainers reject AI-shaped PRs on sight. They closed 9 recent PRs with a two-word comment, "ai slop", and the rejected bodies ran 518 to 2401 characters with `## Summary / ## Root cause / ## Changes / ## Testing` scaffolding. Merged contributor PR bodies have a **median of 24 characters**; a third are empty, and 90% are under 400. Owner, on an AI-written PR: "在用 ai 狂暴拉屎之前先思考". guoh064, on another: "不读规范，不看模板；不审改动，不加核对；不求甚解，不知所云；不合要求，不予合并。"

So for Alas, unslop is mostly deletion: cut to what a maintainer who knows the codebase needs, and let a screenshot or log carry the evidence.

## Title

- `Prefix: [SERVER] subject`. Prefixes by frequency: `Fix`, `Upd`, `Add`, then rarely `Feat`, `Refactor`, `Opt`, `Chore`, `Test`, `Del`. Capitalized, ASCII colon.
- Server tag after the prefix when the change is server-specific: `[JP]`, `[TW]`, `[EN]`, `[CN]`, or a list `[CN, EN, JP]`. Omit it for cross-server code.
- Subject in English, median 37 characters. Name things by their code id: `event_20261022_cn`, `war_archives_20230817_cn`, `AUTO_SEARCH`, `GET_ITEMS_3`, `_guild_logistics_mission_available`. A Chinese event name may follow the id (`Add: TW 真理學院的轉校生 coalition_20261124`).
- Real titles: `Fix: [JP] _guild_logistics_mission_available` · `Fix: [EN] Research queue stuck at 2-row GET_ITEMS` · `Add: [CN, EN, JP] island transport` · `Upd: [TW] Tempesta and the Corridor of Fog` · `Fix: detect stalled OpSi auto search`.

## Body

- **Language**: the author's own. About 40% of merged bodies are Chinese, the rest English; mixing is normal. Maintainers answer in the language the author used.
- **Length**: zero to three lines for an asset, event, or one-function fix. Long bodies appear only for real design changes, and even then as plain notes, never a report.
- **Content, in order of how often it appears**:
  1. Issue link: `fix #6066`, `Fix #5831`, `resolves #6028`, or a bare `#6092`.
  2. One line of what or why, stated flatly: "EX stage asset is placeholder", "config_updater was forgotten", "台服资源更新,测试无问题", "目标是处理这种假死情况".
  3. A screenshot (1280x720 game frame) or a log in `<details>`, instead of describing the screen in words.
  4. What is untested or unknown, said plainly: "需要开了正航天城活动的人来测试", "但我只有国服账号，未对外服的匹配情况做测试", "Verified locally in-game."
  5. An open question for the maintainer, when there is one: "建议其他服也别用？", "thoughts on removing the (previous) duplicate PRIVATE_QUARTERS_SHIP_XXX across the servers?"
- **Lists**: 9 of 174 merged bodies use bullets and 6 use headings. Use a short bullet list only for several separate changes (guoh064 #6105 style: one bullet per change, struck-through `~~bullets~~` for dropped attempts).
- **Absent from merged PRs**: Summary/Root cause/Changes headings, file-by-file change lists, tables of tokens, "This PR ...", checkbox test plans, closing summaries, thanks, emoji. One merged PR disclosed AI help with a single plain line, "Used Claude Code.", after a concrete, evidence-backed body.

## Branch

Contributors' merged PRs target `dev` (features) or `bug_fix` (fixes); most unmerged ones targeted `master`. Branch from the fork's matching branch; guoh064: "我指你的commit需要从你fork的库的bug_fix分支出发，最好别从fork的master向master或者bug_fix直接提交". When asked "需要 rebase 到 bug_fix 分支", rebase and reply.

## Review conversation

What maintainers ask for, so put it in the PR before they ask:

- 1280x720 screenshots of the failing screen, and of every server the asset touches. Templates cropped with `dev_tools/relative_crop.py`, small, on distinctive features ("模板图片太大了，大概有红点和转角，特征就足够了").
- Logs from `log/` and error dumps from `log/error/`.
- Assets for all servers, or a reason one server is excluded ("只改国服不改其他服是什么情况").
- A real fix over a timer or retry tweak ("不要再调这个 timer 了，需要提出有效方案进行真实判定").
- Small scope. Owner on settings bloat: "设置太多了喧宾夺主". On an over-engineered fix: "why so complicated when you can just add the respective servers asset...".

How contributors answer, and how the merged ones sound:

- Quote-reply the point (`> ...`), then a short answer: "改了", "已修改", "好", "ye sure, go ahead", "Sorry, it has been deleted."
- Push back with a technical reason when you disagree; maintainers engage with that (#6139 thread).
- Ping for re-review with a bare mention after changes: "改了 @LmeSzinc".
- Attach evidence as files: `[digits.zip](...)`, `[result.txt](...)`, screenshots.

The regulars (guoh064, dragonheart107, sui-feng-cb) answer in one line. Long replies that thank the reviewer, restate the request in full, and list every edit ("感谢 review！已按照…修改：- … - …") come from first-time, AI-assisted contributors; two such PRs merged, but the style marks the author as one. Apologies and the same reply written in both languages (#5973, closed) read the same way.

## Henry's voice (from #6232, 2026-12-04)

Henry posts in Chinese, as a player who hit a bug and fixed it, not as an engineer writing a report. His verdict on a short, tidy draft that still listed the cause, the method, and what was and wasn't covered: "写的还是太清楚，太细致了，会被看出来是AI写的". Rewrite toward his own sentences, which he gave as the model:

- What should happen, then what went wrong, in game words: "应该都OCR成125级，但是个别婚船因为有婚的那个标志，导致OCR错误，显示为0。"
- Testing, as one sentence about his own setup: "修复后我在我的环境中多次测试都没问题了".
- Background in an issue: "虽然#6157修复过一次这个问题了，但是在我的JP服星界云环境中，OCR还是有问题，大量无法识别被标记成0,有的只读出最后一位。婚船基本上都无法识别".
- Environment, flat and last: "我是日服，用的星界云".

The PR body he approved, in order: one or two sentences of symptom (link the earlier PR by bare `#n`) → the failing log in a `Text` block → the 1280x720 screenshots → at most one sentence of what changed, in plain words ("改成日服不找 L 了，整段 LV.125 拿去 OCR，再把前面的字去掉") → "修复后我在我的环境中多次测试都没问题了" → the fixed log and screenshot → "我是日服，用的星界云，别的服没测。" About 400 characters of prose; the logs and screenshots carry the evidence.

Cut, even when true and verified:
- How the code works: function names, thresholds, pixel rows, the fallback for a skipped `.`, the >125 rule. The diff shows it.
- Comparisons the maintainer didn't ask for (the dock reading unchanged on other screens), counts of runs or lines, and lists of what wasn't covered; "别的服没测" is the whole caveat.
- Headings, bullets, bold, numbered steps, and any closing summary.
- Any attribution: "Generated with Claude Code", `Co-Authored-By`, a session link, "Used Claude Code.". For Henry's PRs and commits this is settled, not a judgment call.
- In an issue form, every field gets one plain sentence; "还有别的吗？" is the environment line, nothing more.

Keep his punctuation habits as he types them (half-width commas, no full stop after a last clause, no space around `#6157`); don't normalize a sentence he wrote.
