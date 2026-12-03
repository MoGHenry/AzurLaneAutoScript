# show-me components

All styling lives in `base.css`. You write only the inside of `<body>`, put together from the snippets below, and `build.sh` adds the page shell and inlines the CSS:

```bash
bash <skill-dir>/components/build.sh body.html show-me-<topic>.html --title "<2–4 word name>" --desc "<one sentence>" --lang zh-CN --open
```

Rules:
- Use only these classes. Don't write `:root`, theme, reset, font or layout CSS. Light/dark mode, phone width and print are already handled.
- If a page needs one rule the library lacks, put it in a single `<style>` at the top of `body.html`, using the tokens (`var(--ink-2)`, `var(--a)`, ...). If two pages need the same rule, add it to `base.css` instead.
- Colour coding: `.a` is the blue side, `.b` the orange side, and no modifier means shared or neutral. Use the same side for the same thing across the whole page.
- Leave out snippets you don't need. A short page can be just `mast` plus one `section`.
- For bar charts, use `.bars` and set `--v` (0–100, as a share of the largest value). Hand-written SVG is only for diagrams that `.bars`, `.cmp` rows, or Mermaid in chat can't show.

Tokens: `--bg --paper --ink --ink-2 --ink-3 --rule --rule-2 --a --a-wash --a-ink --b --b-wash --b-ink --shared --shared-wash --ok --warn --bad --quote --measure`.

## Page skeleton

```html
<header class="mast"><div class="wrap">
  <div class="eyebrow">决策记录 · 项目 · 2026-10-23</div>
  <h1>标题：一句话结论</h1>
  <p class="dek">两三句导语。</p>
  <div class="meta">
    <span class="status">提议中</span>            <!-- .status.ok / .warn / .bad -->
    <span><b>决定人</b> Henry</span>
    <span><b>出处</b> <a href="…">issue 名</a></span>
  </div>
  <div class="legend">                           <!-- only if the page uses .ev chips -->
    <span><span class="ev m">量过</span> 实测</span>
    <span><span class="ev d">资料</span> 文档</span>
    <span><span class="ev i">推断</span> 判断</span>
  </div>
</div></header>

<nav class="nav"><div class="wrap"><ol>
  <li><a href="#s1">全局</a></li><li><a href="#s2">对比</a></li>
</ol></div></nav>

<main>
<section id="s1"><div class="wrap">
  <div class="sec-head">
    <span class="sec-no">01</span>
    <h2>章节标题</h2>
    <p class="lead">章节导语。</p>
  </div>
  <div class="prose"><p>正文段落。</p></div>
  <h3 class="sub">小节标题</h3>
  …components…
</div></section>
</main>

<footer class="page-foot"><div class="wrap">页脚一句话</div></footer>
```

## Inline bits

```html
<span class="ev m">量过</span> <span class="ev d">资料</span> <span class="ev i">推断</span>   <!-- evidence chips -->
<span class="side a">学员这边</span> <span class="side b">员工这边</span> <span class="side">共用</span>
<span class="tag a">推荐</span> <span class="tag">备选</span> <span class="tag ok">通过</span> <span class="tag bad">失败</span>
<code>csr = false</code>
```

## Map: lanes side by side

```html
<div class="map">
  <div class="row2">                             <!-- .row3 for three lanes -->
    <div class="lane a">
      <div class="lane-head"><h3><span class="side a">学员这边</span></h3><span class="count"><b>49</b> 条</span></div>
      <p class="kv"><b>谁在用</b>：…</p>
      <ul class="doms">
        <li><span class="n">35</span><span>营销与内容<small>说明</small></span></li>
      </ul>
    </div>
    <div class="lane b">…</div>
  </div>
  <div class="lane shared">…</div>               <!-- full-width row -->
  <div class="lane">                             <!-- plain paper row -->
    <div class="lane-head"><h3>共用模块</h3></div>
    <div class="mods-grid"><div class="mod"><b>数据模块</b><span>说明</span></div></div>
  </div>
</div>
<div class="legacy"><b>不在范围内的部分</b><span>说明</span></div>
<p class="foot">数据来源说明。</p>
```

## Stat tiles

```html
<div class="stats">
  <div class="stat a"><span class="v">117</span><span class="k">需求总数</span></div>
  <div class="stat"><span class="v">36 KB</span><span class="k">gzip 后</span></div>
</div>
```

## Comparison rows (instead of tables)

