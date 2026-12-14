# 调度器：精确到分钟的运行时间和刷新点前后挤空档

MoGHenry/AzurLaneAutoScript#54 的调研（冲刺地图 #51）。所有引用都指向 upstream/master 的 `8125e6f11`。

## 结论速览

1. `NextRun` 精确到秒；调度器在 `NextRun` 之后 1 到 6 秒醒来。但只在队列空闲时才是这样：调度器不抢占，正在跑的任务结束之前，到点的任务只能排队。
2. 没有现成的办法“某个时刻之前不启动长任务”。能用上的只有两样：`SCHEDULER_PRIORITY` 决定 pending 任务的先后；长任务在每一关之间会调用 `task_switched()`，一旦有排在它前面的任务到点就让出。`TaskHoardingDuration` 是全局的“攒一会儿再跑”，跟这个需求不是一回事。
3. 任务可以在自己里面等到刷新点再接着跑：`OpsiCrossMonth` 就是这么做的。代价是等待期间所有其他任务都被挡住；还有，等完之后要先清一次卡死检测的计时。
4. 任务里自己重启游戏有先例（`OSMap` 的迷雾卡死处理），但它故意没调用 `LoginHandler.app_restart()`，因为 `app_restart()` 会把**当前任务**推迟到下一个 `ServerUpdate`。

## 1. `task_delay` / `NextRun` 的精度，调度器醒来的延迟

### 精度：秒

- `task_delay()`（`module/config/config.py:381-449`）可以组合 `success`、`server_update`、`target`、`minute`，取其中最早的时刻，再 `.replace(microsecond=0)`（`:425`）后写进 `<task>.Scheduler.NextRun`（`:435-439`）。
- `minute` 可以是小数，经 `ensure_delta` 换成整数秒（`:402-403`）：`minute=0.5` 就是 30 秒。`target` 直接传 `datetime`，可以精确到秒（`:417-420`）；传多个 `target` 时，`nearest_future` 会把相隔不到 120 秒的几个合成较晚的那个（`module/config/utils.py:435-453`）。
- `server_update` 走 `get_server_next_update()`（`module/config/utils.py:387-408`）：按服务器时区把 `"HH:MM"` 换成本地时间，秒归零。所以 `ServerUpdate` 只能精确到分钟，但 `target` 不受这个限制。
- 写盘时 `json.dumps(default=str)`（`module/config/utils.py:109`），读回时 `datetime.fromisoformat`（`module/config/utils.py:218`），秒不会丢。
- `get_server_next_update` 用的是 `% 86400`（`utils.py:404`）：如果恰好在刷新那一秒调用，返回的就是“现在”，也就是任务会马上再跑一次。冲刺时如果在刷新点附近收尾调用 `task_delay(server_update=True)`，要注意这一点。

### 醒来的延迟：1 到 6 秒，前提是没有别的任务在跑

- `get_next_task()`（`alas.py:496-551`）发现最近的任务还没到点，就调用 `wait_until(task.next_run)`。
- `wait_until()`（`alas.py:470-494`）先给目标时间加 1 秒（`:480`），然后每轮 `time.sleep(5)`（`:491`）。所以实际是在 `NextRun + 1s` 到 `NextRun + 6s` 之间醒来。期间用户在 GUI 里改了配置，`should_reload()`（`module/config/watcher.py:23-33`）会让它立刻重新算队列（`alas.py:493-494`）。
- `Optimization.WhenTaskQueueEmpty` 会改变醒来之后的事（`alas.py:513-546`）：
  - `goto_main`（默认值，`module/config/argument/args.json:214-222`）：等待前先回主界面，醒来后直接跑任务。
  - `close_game`：等待期间关掉游戏，醒来后**先** `task_call('Restart')`（`alas.py:522-525`），要先登录一遍才轮到目标任务，通常要多花一两分钟。冲刺不能用这个模式，或者得把 `NextRun` 提前一截。
