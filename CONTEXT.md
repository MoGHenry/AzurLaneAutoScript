# Alas fork context

What this fork has learnt about testing Alas, and the words it uses for it. Read the section your branch needs; `CLAUDE.md` points here.

## Language

**Cloud phone** (云手机):
Henry's 星界云 Android instance running the JP client, reached over public adb. The only device sessions test on.
_Avoid_: emulator, device (when this one is meant)

**Hosted Alas** (托管 Alas):
The Alas instance 星界云 runs for the cloud phone, from its own network. It tracks upstream `master` and offers no repository or branch setting, so it cannot run this fork's code.

**Self-hosted Alas** (自建 Alas):
The Alas Henry runs day to day: a Docker container on this desktop, connected to the cloud phone over adb, its GUI at `alas.moghenry.com` behind Cloudflare Access. It runs the fork's **deploy branch**, so fixes run before upstream merges them. It and the hosted Alas never run at once.
_Avoid_: Docker Alas

**Deploy branch**:
The fork branch `deploy`, which the self-hosted Alas updates from: `upstream/master` with Henry's open upstream PRs merged in, rebuilt daily. A PR closed unmerged stays until Henry keeps or drops it (ADR-0001).

**Keep list** (保留清单):
The upstream PRs closed unmerged that the deploy branch still carries, one number a line, in a local file never committed. A PR goes on it when upstream closes it; it leaves when Henry drops it.

**Smoke test**:
One run of `scripts/smoke-ingame.sh`: connect, time screenshots, recognise the page, and optionally go to one page and back.

## Deploy branch

`scripts/rebuild-deploy.sh` rebuilds `deploy` from the shared checkout; its header says how it decides. A systemd user timer runs it at 05:00, or at the next boot when the desktop was off then; `scripts/install-deploy-timer.sh` installs it, once per machine.

- **Rebuild now**, say for a PR just opened: `systemctl --user start alas-deploy-rebuild.service`, then `journalctl --user -u alas-deploy-rebuild.service -n 50` for what it did.
- **Drop a kept PR** when Henry says so: delete its line from `.claude/deploy-keep.local.txt` in the shared checkout, and rebuild. Keeping it needs nothing.
- A conflict gives up the whole rebuild and leaves `deploy` as it was; WeChat names the PR. Fix it on the PR's branch, then rebuild.

Notifications go through `scripts/notify.sh`, to WeChat by Server酱: its SendKey is in `.claude/notify.local.env`, untracked, and each message is also logged to `~/.local/state/alas-fork/notify.log`.

## Self-hosted Alas

The container `alas-selfhost`, from `selfhost/compose.yaml`, runs the `alas:py37` image's GUI on `~/alas-selfhost`, a clone of the fork's `deploy` branch of its own: never a worktree, since Alas resets it hard on each update. `scripts/install-selfhost.sh` clones it, writes its `config/deploy.yaml` and starts the container; its header says what it sets. Rerun it to put those settings back, or after the compose file changes.

