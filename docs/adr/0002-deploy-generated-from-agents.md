# Deploy generated from agents

Henry's rule (2026-12-29): the fork's branches are `agents`, `deploy` and upstream. Work on the fork starts from `agents` brought level with `deploy`, is done on `agents`, and then goes to `deploy` to run; both follow upstream daily and keep the fork's own changes.

Under ADR-0001, `deploy` was rebuilt from `upstream/master` each day and force-pushed, without reading `agents`, so work merged from `agents` into `deploy` was lost at the next rebuild. Now `scripts/rebuild-deploy.sh` merges into `agents` whatever is new on `deploy`, on upstream, in Henry's open upstream PRs and on the fork-only list's branches, and then commits `agents`' tree, without the agent config and with upstream's tests, on top of `deploy`. Neither branch is ever force-pushed.

## Considered Options

- **Merging `agents` into `deploy` whole**: the agent config would sit in the phone's checkout, and the upstream tests Henry dropped from `agents` would go from `deploy`.
- **Keeping the daily rebuild**, with `agents` left out: dropping a feature takes one line off a list, but it does not follow the rule.

## Consequences

- Taking a feature out is a revert on `agents`, not a line deleted from a list.
- What is pushed to `agents` runs on Henry's account from the next run on, so unfinished work stays on a branch of its own.
- A conflict is resolved once, on `agents`, rather than on each feature branch.
- A `deploy` commit never has an `agents` commit as its parent: Git would then read the missing agent config as deleted, and merging `deploy` back into `agents` would delete it there.