- `TaskHoardingDuration` 不为 0 时，空闲状态下的任务要过期 X 分钟才算 pending（`module/config/config.py:184-191, 212-213, 257`），醒来时间就推迟 X 分钟。默认是 0（`args.json:210-213`）。
- 进入任务之后还有固定开销：`run()` 先截一张图（`alas.py:67-68`），然后 `Exercise.run()` 用 `ui_ensure(page_exercise)` 导航过去（`module/exercise/exercise.py:198`）。从主界面过去大概几秒。

### 不抢占

调度循环是单线程的（`alas.py:553-622`）：`self.run(task)` 返回之前，不会再去看队列。`Exercise` 的 `NextRun` 即使到了，只要前面有一个任务在跑，就得等它结束，或者等它自己在 `task_switched()` 那里让出（见第 2 节）。

## 2. 有没有现成的办法让长任务在某个时刻之前不启动

没有通用的“预留时段”或“时刻之前不启动”。现有的几样东西分别能做到下面这些：

### `SCHEDULER_PRIORITY`：只排 pending 任务的先后

- `get_next_task()`（`module/config/config.py:204-236`）把已到点的放进 pending，按 `SCHEDULER_PRIORITY`（`module/config/config_manual.py:11-31`）排序；没到点的放进 waiting，按 `next_run` 排序（`:229-231`）。`get_next()` 取 pending 的第一个，pending 为空才取 waiting 的第一个去等（`:238-263`）。
- `Exercise` 排在 `Restart > OpsiCrossMonth > Commission > Tactical > Research` 之后，在 `Dorm`、`Reward`、各种商店、大世界、活动和主线之前（`config_manual.py:12-15`）。也就是说，同时到点的时候，委托、战术学院和科研会先跑；它们都是短任务。
- 优先级只在“同时都 pending”时起作用。还没到点的 `Exercise` 挡不住一个已经到点的长任务：`get_next()` 会直接把那个长任务交出去。

### `task_switched()`：长任务的让出点

- `task_switched()`（`module/config/config.py:603-622`）重新读配置、重新算 `get_next()`，结果和当前任务不一样就返回 `True`；`check_task_switch()`（`:624-632`）在这时抛 `TaskEnd`。
- 主线、活动类的长任务每打完一关检查一次：`module/campaign/run.py:462-464`、`module/event/campaign_abcd.py:67`、`module/raid/run.py:141`、`module/coalition/coalition.py:235`、`module/event_hospital/hospital.py:138`、`module/campaign/gems_farming.py:685`。大世界任务也一样：`module/os/tasks/explore.py:100`、`daily.py:57`、`obscure.py:46`、`abyssal.py:47`、`stronghold.py:40`、`meowfficer_farming.py:78,93`、`hazard_leveling.py:69`、`module/os/map.py:533`、`module/os_ash/meta.py:137`。
- 所以 `Exercise` 一到点，这些优先级比它低的任务会在当前这一关打完之后让出。最坏情况下的延迟就是一关（大世界是一个格子或一张图）的时长。
- 优先级比 `Exercise` 高的任务不会让出；没有这类检查点的任务（比如 `Dorm`、`Shop*`、`Island*`、`Reward`、`Daily`、`Hard`）也会一直跑到结束。

### `TaskHoardingDuration`：全局攒任务，不按时刻

`is_hoarding_task` 是类属性（`module/config/config.py:65`）。空闲时把它设成 `True`（`:250-252`），这时 `now -= hoarding`，任务要过期 X 分钟才算 pending（`:212-213`）；开始跑任务时再设回 `False`（`alas.py:550`, `config.py:246`）。这是“降低操作频率”的全局开关（`module/config/i18n/zh-CN.json:565-568`），没法只对某个时刻前后生效。

### 其他任务里和时刻有关的写法

