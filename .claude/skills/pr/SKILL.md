---
name: pr
description: "Use when writing a PR body."
metadata:
  credits:
    skill: show-me
    author: Dex Horthy
    organisation: Humanlayer
    url: "https://github.com/humanlayer/skills/blob/main/plugins/show-me/skills/show-me/SKILL.md"
---

This repo's PRs go to upstream, `LmeSzinc/AzurLaneAutoScript`, whose maintainers read and merge them. The body is for them: short, in Chinese, with nothing about this fork's own process. The review reports go on the fork's issue instead ([评审](#评审)).

Use this template for writing the PR body:

```markdown
## Summary

<diagram, diff-sketch, or tree>

## Evidence

- **Before:** <screenshot/log/failing test run>
  **After:** <screenshot/log/passing test run>

**测试环境：** <server (CN/EN/JP/TW), emulator and resolution, or "pytest only">

## Merge Danger

**Door:** <one-way or two-way>

<optional: description>

**Blast Radius:** <one-word description>

<optional: potential ramifications of merge>
```

The PR title follows upstream's commit style: `Fix: …`, `Add: …`, `Opt: …`, `Upd: …`, `Refactor: …`, as `git log upstream/master` shows.

Who sees the body before the PR opens, and what the session asks, are in `docs/agents/sessions.md`, "The PR".

## Sections

Skip all preambles and keep prose brief. Use Alas's own names, as the code and `CONTEXT.md` (this fork's glossary, if it exists) use them: a module, a task, a `Button`, a campaign's map name.

### Summary

Pick the smallest view that makes the key point clear.

- Show logic or an algorithm as pseudocode:

```text
on(save)
  if content is unchanged
    return cached result
  write new content
  return fresh result
```

- Show runtime control flow as a call tree:

```text
submitForm
  createSession
    persistPrompt
    launchAgent
  navigateToSession
```

- Show UI structure as a component tree, including state and module boundaries that matter:

```text
<SessionPage> (module/example/session.py)
  useSessionEvents()
  <SessionToolbar>
    <RunSkillButton> (packages/ui)
```

- Show file responsibility or a broad refactor as a shallow file tree:

```text
src/
├── commands/       # parses user actions
├── sessions/       # owns session state
└── transport/      # sends API requests
```

- Show component interaction, control flow, or data flow with Mermaid:

```mermaid
sequenceDiagram
    participant User
    participant UI
    participant Daemon
    User->>UI: choose command
    UI->>Daemon: send expanded prompt
    Daemon-->>UI: stream result
```

- Use `diff` when the point is what changes and the surrounding shape already exists. Match the diff shape to the topic.

For a component change:

```diff
 <SessionPage>
   useSessionEvents()
   <SessionToolbar>
+    <RunSkillButton />
   <SessionTimeline>
+    <SkillResultCard />
```

For a file-layout change:

```diff
 src/
 ├── commands/
+│   └── show-me.ts       # expands the slash command
 ├── sessions/
-└── transport.ts
+└── transport/
+    ├── client.ts
+    └── stream.ts
```

For a call-tree or call-stack change:

```diff
 submitForm
   createSession
     persistPrompt
+    expandSkillMention
     launchAgent
-  navigateToSession
+  navigateToSession
+    subscribeToEvents
```

For a state or control-flow change:

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
+  invalidate cache
```

- Show the whole block when most of it is new, when omitted context would hide ownership or order, or when the user needs a copyable target shape:

```python
def expand_skill(command: str) -> str:
    skill_name = command[1:]
    return f'use the {skill_name} skill'
```

#### Guidance

Place each visual next to the short text it supports. Keep only the calls, files, props, states, and boundaries needed to answer the user's current question or the options to resolve the current discussion point.

You may use one of these, you may use several, it is unlikely you will use all of them. Use your judgement and don't overwhelm the user.

### Evidence

Concrete evidence that the change works. Show a before and after.

Screenshots are S-tier - when the environment is set up for it and the change is visual. For Alas that is usually an emulator screenshot of the screen the change recognises or taps, or a log excerpt of the run (`log/` holds them).

Execution-based evidence is A-tier. Test results, console output. Show the exact test that now fails and passes, using pseudocode.

### Merge Danger

Describe whether it's a one-way or two-way door. You can walk back through two-way doors, but not one-way doors. A PR that is cheap to roll back is lower risk. Changes that involve destructive actions or hard-to-reverse decisions are one-way doors.

The blast radius is the potential impact or scope of the changes introduced by this PR. Consider all possibilities. Examples are other servers (CN, EN, JP, TW) whose screens differ, other tasks that share the module, the GUI's config, and users' saved configs.

### 评审

Not in the body. The `/code-review` reports, a one-line summary of each, and what changed after them go in a comment on the fork's issue, posted when the PR opens; a PR whose issue lacks that comment has not been reviewed.

### Closing line

None in the body: a `Closes` line in an upstream PR cannot close an issue on the fork. Instead, the fork's issue gets the PR's link when it opens, and is closed once upstream merges the PR (`docs/agents/sessions.md`).
