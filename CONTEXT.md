# Alas fork context

What this fork has learnt about testing Alas, and the words it uses for it. Read the section your branch needs; `CLAUDE.md` points here.

## Language

**Cloud phone** (云手机):
Henry's 星界云 Android instance running the JP client, reached over public adb. The only device sessions test on.
_Avoid_: emulator, device (when this one is meant)

**Hosted Alas** (旧 Alas):
The Alas instance 星界云 runs for the old cloud phone, from its own network; the new one, since 2026-12-04, is the plain plan without it. It tracks upstream `master` and offers no repository or branch setting, so it cannot run this fork's code. The backup since the switch of 2026-12-03: stopped, and started by Henry only when the self-hosted Alas cannot run ("Switching").

**Self-hosted Alas** (本地 Alas):
The Alas Henry ran day to day until the phone Alas replaced it on 2026-12-04, and now stopped: a Docker container on this desktop, connected to the cloud phone over adb, its GUI then at `alas.moghenry.com` behind Cloudflare Access. It runs the fork's **deploy branch**, so fixes run before upstream merges them. It and the hosted Alas never run at once.
_Avoid_: Docker Alas

**Phone Alas** (新云 Alas):
The Alas Henry runs day to day since 2026-12-04: inside the cloud phone itself, in a Debian chroot, on the fork's **deploy branch**, its GUI at `alas.moghenry.com`. It replaced the self-hosted Alas, now stopped, as the one that plays.
_Avoid_: 云 Alas, which is kept for it once the hosted Alas is gone

**Deploy branch**:
The fork branch `deploy`, which the self-hosted Alas updates from: `upstream/master` with Henry's open upstream PRs and the branches on the fork-only list merged in, rebuilt daily. A PR closed unmerged stays until Henry keeps or drops it (ADR-0001).

**Keep list** (保留清单):
The upstream PRs closed unmerged that the deploy branch still carries, one number a line, in a local file never committed. A PR goes on it when upstream closes it; it leaves when Henry drops it.

**Fork-only list** (自用分支清单):
The fork branches that the deploy branch also merges, one name a line, in a local file that is never committed. Each branch holds a temporary change Henry wants only for himself and never offers upstream, such as one for a selectable rerun. A branch leaves the list when its cleanup issue is done.

**Selectable rerun** (自选复刻):
A rerun the player chooses from several past events on the game's rerun-select page (`RERUN_SELECT_CHECK`). Once chosen, it is entered like a live event and its stages come from the original event's `campaign/event_*` folder. Upstream only dismisses the page and does not support entering the rerun.
_Avoid_: war archives (作战档案), which is the permanent replay of old events and uses data keys

**Screen peek** (看屏):
One picture of the cloud phone's current screen that the GUI takes itself, through adb `screencap`, and shows on the overview page for 10 seconds. It works while the scheduler is stopped or Alas is stuck, and writes nothing to disk. It comes from the fork-only branch `add/gui-screen-peek-42`.
_Avoid_: screenshot, which is the frame Alas takes to recognise the game

**Resource record** (资源记录):
The oil and coin amounts Alas last read from the game, kept per instance for the GUI's overview page to show. It is as old as the last read, since Alas writes it only when a task reads those amounts for its own use. In code it is `resource_record`; it comes from the fork-only branch `add/gui-screen-peek-42`.
_Avoid_: balance, dashboard

**Mail storage** (貯蔵庫):
The mailbox's second sidebar, under メール and above 保管庫, where the oil and coins sent by mail wait until the player takes them out. Each has a stock, such as `91800/600000`, and an amount field the game cuts down to what fits under a holding cap, worked out as 25000 oil and 600000 coins on 2026-12-14 and shown nowhere, not the MAX shown in the header. A withdrawal asks for 確定 and then only shows a toast, 「資源を取り出しました」.
_Avoid_: mail sidebar, 第二个侧栏

**Sprint** (冲刺):
One exercise refresh point, from Friday 18:00 to Sunday 18:00 of an exercise period's last days, that Henry picks for the `Exercise` task: 15 minutes before it, Alas restarts the game and fights the attempts it has kept, waits in the task, and as soon as it passes, fights the ones the refresh adds without restarting. Until the next refresh point it keeps no attempts, so a rerun after an error or a late start still fights them all. A period can have several; they replace the single window that upstream's `ExerciseStrategy` offers.
_Avoid_: admiral trial window, 冲刺期 (a sprint is a moment, not a span)