- `OpsiCrossMonth` 是唯一一个“提前占位”的任务：它把 `NextRun` 设到大世界重置前 10 分钟（`module/os/tasks/cross_month.py:11-13`），在优先级表里排第二（`config_manual.py:13`），然后在任务里等到重置（见第 3 节）。在它前面排着的只有 `Restart`。
- `EventGeneral.TimeLimit`：活动类任务过了这个时间就停用自己（`module/campaign/campaign_event.py:90-110`）。这是截止时刻，不是保留时段。
- 大世界的行动力逻辑会按“距 00:00 还有多久”调整（`module/os_handler/action_point.py:366-367`），委托在 21:00 到 02:00 之间有特殊处理（`module/commission/commission.py:142-143, 301`）。这些都只在各自任务里判断，调度器本身不认识“时段”。

### 可以借用的做法（推断，未验证）

要在刷新点前空出时间，现有零件能拼出两种办法：

- 冲刺开始前，用 `task_delay(target=..., task=<其他任务>)` 把会跑很久的任务推迟到冲刺结束以后（`task_delay` 的 `task` 参数可以改别的任务，`config.py:398-399, 435-438`）。`opsi_task_delay` 就是按这个思路批量推迟大世界任务的（`config.py:445-...`）。
- 或者照 `OpsiCrossMonth` 的写法：提前几分钟启动，在任务里等，等的时候不让出（第 3 节）。

## 3. 演习能不能在任务里等到刷新点再接着打

### 可以，`OpsiCrossMonth` 就是先例

`os_cross_month()` 在 `next_reset` 之前用 `self.device.sleep(min(remain, 60))` 循环等待（`module/os/tasks/cross_month.py:33-43`），等到之后接着清大世界每日（`:45-78`）。为了不被其他任务打断，它把 `self.config.task_switched` 换成了恒返回 `False` 的函数（`:47-51`）。等不到每日刷新时，它每分钟重试一次，最多 5 次（`:69-78`）。

### 对其他任务的影响

- 调度是单线程的（第 1 节），所以在任务里等的这段时间，**所有其他任务都在排队**：委托、科研这类到点的任务都要等演习结束才会跑。等 3 到 5 分钟问题不大；等得更久会推迟收菜。
- 等待期间也不会调用 `release_during_wait()`（`module/device/device.py:216-222`；调度器只在空闲时调用它，`alas.py:518, 529, 536, 543`）：scrcpy / nemu_ipc 的截图流一直开着。
- GUI 的更新事件 `stop_event` 只在 `wait_until()` 和 `loop()` 里检查（`alas.py:484-488, 558-562`），任务内的 `device.sleep` 不看它，更新要等任务跑完才生效。

### 对 `Restart` 的影响

- `Restart` 的 `ServerUpdate` 是 `00:00`（`module/config/argument/args.json:414-417`）。每次 `app_restart()` 都会把 `Restart` 推迟到下一个 00:00（`module/handler/login.py:166-172`）。所以每天服务器 00:00 之后 `Restart` 会变成 pending，而且优先级最高。
- 演习在任务里等过 00:00 时：`Exercise` 不调用 `task_switched()`，`Restart` 不会打断它；演习一结束，调度器就会先跑 `Restart`，重启游戏。
- 12:00 和 18:00 两个演习刷新点（`Exercise` 默认 `ServerUpdate` 是 `00:00, 12:00, 18:00`，`module/config/argument/args.json:7685-7687`）不触发 `Restart`。
- 任务里只有出错才会 `task_call('Restart')`：`GameNotRunningError`、`GameStuckError`、`GameTooManyClickError`、`GameBugError`（`alas.py:73-91`）。这时任务已经被异常终止，算一次失败（`alas.py:593-611`，连续失败 3 次就请求人工接管）。

### 服务器维护检测

`checker.wait_until_available()` 只在每次取任务之前检查（`alas.py:565-573`），任务内部不检查。刷新点如果恰好碰上维护，演习会在任务里按普通的页面错误处理。

### 卡死检测：等完之后先清计时

