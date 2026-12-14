<script>
  import { app, stopRun, go } from "../lib/app.svelte.js";
  import { fmt } from "../lib/core.js";
  import Orbit from "../components/Orbit.svelte";

  let showLog = $state(false);
  const LEGS = [["impl", "实现", "codex"], ["check", "测试", "check"], ["review", "审查", "claude"], ["final", "复测", "check"]];

  function legOf(e) {
    if (e.agent === "codex") return "impl";
    if (e.agent === "claude") return "review";
    if (e.agent === "check") return String(e.summary).startsWith("复测") ? "final" : "check";
    return null;
  }
  // Per round, per leg: "" | active | done | fail — the stage "battery" bars.
  const relay = $derived.by(() => {
    const rows = {};
    const row = (r) => (rows[r] ||= Object.fromEntries(LEGS.map(([k]) => [k, { st: "", text: "" }])));
    let current = null;
    for (const e of app.events) {
      const leg = legOf(e);
      if (!leg) continue;
      if (e.kind === "phase") {
        if (current?.st === "active") current.st = "done";
        current = row(e.round)[leg];
        current.st = "active";
      } else if (e.kind === "result") {
        const cell = row(e.round)[leg];
        const ok = /退出码 0$|批准/.test(e.summary);
        cell.st = ok ? "done" : "fail";
        cell.text = ok ? "" : e.summary;
      }
    }
    const st = app.status;
    if (st?.state && st.state !== "running" && current?.st === "active")
      current.st = ["passed", "reviewed_only"].includes(st.state) ? "done" : "fail";
    const total = st?.rounds || Math.max(1, ...Object.keys(rows).map(Number));
    return Array.from({ length: total }, (_, i) => ({ round: i + 1, cells: rows[i + 1] }));
  });
  const lane = (who) => app.events.filter((e) => e.kind !== "start" && (who === "claude" ? e.agent === "claude" : e.agent !== "claude")).slice(-300);
  const tok = $derived(app.status?.tokens);
  const cls = (e) => ({ command: "cmd", edit: "edit", error: "err", phase: "phase" })[e.kind] ||
    (e.kind === "result" ? (/退出码 0$|批准/.test(e.summary) ? "ok" : "bad") : "");
  const text = (e) => e.kind === "phase" ? `第 ${e.round} 轮 · ${String(e.summary).replace(/\s*\d+\/\d+$/, "")}` : e.kind === "usage" ? "用量 " + e.summary : e.summary;

  function scroll(node) {
    const obs = new MutationObserver(() => (node.scrollTop = node.scrollHeight));
    obs.observe(node, { childList: true, subtree: true });
    return { destroy: () => obs.disconnect() };
  }
</script>

<header class="row">
  <div class="grow">
    <h1>运行</h1>
    <p class="hint">{app.runId ? "运行 " + app.runId : app.job ? "启动中…" : "还没有运行。到「任务」开始。"}
      {#if app.status?.state === "running"} · 第 {app.status.round} / {app.status.rounds} 轮{/if}</p>
  </div>
  {#if app.job === "run" || app.job === "resume"}<button class="danger" onclick={stopRun}>停止</button>
  {:else if !app.runId}<button class="primary" onclick={() => go("task")}>去写任务</button>{/if}
</header>

<section class="stage card"><Orbit status={app.status} /></section>

<section class="relay">
  {#each relay as r (r.round)}
    <div class="rrow"><b>第 {r.round} 轮</b>
      {#each LEGS as [k, name, role]}
        {@const c = r.cells?.[k] || { st: "" }}
        <div class="cell {role} {c.st}" title={c.text}><i></i><span>{name}</span></div>
      {/each}
    </div>
  {/each}
</section>

<section class="lanes">
  {#each [["codex", "Codex · 实现与测试"], ["claude", "Claude · 审查"]] as [who, title]}
    <div class="lane card {who}">
      <div class="lt"><b>{title}</b>
        <span class="hint">{#if tok}{who === "codex" ? `输入 ${fmt(tok.codex?.input)} · 输出 ${fmt(tok.codex?.output)}` : `输入 ${fmt(tok.claude?.input)} · 输出 ${fmt(tok.claude?.output)} · $${(tok.claude?.cost_usd || 0).toFixed(4)}`}{/if}</span>
      </div>
      <ol use:scroll>
        {#each lane(who) as e}
          <li class={cls(e)}><time>{String(e.t || "").slice(11, 19)}</time><p>{text(e)}</p></li>
        {/each}
      </ol>
    </div>
  {/each}
</section>

<details bind:open={showLog}>
  <summary>完整输出（{app.output.length} 行）</summary>
  <pre use:scroll>{app.output.join("\n")}</pre>
</details>

<style>
  header { margin-bottom: var(--s-4); align-items: flex-start; }
  .hint { margin: 4px 0 0; }
  .stage { padding: var(--s-2); background: radial-gradient(ellipse at center, var(--panel-2), var(--panel) 70%); }
  .relay { margin: var(--s-4) 0; display: flex; flex-direction: column; gap: 6px; }
  .rrow { display: grid; grid-template-columns: 64px repeat(4, 1fr); gap: 6px; align-items: center; font-size: var(--t-sm); }
  .rrow b { color: var(--ink-3); font-weight: 500; }
  .cell { position: relative; height: 26px; border-radius: 6px; background: var(--panel); border: 1px solid var(--line-soft); overflow: hidden; display: flex; align-items: center; padding: 0 10px; color: var(--ink-3); }
  .cell i { position: absolute; inset: 0; width: 0; transition: width var(--slow) var(--ease); }
  .cell span { position: relative; }
  .cell.codex i { background: var(--codex-dim); } .cell.claude i { background: var(--claude-dim); } .cell.check i { background: var(--check-dim); }
  .cell.active i { width: 60%; animation: charge 1.6s ease-in-out infinite; }
  .cell.done i { width: 100%; } .cell.done { color: var(--ink); }
  .cell.fail { border-color: var(--bad); color: var(--bad); } .cell.fail i { width: 100%; background: var(--bad-dim); }
  @keyframes charge { 0% { width: 15%; } 100% { width: 92%; } }
  .lanes { display: grid; grid-template-columns: 1fr 1fr; gap: var(--s-4); }
  .lane { padding: 0; display: flex; flex-direction: column; min-height: 220px; max-height: 340px; }
  .lane.codex { border-top: 2px solid var(--codex); } .lane.claude { border-top: 2px solid var(--claude); }
  .lt { display: flex; justify-content: space-between; gap: var(--s-2); padding: var(--s-2) var(--s-3); border-bottom: 1px solid var(--line-soft); }
  ol { list-style: none; margin: 0; padding: var(--s-2) var(--s-3); overflow: auto; flex: 1; font-size: var(--t-sm); }
  li { display: flex; gap: var(--s-2); padding: 2px 0; }
  li p { margin: 0; word-break: break-word; }
  time { color: var(--ink-3); font-family: var(--mono); font-size: var(--t-xs); padding-top: 2px; }
  li.cmd p { font-family: var(--mono); color: var(--ink-2); }
  li.edit p { color: var(--codex); } li.err p, li.bad p { color: var(--bad); } li.ok p { color: var(--meet); }
  li.phase p { color: var(--ink); font-weight: 600; }
  details { margin-top: var(--s-4); }
  summary { cursor: pointer; color: var(--ink-3); }
  pre { max-height: 300px; overflow: auto; background: var(--panel); padding: var(--s-3); border-radius: var(--r-sm); font: var(--t-xs)/1.5 var(--mono); white-space: pre-wrap; }
</style>
