# Triage Labels

The skills speak in terms of five canonical triage roles. This file maps those roles to the actual label strings used on the fork's issue tracker, `MoGHenry/AzurLaneAutoScript`.

| Label in mattpocock/skills | Label in our tracker | Meaning                                  |
| -------------------------- | -------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`       | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info-human`   | Waiting on a person for information: Henry, or whoever was asked, such as a run against the game |
| `ready-for-agent`          | `ready-for-agent`    | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`    | Requires human implementation            |
| `wontfix`                  | `wontfix`            | Will not be actioned                     |

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding label string from this table.

One more label is this fork's own: `upstream-pr`, on an issue whose PR is open on upstream and waits for its maintainers.
