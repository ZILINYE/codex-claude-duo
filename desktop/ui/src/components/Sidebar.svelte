<script>
  import { app, go, openProject, chooseProject, checkEnv } from "../lib/app.svelte.js";
  import { installUpdate } from "../lib/update.js";
  import { call } from "../lib/core.js";
  import Logo from "./Logo.svelte";

  const NAV = [
    ["chat", "需求"], ["task", "任务"], ["run", "运行"], ["history", "历史"], ["iterate", "版本迭代"],
    ["config", "项目配置"], ["agents", "Agent"], ["settings", "设置"],
  ];
  let picking = $state(false);
  const others = $derived(app.projects.filter((p) => p.path !== app.project?.path));

  async function forget(p, e) {
    e.stopPropagation();
    await call("project-forget", { project: p.path }).catch(() => {});
    app.projects = app.projects.filter((x) => x.path !== p.path);
  }
</script>

<aside>
  <div class="brand"><Logo /><b>Duo</b>{#if app.job}<span class="pulse" title="正在运行"></span>{/if}</div>

  <div class="proj">
    <button class="current" onclick={() => (picking = !picking)} aria-expanded={picking}>
      {#if app.project}
        <span class="name">{app.project.name}</span>
        <span class="path" title={app.project.path}>{app.project.path}</span>
      {:else}
        <span class="name">还没有选择项目</span>
        <span class="path">点这里选择文件夹</span>
      {/if}
    </button>
    {#if picking || !app.project}
      <div class="menu">
        {#each others as p (p.path)}
          <div class="item" class:missing={!p.exists}>
            <button class="ghost" disabled={!p.exists} onclick={() => { picking = false; openProject(p.path); }} title={p.path}>{p.name}</button>
            <button class="ghost x" aria-label="从列表移除" onclick={(e) => forget(p, e)}>×</button>
          </div>
        {/each}
        <button class="primary" onclick={async () => { picking = false; await chooseProject(); }}>打开文件夹…</button>
      </div>
    {/if}
  </div>

  <nav>
    {#each NAV as [id, label]}
      <button class:on={app.view === id} onclick={() => go(id)}>
        {label}
        {#if id === "run" && app.job}<i class="dot"></i>{/if}
      </button>
    {/each}
  </nav>

  <div class="foot">
    {#if app.update?.state === "available" || app.update?.state === "downloading" || app.update?.state === "installing"}
      <button class="update" onclick={installUpdate} disabled={app.update.state !== "available"}>
        {#if app.update.state === "available"}新版本 {app.update.version} · 更新并重启
        {:else if app.update.state === "downloading"}下载中 {Math.round((app.update.progress || 0) * 100)}%
        {:else}正在安装…{/if}
      </button>
    {/if}
    <button class="env {app.env.state}" onclick={checkEnv} title={app.env.detail}><i></i>{app.env.text}</button>
    <span class="ver">Duo {app.version}{app.frozen ? "" : " · 源码"}</span>
  </div>
</aside>

<style>
  aside {
    width: 232px; flex: none; display: flex; flex-direction: column; gap: var(--s-4);
    background: var(--sky-2); border-right: 1px solid var(--line-soft); padding: var(--s-4) var(--s-3);
  }
  .brand { display: flex; align-items: center; gap: var(--s-2); font-size: var(--t-lg); padding: 0 var(--s-2); }
  .pulse { width: 8px; height: 8px; border-radius: 50%; background: var(--codex); margin-left: auto; animation: pulse 1.6s infinite; }
  @keyframes pulse { 50% { opacity: .25; } }
  .proj { position: relative; }
  .current { width: 100%; text-align: left; display: flex; flex-direction: column; background: var(--panel); border-color: var(--line-soft); padding: 10px 12px; }
  .name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .path { color: var(--ink-3); font-size: var(--t-xs); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .menu { margin-top: var(--s-2); display: flex; flex-direction: column; gap: 2px; }
  .item { display: flex; }
  .item button:first-child { flex: 1; text-align: left; border: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .item.missing button:first-child { text-decoration: line-through; }
  .x { border: 0; color: var(--ink-3); padding: 4px 8px; }
  .menu .primary { margin-top: var(--s-2); }
  nav { display: flex; flex-direction: column; gap: 2px; }
  nav button { text-align: left; border: 0; background: transparent; color: var(--ink-2); padding: 8px 12px; display: flex; align-items: center; }
  nav button:hover { background: var(--panel); }
  nav button.on { background: var(--panel); color: var(--ink); box-shadow: inset 2px 0 0 var(--codex); }
  .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--claude); margin-left: auto; animation: pulse 1.2s infinite; }
  .foot { margin-top: auto; display: flex; flex-direction: column; gap: var(--s-2); }
  .update { border-color: var(--claude); color: var(--claude); background: var(--claude-dim); font-size: var(--t-sm); }
  .env { display: flex; align-items: center; gap: var(--s-2); font-size: var(--t-sm); background: transparent; }
  .env i { width: 8px; height: 8px; border-radius: 50%; background: var(--ink-3); }
  .env.ok i { background: var(--codex); } .env.bad i { background: var(--bad); }
  .env.busy i { background: var(--claude); animation: pulse 1s infinite; }
  .ver { color: var(--ink-3); font-size: var(--t-xs); padding: 0 var(--s-2); }
</style>
