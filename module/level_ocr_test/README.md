# 等级OCR测试（Level OCR Test）

**English summary.** A tool task on a test branch that collects data on how Alas reads ship levels from the fleet sidebar in a map. Start it by hand from the GUI, under Tool → Level OCR Test. Fill in the stages, the fleets, and the correct level of each ship. The tool enters each stage in turn, takes 5 screenshots of the sidebar for each fleet, then withdraws without any battle. On every screenshot it runs three ways of reading the levels side by side. It writes a text report with each slot's raw OCR output, final value, right or wrong and time, and an accuracy summary per reading. It also saves a small crop of every slot, named with the correct level and the readings that got it wrong. A second mode, Dock, reads the levels on the cards of the ship list instead, filtered to enhanceable ships or not filtered (Dock Filter), sorted by level ascending or descending or as in game (Dock Sort), page by page, 5 screenshots a page, without tapping any card; the dock has no correct levels, so its crops are labelled by hand afterwards. Send the maintainer the `report.txt` file, `example.png`, and the crops, all from the run's folder under `log/level_ocr_test/`. The tool is only for collecting data, and its branch is deleted once the fix is settled.

---

这个工具用来收集数据：在不同服务器、不同地图背景下，Alas 读侧边栏舰船等级（`LV.xxx`）的准确率和耗时。它只截图、对比读法，然后撤退，不打仗，不消耗资源。

它有两种模式，在「模式」里选：

- **侧边栏**（默认）：进图读舰队侧边栏的等级，下面「测试方式」到「结果怎么用」讲的都是这个模式。
- **船坞**：读舰船列表卡片上的等级，见后面的「船坞模式」。LevelOcr 也用来读船坞卡片（退役的 LevelScanner、战术学院加新学生），全服统一的改动也会影响这里。

## 测试方式

1. 切到测试分支 `test/level-ocr-20`，重启 Alas。
2. 先停掉 Alas 里正在跑的任务，让游戏停在主界面。
3. 在 GUI 侧边栏的「工具」里打开「等级OCR测试」，填好设置：

| 设置 | 填什么 |
| --- | --- |
| 模式 | 选「侧边栏」 |
| 关卡 | 主线关卡 `N-4`，N 是 1~15，多张图用 `>` 分开，按顺序测，比如 `12-4 > 13-4`。全角的 `＞` 也可以 |
| 全部 | 打开后测 1-4 到 15-4 全部 15 张图，这时不看「关卡」 |
| 一队编号 | 进图用的第一支舰队 |
| 舰队1等级 | 一队 6 艘船的正确等级，按侧边栏从上到下，用空格分开，空位填 0，比如 `120 100 0 75 1 0` |
| 二队编号 | 第二支舰队。只在「舰队2等级」填了时使用，不能是 0，也不能跟一队相同 |
| 舰队2等级 | 二队的正确等级，格式同上。留空就只带一队进图，也不切换舰队 |

4. 点「启动」。跑完后游戏回到主界面，日志里有 `Results saved to ./log/level_ocr_test/<时间>` 这一行。

等级按进图后侧边栏从上到下的顺序填。不确定顺序时，先跑一次，对照 `example.png` 里的侧边栏改好再跑。

阵容最好能覆盖这些等级和情况，读错大多出在这里：1 位数等级；带 `1`、`7` 的 2 位数；100~109；110~125；婚船；深色和浅色立绘；低血量变暗的船。

## 测试逻辑

**开始前**：先检查全部设置。等级个数不对、有大于 125 的数，或者填了二队等级但二队编号不对，都直接报错，不进图。写错的关卡（比如 `12-3`、`16-4`）打 warning、跳过，只要还剩一个能测的关卡就继续。

**每张图**：

1. 进到这张图的出击准备页。章节或关卡未解锁、点了进不去时，打 warning、跳过这张图，接着测下一张。
2. 第一张进得去的图上记下游戏里「自律寻敌」的状态。进图前把自律寻敌关掉，这样进图后不会自己开打；「清图模式」保持原样不动。
3. 进图后，等侧边栏不再变化，隔 1 秒截一张，共 5 张。
4. 填了二队时，切到二队，再等侧边栏稳定、截 5 张。没填二队就不切换舰队。1-4 这类前期关卡只能带一支舰队，这时打 warning、只测一队，跳过这张图的二队。
5. 撤退，回到关卡页，进下一张图。

