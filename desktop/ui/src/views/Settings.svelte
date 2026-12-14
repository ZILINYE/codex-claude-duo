<script>
  import { app, checkEnv, notice } from "../lib/app.svelte.js";
  import { call, openDir } from "../lib/core.js";
  import { checkUpdate, installUpdate, autoUpdateEnabled } from "../lib/update.js";

  let auto = $state(true);
  autoUpdateEnabled().then((v) => (auto = v));
  async function setAuto() {
    try { await call("setting-set", { key: "update.auto", value: auto }); } catch (e) { notice(e); }
  }
</script>

<header><h1>设置</h1></header>

<div class="stack">
  <section class="card">
    <h2>更新</h2>
    <p>当前版本 <b>Duo {app.version}</b>{app.frozen ? "" : "（源码运行，无法自动更新）"}</p>
    <div class="row">
      <button onclick={() => checkUpdate()} disabled={app.update?.state === "checking" || app.update?.state === "downloading"}>
        {app.update?.state === "checking" ? "正在检查…" : "检查更新"}</button>
      {#if app.update?.state === "available"}
        <button class="primary" onclick={installUpdate}>更新到 {app.update.version} 并重启</button>
      {:else if app.update?.state === "downloading"}
        <span>下载中 {Math.round((app.update.progress || 0) * 100)}%</span>
      {:else if app.update?.state === "latest"}<span class="hint">已是最新版本</span>
      {:else if app.update?.state === "error"}<span class="hint">检查失败：{app.update.error}</span>{/if}
    </div>
    {#if app.update?.notes}<pre class="notes">{app.update.notes}</pre>{/if}
    <label class="check"><input type="checkbox" bind:checked={auto} onchange={setAuto}/> 启动时自动检查更新</label>
    <p class="hint">更新包来自 GitHub Releases，安装前会校验签名。</p>
  </section>

  <section class="card">
    <h2>环境</h2>
    <div class="row"><button onclick={checkEnv} disabled={app.env.state === "busy"}>检查 Codex 与 Claude</button><span>{app.env.text}</span></div>
    {#if app.env.detail}<pre>{app.env.detail}</pre>{/if}
  </section>

  <section class="card">
    <h2>本地数据</h2>
    <p class="hint">运行记录、Agent 配置档和项目列表保存在：</p>
    <div class="row"><code class="grow">{app.stateDir}</code><button class="ghost" onclick={() => openDir(app.stateDir).catch(notice)}>打开</button></div>
  </section>
</div>

<style>
  header { margin-bottom: var(--s-4); }
  .stack { display: flex; flex-direction: column; gap: var(--s-4); max-width: 760px; }
  h2 { font-size: var(--t-md); margin-bottom: var(--s-2); }
  p { margin: 0 0 var(--s-2); }
  pre { background: var(--panel-2); padding: var(--s-3); border-radius: var(--r-sm); font: var(--t-xs)/1.5 var(--mono); white-space: pre-wrap; max-height: 240px; overflow: auto; }
  .check { display: flex; gap: 6px; align-items: center; margin: var(--s-3) 0 0; }
  .check input { width: auto; }
</style>