- `Device.screenshot()` 每次都先调用 `stuck_record_check()`（`module/device/device.py:190-195`）。`stuck_timer = Timer(60, count=60)`、`stuck_timer_long = Timer(180, count=180)`（`:69-71`）。
- `Timer.reached()` 要同时满足“时间超过 limit”和“访问次数超过 count”（`module/base/timer.py:150-161`）。睡觉不增加访问次数，所以等 5 分钟之后**不会**立刻抛异常：要再截 61 张图都没有点击，才会抛 `GameStuckError`（`device.py:242-266`）。每次点击都会通过 `handle_control_check()` 清零（`:266-269`）。
- 但等完之后的头几十张截图里，只要有一段循环既不点击又持续截图（比如等某个按钮出现），就会提前碰到这个上限。稳妥的做法是等完先调用 `self.device.stuck_record_clear()`（`device.py:237-240`）。调度器在每个任务开始前也是这么做的（`alas.py:588-589`）。
- `OpsiCrossMonth` 等完之后没有清，靠的是接下来的操作很快就有点击。

## 4. 在演习任务里调用 `app_restart` 重新登录

### 先例

- 任务内直接重启：`OSMap` 处理大世界迷雾卡死时（`module/os/map.py:375-392`）调用的是 `self.device.app_stop()`、`self.device.app_start()`、`LoginHandler(self.config, self.device).handle_app_login()`，然后 `ui_ensure(page_os)` 回到原来的页面。注释写明“Restart the game manually rather than through 'task_call'. Ongoing task is uninterrupted”（`:382-384`）。
- 剧情活动任务里也直接调用 `self.app_start()`（`module/eventstory/eventstory_base.py:221, 266`）。
- 其他地方都是通过 `task_call('Restart')`，等当前任务结束后由调度器重启：主线情绪 bug（`module/campaign/run.py:141-146`）、各类异常（`alas.py:73-91`）、服务器恢复（`alas.py:566-573`）。
- `OpsiCrossMonth` 在刷新点前后**没有**重启游戏。

### 坑

1. **`app_restart()` 会推迟当前任务。** `LoginHandler.app_restart()` 最后一行是 `self.config.task_delay(server_update=True)`（`module/handler/login.py:166-172`）。`task_delay` 不传 `task` 时改的是 `self.config.task.command`（`config.py:435-436`）。在 `Restart` 任务里，这样做是把 `Restart` 推到下一个 00:00；在 `Exercise` 里调用，就会把 `Exercise` 推到下一个演习刷新点。`Exercise.run()` 结束时会重新 `task_delay`（`exercise.py:236-242`）把它覆盖掉，但只要中途抛了异常，这次推迟就留下来了。应该照 `OSMap` 那样直接调用 `app_stop()`、`app_start()`、`handle_app_login()`。
2. **`Error.HandleError` 关闭时不能重启。** `Device.app_start()` / `app_stop()` 在 `Error_HandleError` 为 `False` 时直接抛 `RequestHumanTakeover`（`module/device/device.py:331-345`），Alas 会退出。
3. **登录后在主界面。** `handle_app_login()` 的终点是主界面，需要再 `ui_ensure(page_exercise)`，并重新识别剩余次数和对手（`exercise.py:198-221`）。
4. **重启要花时间。** 登录时截图间隔设为 1 秒（`login.py:150`），加上启动和公告，一般要一到两分钟，刷新点后“马上接着打”的那段时间会被吃掉。`Device.app_start()` / `app_stop()` 会顺带清掉卡死和点击记录（`device.py:336-337, 344-345`）。
5. **之后还会再重启一次。** 任务内重启不会更新 `Restart.Scheduler.NextRun`。如果刷新点是 00:00，演习结束后调度器照样会跑一次 `Restart`（见第 3 节）。

### 需要游戏内验证的问题（未验证）

演习次数在刷新点之后，是游戏客户端自己刷新，还是必须重新登录才会刷新，代码里看不出来。`OpsiCrossMonth` 没有重启，只在刷新后每分钟重试一次（`cross_month.py:69-78`），说明大世界每日不需要重新登录就会出现。演习页面的剩余次数（`OCR_EXERCISE_REMAIN`，`exercise.py:216`）在刷新点之后会不会自己变化，要在云手机上看一次才能知道。如果会变，就完全不需要重启。