**每张截图**同时跑三种读法，每种都是代码的副本，不管分支上 Alas 本身的 LevelOcr 怎么写，比的都是同一份代码：

| 读法 | 做法 |
| --- | --- |
| `master` | 上游 master 原来的写法：在图里找 `L`，只裁后面的数字来读 |
| `whole` | 整段读 `LV.125`，读完后在文字里去掉前面的 `LV.` |
| `two_pass` | 先按 `whole` 读；读出来的等级不合理的格子，在图上找到 `.` 的位置，只裁右边的数字再读一次 |

某种读法在一格上报错（比如日服 `master` 在 62 px 宽的船坞卡片上，如果第一列够深的像素落在 x=39~43，会把它当成 `L`，从卡片右边缘以外开始裁，得到空图，OpenCV 报错）时，这一格记 0，原始输出写成 `error: ` 加报错信息，测试接着跑。

**结束时**：如果原来自律寻敌是开的，回到记下状态的那张图的出击准备页把它打开，然后回主界面。中途出错停下时不会自动恢复，需要自己在游戏里打开。

## 结果怎么用

每次运行的结果都放在 `log/level_ocr_test/<运行时间>/` 里：

| 文件 | 内容 |
| --- | --- |
| `report.txt` | 开头是服务器、分辨率、截图方式、跳过的关卡和跳过的舰队；然后每张截图一段，每格每种读法一行：正确等级、模型原始输出、最终值、对错（`o`/`x`）、耗时（毫秒）；最后是每种读法的准确率和每格平均耗时 |
| `example.png` | 这次运行的第一张整图，用来看分辨率、服务器和画面 |
| `<关卡>_fleet_<舰队>_<第几张>_slot<格>_lv<正确等级>[_<读法>].png` | 每个格子的小裁图，每张截图 6 张。文件名里有正确等级；有读法读错时，后面接上读错它的读法 |

交回结果时，把整个文件夹打包发给维护者，或者至少贴上 `report.txt` 的内容。小裁图能让维护者离线看为什么读错。

看报告时：

- 汇总表里每种读法的准确率可以直接比较。读错的格子，看 `raw` 一列能知道模型读出了什么。
- 同一格的 5 张截图结果不一样，说明这一格读得不稳定。
- 耗时是每格单独调一次模型的时间；Alas 平时是 6 格一次读完，实际会更快。耗时适合在读法之间比较，不适合当绝对值看。
- 每张图背景不同，所以按关卡看哪里读错，能看出颜色处理在哪种背景下不可靠。

报告会在每张图测完后更新。中途停下时，已经测完的图的结果也在。

## 船坞模式

用来收集 LevelOcr 读船坞卡片等级的数据。只截图、对比读法，不点任何卡片。

**设置**：「模式」选「船坞」，「船坞页数」填要读几页（1~100，每页 14 张卡片），「船坞筛选」选「可强化」或「无限制」，「船坞排序」选「保持」「升序」或「降序」。要读 1 位数、2 位数这些低等级，选「无限制」加「升序」。关卡和舰队的设置在这个模式下不用。

**测试逻辑**：

1. 从主界面进舰船列表（ドック）。
2. 「其他」筛选改成「船坞筛选」选的那项。「可强化」只剩还能强化的船，等级多在 70 上下；「无限制」不筛选，等级更杂。排序按等级；「船坞排序」不是「保持」时，用右上角筛选左边的排序按钮切成升序或降序。
3. 每页等卡片不再变化后，隔 1 秒截一张，共 5 张；每张的 14 格每格用三种读法各读一次。读 5 遍是为了看出单张截图的偶然误差。
4. 用滚动条翻到下一页，直到读够页数，或者滚动条到底。
5. 排序改回进来时的样子（读不出原来的排序时不改），筛选改回「无限制」，回主界面。中途出错停下时这两项都不会自动改回。

