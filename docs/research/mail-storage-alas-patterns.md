# Alas patterns for a one-shot task, failure notification and text input

Research for MoGHenry/AzurLaneAutoScript#45 (map #43, the fork-only `MailStorage` task).
All citations are to upstream/master at `8125e6f11`.

## 1. How a one-shot task disables itself, and how that is persisted

### The pattern

Set the bound `Scheduler_Enable` to `False`, then end the task with `self.config.task_stop()`:

- `module/guild/guild_reward.py:19-21`: nothing enabled, so `Scheduler_Enable = False` then `task_stop()`.
- `module/shipyard/shipyard_reward.py:224-226`, `module/dorm/dorm.py:632-635`, `module/sos/sos.py:205-207`, `module/meowfficer/meowfficer.py:40`, `module/raid/daily.py:30`: same two lines.
- `module/campaign/run.py:73,83,104`: stop conditions set `Scheduler_Enable = False` and `return True` instead of raising, and also send a OnePush message (section 2).
- `module/handler/fast_forward.py:482,484`, `module/coalition/coalition.py:110`, `module/campaign/gems_farming.py:676`: set it and fall through / `break`.

`task_stop()` raises `TaskEnd` (`module/config/config.py:590-601`, class at `:20`); `AzurLaneAutoScript.run` catches it and returns `True`, a success (`alas.py:71-72`). A plain `return` from the task method is also a success (`alas.py:69-70`).

### Why `Scheduler_Enable` means "this task's" Enable

`AzurLaneConfig.bind` builds `func_list = [General, Alas, <task>, ...]` (`module/config/config.py:135-164`) and binds each `<group>.<arg>` to the first task that has it (`:165-178`). `General` and `Alas` have no `Scheduler` group (`module/config/argument/task.yaml:11-21`), so `Scheduler_Enable` binds to `<task>.Scheduler.Enable` of the running task.

### How it is persisted

- `AzurLaneConfig.__setattr__` puts a bound attribute into `self.modified[path]` and, with `auto_update` on (the default, `config.py:88`), calls `update()` right away (`config.py:67-74`).
- `update()` = `load()` + `config_override()` + `bind()` + `save()` (`config.py:279-283`); `save()` deep-sets every modified path into `self.data` and writes `./config/<name>.json` (`config.py:265-277`).
- So the change is on disk the moment the attribute is assigned, before `task_stop()`. After a successful task the loop drops the cached config and reloads it (`alas.py:613-615`); `get_next_task` skips any task whose `Scheduler.Enable` is false (`config.py:215-217`).
- The GUI shows the unticked box the next time it reads the file. To run the task again, the user ticks Enable; the default `NextRun` is `2020-01-01 00:00:00` (`module/config/argument/argument.yaml:12`), so a fresh task is due at once.

## 2. Failing mid-way the Alas way

### What `alas.py` does with each exception (`AzurLaneAutoScript.run`, `alas.py:65-133`)

| Exception (all in `module/exception.py`) | Handling | Notification | Alas keeps running? |
|---|---|---|---|
| `TaskEnd` (`config.py:20`) | `return True` (`:71-72`) | none | yes |
| `GameNotRunningError` | `task_call('Restart')`, `return False` (`:73-76`) | none | yes |
| `GameStuckError`, `GameTooManyClickError` | save error log, `task_call('Restart')`, sleep 10 s, `return False` (`:77-84`) | none | yes |
| `GameBugError` | same as stuck (`:85-92`) | none | yes |
| `GamePageUnknownError` | checks server; if server is up: error log, notify, `exit(1)`; else wait (`:93-107`) | `Alas <name> crashed` / `GamePageUnknownError` | no if server is up |
| `ScriptError` | notify, `exit(1)` (`:108-116`) | `... crashed` / `ScriptError` | no |
| `RequestHumanTakeover` (and subclass `HardNotSatisfied`) | notify, `exit(1)` (`:117-124`) | `... crashed` / `RequestHumanTakeover` | no |
| any other `Exception` | error log, notify, `exit(1)` (`:125-133`) | `... crashed` / `Exception occured` | no |

In the loop (`alas.py:553-622`), a `False` return counts a failure for the task; at 3 in a row Alas sends `RequestHumanTakeover` + `Task <task> failed 3 or more times.` and exits (`:595-611`). Otherwise, with `Error.HandleError` on (default `true`, `argument.yaml:85`), it reloads config and continues (`:616-620`); with it off, the loop breaks (`:621-622`).

`handle_notify(config_str, title=..., content=...)` (`module/notify/__init__.py:1-4`, `module/notify/notify.py:14-`) parses `Error_OnePushConfig` (default `'provider: null'`, `argument.yaml:87-90`) and returns `False` without sending when no provider is set (`notify.py:23-26`). `save_error_log()` (`alas.py:135-163`) saves the last screenshots and log to `./log/error/<ms>/` when `Error.SaveError` is on.

