# Self-hosted Alas on a daily rebuilt deploy branch

Superseded by ADR-0002 in how the deploy branch is made: it is no longer rebuilt from upstream or force-pushed.

Henry wants both upstream's steady maintenance and his own changes running on his account. The hosted Alas tracks upstream `master` only and offers no repository setting, so the self-hosted Alas replaces it, running in Docker on this desktop, and updates from a deploy branch rebuilt each day as `upstream/master` plus each of Henry's open upstream PRs. A PR merged upstream drops out on its own; a PR closed unmerged stays in until Henry decides to keep or drop it. The hosted Alas stays stopped as a fallback for when the desktop is down.

The deploy branch also merges, after the PRs, the fork branches named on the fork-only list: changes Henry wants only on his own account and never offers upstream, such as the `campaign/Readme.md` row that lets Alas pick a selectable rerun, which upstream does not support. Such a branch starts from `upstream/master` like a PR's and conflicts the same way; it stays in for as long as its line stays on the list, which its cleanup issue removes.

## Considered Options

- **Changes on the fork's `master`, kept current with GitHub's Sync fork**: each fix would be committed twice, on its PR branch and on `master`, and dropped from `master` by hand once upstream merges it.
- **A VPS instead of this desktop**: a fixed IP keeps the cloud phone's adb whitelist valid, but it costs money; the desktop is free, and a check warns Henry when its public IP changes.

## Consequences

- The deploy branch is force-pushed daily. Alas's updater resets hard onto its configured branch, so it follows the rewrite.
- An open PR still under change runs on Henry's account as soon as it is pushed.