翻页后卡片不会对齐到固定的格子上，整体往下错开几十像素。每张截图先用第 1 页第一张卡的「Lv.」当模板，在每列卡片的整个等级裁图宽度里找「Lv.」（等级是右对齐的，位数越少「Lv.」越靠右，Lv.1 比 Lv.70 靠右 10 px），求出卡片往下错开多少，再把裁切的格子一起下移；报告开头的「Page N offset」是每张截图的下移像素，第 1 页应为 0。每页的整图也都存下来。滚到底时最后一页可能只滚动了不到一页，和上一页有重复的卡片，汇总里会重复计数。

**结果**也在 `log/level_ocr_test/<运行时间>/` 里：

| 文件 | 内容 |
| --- | --- |
| `report.txt` | 开头是服务器、分辨率、截图方式、筛选、排序（设置和进来时的排序，比如 `ascending (was Descending)`）、读了几页、每页的下移像素；然后每张截图一段，每格每种读法一行：模型原始输出、最终值、耗时；最后是每种读法读出等级的格数、耗时、5 张截图读数都一样的格数（`stable`），以及同一张截图上三种读法读数一致的格数 |
| `page_<页>_<第几张>.png` | 每张截图的整图 |
| `page_<页>_<第几张>_slot<格>.png` | 每张截图每格的等级裁图，格子从左上开始按行编号，0~6 是上排，7~13 是下排 |

船坞没有现场填的正确等级，报告里没有对错和准确率。要算准确率，先按裁图人工标注每格的正确等级，再用 `report.txt` 里的读数离线重算。三种读法读数不一致的格子最值得先看。

## 检测方案的评测（#28）

两段式第一遍的校验有两个漏洞：少读一位（Lv.125 读成 `'-25'`）能通过；有船的格子读成空串直接记 0。`detection.py` 实现了几种堵漏洞的检测方案，`evaluate.py` 在已有的日服数据上评测它们。这部分不用游戏，只读本机的截图和裁图。

```bash
docker run --rm -v "$PWD":/app/AzurLaneAutoScript -w /app/AzurLaneAutoScript alas:py37 \
  python -m module.level_ocr_test.evaluate --output log/level_ocr_test/detection.md
```

- 小数据集（#71）：默认只读小数据集，研究阶段不跑扰动，计时只读 1 遍（`--repeat` 默认 1，`--full` 时 20），一次约 10 分钟：读数约 3 分钟、计时约 5.5 分钟、扫参等约 1.5 分钟；加 `--full` 读全部 3542 格，只在最后定方案时做一次验证，`--perturb` 也只能跟 `--full` 一起用。小数据集是 `small.json` 里列的整张截图：25 张截图全部（侧边栏只在它们上计时）；还在比的读法（`whole` 和 #33 以后的方案，不算 master 和 #28 的早期方案）在原图上读错过的格子、测试里点名的格子，它们所在的整张截图；再从每个数据来源的其余截图里抽 10%（种子 71）。难格子要连整张截图一起收：一张截图的格子是一批送进模型的，单独读一格结果会变（暗色 Lv.104 整张读是 `101`，单独读是 `10`）。船坞的一张截图在 62 px 和 61 px 下一起进或一起不进。数据有变动时用 `python -m module.level_ocr_test.small` 重新生成，它会用全部读法在全量上读一遍，约 10 分钟。全量数据（截图和 `dataset.py` 列的各次运行）2026-12-17 备份在本机 `~/backups/level-ocr-data-20261217.tar.gz`。

