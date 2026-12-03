---
name: show-me
description: Help the user understand the current topic visually with concise diagrams, code-shape sketches, and focused HTML pages. HTML pages are built from the bundled component library (components/base.css + build.sh) so only page content is written.
---

Help the user understand the current topic of conversation visually. Skip the preamble and keep prose brief. Pick the smallest view that makes the key point clear.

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

```tsx
<SessionPage> (apps/example/src/routes/session.tsx)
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

```ts
function expandSkill(command: string): string {
  const skillName = command.slice(1)
  return `use the ${skillName} skill`
}
```

- For a visual UI, layout, state comparison, decision record, or concept too dense for Mermaid, write one focused HTML page. Build it from the component library (next section), not from scratch.

### HTML pages: build from the components

Always use `components/` (next to this file) for HTML. Every hand-written stylesheet means redoing design work, writing about 16 KB of CSS, and checking screenshots over and over. The library has already done that work and has been checked in light mode, dark mode and at phone width. All your output should be page content.

1. Read `components/README.md` once. It lists every component as a copy-ready snippet. Don't open `base.css`; you only need the class names.
2. Write only the inside of `<body>` to a scratch file, using the snippets. No `<head>`, no `:root`, no theme, reset or layout CSS. If a page truly needs a rule the library lacks, put it in one small `<style>` at the top of the body file.
3. Build and open:

```bash
bash <this-skill-dir>/components/build.sh body.html show-me-{description}.html --title "<2–4 word name>" --desc "<one sentence>" --lang <code> --open
```

To keep it fast:
- Write the body in one go. Don't build it from fragments and stitch them together.
- Use `.bars` for bar charts, `.cmp` rows for comparisons (never a `<table>`: tables are unreadable on phones), and `.map` lanes for "two sides" overviews. Hand-drawn SVG is only for diagrams none of these can show; it is the slowest thing on a page.
- Don't screenshot the page to check styling. The components are already verified. Check the content instead: real labels, real numbers, and every claim tagged with its evidence where the page uses `.ev` chips.
- Use real labels and data from the conversation. Colour-code with `.a` (blue) and `.b` (orange) only when the topic genuinely has two sides.

### guidance

Place each visual next to the short text it supports. Keep only the calls, files, props, states, and boundaries needed to answer the user's current question or the options to resolve the current discussion point.

You may use one of these, you may use several, it is unlikely you will use all of them. Use your judgement and don't overwhelm the user.
