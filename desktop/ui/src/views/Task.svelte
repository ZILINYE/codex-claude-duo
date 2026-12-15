<script>
  import { app, saveProject, startRun, initProject, chooseProject, go } from "../lib/app.svelte.js";
  let autoApply = $state(false);
  const impl = $derived(app.agents.find((a) => a.id === (app.config?.implementer || "codex")));
  const rev = $derived(app.agents.find((a) => a.id === (app.config?.reviewer || "claude")));
  const mark = () => (app.dirty = true);
</script>

<header>
  <div><h1>任务</h1><p class="hint">写清楚这一阶段要交付什么。Codex 实现，沙盒测试，Claude 审查，循环到通过。</p></div>
</header>

{#if !app.project}
  <div class="card empty-state">
    <p>先选择要让 Duo 修改的项目文件夹。</p>
    <button class="primary" onclick={chooseProject}>选择文件夹…</button>
  </div>
{:else}
  {#if !app.initialized}
    <div class="card init">
      <p>这个项目还没有 Duo 配置。初始化会创建 <code>.duo/config.json</code> 和任务模板，并尝试识别测试命令。</p>
      <button class="primary" onclick={initProject}>初始化项目</button>
    </div>
  {/if}

  <div class="grid">
    <label class="task">
      <span>任务（.duo/{app.config?.task_file || "TASK.md"}）</span>
      <textarea bind:value={app.task} oninput={mark} spellcheck="false" placeholder="例如：给 CLI 加 --json 输出，并补充测试。"></textarea>
    </label>
    <label class="memory">
      <span>项目记忆（.duo/MEMORY.md）<small>每轮都会发给两个 agent 作为背景，最多 8000 字节</small></span>
      <textarea bind:value={app.memory} oninput={mark} spellcheck="false" placeholder="代码风格、约定、不要碰的目录……"></textarea>
    </label>
  </div>

  <div class="bar card">
    <div class="who">
      <span class="pill codex">实现 · {impl?.name || app.config?.implementer || "Codex"}</span>
      <span class="pill claude">审查 · {rev?.name || app.config?.reviewer || "Claude"}</span>
      <button class="ghost small" onclick={() => go("config")}>更换</button>
    </div>
    <span class="grow"></span>
    {#if app.dirty}<span class="hint">有未保存的修改</span>{/if}
    <label class="check"><input type="checkbox" bind:checked={autoApply}/> 通过后自动写回</label>
    <button onclick={() => saveProject()}>保存</button>
    <button class="primary" disabled={!!app.job || app.starting} onclick={() => startRun(autoApply)}>{app.job ? "运行中…" : "开始运行"}</button>
  </div>
{/if}

<style>
  header { margin-bottom: var(--s-4); }
  .hint { margin: 4px 0 0; }
  .empty-state, .init { display: flex; align-items: center; gap: var(--s-4); margin-bottom: var(--s-4); }
  .empty-state p, .init p { margin: 0; flex: 1; }
  .grid { display: grid; grid-template-columns: 3fr 2fr; gap: var(--s-4); }
  .grid label { margin: 0; display: flex; flex-direction: column; }
  textarea { flex: 1; min-height: 360px; font-family: var(--mono); font-size: var(--t-sm); }
  .memory textarea { border-color: var(--line-soft); }
  .bar { display: flex; align-items: center; gap: var(--s-3); margin-top: var(--s-4); flex-wrap: wrap; }
  .who { display: flex; gap: var(--s-2); align-items: center; }
  .pill { padding: 3px 10px; border-radius: 99px; font-size: var(--t-sm); }
  .pill.codex { background: var(--codex-dim); color: var(--codex); }
  .pill.claude { background: var(--claude-dim); color: var(--claude); }
  .small { padding: 3px 8px; font-size: var(--t-sm); }
  .check { display: flex; gap: 6px; align-items: center; margin: 0; color: var(--ink-2); }
  .check input { width: auto; }
  @media (max-width: 1100px) { .grid { grid-template-columns: 1fr; } textarea { min-height: 220px; } }
</style>