- 数据：`dataset.py` 列出的 `collection/combat/level/captures/` 25 张截图（正确等级在 `levels.json`），和 `log/level_ocr_test/` 里 #23、#24 几次运行存下的裁图（正确等级在各自的 `report.txt`）。都不进仓库，换一台机器要先拷过来。
- 方案：都保留 `TwoPassLevelOcr.is_valid()` 作为基线，再各加一个检测部件；不通过的格子走 `locate_dot` 的第二遍。
  - `baseline`：只有基线。
  - `pixel_empty`：`is_occupied()` 看最后 8 列有没有近白的字，跟整段读是不是空串比。
  - `digit_count`：`count_digits()` 数 `.` 右边有几个字形，跟整段读出的位数比。
  - `cross_check`：整段读和第二遍的读数一致才通过，第二遍每格都跑。
  - `template`：`read_template()` 用数字模板读，跟整段读出的数字比。
  - `digit_count_crop`：校验同 `digit_count`；第二遍不从 `locate_dot` 找到的 `.` 右边裁，而是从 `count_digits()` 找到的第一位数字左边 1 px 裁，还是 LevelOcr 的灰度图、纯数字读。
  - `digit_count_crop_fallback`（#33）：同 `digit_count_crop`；第二遍找不到数字（`'?'`）、整段读又通过 `is_valid()` 时，改用整段读。这批数据上回退到的只有读成 `''` 的空位，结果跟 `digit_count_crop` 一样。
  - `digit_count_crop_text_fallback`（#33）：同 `digit_count_crop`；第二遍记 0、`count_digits()` 又找到了字时，改用整段读（按 `after_process`，不要求 `-`）。针对 #29 船坞暗色 Lv.104：整段读 `'104'` 没有 `-`，165 下只有 `4` 算字形，从它裁出来读成 `''`。读成 `'1'` 的空位 `count_digits()` 是 0，挡在外面。
  - `digit_count_crop_text_fallback_no_dash`（#38）：同 `digit_count_crop_text_fallback`，但整段读不要求有 `-`：经 `after_process` 得出 1~125 的等级、位数又等于 `count_digits()` 就通过。#29 船坞 61 px 的 350 格里有 327 格整段读读对了却没有 `-`（比如 `'120'`），原来都走第二遍；放宽后其中 272 格一遍通过，其余位数还是对不上（比如暗色 Lv.104）。少读一位的 `'-25'`、读成 `'1'` 的空位和暗色 Lv.104 都是位数对不上，还是挡下。报告最后一节「No-dash check, #38」跟 `digit_count_crop_text_fallback` 对比：各类别一遍通过的格数和其中读错的，这三种格子逐格的结果，以及两者等级不同的格子。只用 165 跑。