Device-level retries end the same way: `Uiautomator2`'s `@retry` gives up after `RETRY_TRIES = 5` with `raise RequestHumanTakeover` (`module/device/method/uiautomator_2.py:98-99`, `module/device/method/utils.py:55`).

### Two precedents a task can follow

1. **Disable, notify, keep Alas running** (`module/campaign/run.py:70-79`, also `:81-89`, `:102-110`): `self.config.Scheduler_Enable = False`, then
   `handle_notify(self.config.Error_OnePushConfig, title=f"Alas <{self.config.config_name}> campaign finished", content=...)`, then return. The task ends as a success, other tasks keep running, and the title is the task's own. This is the only place outside `alas.py` that calls `handle_notify`.
2. **Raise `RequestHumanTakeover`** (e.g. `module/os/tasks/meowfficer_farming.py:68` with a message, `module/campaign/run.py:53`, `module/commission/commission.py:601`): Alas logs `Request human takeover`, sends `Alas <name> crashed` / `RequestHumanTakeover`, and **the whole Alas process exits**, so no other task runs until someone restarts it. A `Scheduler_Enable = False` set before the raise is already on disk (section 1), so after a restart the task does not run again.

### Returning to the main page

No exception handler in `alas.py` navigates. Tasks go back themselves before ending: `self.ui_goto(page_main)` (`module/guild/guild_reward.py:37`) or `self.ui_goto_main()` (`module/ui/ui.py:303`); `ui_ensure(page)` at `module/ui/ui.py:284`. The recoverable errors (`GameStuckError`, `GameNotRunningError`, `GameBugError`) call `Restart`, which relaunches the game to its main page.

So a "fail, go home, disable, notify" path is: `ui_goto_main()` (or `ui_goto(page_main)`), `Scheduler_Enable = False`, then either `handle_notify(...)` + return (Alas continues) or `raise RequestHumanTakeover` (Alas stops, standard "crashed" message). The self-hosted instance's OnePush is set to Server酱, so either reaches Henry (fork `CONTEXT.md`, "Self-hosted Alas").

## 3. Adding a task with its own Scheduler under the `Alas` menu after `Restart`

Pattern from upstream's commit `09caf9704` ("Add: [EN] Private Quarters support"), which added one task with a Scheduler and its own group.

Hand-edited files:

1. `module/config/argument/task.yaml`: the `Alas` menu is lines 7-23; `Restart` is `:22-23`. Add after it:
   ```yaml
       MailStorage:
         - Scheduler
         - MailStorage
   ```
   Do not name the group `Storage`: the generator appends a `Storage` group to every task (`module/config/config_updater.py:180-185`).
2. `module/config/argument/argument.yaml`: the group and its arguments, e.g. an int is written plain (`Shipyard.BuyAmount: 2`, `argument.yaml:588`), a choice as `value` + `option` (`:582-587`). `Scheduler` is shared and needs no edit (`argument.yaml:7-22`: `Enable` checkbox default `false`, `NextRun 2020-01-01`, `FailureInterval 120`).
3. `module/config/argument/override.yaml` (optional): fixed non-editable values, e.g. `PrivateQuarters.Scheduler.SuccessInterval/FailureInterval/ServerUpdate` in `09caf9704`. A plain override is hidden in the GUI (`config_updater.py:220-236`). `Restart` locks `Enable` with `type: state` (`override.yaml:7-16`); a one-shot task wants the normal checkbox, so it does not copy that.
4. `module/config/argument/default.yaml` (optional): defaults that differ from `argument.yaml`, checked for type and option (`config_updater.py:192-219`).
5. `module/config/config_manual.py:11-36` `SCHEDULER_PRIORITY`: **required**. `get_next_task` passes pending and waiting tasks through `Filter.apply` (`config.py:225-230`), which only outputs objects matching an entry in the list (`module/base/filter.py:60-80`), so a task missing here never runs. `09caf9704` added `> PrivateQuarters`.
6. `alas.py`: a method named the snake_case of the task, since the loop calls `self.run(inflection.underscore(task))` (`alas.py:591`) and `run` does `self.__getattribute__(command)()` (`:69`). Pattern (`alas.py:244-246`):
   ```python
   def mail_storage(self):
       from module.mail.storage import MailStorage   # path is the spec's choice
       MailStorage(config=self.config, device=self.device).run()
   ```
7. `module/config/i18n/{zh-CN,en-US,ja-JP,zh-TW}.json`: after generation, replace the placeholders under `Task.MailStorage` and `MailStorage.*` with text. The generator keeps existing translations and fills missing keys with their key path (`config_updater.py:278-296`); `Task.Restart` reads `重启设置` (`zh-CN.json:49-52`).