- **GUI**: `http://127.0.0.1:22267` on this desktop only. Its password is in `.claude/selfhost.local.env` in the shared checkout, untracked: Henry's own, `ALAS_PASSWORD_HENRY`, or else the generated `ALAS_PASSWORD`.
- **From outside**: `https://alas.moghenry.com`, through the Cloudflare named tunnel `alas-selfhost`, which the container `alas-tunnel` runs: the compose file's `tunnel` profile, which the install script starts when `.claude/selfhost.local.env` holds the tunnel's `TUNNEL_TOKEN`. The tunnel is managed in Cloudflare, not in this repo: its route, `alas.moghenry.com` to `http://alas:22267`, and the hostname's DNS record are set there. In front of it is the Cloudflare Access application `alas-selfhost`: only Henry's email gets in, by a one-time code mailed to it, for 24 hours.
- **The tunnel's state**: `docker ps --filter name=alas-tunnel`, and `docker logs alas-tunnel 2>&1 | grep 'Registered tunnel connection'`, one line per connection to Cloudflare; in the Cloudflare dashboard, Networking → Tunnels shows `alas-selfhost` as healthy, and Zero Trust → Access → Applications holds its login. From anywhere, `curl -sI https://alas.moghenry.com` answers a redirect to the Access login, never the GUI itself. A leaked token is replaced with **Rotate token** on the tunnel's page; the new one goes in the env file, and the install script runs again.
- **Updates**: Alas checks `deploy` every 5 minutes and restarts onto it at 05:30 desktop time, after the 05:00 rebuild. It resets hard onto the force-pushed branch; a rebuild that only drops commits, with no new ones, looks like no update to it until the next one.
- **The device**: the cloud phone's adb serial goes in the Alas instance's `Emulator.Serial` setting, in `~/alas-selfhost/config/<instance>.json`, which upstream's `.gitignore` keeps out of the checkout's git, as it does `config/deploy.yaml` and its password. The container runs its own adb, from this desktop's IP.
- **Smoke test on it**, its Alas idle (`scripts/selfhost.sh status`) and the hosted Alas stopped: `docker exec -i alas-selfhost bash -c 'adb connect "$0" >/dev/null && python - "$0" uiautomator2 5' <serial> <scripts/smoke_ingame.py`, then `docker exec alas-selfhost rm config/smoke.json`, or the GUI lists `smoke` as an instance.
- The container runs as root, so Alas's own writes in `~/alas-selfhost` are root-owned, `config/deploy.yaml` among them; the script chowns `config/` back before writing it.
- **Stop, start, status**: `scripts/selfhost.sh stop|start|status`, from the shared checkout, for a session's in-game test; "In-game testing" says when, its header how it decides.
- **Health check**: `scripts/health-check.sh`, every 10 minutes by a systemd user timer that `scripts/install-health-timer.sh` installs, once per machine. It checks that the public IP is still the whitelisted one, that the container's adb reaches the cloud phone, that the container runs and that the GUI answers, and sends WeChat once when one goes wrong and once when it comes right; its header says which checks it skips when. It reads `WHITELIST_IP=` and `ADB_SERIAL=` from `.claude/selfhost.local.env`: when Henry whitelists a new IP, change `WHITELIST_IP` there too. What it last told him is in `~/.local/state/alas-fork/health.state`. `scripts/selfhost.sh` stops and starts the timer with the container; before stopping the container any other way, `systemctl --user stop alas-health-check.timer`, and start it again after; `journalctl --user -u alas-health-check.service` shows its runs.
- **External watchdog**: the Cloudflare Worker `alas-watchdog`, from `selfhost/watchdog/`, runs every hour on the hour, outside this desktop, so it speaks when the desktop is off or offline and the health check with it. It asks the Cloudflare API whether the tunnel `alas-selfhost` has connections, and sends WeChat once when it has none and once when it has them again. A status it cannot read, most often an expired `CF_API_TOKEN`, sends no WeChat: it files one issue on the fork, and closes it once it reads again. Its header in `src/index.js` lists the secrets, set with `npx wrangler@4 secret put <name>` from that directory; none is in the repo. Its state is in the KV namespace `alas-watchdog-state`, its runs under the Worker's Observability → Logs in the dashboard. Tests: `node --test selfhost/watchdog/watchdog.test.js`. Deploy: `npx wrangler@4 deploy` from that directory.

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

**After.** Bring the game back to 主界面, then `scripts/selfhost.sh start`: it starts the container and the health check, and tells Henry. An instance's scheduler runs again only if `config/deploy.yaml`'s `Run` names it; when it ran before the stop and `Run` does not, the WeChat message asks Henry to start it in the GUI. Leave the hosted Alas stopped: Henry restarts it himself, if he had it running.

**The device** (these change; check with Henry when one fails):

- Its adb address and this machine's whitelisted IP are in `.claude/device.local.md`, untracked, since this fork is public, and again as `ADB_SERIAL=` and `WHITELIST_IP=` in `.claude/selfhost.local.env`, for the health check. adb accepts only whitelisted IPs: a refused connection means a new IP for Henry to whitelist.
- `devrec.sh` runs adb on this machine (`ADB=<path>/adb`), Google's platform-tools; that file says where it is. The container ships its own.
- JP maintenance stops the game; the login page then shows the notice.

**Gotchas.**

- `adb shell` reads stdin: in a command fed a script on stdin, such as the smoke test through `docker exec -i`, an `adb shell` before `python -` swallows the script and Python runs nothing. Use `adb shell -n` there.
- The phone's foreground falls back to the hosted Alas's GUI, in `com.mmbox.xbrowser`, when Henry leaves the game. Alas then sees no known page and ends with `GameNotRunningError: Game died`. Bring the game forward first: `adb shell monkey -p com.YoStarJP.AzurLane -c android.intent.category.LAUNCHER 1`.
- Use the `uiautomator2` screenshot method: 0.7–2.2 s a frame over the public link, against 2.3 s for `DroidCast_raw` and 3.9 s for `ADB_nc`. The cost is the transfer, not the capture (0.2 s on the device).
- The first tap through uiautomator2 installs `app-uiautomator.apk` and its test apk, about 40 s, and atx-agent then restarts once or twice (`atx-agent has something wrong, auto recovering`). Later taps take seconds.
- A recording runs about 450 MB an hour and pulls at 0.5–0.7 MB/s: record only the test's own span.