- 报告：各方案的最终准确率（按数据来源分）、错等级和记 0 的格数、按位数拆开的准确率、读一组格子的平均和最坏耗时（平均跟只整段读比，侧边栏或船坞有一个超过 2 倍就不入选）、各读法读错的格子、各检测部件逐格的判断对不对、各方案的校验对整段读读错的格子拦下了几个，最后按票里的规则选出胜者。
- #29 的侧边栏数据（每格都存了裁图）是单独的数据来源。
- 船坞数据：`dataset.py` 的 `DOCK_RUNS` 里列的运行，正确等级是人工对着裁图标的，存在运行文件夹的 `labels.json`（键 `page N`，值这一页 14 张卡的等级，先上排 7 张）。现在有 #29 的 `20261207_153749`（降序，Lv.103~125）和 #31 的 `20261208_225710`（升序：编队里的船排在最前，70~120，然后是 Lv.1、76、80~85；翻页会跳过卡，读到的 70 以下只有 Lv.1，账号里有没有 Lv.2~69 不知道）。#31 的裁图是跑完后从整图重新切的，见运行文件夹的 `recrop.txt`。
- 船坞裁剪（#35）：日服 `CARD_LEVEL_GRIDS` 是卡片 x 74~136，62 px；有的卡片带金色边框，框角从卡片 x 130（裁图第 56 列）进来，文字最右到第 55 列。62 px 时整段读和第二遍都把框角读成第 4 位（Lv.120 读成 `'1201'`、Lv.125 读成 `'-1251'`），`is_occupied()` 也看不到最后 8 列里的字。评测把每张卡读两遍：运行存下的 62 px，和裁到 `dataset.py` 的 `DOCK_LEVEL_WIDTH`（61 px，卡片 x 74~135）的，后者是单独的数据来源和类别 `#29 dock 61px` / `dock 61px`。改的是坐标，检测逻辑不变。报告最后一节「Dock crop, #35」把框角卡和暗色 Lv.104 在两种宽度下的整段读、`count_digits()`、第二遍和最终值分开列。运行中的船坞模式还是按 62 px 存裁图，窄的可以从它切出来。其他服的卡片框应该在同一位置，但没有数据：要等那边的船坞截图量过再定坐标。
- 参照（#32）：除了各方案，表里还有两个不做校验的参照：上游 master 的 LevelOcr（`master`，找 `L`）和只整段读（`whole`）。退役扫描现在就用 master 的 LevelOcr 读船坞卡片，所以船坞上也要有 master 的数字。两个参照都是一组格子一次模型调用，跟 LevelOcr 一样。
- 读错分两种，分开数：**错等级**（不是 0 也不是正确等级，空位读出等级也算），Alas 拿它判断升级，是真正的风险；**记 0**（有船的格子读成 0），Alas 当空位跳过检查，是安全失败。准确率再按侧边栏 / 船坞和正确等级的位数（空位、1 位、2 位、3 位）拆开。
- 耗时分侧边栏（25 张截图，每组 6 格）和船坞（每组 14 格）两张表，每张有平均每组耗时和最坏情况（每格都走第二遍），都跟只整段读比。
- 阈值（#34）：`thresholds.py` 里四种阈值，`detection.py` 的 `DETECTORS` 把它们配成检测部件（`count_digits()` 一个，`is_occupied()` 一个）：`fixed`（165 / 160，#34 之前的写法）、`otsu`（格子自己的 Otsu 阈值加一个偏移）、`relative`（格子最亮处的比例）、`otsu_clamped`（Otsu 阈值限制在一个下限和 165 / 160 之间）。`pixel_empty` 和 `digit_count_crop_text_fallback` 两个方案会用每种检测部件各跑一遍，表里记作 `方案@检测部件`；另外几个用 `count_digits()` 的方案（`digit_count`、`digit_count_crop`、`digit_count_crop_fallback`）#33 已经比下去了，只用 165 跑。报告最后一节「Thresholds, #34」：每种阈值只在调参集上扫一遍（#34 时调参集是 #28 的数据，`load_cells()` 的 402 格），报稳定区间（拿到最多格子对的最宽的一段取值，另一列看这一段里对的是不是同一批格子）和用的值（区间中点，`fixed` 保留 165 / 160）；再按数据来源列两个部件的逐格对错；最后单列三种格子：船坞暗色 Lv.104、读成 `'1'` 的空位（11 格）、#29 上 165 下有字但找不到 `.` 的空位（14 格）。
- 数字模板在 `digit_templates/`，是从那 25 张截图上切的。加 `--build-templates` 重新切。所以模板在这 25 张上是样本内，在 #23、#24 的裁图上才是样本外。
- 数据划分（#71，代替 #36 的划分）：`dataset.py` 的 `split_of()` 把小数据集里的截图分进调参集（`TUNING`），其余的都是 held-out（`HELD_OUT`），包括以后加的任何运行。研究阶段只读调参集，阈值和坐标也只在它上面扫；held-out 只在加 `--full` 做最终验证时读。报告开头的「Split」一行列出两边的格数和数据来源。
- 坐标（#36）：报告「Coordinates, #36」在调参集上逐个扫 `count_digits()` 的 `DOT_MAX_HEIGHT`、`DOT_MIN_TOP`，`is_occupied()` 的 `OCCUPIED_PIXELS`、`OCCUPIED_COLUMNS`，第二遍从第一位数字左边裁的 `CROP_MARGIN`，列法同「Thresholds, #34」；船坞裁剪宽度 `DOCK_LEVEL_WIDTH` 在船坞上扫 50~62 px，看 `digit_count_crop_text_fallback` 的最终值。侧边栏 grid 本身偏 1 px 看下面的平移扰动。
- 扰动（#36）：加 `--perturb`，`perturb.py` 把每格改一遍再用每种读法重读，共 17 档；加 `--full` 时每档约 5.5 分钟，全部约 1.5 小时；加 `--repeat 0` 可以不测耗时，省一个多小时（耗时见 #38 的报告）。
  - 亮度：每个像素每个通道加 ±15、30、45、60、75、90，截到 0~255。
  - 平移：裁图整体左右、上下各移 1 px，移进来的一列或一行复制边缘：运行只存了裁图，没有周围的像素。
  - 换背景：侧边栏每个有船的格子，按最暗通道当透明度（140 以下全是背景，180 以上全是字；数字是淡蓝、淡紫色，最暗通道多在 180~200，起初用 150~230 时数字半透明，整段读把 402 格里 314 格读成 0），把字贴到另一张截图的一个空位裁图上（空位跟这格在数据划分的同一边，调参集的格子不会带上 held-out 的像素），随机种子固定（`SEED`，36），每次跑结果一样。空位和船坞卡片不换。
  - 报告「Perturbations, #36」：每种读法在每档扰动下的错等级数和记 0 数。「Known failures, #36」：逐格跟不扰动时比：不扰动时不是错等级、扰动后是的格子算新错等级，记 0 同样。每种读法变暗、变亮各从多大幅度开始有新错等级或新记 0，平移和换背景各有几格；`master`、`whole`、`digit_count_crop_text_fallback` 和 `_no_dash` 在每档扰动下新错等级和新记 0 的格子。「Named slots by brightness」：读成 `'1'` 的 11 格空位、暗色 Lv.104（62 px 和 61 px）、14 格亮空位，亮度 -100~+100 每 1 一档，每格的 `count_digits()` 和整段读成对列出，再列两个方案的结果，结果相同的相邻幅度合成一行。「Fixed thresholds swept again」：165 / 160 在扰动后的调参集上重扫，看还在不在稳定区间里。
