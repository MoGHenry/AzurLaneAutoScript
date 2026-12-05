# Coding standards: all code

Judgement calls for any code a PR to upstream, `LmeSzinc/AzurLaneAutoScript`, adds or changes. Upstream writes none of these down: each entry is what its reviewers asked for in pull requests from 2023-12 to 2026-12, or what its maintainers did in their own commits, with the links. Read [pull-requests.md](pull-requests.md) for the PR itself, [game-interaction.md](game-interaction.md) for code that taps or waits on the game, and [recognition.md](recognition.md) for OCR, templates and assets.

Upstream's code is hand-written and in places departs from general Python practice: star imports, shared mutable class attributes, logic copied per server. A habit that only old code shows, and no reviewer asked for, is not a rule here: new code may leave it out, unless the lines around it would read oddly without it. A habit reviewers enforce is a rule even where general practice says otherwise; the entry says so.

### A fix stays in the module that has the problem

A change to shared or low-level code (`Button`, `appear`, `info_bar_count`, `is_in_map`, a generic GUI helper, a global threshold) reaches every task that calls it, and the maintainers have to test all of them. Reviewers refuse such changes for a local problem, and close the PR when the change stays: "只修复你遇到的问题，不要轻易改底层除非你知道你在做什么" ("only fix the problem you hit; don't casually change the low-level code unless you know what you're doing"). Fix it in the subclass, the task or the asset that misbehaves.

