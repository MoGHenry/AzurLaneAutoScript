# Alas GUI：按前一个选项动态显示后面的选项框

MoGHenry/AzurLaneAutoScript#53（地图 #51，演习冲刺）的调研。问题：先选冲刺个数 N，再出现 N 个选项框各选一次冲刺时间，现有配置系统和 GUI 能不能做到？做不到的话有哪些现成写法，各自给 fork 的改动面多大。

引用的行号都以 upstream/master `8125e6f11` 为准；PyWebIO 的行为以 `alas:py37` 镜像里装的 pywebio 1.6.2 源码为准。

## 结论

1. **配置系统本身做不到。** `display` 只有 `hide` / `disabled` 两种静态取值，在生成 `args.json` 时就定死了，跟别的选项的值无关；GUI 渲染时也只读这个静态值。仓库里没有任何「A 的值决定 B 显示与否」的声明式写法。
2. **GUI 代码改一点就能做到。** PyWebIO 1.6.2 的 `pin_on_change` 和保存线程都能在用户改值后重新输出或隐藏控件，所以在 `module/webui/app.py` 加几十行就能实现「按个数显示前 N 个框」。但这是 Alas 里第一个这样的机制，没有先例可抄。
3. **最省事的现成写法是「固定槽位 + `none` 占位」**：像 `Fleet2` 选 `0` 表示不用、`KoiWaitress2` 选 `none` 表示空，不需要改 GUI 代码。可以再叠一层第 2 条的动态隐藏，作为可选的体验改进。

## 1. 现有的显示控制机制

### `display` 是静态的

- `argument.yaml` 里可以手写 `display: hide` 或 `display: disabled`，例如 `module/config/argument/argument.yaml:16-22`（`Scheduler.NextRun` / `Command` / `ServerUpdate`）、`:218`、`:229`、`:909`。
- `override.yaml` 里给了固定值的参数，生成时自动加 `display: hide`（`module/config/config_updater.py:230-237`）；每个任务的 `Scheduler.Command` 也被设成 hide（`:239-244`）。`override.yaml:44`、`:59` 用 `display: display` 把它重新显示出来。
- GUI 渲染每个参数时只看这个值：`hide` 就跳过，`disabled` 就灰掉（`module/webui/app.py:322-328`，在 `set_group` 里，`:314`）。
- 隐藏的参数不注册保存回调（`module/webui/utils.py:541-545` 的 `get_alas_config_listen_path` 跳过 `hide` / `readonly`），而且读配置时值会被重置成默认值（`module/config/config_updater.py:694-697`：`display == 'hide' and typ != 'stored'` 就用 `data['value']`）。

所以**不能靠改 `args.json` 里的 `display` 来做动态隐藏**：被标成 hide 的槽位，用户之前填的值会在下次读配置时被冲掉。

### 渲染时已有的「看别的设置」逻辑

`set_group` 里有几处是按另一个设置决定怎么显示的，但都只在打开页面时算一次，改值后不会刷新：

- 按 `Alas.Emulator.PackageName` 推出的服务器，选用 `option_{server}` 作为下拉选项（`module/webui/app.py:316`、`:347-351`）。
- `GemsFarming.Campaign.Event` 只有一个选项时整项不显示（`:352-359`）。
- 下拉只有一个选项且在 `option_bold` 里时，改成只读的 `state` 样式（`:360-363`）。

### 改值后的回调

- 每个可见参数在会话开始时注册一次 `pin_on_change`，回调只是把改动放进队列（`module/webui/app.py:501-508`，在 `:1235` 调用）。
- 保存线程 `_alas_thread_update_config`（`:511-528`）用 `register_thread` 注册到会话（`:1238-1239`），所以它能调用输出函数；`_save_config`（`:530-584`）里已经在用 `toast()` 和 `pin[...] = ...` 改界面。
- `_save_config` 会调用 `save_callback`，用来在改 A 时顺带改 B 的值（`:560-564`）。`save_callback` 现在只处理 `Emotion` 的 `Value → Record`（`module/config/config_updater.py:823-836`）；后面被注释掉的联动写着「dynamic dropdown update can only be used on pywebio > 1.8.0」（`:837-841`）。仓库锁的是 `pywebio==1.6.2`（`requirements-in.txt:39`、`deploy/docker/requirements.txt:39`），所以「改选项列表」这条路走不通，但「改值」「重画控件」「用 JS 隐藏」都可以。