- 回退条件（#30）：两个回退方案在第二遍记 0 后什么时候改用整段读，#33 留给 #30 定。`detection.py` 的 `FALLBACK_CONDITIONS` 有三种：`text`（`count_digits()` 不是 0，方案现在的写法）、`digits`（不是 0 也不是 None，即找到了 `.` 而且右边有字形）、`occupied`（`is_occupied()` 认为有船）。校验和第二遍都一样，所以 `fallback_level()` 直接从方案的记录重算另外两种条件下的等级，不再调模型。报告「Fallback condition, #30」一节：每种条件下两个方案按类别的错等级 / 记 0，三种条件等级不同的格子（按来源、正确等级、读数、两个部件的输出归类）；加了 `--perturb` 时再列每档扰动下的错等级 / 记 0 和等级不同的格子。
- 扰动下的改法（#39）：`digit_count_crop_text_fallback_no_dash` 在扰动下有一批格子每张截图都错得一样。`detection.py` 的 `CHANGED_SCHEMES` 是在它上面各加几种改法的方案，名字里写了加的是哪几种，不改原方案：
  - `refined`：位数、第二遍的裁剪位置和回退条件改用 `refined_digit_runs()`。它在 `digit_runs()` 上加四条：文字基线以下的亮线不算字形（平移后露出来的下一张卡的框线）；`.` 的底要落在基线上（暗色 Lv.104 的 `4` 的横杠原来被当成 `.`）；船坞卡右上角的金框角不算数字；左右两半被拆开的数字（`0`、`6` 上下两头暗于 165）并成一位。这四条是看着船坞卡定的，船坞全在 held-out 里，没有调参集。
  - `suffix`：第二遍的读数是整段读的后半截（`'125'` 和 `'25'`）、整段读又只有数字（前面最多一个 `-`）时，用整段读。针对开头的 `1` 暗于 165：`count_digits()` 数不到它，第二遍又从它右边裁，两边一起少一位。
  - `veto`：第二遍读出的位数比数到的少，记 0。针对两遍都少读同一位（船坞 Lv.76 暗 15 后两遍都读成 `'6'`）。
  - `digits`：回退条件用 `FALLBACK_DIGITS`，找不到 `.` 的格子不回退到整段读。
  - 报告最后一节「Changes, #39」：原方案和这几个方案并排，不扰动时、可能遇到的几档扰动（-15、+15、+30、平移 1 px）合计、全部扰动合计的错等级 / 记 0，以及不扰动时等级跟原方案不同的格子。准确率、耗时在前面各节里，跟其他方案列在一起。
