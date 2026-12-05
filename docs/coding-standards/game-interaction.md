# Coding standards: code that taps or waits on the game

For any code that clicks, swipes, waits for a screen or reads one inside a loop. The state loop is the topic upstream's reviewers raise most often. The wiki's [4.4 State loop](https://github.com/LmeSzinc/AzurLaneAutoScript/wiki/4.4.-State-loop) page is the reference: "在 Alas 内使用 '点击-等待' 模式是禁止的，所有对游戏的操作都必须使用 '状态循环'" ("the click-then-wait pattern is forbidden in Alas; every game operation must use a state loop").

### Every click is inside a state loop, and nothing sleeps

A click followed by a wait fails on a slow device or a dropped tap, and Alas runs on many of both. So a click happens in a loop that takes a screenshot, checks the screen, and clicks again until the screen shows the result. `time.sleep` and fixed waits are refused, after a successful input too. A flow too complex for `ui_click()` becomes two linear `for _ in self.loop():` loops.

Source: [#3086](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3086#discussion_r1335693619), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837#discussion_r1623495690), [#3998](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3998#discussion_r1681100648), [#3563](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3563#discussion_r1531720235), [#3811](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3811), [#4756](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4756#discussion_r2070580574), [#6105](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6105#discussion_r4453862357), [#4967](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4967#discussion_r2222634564).

### A loop ends on a positive image detection, with no interval and no side effect

`appear(..., interval=1)` returns False for a second after it fires, so its `else` is not proof that a screen is gone; a `handle_*` call clicks, so ending on it makes the loop a simple click. The exit is an `appear()` of the screen that should come next, without `interval`, and never `if not appear(...)`. Counting iterations is not an exit either.

Source: [#3086](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3086#discussion_r1347626074), [#5174](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5174#discussion_r2385940565), [#3563](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3563#discussion_r1549361706), [#4756](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4756#discussion_r2070583086), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837#discussion_r1638763091), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837#discussion_r1623733778); wiki 4.4.

### The screenshot comes first in each iteration, and a continuing flow reuses the last one

Each loop starts with `if skip_first_screenshot: skip_first_screenshot = False else: self.device.screenshot()`, and a caller that just took a screenshot passes `skip_first_screenshot=True`. Saving a few lines of `if`/`else` here can make a loop that never takes a new screenshot.

Source: [#3563](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3563#discussion_r1531724253), [#4756](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4756#discussion_r2070584365), [#5598](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5598#discussion_r3054126056).

### Every loop is bounded

A loop has a timeout or a click count (`multi_click()` counts, screenshots don't), and what happens when it runs out. A loop that can run forever is refused. The stuck timer is left alone: an animation may never go away.

Source: [#3860](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3860#discussion_r1630472682), [#5161](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5161#discussion_r2386267841), [#5516](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5516#discussion_r2819804398), [#5093](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5093#issuecomment-3266971587).

### No game operation the task doesn't need, and a getter only reads

Each extra page visit, scan or wait costs every user time on every run, and Alas runs all day. Read the state on the screen already open; skip waits that change nothing. A function named `get_*` reads the screen and returns; it does not tap. A feature that needs many extra operations for a small gain is refused.

Source: [#3660](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3660#discussion_r1573691399), [#3786](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3786#discussion_r1615262040), [#5178](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5178), [#4636](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4636#issuecomment-2701500970), [#5176](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5176#issuecomment-3343524580), [#3534](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3534), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837#discussion_r1655299554).

### Taps go through the framework, on assets

Click through `self.device.click(BUTTON)` and the other wrappers, on a `Button` from the module's assets, not a method of one device backend or a coordinate typed into the code. Swipes use `random_rectangle_vector`.

Source: [#5598](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5598#discussion_r3503062478), [#4100](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4100#discussion_r1721111549), [#3086](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3086#discussion_r1435244440).