### PyWebIO 1.6.2 能做什么

- `pin_on_change(name, onchange, clear=False, init_run=False)`（镜像内 `pywebio/pin.py:333-359`）。前端按控件名保存回调表，改值时才按名字查（`pywebio.min.js` 里的 `PinChangeCallback`），所以控件后来重画，回调照样有效。
- `pin_update(name, **spec)`（`pywebio/pin.py:321-330`）可以改 `value`、`disabled` 等属性，但改不了类型。
- 每个参数外面包着一个有名字的 scope，例如 `arg_container-select-{name}`（`module/webui/widgets.py:379-385`），对应的 DOM id 是 `pywebio-scope-arg_container-select-{name}`；`run_js` 可以直接按这个 id 隐藏或显示整项。

## 2. 可选写法

下面都以「最多 K 个冲刺，每个冲刺从 `fri18, sat0, …, sun18` 里选一个时间」为例。现有的 `ExerciseStrategy` 是单个下拉（`module/config/argument/argument.yaml:676-678`），由 `module/exercise/exercise.py:188-195` 查 `ADMIRAL_TRIAL_HOUR_INTERVAL`（`:64`）。

### A. 固定槽位 + `none` 占位（推荐的底子）

在 `Exercise` 组加 `Sprint1`…`SprintK` 几个下拉，选项是 `none` 加各个时间点；可以不要「个数」这个选项，选了几个非 `none` 就是几个冲刺。

仓库里的先例：

- `Fleet.Fleet2` 的选项带 `0`，表示不用第二队（`argument.yaml:183-185`，中文翻译「不使用」在 `module/config/i18n/zh-CN.json:989-992`）。
- `IslandRestaurant` 每家店的 `Waitress1` / `Waitress2` 槽位，选项第一个是 `none`，第二个槽位默认 `none`；用 YAML 锚点 `&KoiWaitressSlot` / `<<: *KoiWaitressSlot` 复用定义（`argument.yaml:800-805`，以及后面的 Bear / Eatery / Grill / Cafe）。
- `Fleet1*` / `Fleet2*` 成组的编号参数（`argument.yaml:171-196`）、`Emotion` 的 `Fleet1Value…Fleet2Oath`（`:215-236`）。

改动面：

- 手写：`argument.yaml` 的 `Exercise` 组加 K 项（用锚点的话十来行）；4 个 i18n 文件里填名字和选项译文；`module/exercise/` 读这 K 个值。
- 生成：跑 `config_updater` 后 `args.json`、`config_generated.py`、`module/config/i18n/*.json` 会跟着变。
- GUI 代码：不用改。
- 缺点：K 个框总是都显示，用户看到的是「最多 K 个，用不到的选不使用」，而不是「选了 N 才出现 N 个」。

### B. 在 A 的基础上加动态隐藏（满足「选了 N 才出现 N 个框」）

加一个 `SprintCount` 下拉，再加 A 的 K 个槽位；GUI 按 `SprintCount` 的值隐藏多出来的槽位。槽位在 `args.json` 里保持可见，所以值不会被重置，保存回调也照常注册；隐藏只发生在浏览器里。

实现要点：

- `set_group` 画完 `Exercise` 组后，按配置里的 `SprintCount` 用 `run_js` 隐藏第 N+1…K 个槽位的 `#pywebio-scope-arg_container-select-Exercise_Exercise_Sprint{i}`。
- 用户改 `SprintCount` 时也一样：可以在 `_save_config` 写完文件后（`app.py:581` 之后）判断 key，也可以给这个 pin 单独再挂一个 `pin_on_change`，直接用新值跑同一段 JS，不用等保存线程的 1 秒合并（`app.py:519-525`）。
- 另一种做法是重画整页（`alas_set_group(task)`，`app.py:291`）或重画 `group_Exercise` 这个 scope，在 `set_group` 里按值跳过槽位；比 JS 隐藏改得多，而且切换时页面会跳一下。

改动面：A 的全部，再加 `module/webui/app.py` 约 20–40 行。最好写成一张「触发参数 → 受控参数」的小表，而不是在 `set_group` 里写死 `Exercise`。这是 Alas 里第一个这样的机制，没有现成代码可以照抄。

### C. 一个逗号分隔的文本框