Never write `<table>`: tables force sideways scrolling and are hard to read on phones. Put a comparison in `.cmp` rows instead. Each row is one thing being compared; on a wide screen its values sit side by side, and on a phone they stack, each labelled with its own `dt`.

```html
<div class="cmp">
  <div class="cmp-row">
    <h4>设备</h4>                                <!-- what this row compares -->
    <dl>
      <div class="a"><dt>学员这边</dt><dd>手机 <span class="ev m">量过</span><small>补充</small></dd></div>
      <div class="b"><dt>员工这边</dt><dd>电脑</dd></div>   <!-- .a / .b / none colours the left bar -->
    </dl>
  </div>
  <div class="cmp-row">…</div>
</div>
```
Repeat the `dt` in every row, because on a phone it is the only label left. Add `class="muted"` to one `dl > div` to grey that value. With more than three or four columns, split it into several `.cmp` blocks or use option cards instead.

## Quote

```html
<blockquote><p>原话。</p><footer>Henry，2026-10-23</footer></blockquote>
```

## Ranked ladders (criteria in priority order)

```html
<div class="ladders">
  <div class="ladder a">
    <h3><span class="side a">学员这边</span></h3>
    <ol><li><span>兼容<small>说明</small></span></li><li><span>性能</span></li></ol>
  </div>
  <div class="ladder b">…</div>
</div>
```

## Option cards

```html
<div class="opts">                               <!-- .opts.cols2 for two per row -->
  <article class="opt">
    <div class="opt-head"><h3>SvelteKit 3</h3><span class="ver">3.1</span><span class="tag a">推荐</span></div>
    <p class="opt-sum">一句话概括。</p>
    <div class="pc-grid">
      <div><h4>好处</h4><ul class="pc pro"><li><span>… <span class="ev d">资料</span></span></li></ul></div>
      <div><h4>代价</h4><ul class="pc con"><li><span>…</span></li></ul></div>
    </div>
    <p class="when"><b>什么时候选它：</b>…</p>
  </article>
</div>
```

## Bar chart (no SVG)

```html
<figure>
  <div class="bars">
    <div class="bar a" style="--v:32"><span>SvelteKit 3</span><span class="track"><span class="fill"></span><span class="val">36–38 KB</span></span></div>
    <div class="bar a" style="--v:63"><span>Astro 7</span><span class="track"><span class="fill"></span><span class="val">约 72 KB</span></span></div>
    <div class="bar" style="--v:100"><span>React Router</span><span class="track"><span class="fill"></span><span class="val">约 115 KB</span></span></div>
  </div>
  <figcaption>说明 <span class="ev m">量过</span></figcaption>
</figure>
```
The longest bar's `--v` should be at most ~85 so its value label fits, or put the label inside the bar.

## Inline SVG figure (only when needed)

```html
<figure class="diagram">                         <!-- .chart min 30rem, .diagram min 46rem -->
  <div class="fig-frame"><svg viewBox="0 0 640 200" role="img" aria-label="…">
    <rect class="f-a-wash s-a" …/><text class="t-ink" …>…</text>
  </svg></div>
  <figcaption>…</figcaption>
</figure>
```
SVG classes: text `t-ink t-2 t-3`; fill `f-a f-b f-shared f-a-wash f-b-wash f-shared-wash f-paper f-bg mk`; stroke `g-rule g-rule2 s-ink2 s-a s-b`.

## Callouts

```html
<p class="note"><b>为什么：</b>说明。</p>       <!-- a div.note can hold a <ul> -->
<div class="must b">                             <!-- left bar: .a / .b / none -->
  <h3><span class="side b">员工这边</span>还要做到的三条</h3>
  <p>说明。</p>
  <ol><li><b>要点</b>：…</li></ol>
</div>
```

## Conclusion

```html
<div class="picks">
  <div class="pick a">
    <span class="side a">学员这边</span>
    <div class="name">SvelteKit 3</div>
    <p class="sub">技术栈补充</p>
    <h4>为什么</h4><ul><li>…</li></ul>
    <h4>出现这些情况，改选 X</h4><ul><li>…</li></ul>
  </div>
  <div class="pick b">…</div>
</div>
<h3 class="sub">留到下一轮定的</h3>
<ol class="open-qs"><li>…</li></ol>
```

## Sources

```html
<ul class="src"><li><a href="…">文档名</a>：用来核对什么</li></ul>
```

## Code

```html
<pre><code>on(save)
  if unchanged return cached</code></pre>
```
