<script>
  import { app, notice, runJob, resetLive, watchRun, go } from "../lib/app.svelte.js";
  import { call, ask, openDir, fmt } from "../lib/core.js";

  let mine = $state(true);
  let runs = $state([]);
  let selected = $state(null);
  let detail = $state(null);

  async function load() {
    try {
      runs = await call("runs", { limit: 100, project: mine && app.project ? app.project.path : null });
      if (!runs.some((r) => r.id === selected)) selected = runs[0]?.id || null;
      if (selected) await show(selected);
      else detail = null;
    } catch (e) { notice(e); }
  }
  async function show(id) {
    selected = id;
    try { detail = await call("run-detail", { id }); } catch (e) { notice(e); }
  }
  $effect(() => { void mine; void app.project?.path; void app.job; load(); });

  const stateClass = (s) => /^已写回/.test(s) ? "ok" : /^通过|^仅审查/.test(s) ? "wait" : s.startsWith("运行中") ? "run" : "bad";
  const canApply = $derived(detail && /^通过|^仅审查/.test(detail.state));
  const canResume = $derived(detail?.state.startsWith("审查中断"));

  async function apply() {
    const files = detail.files || [];
    const list = files.slice(0, 20).map((f) => "  • " + f).join("\n") + (files.length > 20 ? "\n  …" : "");
    const ok = await ask(`把 ${files.length} 个文件写回到：\n${detail.project}\n\n${list}\n\n写回前会再次核对项目文件，项目有变化时会拒绝。写回后可以在「版本迭代」提交。`,
      { title: "写回项目", kind: "warning", okLabel: "写回", cancelLabel: "取消" });
    if (ok && (await runJob(["apply", detail.id], "apply"))) notice("正在写回…", "info");
  }
  async function resume() {
    const ok = await ask("重新测试并续审这次运行？续审完成后仍需手动写回。", { title: "续审", okLabel: "续审", cancelLabel: "取消" });
    if (!ok) return;
    resetLive();
    if (await runJob(["resume", detail.id], "resume")) { watchRun(detail.id); go("run"); }
  }
  async function openRun() {
    const sep = app.stateDir.includes("\\") ? "\\" : "/";
    try { await openDir(app.stateDir + sep + "runs" + sep + detail.id); } catch (e) { notice(e); }
  }
  const lineCls = (l) => /^(\+\+\+|---)/.test(l) ? "meta" : l.startsWith("@@") ? "hunk" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
</script>

<header class="row">
  <div class="grow"><h1>历史</h1><p class="hint">查看每次运行的审查意见和改动，确认后写回项目。</p></div>
  <label class="check"><input type="checkbox" bind:checked={mine}/> 只看当前项目</label>
</header>

<div class="split">
  <ul class="list">
    {#each runs as r (r.id)}
      <li><button class:on={r.id === selected} onclick={() => show(r.id)}>
        <span class="id mono">{r.id}</span>
        <span class="st {stateClass(r.state)}">{r.state}</span>
        <span class="sub">{r.files?.length ? r.files.length + " 个文件" : "无改动记录"} · 第 {r.round || 0} 轮{#if r.tokens?.codex} · Claude ${(r.tokens.claude?.cost_usd || 0).toFixed(2)}{/if}</span>
      </button></li>
    {:else}
      <li class="empty">还没有运行记录。</li>
    {/each}
  </ul>

  <div class="detail card">
    {#if detail}
      <div class="row"><h2 class="grow">{detail.state}</h2>
        {#if canApply}<button class="primary" disabled={!!app.job} onclick={apply}>写回项目…</button>{/if}
        {#if canResume}<button disabled={!!app.job} onclick={resume}>续审</button>{/if}
        <button class="ghost" onclick={openRun}>打开运行文件夹</button>
      </div>
      <p class="hint">运行 {detail.id} · {detail.project}</p>
      {#if detail.files?.length}<h3>改动的文件</h3><div class="mono">{#each detail.files as f}<div>{f}</div>{/each}</div>{/if}
      {#if detail.review}
        <h3>Claude 审查：{detail.review.status === "approved" ? "批准" : "要求修复"}</h3>
        {#each detail.review.findings || [] as x}<div class="finding">{x}</div>{/each}
        {#each detail.review.notes || [] as x}<p class="note">{x}</p>{/each}
      {/if}
      {#if detail.diff?.length}
        <h3>改动内容</h3>
        {#each detail.diff as p}
          <div class="diff"><div class="file">{p.path}{p.new ? "（新文件）" : ""}</div>
            {#each p.diff || [] as l}<div class={lineCls(l)}>{l.replace(/\n$/, "")}</div>{/each}
          </div>
        {/each}
      {/if}
    {:else}
      <p class="empty">选择左侧的一次运行。</p>
    {/if}
  </div>
</div>

<style>
  header { margin-bottom: var(--s-4); }
  .hint { margin: 4px 0 0; }
  .check { display: flex; gap: 6px; align-items: center; margin: 0; }
  .check input { width: auto; }
  .split { display: grid; grid-template-columns: 300px 1fr; gap: var(--s-4); align-items: start; }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; max-height: calc(100vh - 160px); overflow: auto; }
  .list button { width: 100%; text-align: left; display: flex; flex-direction: column; gap: 2px; background: var(--panel); border-color: var(--line-soft); }
  .list button.on { border-color: var(--codex); }
  .id { font-size: var(--t-xs); color: var(--ink-3); }
  .st { font-weight: 600; } .st.ok { color: var(--meet); } .st.wait { color: var(--codex); } .st.run { color: var(--claude); } .st.bad { color: var(--ink-3); }
  .sub { font-size: var(--t-xs); color: var(--ink-3); }
  .detail { min-height: 300px; max-height: calc(100vh - 160px); overflow: auto; }
  .finding { border-left: 3px solid var(--claude); background: var(--claude-dim); padding: 6px 10px; margin: 6px 0; border-radius: 0 6px 6px 0; }
  .note { color: var(--ink-2); margin: 6px 0; }
  .diff { font: var(--t-xs)/1.55 var(--mono); border: 1px solid var(--line-soft); border-radius: var(--r-sm); margin: var(--s-2) 0; overflow: auto; }
  .diff > div { white-space: pre; padding: 0 10px; }
  .diff .file { background: var(--panel-2); padding: 6px 10px; font-weight: 600; }
  .add { background: rgba(43, 212, 196, .1); color: var(--codex); } .del { background: var(--bad-dim); color: var(--bad); }
  .hunk { color: var(--check); } .meta { color: var(--ink-3); }
</style>
