---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

If the user passes a ticket reference, fetch it from the issue tracker and state its title before starting. If the reference is ambiguous, ask. Then check it, take it and make its worktree as `docs/agents/sessions.md` says, before any other write.

Call the Skill tool with "tdd" where possible, at pre-agreed seams.

Run single test files regularly (`python -m pytest tests/<area>/<file>.py`), and the full suite once at the end (`python -m pytest`). A change to how Alas reads or taps a screen also needs a run against the game, which only Henry can do: say what to run and on which server, and wait for the result before the PR.

Once done, call the Skill tool with "code-review" to review the work.

Commit, push and open the PR as `docs/agents/sessions.md` says.