Regenerate, from the repo root (on Python 3.7, i.e. the `alas:py37` image):

```
python -m module.config.config_updater
```

`__main__` (`config_updater.py:890-909`) chdirs to the root, runs `ConfigGenerator().generate()` (`:587-600`) and updates `config/template.json`. It rewrites `module/config/argument/args.json`, `module/config/argument/menu.json`, `module/config/config_generated.py` (adds `MailStorage_*` attributes), the four i18n files, `config/template.json` and the `config/deploy.*.yaml` templates. Commit the generated files with the change, as `09caf9704` did (args.json, menu.json, config_generated.py, template.json, i18n).

GUI: nothing else. `module/webui/app.py:106-107` reads `menu.json` and `args.json`; `alas_set_menu` lists each menu's tasks with `Task.<task>.name` (`app.py:246-265`) and `alas_set_group` renders `ALAS_ARGS[task]` groups (`app.py:290-311`). Existing user configs gain the new task on next read: `ConfigUpdater.config_update` fills every arg in `args.json` from defaults when missing (`config_updater.py:680-699`).

Fork note: the generated files (args.json, config_generated.py, i18n, template.json, menu.json) change whenever upstream adds an argument, so a fork-only task in them is a merge-conflict point on each upstream merge; regenerating after the merge resolves them.

## 4. `input_text` in `module/device/input.py`

**Upstream, not fork-only**: added by `cdf11edee` "Add: device input backends" (guoh064), the only commit on `git log upstream/master -- module/device/input.py`. `Device` mixes it in (`module/device/device.py:17,65`).

Dispatch (`module/device/input.py:6-13`): `_use_fastinput` is true when `Emulator_ControlMethod in AppControl._app_u2_family`, which is `['uiautomator2', 'minitouch', 'scrcpy', 'MaaTouch', 'nemu_ipc']` (`module/device/app_control.py:14`).

| ControlMethod | `input_text` path |
|---|---|
| `uiautomator2`, `minitouch`, `MaaTouch` (also `scrcpy`, `nemu_ipc`) | `input_text_fastinput_ime` |
| `ADB`, `Hermit` | `input_text_adb` |

The fork's self-hosted Alas uses `ControlMethod: MaaTouch` (its `config/alas.json`, copied from the hosted Alas), so it takes the **FastInputIME** path. `ensure_clipboard` / `get_clipboard` follow the same switch (`input.py:21-30`); `is_keyboard_shown` always uses adb `dumpsys input_method` (`input.py:15-19`).

`input_text_fastinput_ime(text, button)` (`module/device/method/fastinput_ime.py:88-124`, `@retry`): taps `button`, waits up to 20 s for the FastInputIME keyboard, switching the IME with `u2.set_fastinput_ime(True)` and, if that fails, ticking it in Android's input-method settings (`:34-39`, `:41-86`); then broadcasts `ADB_SET_TEXT` (base64 UTF-8, replaces the field's text) and `ADB_EDITOR_CODE 6` (submit). Any text is allowed. On BlueStacks Air it turns on `show_ime_with_hard_keyboard` (`:13-27`).

`input_text_adb(text, button)` (`module/device/method/adb_input.py:30-63`, `@retry`): printable ASCII only, else `RequestHumanTakeover` (`:33-35`); taps `button` until a focused `EditText` shows up in the adb hierarchy (10 s), deletes its text with key events, sends `input text`, then `KEYCODE_ENTER`, then `KEYCODE_BACK` until the keyboard is gone (5 s).

Both replace the field's whole content and submit it. Failures raise `OSError`, which `@retry` retries 5 times and then turns into `RequestHumanTakeover` (`module/device/method/uiautomator_2.py:98-99`), i.e. Alas's crash notification and exit (section 2).

Callers: one in production, `module/equipment/equipment_code.py:119-131` (`_code_input`):

```python
self.device.input_text(code, EQUIPMENT_CODE_TEXTBOX)
for _ in self.loop(timeout=10, skip_first=False):
    if self.device.is_keyboard_shown():
        continue
    if self.is_code_preview_loaded():
        return True
    if self.appear_then_click(EQUIPMENT_CODE_ENTER, offset=(5, 5), interval=3):
        continue
else:
    logger.warning("Equipment code load failed")
    return False
```

It passes the textbox `Button` (tapped by `input_text` itself), waits for the keyboard to close, then checks the game's result and retries the whole input up to 5 times in `_code_apply` (`:147-161`). Tests: `tests/device/test_input.py` (dispatch per ControlMethod), `tests/device/test_adb_input.py`, `tests/equipment/test_equipment_code.py`.