- 船坞的数字模板（#40）：`no_dash_refined_veto` 在船坞上还会把一些卡记 0（62 px 时两遍都把金框角读成第 4 位的卡，和 `veto` 记 0 的卡）。`detection.py` 的 `CHANGED_SCHEMES` 里有两个在它上面加数字模板的方案，只改船坞卡的读数，侧边栏跟 `no_dash_refined_veto` 逐格相同：
  - `no_dash_refined_veto_template`（补救）：方案记 0 的卡，模板读出等级、位数又等于 `count_refined_digits()` 时，用模板的等级。
  - `no_dash_refined_veto_template_check`（补救 + 核对）：在补救之上，方案读出的等级跟模板读出的不一致时记 0。模板没读出等级时两个方案都不改读数。
  - 模板：`build_dock_templates()` 用 `refined_digit_runs()` 从不扰动的 62 px 船坞卡（`load_dock()`）上切字形，每个数字取灰度字形的平均，不存文件，每次评测现切。`read_dock_template()` 把每段字形跟各数字的模板算归一化相关，字形上下左右各挪 1 px 取最高分。只用 165 以上的像素做模板时，一张 Lv.105 的 `0` 顶上断开，8 张裁图读成 `'195'`，所以用灰度。
  - 留出：读一张截图时用 `DockTemplates.without()`，模板不含这张截图切出的字形，61 px 和扰动后的同一张截图也一样。同一页的另外 4 张截图里还是同一批卡，所以模板见过每张卡，数字偏乐观。`9` 只有 5 个字形，`3`、`4` 各不到 50 个。
  - 报告的「Dock templates, #40」一节：选定的读法、`no_dash_refined_veto` 和这两个方案并排，不扰动时按来源和位数拆开的读对 / 错等级 / 记 0；加了 `--perturb` 时再列每档扰动和合计的错等级 / 记 0，比选定的读法多出错等级的格子（哪些卡、模板各位的得分），以及暗色 Lv.104 在不扰动、亮度 -15 和左移 1 px 下的读数。耗时在前面的「Time per group」里。
- 模板的最低分（#41）：亮度 -30 及更暗时，模板会在 165 下切碎的字形上读出位数对得上的数字，把 `no_dash_refined_veto` 记 0 的卡变成错等级（#31 船坞的 Lv.76 读成 41 或 81，`7` 的那段对 `4` 只有 0.48 分）。`CHANGED_SCHEMES` 里再加两个方案，各是 #40 的一个方案加最低分：
  - `no_dash_refined_veto_template_min`（补救）和 `no_dash_refined_veto_template_check_min`（补救 + 核对）。
  - 一位的得分是这段字形对 10 张模板的最高分，一个读数的最低分是各位得分里最小的（`TemplateReading.min_score`）。最低分低于 `TEMPLATE_MIN_SCORE`（0.65）时模板算没读出：补救不采用，核对不拿它否决。等于 0.65 算读出。模板、留出、补救和核对的规则都跟 #40 一样。
  - 0.65 是在这批船坞卡上看出来的，模板和评测也用这批卡，数字偏乐观。
  - 报告的「Dock templates, #40」一节里六个读法并排；最后一节「Lowest template score, #41」：每档扰动下新方案跟 #40 对应方案相比读对少了 / 多了、错等级少了 / 多了多少格，不扰动和可能遇到的几档里少读对的格子（模板各位的得分），亮度 -30 下 #40 多出错等级的卡各读成什么，以及最低分取 0.55、0.60、0.65、0.70、0.75 时读对的模板读数保留多少、读错的剩多少。亮度 -30 那张表和各档扰动的数要加 `--perturb`，不加时只有不扰动的一行。
- 单遍读法（#71）：`readings.py` 的 `SinglePassLevelOcr`，表里叫 `single_pass`。跟 `whole` 一样整段读一遍 `LV.125`，只把预处理换成 `Ocr` 自带的 `extract_letters()`（字色白、threshold `SINGLE_PASS_THRESHOLD`），没有第二遍，也没有模板。它跟 `master`、`whole` 一样是参照，不参加「Winner」一节的选择。
  - 报告最后一节「Single pass, #71」：`master`、`whole`、现在 PR 的读法（`no_dash_refined_veto_template_min`）和 `single_pass` 并排；再用 `azur_lane_jp` 在每个 threshold（`SINGLE_PASS_THRESHOLDS`）下读一遍，列出错等级、记 0、稳定区间、空位读出了什么、读错的每一格；最后换 `azur_lane` 同样读一遍，裁图是日服字体，只作其他服的参考。算稳定区间时不算 62 px 的船坞，PR 裁的是 61 px。
  - `small.py` 选难格子时不看这个读法，小数据集不变。

```bash
docker run --rm -v "$PWD":/app/AzurLaneAutoScript -w /app/AzurLaneAutoScript alas:py37 \
  python -m module.level_ocr_test.evaluate --perturb --repeat 0 --output log/level_ocr_test/detection_36.md
```
