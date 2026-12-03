# Report content

The architectural review is a show-me page (SKILL.md, step 2). show-me's components carry the layout and styling, so this file covers what each part of the page says and the component that carries it. Class names are from show-me's `components/README.md`.

## Header

The `mast`: repo name and date in the eyebrow. No introduction paragraph. Straight into the candidates.

## Candidate card

The diagrams carry the weight. Prose is sparse, plain, and uses the glossary terms (from the `/codebase-design` skill) without ceremony.

Each candidate is one `<section>`:

- **Title**: the `sec-head`'s `h2`, short, naming the deepening (e.g. "Collapse the Order intake pipeline").
- **Problem**: the `sec-head`'s `lead`, one sentence. What hurts.
- **Tag row**: recommendation strength (`Strong` = `tag ok`, `Worth exploring` = `tag a`, `Speculative` = a plain `tag`), plus a `tag` for the dependency category (`in-process`, `local-substitutable`, `ports & adapters`, `mock`).
- **Files**: each in `<code>`.
- **Before / After diagram**: the centrepiece, side by side. See patterns below.
- **Solution**: one sentence. What changes.
- **Wins**: bullets, ≤6 words each. e.g. "Tests hit one interface", "Pricing logic stops leaking", "Delete 4 shallow wrappers".
- **ADR callout** (if applicable): one line in a `note`.

No paragraphs of explanation. If the diagram needs a paragraph to be understood, redraw the diagram.

## Diagram patterns

Pick the pattern that fits the candidate. Mix them. Don't make every diagram look the same. Variety is part of the point. Before is the `b` side and after the `a` side, on every candidate.

### Comparison rows (the workhorse)

A `.cmp`, one row per call path, responsibility or test, with **Before** and **After** as each row's two `dt`s. Use it when the point is "this call crosses 4 modules; after, 1", or "no test sees this bug; after, one does".

### Lanes (modules side by side)

A `.map` with a `.row2`: the before lane and the after lane, each holding its modules as `.mod` boxes in a `.mods-grid`. Reach for this when the "after" is one deep module, with the modules it absorbs listed inside it.

### Cross-section (good for layered shallowness)

Before: one `.mod` per thin layer a call passes through, in call order. After: one box labelled with the consolidated responsibility.

### Mass diagram (good for "interface as wide as implementation")

`.bars`, two bars per module: the size of its interface and the size of its implementation, counted in exported names or in lines. Before: the two bars are nearly equal (shallow). After: a short interface bar beside a long implementation bar (deep).

### Boxes and arrows (when the point is a graph)

show-me's inline SVG figure, for "X calls Y calls Z, and look at the leak": modules as boxes, a dashed line for a seam, the `b` colour (`s-b`) for leakage, and the marks explained in the `figcaption`. It is the slowest pattern to draw, so keep it for a graph that no other pattern shows.

## Top recommendation section

The `picks` conclusion, with one `pick`: the candidate's name, one sentence on why, and an anchor link to its section. That's it.

## Tone

Plain English, concise, but the architectural nouns and verbs come straight from the `/codebase-design` skill. Concision is not an excuse to drift.

**Use exactly:** module, interface, implementation, depth, deep, shallow, seam, adapter, leverage, locality.

**Never substitute:** component, service, unit (for module) · API, signature (for interface) · boundary (for seam) · layer, wrapper (for module, when you mean module).

**Phrasings that fit the style:**

- "Order intake module is shallow: interface nearly matches the implementation."
- "Pricing leaks across the seam."
- "Deepen: one interface, one place to test."
- "Two adapters justify the seam: HTTP in prod, in-memory in tests."

**Wins bullets** name the gain in glossary terms: *"locality: bugs concentrate in one module"*, *"leverage: one interface, N call sites"*, *"interface shrinks; implementation absorbs the wrappers"*. Don't write *"easier to maintain"* or *"cleaner code"*, because those terms aren't in the glossary and don't earn their place.

No hedging, no throat-clearing, no "it's worth noting that…". If a sentence could be a bullet, make it a bullet. If a bullet could be cut, cut it. If a term isn't in the `/codebase-design` glossary, reach for one that is before inventing a new one.