Source: [#3244](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3244), [#3906](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3906), [#5027](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5027), [#5040](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5040), [#5433](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5433), [#4384](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4384), [#4078](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4078), [#4202](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4202), [#4253](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4253); commit `1d5d461b5`, which reverted a JP fix made in the shared `Digit` classes.

### A change for one server is gated to that server, and the others stay byte-identical

Only the server that was tested should change: CN, EN and TW players run the same code, and a PR from a JP player cannot show that their branch still works. Import the module, `import module.config.server as server`, never the name (`module/config/server.py` L1–4 says why). Methods on a `ModuleBase` subclass branch with `@Config.when(SERVER='jp')`, `SERVER=None` last; OCR classes and module-level constants, which have no `self.config`, branch with `if server.server != 'jp':`, the existing code first and untouched. `@Config.when` needs a globally unique function name, so with many variants an inline `if` is preferred.

Source: [#4269](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4269#discussion_r1795516317) ("需要按服务器区分", "needs to be split by server"), [#3563](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3563#discussion_r1531730270); `module/combat/level.py` (`_lv_grid`, `LevelOcr.pre_process`), `module/retire/dock.py` L25–30.

### Fix the cause, not the symptom

A retry, a longer wait or a few more clicks that make the failure rarer are refused: "这没有真正的解决问题，是逃避问题" ("this doesn't really solve the problem, it avoids it"). The PR names what went wrong, from the log or the screenshot, and changes that. Read what the original code does and what its log said first: "先看一下原来代码在干什么和原来运行log是什么吧".

Source: [#5063](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5063#discussion_r2296147908), [#6005](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6005), [#6001](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6001), [#4384](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4384).

### Reuse what exists; never a second copy

A helper, a cached property, an OCR object or a buy flow that already exists is called, not rewritten beside it: "这里已经有这个缓存属性了，不要另起炉灶" ("there's already a cached property for this, don't build your own"). Logic used four times becomes one function. Look for a sibling class that solved the same problem, such as `MeowfficerLevelOcr` for a level with `LV` in front, before writing a new approach.

Source: [#3520](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3520#discussion_r1515800484), [#3660](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3660#discussion_r1573764824), [#5821](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5821#discussion_r3596965849), [#4946](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4946), [#5161](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5161#discussion_r2421134279), [#6105](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6105#discussion_r4453629685), [#5176](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5176#issuecomment-3351614241).

### Branches are written out, not packed into one expression

Alas favours explicit `if`/`else` that a log line can be traced through over compact expressions, lambdas and functional style: "展开写，不差这点行数" ("write it out; a few extra lines don't matter"); "考虑到 Alas 整体风格并不是函数式编程，用 lambda 并不是特别好". Conditions are written in the positive form, and a branch over a setting handles each of its values, with a warning in the last `else`. Index loops (`for i in range(len(x))`) are refused too. This departs from guides that favour concise Python.

Source: [#3897](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3897#discussion_r1647839086), [#3974](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3974#discussion_r1669613259), [#3086](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3086#discussion_r1447305677), [#3786](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3786#discussion_r1623491499).

### Python 3.7, and no new dependency

Alas ships its own Python 3.7 and the versions `requirements.txt` pins (numpy 1.16): no newer syntax or library, no new package. Use Alas's own `cached_property` from `module.base.decorator`, `ctypes` rather than pywin32, `psutil` for processes, and commands as `list[str]` with exception handling. Keep imports local and few.

Source: [#6199](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6199), [#3867](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3867#discussion_r1638779365), [#5658](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5658), [#6105](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6105#discussion_r4438908812), [#6219](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6219#discussion_r4787620384), [#4376](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4376).

### Generated files come from their generator

`assets.py` comes from `python -m dev_tools.button_extract`, and `args.json`, `menu.json`, `config_generated.py` and the i18n files from `python -m module.config.config_updater`. A hand edit is lost at the next run and is refused in review: "自动生成的文件不应该被手动修改". Edit the source (the asset image, the YAML), run the generator, and commit its output with the change.

Source: [#4271](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4271), [#4985](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4985), [#3360](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3360), [#4564](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4564#discussion_r1944839299), [#4191](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4191).

### As few user settings as possible

Each setting is one more thing every user reads and the maintainers translate and support. An internal value is hard-coded; a feature that is good to have is on by default; an option's name says what it does, without help text. A new setting, when one is needed, follows the wiki's GUI-option page and comes with every language's translation.

Source: [#3144](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3144#discussion_r1333487009), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837), [#3786](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3786#discussion_r1623371671), [#4967](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4967#discussion_r2222668915), [#5044](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5044#issuecomment-3353550497), [#6089](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6089), [#4267](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4267#discussion_r1795513011), [#3520](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3520#discussion_r1515805486).

### Settings are read in one place and passed to the code that acts

A function that operates the game takes what it needs as parameters and does not read `self.config`; one function reads the settings and the screen and decides, another carries the decision out, and `run()` chains them. That keeps the operation reusable and testable.

Source: [#4957](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4957#discussion_r2203813191), [#5310](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5310#issuecomment-3536653183), [#5659](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5659#discussion_r3217156819).

### Errors: custom exception classes, outer retries, and nothing real in `except`

A failure the scheduler should act on raises a class from `module/exception.py`, or a subclass of one, not a magic string; `ScriptError` is for a developer's wrong call, not a timeout. A retry wraps the call in an outer loop that catches that class. An `except` block only logs and re-raises with a bare `raise`; work there can fail again inside the handler. Parsing that can fail (`int()`, indexing, `re.search().group()`) is guarded, and a bad input is logged and skipped.

Source: [#3867](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3867#discussion_r1638776753), [#5598](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5598#discussion_r3503098546), [#5659](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5659#discussion_r3217194392), [#3930](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3930#discussion_r1655294464), [#5660](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5660#discussion_r3217121004), [#4967](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4967#discussion_r2222640733).

### Logs record decisions, in Alas's logger

`logger.attr(NAME, value)` for a value read from the screen, `logger.info` for a decision, `logger.warning` for an unexpected value the code survives, `logger.hr` for a section. No `print`, and no local path in a log, since users paste logs into issues. An OCR class does not log its own result: `Ocr.ocr` already does.

Source: [#3660](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3660#discussion_r1573764824), [#4318](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4318#discussion_r1815459419), [#3714](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3714#discussion_r1587105469), [#4840](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4840#discussion_r2109863798); `module/ocr/ocr.py` `Ocr.ocr`.

### Comments are English and say why, with the numbers measured

A comment states the cause observed on the screen, with the pixel values or the OCR output that showed it, such as `# The background is semi-transparent. It turns (0, 0, 0) to (33, 65, 115)`. Docstrings use the `Args:` / `Returns:` form with the type in parentheses. Names follow the game and the code around them: an in-game name, not an abbreviation, and no name the map classes already use for something else. Reviewers flag typos.

Source: `module/combat/level.py` L109–127, `module/retire/scanner.py` L36–37, `module/dorm/dorm.py` L27–34 (commit `6bf460a77`); [#5837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5837), [#3658](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3658#discussion_r1572299825), [#3144](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3144#discussion_r1333487696).