一个输入框，写成 `fri18, sat12`，或者照 `ServerUpdate` 的格式写时刻。

仓库里的先例：

- `Scheduler.ServerUpdate` 存的就是 `00:00, 12:00, 18:00` 这种字符串（`override.yaml:377`，演习就是这一行），由 `get_server_next_update` 去空格后按逗号切开（`module/config/utils.py:387-396`）。但它在 GUI 里是隐藏的（`argument.yaml:20-22`），并不是用户能看到的例子。
- 用户能看到的文本列表输入：`SuccessInterval` / `FailureInterval` 可以填 `10, 30` 这种范围（`module/config/utils.py:325-344` 的 `ensure_time`）；`Enhance.Filter`（`argument.yaml:135`，`module/retire/enhancement.py:382` 按 `>` 切开）；`RaidDaily.StageFilter`（`argument.yaml:309-310`，`module/raid/daily.py:51-53`）。
- 格式校验：`args.json` 里的 `validate` 可以是任意正则，保存时用 `re_fullmatch` 检查，不合格就标红并不保存（`module/webui/app.py:548-571`，`module/webui/utils.py:466-474`）。但现在 `argument.yaml` 里只自动用到了 `validate: datetime`（`config_updater.py:114-116`），没有写正则的先例。

改动面：最小，`argument.yaml` 一项加 4 个 i18n 文件各一条，加上解析代码，不改 GUI。缺点是要自己打字，拼错只能靠 `validate` 正则或解析时报错兜底。

### D. 多选框（一组勾选项）

GUI 现有的 `checkbox` 只是一个开关：只有一个选项（`module/webui/widgets.py:435-448`，注释写明 `Not real checkbox, use as a switch`），而 `parse_pin_value` 把任何列表都转成布尔值（`module/webui/utils.py:402-412`）。`_widget_type_to_func` 里没有多选类型（`widgets.py:493-503`）。

要做多选，得新增一个控件类型、它的取值解析和存储格式（列表或逗号字符串）。改动集中在 `module/webui/widgets.py` 和 `module/webui/utils.py`，大约 30–50 行，还要确认 `config_updater` 的类型推断和 `parse_value` 接受这种值。对冲刺来说，它表达的是「选哪些刷新点」，本来就不需要「个数」，界面上也最直观。但这是新控件，仓库里没有先例。

## 3. 和上游合并时的冲突风险

统计的是 upstream/master 上 2025-12-14 以来改过各文件的提交数：

| 文件 | 提交数 | 说明 |
|---|---|---|
| `module/config/argument/args.json` | 94 | 生成文件，几乎每次加活动都会改 |
| `module/config/i18n/zh-CN.json`（其他语言类似） | 80 | 生成文件加人工翻译 |
| `module/config/config_generated.py` | 34 | 生成文件 |
| `module/config/argument/argument.yaml` | 31 | 但这一年没有提交碰过 `Exercise:` 那十几行 |
| `module/webui/app.py` | 5 | |
| `module/webui/widgets.py` | 0 | |
| `module/exercise/exercise.py` | 1 | |

- A、C 只在 `Exercise` 组附近加行。生成文件冲突的概率高，但这些冲突不用手工合：取上游版本后在合并结果上重跑 `config_updater` 就能重新生成。真正要手合的只有 `argument.yaml` 和 i18n 里人工写的译文，而这一带上游很少动。
- B 多一个 `app.py` 的小块，上游一年改 5 次，冲突的机会小；要写成独立的函数和表，`set_group` 里只加一行调用，冲突面才最小。
- D 改 `widgets.py` / `utils.py`，上游几乎不动，但改的是通用的取值解析，一旦写错会影响所有参数。
- 不管选哪种，新冲刺配置和 `ExerciseStrategy` 是替换还是并存（地图 #51「Not yet specified」）会改变 `argument.yaml` 和 `exercise.py` 的冲突面：保留 `ExerciseStrategy` 不动、另加新组，冲突最少。

## 4. 建议

用 A（`Sprint1`…`SprintK`，`none` 占位）。如果 Henry 一定要「选了 N 才出现 N 个框」，就在 A 上加 B 的 JS 隐藏：槽位留在 `args.json` 里保持可见，只在浏览器端隐藏，这样不会触发 hide 参数被重置。C 最省代码但要手打；D 界面最顺手，可是要新增控件类型，改动面最大。