**Refresh run** (刷新那次):
The `Exercise` run that follows a refresh point outside sprints: it restarts the game and fights down to the attempts it keeps. It starts a delay after the refresh point, 0 to 120 minutes and 60 by default, so that opponents who fight as soon as the refresh comes have done so first.
_Avoid_: 刷新后马上打 (that is a sprint's second half)

**Patrol** (巡查):
A game restart by the `Exercise` task at 03:00, 06:00, 09:00, 15:00 and 21:00 server time, the 3-hour marks between refresh points, outside sprints, only to read the exercise page's fresh ranks: a restart keeps the same 4 opponents and updates only their ranks. An opponent whose rank has risen at least 25% from its **baseline rank** and now stands above Henry's is worth an **opportunistic attack**.

**Baseline rank** (基准排名):
An opponent's rank when Alas first read it in the current set of 4. Alas records it again only when it fights or refreshes the opponents itself, not when Henry does by hand.

**Opportunistic attack** (顺手攻击):
One exercise fought from the kept attempts when a patrol finds an opponent whose rank rose; if several rose, the one that rose most. At most one between two refresh points, a lost one included, and never below 4 kept attempts.
_Avoid_: 偷袭, sneak attack

**Exercise period** (本期):
The 14 days that exercise scores, ranks and 军衔 last, from a Monday 00:00 JST to the Monday 00:00 JST two weeks later, counted from 2026-12-14. Fork code finds the current one from the date. The exercise page's remaining time agreed with the date in #55.
_Avoid_: 赛季, season

**Exercise record** (演习记录):
What Alas writes down about each exercise it fights and each patrol, kept per instance for Henry to tune the opportunistic attack's 25% rule and for the GUI overview's win and loss count of the current exercise period. Fights Henry plays by hand are not in it.

**Rank choice** (按排名选对手):
How the fork's `Exercise` picks an opponent in sprints and in every other fight but an opportunistic attack, from the ranks and main-fleet power on the exercise page, without the 军衔 or the preparation page: first the opponents ranked above Henry, lowest main power first, then the rest, highest rank first, ties going to the leftmost; with no one above Henry, the lower-powered of the 2 highest-ranked comes first. It moves to the next opponent after a low-HP retreat and changes the 4 only when all have failed. When Henry's rank or an opponent's stays unreadable, that fight falls back to `OpponentChooseMode`, which the fork keeps unchanged, its upstream GUI help included, only as this fallback.
_Avoid_: 冲刺选法, 冲排名选法 (the same rule holds outside sprints)

**Smoke test**:
One run of `scripts/smoke-ingame.sh`: connect, time screenshots, recognise the page, and optionally go to one page and back.

## Deploy branch

`scripts/rebuild-deploy.sh` rebuilds `deploy` from the shared checkout; its header says how it decides. A systemd user timer runs it at 17:00, or at the next boot when the desktop was off then; `scripts/install-deploy-timer.sh` installs it, once per machine.

- **Rebuild now**, say for a PR just opened: `systemctl --user start alas-deploy-rebuild.service`, then `journalctl --user -u alas-deploy-rebuild.service -n 50` for what it did.
- **Drop a kept PR** when Henry says so: delete its line from `.claude/deploy-keep.local.txt` in the shared checkout, and rebuild. Keeping it needs nothing.
- **Add a fork-only branch**: push the branch to the fork, from `upstream/master`, or from the fork-only branch whose code it uses ("Fork-only branches"), write its name on a line of `.claude/deploy-fork-only.local.txt` in the shared checkout, below any branch it comes from, and rebuild. **Drop it**: delete the line, and rebuild. A listed branch the fork lacks fails the rebuild. Either way, its entry in "Fork-only branches" changes in the same turn.
- A conflict gives up the whole rebuild and leaves `deploy` as it was; WeChat names the PR or the fork branch. Fix it on that branch, merging `upstream/master` in and regenerating what it generates, then rebuild.

Notifications go through `scripts/notify.sh`, to WeChat by Server酱: its SendKey is in `.claude/notify.local.env`, untracked, and each message is also logged to `~/.local/state/alas-fork/notify.log`.

## Fork-only branches

What the branches on the fork-only list give the Phone Alas beyond upstream. A worktree cut from `upstream/master` holds none of it, so read this before a spec, a ticket or a new branch: when the work reads, extends or sits beside something here, the issue names that branch, and the new branch is cut from it, as `add/mail-storage-48` is cut from `add/gui-screen-peek-42`.

Look these up rather than copy them here, since they change with each rebuild:

- What `deploy` carries now: the keep list and the fork-only list, in the order the rebuild merges them, then `git log --oneline upstream/master..origin/deploy`; the rebuild's last run in `journalctl --user -u alas-deploy-rebuild.service -n 50`.
- A branch's files: `git diff --stat upstream/master...origin/<branch>`; one of them: `git show origin/<branch>:<path>`. Its decisions and test results: its issue's comments.

Each entry holds what the diff does not say: what other work can use, what the branch comes from, and the lessons its sessions paid for. A session that adds a branch, gives one something other work can use, learns a lesson on one, or drops one, rewrites its entry in the same turn, committed on `agents` (`docs/agents/sessions.md`, "Agent config changes").

**`opt/droidcast-on-device-13`** (#13), from `upstream/master`:
- DroidCast skips the adb forward and reads port 53516 on loopback while `ALAS_ON_DEVICE` is set, which the phone's `chroot.sh` does ("Phone Alas").
- Nothing for other work to use. It leaves the list when Alas leaves the phone.

**`add/gui-screen-peek-42`** (#42), from `upstream/master`:
- **Screen peek** on the GUI overview, and the **resource record** behind its oil and coin: `record_oil(config_name, amount)` and `record_coin(...)` in `module/config/resource_record.py`, which skip amounts below 100 as misread, and `read_resource(config_name)`. Already recorded from `CampaignStatus._get_oil` and `get_coin`, the shops, gacha, meowfficer, the supply pack, the event shop, Reward (`reward_record_resource`, JP's white 主界面 only) and Research (`research_record_resource`).
- A task that reads or changes oil or coin calls `record_oil` / `record_coin`, and so comes from this branch.
- The record is `config/<instance>.resource.yaml`: the GUI lists every `config/<name>.<x>.json` as a mod's instance.
- On JP's white 主界面, Shipyard's `MAIN_OCR_COIN` (`letter=(255, 255, 255)`) reads 50994 as 91, so Shipyard records no coin there; Reward reads the same area right with `letter=(201, 201, 201)`.
- Its GUI texts `Gui.Button.Peek`, `Gui.Overview.Oil` and `Gui.Overview.Coin` are in the i18n files but not in `module/config/argument/gui.yaml`, so `config_updater` run on this branch drops them. `add/mail-storage-48` adds them to `gui.yaml` (`7de7729a5`): cherry-pick that commit before regenerating here.

**`add/mail-storage-48`** (#48, #49, #50), from `add/gui-screen-peek-42`, listed below it:
- Task `MailStorage` (邮箱物资提取), one-shot, after `Restart` in the Alas menu and in `SCHEDULER_PRIORITY`: takes the set oil and coin out of **mail storage**, records them, turns itself off, and on a failure goes to 主界面, turns itself off and notifies through `Error_OnePushConfig`. Code in `module/mail_storage/`; its images, cut on JP, are in `assets/cn/mail_storage/`, which every server falls back to.
- A rebuild conflict in `add/gui-screen-peek-42` is fixed there first, then merged into this branch.
- Upstream's JP `MAIL_CHECK` scores 0.8497 on JP's mail page, and `appear()` needs above 0.85, so `ui_goto(page_mail)` never arrives on JP. Enter from 主界面 with `ui_main_appear_then_click(page_mail)`, as upstream's `MailWhite` does.
- The mail page's header holds oil and coin at other places than `OCR_OIL` / `OCR_COIN`, so `get_oil()` reads nothing there: `MailStorage.read_header` reads them with `letter=(201, 201, 201)`.

**`add/exercise-sprint-51`** (#51, #63, #64, #65, #66, #68, #69, #78, #79, #80, #81), from `add/gui-screen-peek-42`, listed below `add/mail-storage-48`:
- **Rank choice** for `Exercise`, on JP only; other servers keep upstream's `OpponentChooseMode`. The rest of #51's tickets go on this branch.
- The **exercise record**'s fights (#65), on JP only: `module/exercise/exercise_record.py` holds `record_exercise(config_name, row)`, which appends to `config/<instance>.exercise.csv` (`EXERCISE_FIELDS`, JST times, `None` as an empty cell), `exercise_period(now)` and `read_period_count(config_name)`, which the GUI overview shows as 本期演习. `Exercise._combat()` writes one row per fight from `self.run_type`: `sprint` while `sprint_active()` names a sprint (#66), else `refresh_run_type()` gives `refresh` or `other`; a patrol sets `opportunistic` there (#68). `combat_result` in `ExerciseCombat._combat_execute()` is `win`, `lose`, `quit` or `None`; a `None` is judged from the score change.
- The **bonus score** (#69), from BWiki 演习: a win scores base and bonus, the base by own score and rank before it (`exercise_base`, `TITLE_BASE`; 1050 and above with the rank unread is no base, as general and colonel differ by rank). The bonus goes by the **score difference** (分差, the opponent's score less one's own, both before the fight) and the title; the general table, also used by a colonel of 1050 and above out of the top 1000, is in the comment by `TITLE_BASE` (#77, BWiki revision 411861): +1 from 35, which a manual fight confirmed (40 → +11 on 2026-12-19), the other rows unconfirmed. BWiki also gives such a colonel base 10, where `exercise_base` gives 12; no fight has shown which. `exercise_row_score(row)` gives `(base, bonus)` from a record row, ints or CSV cells, and 0 for either when it can't be told (unknown result, a score or that rank unread): Henry's call (2026-12-16), until misreads are handled; `exercise.csv` keeps both as columns, and `upgrade_exercise_record()` rewrites a file of the old header, old rows filled the same way. After each write, `rebuild_exercise_period()` rewrites `config/<instance>.exercise_period.csv` from the whole record: one row a period, totals then count and bonus per type (`PERIOD_TYPES`). `read_exercise_summary()` and `summarize_exercise_rows()` sum fights for the sprint push (#67) and the GUI's 本期额外积分; `count` leaves out a fight of unknown result.
- The **ranking page** (#78), on JP only: `module/exercise/ranking.py`, `ExerciseRanking.ranking_read(ranks)` goes from page_exercise through 順位 (`EXERCISE_RANKING`, `RANKING_CHECK`) and reads the ranks asked for into `{rank: score}` (#81): it drags the yellow scrollbar thumb (`RANKING_SCROLL`) to the list position that shows each rank on its second row, about 1 s a rank, corrects by dragging the list for up to 3 rows, and after `RANKING_FIND_MAX` (5) drags, dropped ones counted, falls back to reading the whole top 100 (`_ranking_read_list()`, about 153 s and 62 drags). `Exercise._ranking_scores()` reads rank 100 and the opponents' ranks in the top 100 as a choice or a record needs them, and keeps what it read for the run (`top_scores`), but not a fallback's whole table, which serves that one choice (Henry, 2026-12-21). A sprint doesn't open it. Probes (2026-12-21): the thumb's top goes from y=141 at position 1 (the first row's rank) to 514 at 98, and 10 drags landed within 1 of linear; 30 random ranks, 1 to 3 and 99 and 100 among them, all read the full read's scores, 28 in one thumb drag and 2 with none, 1.2 s at most; a fling, released without hold, moves the list at most 8 rows and takes 3 s to settle, and one of 40 ms mostly doesn't move it. `exercise.csv` ends with `opponent_score` (`ranking_score()`: empty outside the top 100 or unread) and `rank100_score`. The page opens on 階級順位 with the list at its top, and its ranks are page_exercise's. Lessons: ranks 1 to 3 are medals, taken by place on the first screen; rows are found by the star before 得点 (`TEMPLATE_RANKING_STAR`); the 63px rank digits take `cnocr` with an 8px white margin (`azur_lane_jp` misread 4 of 41, no margin 3); a 250px drag moves the list 183 to 260px, the first 460px, so a skipped row drags back 150px (never seen to run yet); each drag counts as a click, so `click_record_clear()` after each new rank, else `GameTooManyClickError` at the 12th; `Scroll` can't drive this list (its thumb reads 6px). A drag can leave the list where it was, which the reader took for its end until #80: on the phone, 3 reads stopped at rank 9, 7 and 79, and the run fell back as #79 says. Below rank 100 it now drags again, and gives up with a warning after `RANKING_DRAG_DROPPED_MAX` (5) such drags in a row. The game drops a touch that goes down while it waits on a server reply: its heartbeat (Unity log `Network sent protocol: 10100`, about every 60.1 s, the reply `cmd: 10101` 0.1 s later) does so on every page. Probes on the phone (2026-12-20): of 282 drags, the 7 that went down between the send and the reply (+0.015 to +0.059 s) all left the list unchanged to the pixel, and every drag outside it (−0.03, +0.12 s on) moved it; InputDispatcher had delivered the dropped drag's events, and the game drew every frame at 33 ms throughout. The same drag 1 s later works. Such a drag reads again in about 0.9 s, against 2.4 s for one that moves. A click is exposed the same way.
- The **score choice** (#79), on JP only, rules from Henry on 2026-12-18 (#79's comment): `opponent_score()` in `ranking.py` takes an opponent's score from the ranking page in the top 100, else interpolates between own (rank, score) and rank 100, and gives `None` when self is in the top 100 or rank 100 is unread. A refresh run (`_exercise_score_choice()`) attacks `score_choice_order()`, the opponents scored above self, lowest main power first; with none, or all lost, it refreshes, up to 3 times a search, a finished fight starting a new search. After 3 it attacks by `rank_choice_order` only while remain is above 5 (`fight_after_search()`, `EXERCISE_MAX` 10 less `EXERCISE_REFRESH_ADD` 5, which Henry confirmed), else sets `opponent_search_stop`, which ends the run as done. Own score unread or rank 100 missing falls back to rank choice. Seen on the phone 2026-12-19: estimated scores, refreshes and the fallbacks all ran; of 11 fights by score, a difference of 38 and of 49 got +1, 1 to 31 none. Since #81 a sprint chooses by rank only (`_exercise_rank_choice()`) and doesn't open the ranking page, so its records leave both scores empty: Henry (2026-12-21) reads the ranking for the bonus only.
- The **baseline rank** is `Exercise.BaselineRank`, a hidden setting such as `526,,671,801` (`parse_baseline` / `format_baseline` / `update_baseline`). `Exercise._read_exercise_page()` reads own score and rank and each opponent's rank, main power and title, rereads up to 3 times, fills the empty baseline slots, and keeps the reading in `self.page_reading` until the opponents may change. A finished fight, won or lost, and `_new_opponent()` clear the baseline: Henry confirmed a lost fight swaps the 4 too (2026-12-15). Patrol reads its baseline from here.
- Opponent titles (军衔) are read by OCR with `lang='cnocr'` (`read_opponent_titles`, `TITLE` grid): the `jp` model reads 中尉 as 中刷.
- In `gui.yaml`, `add/mail-storage-48` adds the same `Oil:` and `Coin:` lines as this branch: a key added right after them makes the deploy rebuild conflict, so `Exercise` and `ExerciseCount` sit after `Scheduler:`. Before pushing a change to `gui.yaml` or the i18n files, try `git merge-tree --write-tree --name-only origin/add/mail-storage-48 HEAD`.
- The **refresh run** (#64): `Exercise.RefreshDelay` (0 to 120 minutes, 60 by default), applied by `exercise_next_run()` (below), and `Exercise._game_restart()`, which restarts the game without `LoginHandler.app_restart()` and its delay to the next refresh point. Every `Exercise.run()` that is no patrol restarts first, retries too, on every server. `Exercise` sits after `OpsiCrossMonth` in `SCHEDULER_PRIORITY`.
- The **sprint** (#66): group `ExerciseSprint`, 7 checkboxes `Fri18` to `Sun18`; `ExerciseStrategy` is hidden and read by nothing, so a value set there before is lost until the matching box is ticked. In `module/exercise/exercise.py`, from `OCR_PERIOD_REMAIN` (`SPRINT_HOURS_TO_PERIOD_END`): `sprint_active(period_remain, sprints)` names the sprint from R−15 to the next refresh point; `sprint_preserve()` keeps 5 with a box ticked, 0 in a sprint, in the last 6 hours, or with none ticked, and 5 when the remain is unread; `exercise_next_run(now, period_remain, sprints, server_update, delay)` gives the server time of the next run, the earlier of the next ticked R−15 and the next refresh run, a ticked R taking no delay. Waiting past R inside the task is the next ticket's.
- The **patrol** (#68), on JP only: checkbox `ExerciseSprint.Patrol`, off by default. `exercise_next_run(..., patrol=True)` adds `PATROL_TIMES` (03, 06, 09, 15, 21 server time, hard-coded for refresh points 00/12/18) outside ticked sprints. At wake, `patrol_due(now, last_run, ...)` makes the run a patrol if `Exercise.RunRecord` (hidden, local time, written at the end of a run with patrol on) is at or after the latest refresh point plus `RefreshDelay`: a run woken late between a refresh point and its delay runs as `other`, and must not turn the refresh run after it into a patrol. A patrol skips page_exercise if `Exercise.OpportunisticRecord` (hidden, written before the fight) is after the latest refresh point, skips the restart below `PATROL_REMAIN_MIN` (5) exercise, else restarts, reads the page, appends to `config/<instance>.patrol.csv` (`record_patrol`, `PATROL_FIELDS`; one row per reading of the page, so a patrol that refreshes writes several) and attacks `patrol_choice()` (#79): below captain (own score < 400), or with own score or every opponent score unknown, `opportunistic_choice(self_rank, ranks, baseline)`, risen by `OPPORTUNISTIC_RISE` (25%) and above own rank, the most risen by ratio; from captain up it reads the ranking page and attacks the largest **score difference** at or above `bonus_threshold()` (`BONUS_THRESHOLD`: 35 from 1050, 14 from 850, 24 from 400, from BWiki), else refreshes and reads again, up to `OPPONENT_SEARCH_REFRESH` (3), none on a day with a ticked sprint (`sprint_today()`), as refreshes are 5 a day for all runs. Both records share `append_record(file, fields, row)` in `exercise_record.py`. The first run after the box is ticked is still a refresh run, as `RunRecord` starts at 2020: on the phone (2026-12-16 15:24 EST) it logged `[Exercise_last_run] 2020-01-01 14:00:00`, restarted, and set the next run to the 06:00 JST patrol.
- A hidden setting that code writes, such as `BaselineRank`, `RunRecord` and `OpportunisticRecord`, takes `type: stored` next to `display: hide`: without it `ConfigUpdater.config_update()` resets it to its default at every config load, so it never outlives the run that wrote it. Found on the phone (2026-12-16): the 06:00 JST wake logged `[Exercise_last_run] 2020-01-01 14:00:00` again and ran as a refresh run, and `BaselineRank` read `null` in `config/alas.json`; fixed in `6ceb0e023`, with `tests/exercise/test_stored_settings.py`.
- A one-task in-game run from a template instance (`config.bind('Exercise')`, `.run('exercise')`) logs ``Delay task `Alas` ``: outside the scheduler no task is bound, so the next run is not saved under `Exercise`. Read the `Exercise next run at server time` line instead.
- It carries `7de7729a5` too (`fbcc39c69`), so `config_updater` keeps the screen peek, oil and coin texts here.
- For other work: `read_exercise_page(image)` in `module/exercise/rank_choice.py` reads own rank score and rank (assets `OCR_SELF_SCORE`, `OCR_SELF_RANK`, cut on JP into `assets/cn/exercise/`) and each opponent's rank (`RANK` grid) and main power (`POWER` grid, moved to the top of `opponent.py`) from one screenshot of page_exercise; `rank_choice_order(self_rank, ranks, powers)` orders the 4, `None` when a rank reads 0. `Exercise._get_rank_choice_order()` orders from `self.page_reading`, or reads the page first when there is none.
- On JP the opponent ranks are grey, about (198, 199, 206): read with `letter=(200, 205, 215)`; `letter=(255, 255, 255)` reads them as 0. Own score and rank are white and take `letter=(255, 255, 255)`; the grey letter at `threshold=96` read own score 359 as 3859.
- The game swaps the 4 opponents as soon as a won fight is back on page_exercise: one new screenshot then read the new set right (2026-12-15).

**`fix/event-a1-edge-corner-70`** (#70), from `upstream/master`, listed last:
- `event_20261216_cn` A1, and A2/A3, which inherit its `Config`, set `MAP_ENSURE_EDGE_INSIGHT_CORNER = 'bottom'`: on the map's right half the upper edge reads as `0 hori` against the dark background, so an upward `ensure_edge_insight()` swipes off the map until `MapDetectionError` or `GameTooManyClickError`. Nothing for other work to use.
- Lesson: a map that fails only some runs may be `random_direction()` picking the bad edge, first clear or not; compare the `Map swipe` after `Ensure edge in sight.` in failing and passing logs.
- Leaves the list when the event ends or upstream sets the corner itself.

## Phone Alas

The cloud phone (the 星界云 5G plan, x86_64, root adb shell) runs Alas in a chroot of the `python:3.7-slim-bookworm` image, with the same packages as the `alas:py37` image, at `/data/local/alas` on the phone. Its serial and the phone's own whitelisted IP are in `.claude/device.local.md`.

- `/data/local/alas/chroot.sh <command…>` runs a command in the chroot, mounting `/proc`, `/sys`, `/dev` first; the mounts go with a reboot, and it remakes them. It sets `TZ=America/New_York`, the desktop's, so the 17:30 update restart follows the 17:00 deploy rebuild; `ALAS_ON_DEVICE=1`, which the fork-only branch `opt/droidcast-on-device-13` reads to take DroidCast frames from the phone's loopback (0.3 s a frame, against 1.6 s through adb); and the chroot's adb server on port 5038.
- `/data/local/alas/alas-ctl.sh start|stop|status` starts, stops or reports the GUI (`python gui.py` in `/app/AzurLaneAutoScript`, which runs `deploy.yaml`'s `Run`, `["alas"]`) and cloudflared, which runs the tunnel `alas-selfhost` with the token in the chroot's `/root/tunnel.env` (mode 600). The chroot's `/etc/hosts` maps `alas` to 127.0.0.1, so the tunnel's route, `http://alas:22267`, lands on this GUI: nothing in Cloudflare changed. Output: `/data/local/alas/gui.out` and `tunnel.out`; Alas's own logs in the chroot's `/app/AzurLaneAutoScript/log/`.
- The instance's `Emulator.Serial` is the phone's **public** adb address, and `ScreenshotMethod` `DroidCast_raw`. The phone's adbd answers only through its QEMU pipe, which 星界云 links to the public address: its local port 5037 drops every connection. So the phone's own IP must stay on the adb whitelist.
- The desktop's GUI and tunnel containers stay stopped: a second tunnel connector would send part of the requests to a stopped Alas. `scripts/selfhost.sh start|resume` and `scripts/install-selfhost.sh` start both again; do not run them while the phone Alas plays.
- From the desktop, the GUI without the tunnel: `adb -s <serial> forward tcp:22268 tcp:22267`, then `http://127.0.0.1:22268`.
- **Its logs** are in the chroot's `log/<date>_alas.txt`, desktop time, and already hold each task's restarts and timings: read them over `adb shell -n` before measuring anything, with no need to stop Alas. The phone's grep is toybox's: use `grep -E 'a|b'`, as it does not take `\|`. A large `adb pull` drops the device; `adb shell -n 'gzip -c <file>' > <file>.gz` works.
- **A script against the game from the phone** sees what the phone Alas sees: DroidCast on loopback, 0.04–0.9 s a frame, against 1–2 s of lag from the desktop. With the instance stopped, push it to `/data/local/alas/rootfs/tmp/` and run `sh /data/local/alas/chroot.sh sh -c 'cd /app/AzurLaneAutoScript && PYTHONPATH=. python /tmp/<script>.py'`: without `PYTHONPATH=.` it fails with `No module named 'module'`. Copy `config/alas.json` to a throwaway config name, then delete it and the script. `Exercise` has no `handle_app_login`: use a `LoginHandler(config, device=...)` on the same device. `UI.ui_goto` in a fresh process needs a `device.screenshot()` first.

**After the cloud phone reboots** (Henry says so), nothing comes back by itself. With `ADB=~/.local/opt/platform-tools/adb` and the serial from `.claude/device.local.md`:

1. `$ADB connect <serial>`. A refused connection means this machine's IP changed: ask Henry to whitelist the new one.
2. `$ADB -s <serial> shell -n 'ls /data/local/alas/alas-ctl.sh'`. Missing means 星界云 reset the phone and the install is gone: tell Henry; it needs installing again.
3. `$ADB -s <serial> shell -n 'sh /data/local/alas/alas-ctl.sh start'`. It prints `gui: running …` and `tunnel: running …`; it starts only what is not running, so running it twice is safe.
4. Check: `$ADB -s <serial> shell -n 'tail -3 /data/local/alas/tunnel.out'` shows new `Registered tunnel connection` lines; `curl -sI https://alas.moghenry.com` answers a 302 to the Access login; after a minute, `$ADB -s <serial> shell -n 'tail -5 /data/local/alas/gui.out'` shows Alas working, not a traceback. Alas starts the game itself if it is not running.
5. Tell Henry what it printed. If the GUI fails, `gui.out` says why.

## Self-hosted Alas

The container `alas-selfhost`, from `selfhost/compose.yaml`, runs the `alas:py37` image's GUI on `~/alas-selfhost`, a clone of the fork's `deploy` branch of its own: never a worktree, since Alas resets it hard on each update. `scripts/install-selfhost.sh` clones it, writes its `config/deploy.yaml` and starts the container; its header says what it sets. Rerun it to put those settings back, or after the compose file changes.

- **GUI**: `http://127.0.0.1:22267` on this desktop only. Its password is in `.claude/selfhost.local.env` in the shared checkout, untracked: Henry's own, `ALAS_PASSWORD_HENRY`, or else the generated `ALAS_PASSWORD`.
- **From outside**: `https://alas.moghenry.com`, through the Cloudflare named tunnel `alas-selfhost`, which the container `alas-tunnel` runs: the compose file's `tunnel` profile, which the install script starts when `.claude/selfhost.local.env` holds the tunnel's `TUNNEL_TOKEN`. The tunnel is managed in Cloudflare, not in this repo: its route, `alas.moghenry.com` to `http://alas:22267`, and the hostname's DNS record are set there. In front of it is the Cloudflare Access application `alas-selfhost`: only Henry's email gets in, by a one-time code mailed to it, for 24 hours.
- **The tunnel's state**: `docker ps --filter name=alas-tunnel`, and `docker logs alas-tunnel 2>&1 | grep 'Registered tunnel connection'`, one line per connection to Cloudflare; in the Cloudflare dashboard, Networking → Tunnels shows `alas-selfhost` as healthy, and Zero Trust → Access → Applications holds its login. From anywhere, `curl -sI https://alas.moghenry.com` answers a redirect to the Access login, never the GUI itself. A leaked token is replaced with **Rotate token** on the tunnel's page; the new one goes in the env file, and the install script runs again.
- **Updates**: Alas checks `deploy` every 5 minutes and restarts onto it at 17:30 desktop time, after the 17:00 rebuild. It resets hard onto the force-pushed branch; a rebuild that only drops commits, with no new ones, looks like no update to it until the next one.
- **The instance** `alas`, `config/alas.json`, is the hosted Alas's config, exported on 2026-12-03 and copied in as it was, but for two settings: `Emulator.Serial`, the cloud phone's adb address over the public link, and `Emulator.ScreenshotMethod`, `uiautomator2` (see "Gotchas"). The GUI starts it whenever the container starts, after a boot too: `deploy.yaml`'s `Run: '["alas"]'`, which the install script writes, and which the GUI reads when it starts and when it restarts itself after an update. Alas's own OnePush, `Error.OnePushConfig`, is set to Server酱 Turbo with the same SendKey as `scripts/notify.sh`. It sends a message titled `Alas <alas> crashed` when Alas stops on an error: an unknown game page, a `ScriptError`, a request for human takeover, an unexpected exception, or a task failing 3 times in a row. An error Alas recovers from by restarting the game sends nothing.
- **The device**: the cloud phone's adb serial goes in the Alas instance's `Emulator.Serial` setting, in `~/alas-selfhost/config/<instance>.json`, which upstream's `.gitignore` keeps out of the checkout's git, as it does `config/deploy.yaml` and its password. The container runs its own adb, from this desktop's IP.
- **Smoke test on it**, its Alas idle (`scripts/selfhost.sh status`) and the hosted Alas stopped: `docker exec -i alas-selfhost bash -c 'adb connect "$0" >/dev/null && python - "$0" uiautomator2 5' <serial> <scripts/smoke_ingame.py`, then `docker exec alas-selfhost rm config/smoke.json`, or the GUI lists `smoke` as an instance.
- The container runs as root, so Alas's own writes in `~/alas-selfhost` are root-owned, `config/deploy.yaml` among them; the script chowns `config/` back before writing it. Alas rewrites `config/alas.json` too as it runs: change a setting there in the GUI, or from inside the container (`docker exec alas-selfhost python -c …`), not from this desktop's user.
- **Stop, start, status**: `scripts/selfhost.sh stop|start|status`, from the shared checkout, for a session's in-game test, and `backup|resume` to switch to the hosted Alas and back; "In-game testing" and "Switching" say when, its header how it decides.
- **Health check**: `scripts/health-check.sh`, every 10 minutes by a systemd user timer that `scripts/install-health-timer.sh` installs, once per machine. It checks that the public IP is still the whitelisted one, that the container's adb reaches the cloud phone, that the container runs and that the GUI answers, and sends WeChat once when one goes wrong and once when it comes right; its header says which checks it skips when. It reads `WHITELIST_IP=` and `ADB_SERIAL=` from `.claude/selfhost.local.env`: when Henry whitelists a new IP, change `WHITELIST_IP` there too. What it last told him is in `~/.local/state/alas-fork/health.state`. `scripts/selfhost.sh` stops and starts the timer with the container; before stopping the container any other way, `systemctl --user stop alas-health-check.timer`, and start it again after; `journalctl --user -u alas-health-check.service` shows its runs.
- **External watchdog**: the Cloudflare Worker `alas-watchdog`, from `selfhost/watchdog/`, runs every hour on the hour, outside this desktop, so it speaks when the desktop is off or offline and the health check with it. It asks the Cloudflare API whether the tunnel `alas-selfhost` has connections, and sends WeChat once when it has none and once when it has them again. A status it cannot read, most often an expired `CF_API_TOKEN`, sends no WeChat: it files one issue on the fork, and closes it once it reads again. Its header in `src/index.js` lists the secrets, set with `npx wrangler@4 secret put <name>` from that directory; none is in the repo. Its state is in the KV namespace `alas-watchdog-state`, its runs under the Worker's Observability → Logs in the dashboard. Tests: `node --test selfhost/watchdog/watchdog.test.js`. Deploy: `npx wrangler@4 deploy` from that directory.

## Switching

The hosted and the self-hosted Alas never run at once: two fight over the game. `scripts/selfhost.sh backup` and `resume` switch, from the shared checkout; its header says what each does.

**Back to the hosted Alas**, when the self-hosted one cannot run (say, the deploy branch broken):

1. `scripts/selfhost.sh backup`. Like `stop`, it waits until `alas` is between tasks, at 主界面. It then disables the health check's timer and stops the container, so that a boot brings neither back, records that the hosted Alas runs, and tells Henry on WeChat to start it. While that record is there, `scripts/selfhost.sh start` and `scripts/install-selfhost.sh` leave the container stopped, and `status` adds a `backup:` line.
2. Henry starts the hosted Alas from its GUI. Settings changed in the self-hosted GUI since the last switch are not in the hosted one: copy them across by hand, or export `config/alas.json` and import it there, with `Emulator.Serial` and `Emulator.ScreenshotMethod` set to the hosted values, `127.0.0.1:5555` and `DroidCast_raw`.

**To the self-hosted Alas** (the usual state):

1. Henry stops the hosted Alas at 主界面; its GUI shows 闲置 and its log ends `Manual stop`. If his settings changed there, his export goes in `config/alas.json`, with `Emulator.Serial` set to the cloud phone's adb address (`ADB_SERIAL=` in `.claude/selfhost.local.env`) and `Emulator.ScreenshotMethod` to `uiautomator2`.
2. `scripts/selfhost.sh resume`, which needs the record of a `backup`: it starts the container, or restarts it so that the GUI reads `Run` again, enables the health check's timer, drops the record, and tells Henry.
3. `scripts/selfhost.sh status` says `busy` or `waiting` for `alas`; the GUI shows 运行中.

**The desktop off**: nothing on it can switch then, and when it boots, Docker brings the container back with `alas` running. Henry keeps it on, and handles this himself: after a reboot while the hosted Alas runs, he stops the self-hosted one by hand. With the record of a `backup` there, `status` then says both run, and `scripts/selfhost.sh backup` stops the self-hosted one at once, mid-task or not. When he gives up the self-hosted Alas for good, he clears it.

## pytest

`agents` carries no tests: Henry dropped upstream's suite (mostly the island) on 2026-12-03, keeping only `tests/conftest.py`, which loads the screenshot harness (`module/testing/screenshot.py`, `@image(...)`). A session writes and runs only the tests its own change needs, in the `alas:py37` image, built from upstream's `deploy/docker/Dockerfile` (`docker build -t alas:py37 -f deploy/docker/Dockerfile .`), from the worktree's top:

```bash
docker run --rm -v "$PWD":/app/AzurLaneAutoScript alas:py37 \
  bash -c 'pip install -q pytest; python -m pytest -q -p no:cacheprovider tests/<its file>'
```

- Work branches start from `upstream/master`, which still has the full suite: name the test file, never the bare `pytest`.
- How a test goes with a PR to upstream is settled with Henry when that PR comes.
- Merging `upstream/master` into `agents` brings upstream's new and changed tests back, as modify/delete conflicts or new files: delete them again.
- `@image(...)` tests read golden screenshots from `collection/`, gitignored and unshared, and fail with `ScreenshotNotFound` without them. A smoke test's `log/smoke_last.png` is a ready one.
- Upstream runs no CI.
- A screenshot test for one server sets `server.server` first, then calls `resource_release()` on each `Button` it matches, before and after: a `Button` keeps the file and area of the server it was first read on, and modules read some at import. A `Digit` takes the OCR model of the server it is built under, so build one inside the method that reads, as `_get_oil` does.
- The container runs as root, so what it writes into the worktree (`__pycache__`, `log/`, `config/`) is root-owned, and `git worktree remove` then fails with Permission denied. Before removing the worktree, chown it back from a container: `docker run --rm -v "$PWD":/w alas:py37 chown -R "$(id -u):$(id -g)" /w`.

## In-game testing

A change to how Alas reads or taps a screen is checked on the cloud phone, after pytest.

**Before.** No other Alas may run on the game: two fight over it.

1. The hosted Alas is the backup and normally stopped. If Henry runs it, before the switch to the self-hosted one or while this desktop was down, ask him to stop it, then confirm it: its GUI shows 闲置 and its log ends `Manual stop`.
2. Stop the self-hosted Alas: `scripts/selfhost.sh stop`, from the shared checkout. It waits, up to an hour, until no instance is in a task, Alas then waiting for the next one, at 主界面 while its `Optimization.WhenTaskQueueEmpty` is `goto_main`, the default; then it stops the container and the health check's timer and tells Henry on WeChat. Still in a task after the hour, it stops nothing and exits 1: try again later, or ask Henry. `scripts/selfhost.sh status` says what it does: `stopped`, `idle` (the GUI up, no instance running), `busy` or `waiting`; the GUI shows `idle` as 闲置, and an instance `busy` or `waiting` as 运行中, but for a `busy` from a probe that failed or from a smoke test's log, instance `-`.
3. See the game at 主界面 before the first tap. An Alas that was idle, or Henry's own play, may have left it mid-action, such as an exercise's pause popup: any tap there spends a real resource, so hand it to Henry and wait for 主界面.

**Run.**

```bash
SERIAL=<host:port> scripts/devrec.sh start
SERIAL=<host:port> scripts/smoke-ingame.sh <worktree> [goto_page]
SERIAL=<host:port> scripts/devrec.sh stop <local dir>
```

Reproduce the bug's path instead of the smoke test where the issue gives one; the log and the recording are the evidence for the PR's description.

**After.** Bring the game back to 主界面, then `scripts/selfhost.sh start`: it starts the container and the health check, and tells Henry. An instance's scheduler runs again only if `config/deploy.yaml`'s `Run` names it; when it ran before the stop and `Run` does not, the WeChat message asks Henry to start it in the GUI. Leave the hosted Alas stopped: Henry restarts it himself, if he had it running. While the hosted Alas runs instead ("Switching"), `stop` finds the container stopped already and `start` leaves it so.

**The device** (these change; check with Henry when one fails):

- Its adb address and this machine's whitelisted IP are in `.claude/device.local.md`, untracked, since this fork is public, and again as `ADB_SERIAL=` and `WHITELIST_IP=` in `.claude/selfhost.local.env`, for the health check. adb accepts only whitelisted IPs: a refused connection means a new IP for Henry to whitelist.
- `devrec.sh` runs adb on this machine (`ADB=<path>/adb`), Google's platform-tools; that file says where it is. The container ships its own.
- JP maintenance stops the game; the login page then shows the notice.

**Gotchas.**

- To run one task alone from an instance built on `config/template.json`, call `config.bind('<Task>')` then `.run('<task>')`: `.loop()` also runs the always-on tasks (Commission, Research, Reward), and `.run()` without the bind reads the task's settings as their defaults. `.run('goto_main')` starts a closed game and logs in.
- `adb shell` reads stdin: in a command fed a script on stdin, such as the smoke test through `docker exec -i`, an `adb shell` before `python -` swallows the script and Python runs nothing. Use `adb shell -n` there.
- The phone's foreground falls back to the hosted Alas's GUI, in `com.mmbox.xbrowser`, when Henry leaves the game. Alas then sees no known page and ends with `GameNotRunningError: Game died`. Bring the game forward first: `adb shell monkey -p com.YoStarJP.AzurLane -c android.intent.category.LAUNCHER 1`.
- Use the `uiautomator2` screenshot method: 0.7–2.2 s a frame over the public link, against 2.3 s for `DroidCast_raw` and 3.9 s for `ADB_nc`. The cost is the transfer, not the capture (0.2 s on the device).
- The first tap through uiautomator2 installs `app-uiautomator.apk` and its test apk, about 40 s, and atx-agent then restarts once or twice (`atx-agent has something wrong, auto recovering`). Later taps take seconds.
- A recording runs about 450 MB an hour and pulls at 0.5–0.7 MB/s: record only the test's own span.
- Screenshots from the desktop lag the screen by seconds, and `ui_goto` retaps its entrance every 5 s: a retap once landed on the page it had opened, and a later tap near the top right hit the gem "+" and opened the gem purchase popup (2026-12-06, nothing bought). A test tool taps an entrance once and confirms the page before tapping near the top right.
- `LevelOcrTest` in sidebar mode costs about 10 oil a stage, though it withdraws without fighting: ask Henry before a full run.
