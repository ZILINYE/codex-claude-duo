<script>
  import { app, saveProject, initProject, notice, go } from "../lib/app.svelte.js";
  import { splitArgs, joinArgs, lines, openDir } from "../lib/core.js";

  let f = $state(null);
  function fill() {
    const c = app.config || {};
    f = {
      review: !!c.review_only, check: joinArgs(c.check), python: c.python || "",
      only: (c.only || []).join("\n"), exclude: (c.exclude || []).join("\n"),
      implementer: c.implementer || "", reviewer: c.reviewer || "",
      codex_model: c.codex_model || "", claude_model: c.claude_model || "sonnet", effort: c.effort || "high",
      rounds: c.rounds ?? 3, timeout: c.timeout ?? 1200, test_timeout: c.test_timeout ?? 180,
      base_branch: c.base_branch || "main", rel_file: c.release?.file || "", rel_pattern: c.release?.pattern || "",
    };
  }
  $effect(() => { void app.project?.path; void app.config; fill(); });

  async function save() {
    const check = splitArgs(f.check);
    if ((f.rel_file && !f.rel_pattern) || (!f.rel_file && f.rel_pattern)) { notice("发版规则需要同时填写文件和匹配规则。"); return; }
    const cfg = {
      ...app.config,
      review_only: f.review, check: f.review || !check.length ? null : check, python: f.python.trim() || null,
      only: lines(f.only), exclude: lines(f.exclude),
      implementer: f.implementer || null, reviewer: f.reviewer || null,
      codex_model: f.codex_model.trim() || null, claude_model: f.claude_model.trim() || "sonnet", effort: f.effort,
      rounds: +f.rounds, timeout: +f.timeout, test_timeout: +f.test_timeout,
      base_branch: f.base_branch.trim() || "main",
      release: f.rel_file ? { file: f.rel_file.trim(), pattern: f.rel_pattern } : null,
    };
    const old = app.config;
    app.config = cfg;
    if (!(await saveProject({ requireTask: false }))) app.config = old;
  }
  const codexAgents = $derived(app.agents.filter((a) => a.cli === "codex"));
  const claudeAgents = $derived(app.agents.filter((a) => a.cli === "claude"));
</script>

<header class="row">
  <div class="grow"><h1>项目配置</h1><p class="hint">保存在项目的 <code>.duo/config.json</code>。</p></div>
  {#if app.project}<button class="ghost" onclick={() => openDir(app.project.path)}>在文件管理器中打开</button>{/if}
</header>

{#if !app.project}
  <p class="empty">先选择项目。</p>
{:else if !app.initialized}
  <div class="card row"><p class="grow">项目还没有初始化。</p><button class="primary" onclick={initProject}>初始化项目</button></div>
{:else if f}
  <form onsubmit={(e) => { e.preventDefault(); save(); }}>
    <section class="card">
      <h2>Agent</h2>
      <div class="two">
        <label><span>实现（Codex）</span>
          <select bind:value={f.implementer}>
            <option value="">不用配置档：使用下方「模型」</option>
            {#each codexAgents as a}<option value={a.id}>{a.name}</option>{/each}
          </select></label>
        <label><span>审查（Claude）</span>
          <select bind:value={f.reviewer}>
            <option value="">不用配置档：使用下方「模型」</option>
            {#each claudeAgents as a}<option value={a.id}>{a.name}</option>{/each}
          </select></label>
      </div>
      <button type="button" class="ghost" onclick={() => go("agents")}>管理 Agent 配置档…</button>
    </section>

    <section class="card">
      <h2>验收</h2>
      <div class="row radios">
        <label><input type="radio" bind:group={f.review} value={false}/> 运行测试（推荐）</label>
        <label><input type="radio" bind:group={f.review} value={true}/> 只审查，不跑测试</label>
      </div>
      <label><span>测试命令 <small>@python 表示 Python 解释器，例如 @python -m pytest -q</small></span>
        <input class="mono" bind:value={f.check} disabled={f.review}/></label>
      <label><span>Python 解释器 <small>可选，例如 .venv/Scripts/python.exe</small></span><input class="mono" bind:value={f.python}/></label>
      <div class="two">
        <label><span>允许修改的路径 <small>每行一个，留空表示不限</small></span><textarea rows="4" class="mono" bind:value={f.only}></textarea></label>
        <label><span>忽略的文件或目录名 <small>每行一个</small></span><textarea rows="4" class="mono" bind:value={f.exclude}></textarea></label>
      </div>
    </section>

    <section class="card">
      <h2>轮次与超时</h2>
      <div class="three">
        <label><span>最多轮次</span><input type="number" min="1" max="8" bind:value={f.rounds}/></label>
        <label><span>单次调用超时（秒）</span><input type="number" min="1" max="7200" bind:value={f.timeout}/></label>
        <label><span>测试超时（秒）</span><input type="number" min="1" max="3600" bind:value={f.test_timeout}/></label>
      </div>
      <details>
        <summary>不用配置档时的模型</summary>
        <div class="three">
          <label><span>Codex 模型 <small>留空用 CLI 默认</small></span><input class="mono" bind:value={f.codex_model}/></label>
          <label><span>Claude 模型</span><input class="mono" bind:value={f.claude_model}/></label>
          <label><span>推理强度</span><select bind:value={f.effort}><option>low</option><option>medium</option><option>high</option></select></label>
        </div>
      </details>
    </section>

    <section class="card">
      <h2>版本迭代</h2>
      <div class="three">
        <label><span>基准分支</span><input class="mono" bind:value={f.base_branch}/></label>
        <label><span>版本号所在文件 <small>可选</small></span><input class="mono" placeholder="duo.py" bind:value={f.rel_file}/></label>
        <label><span>版本号匹配规则 <small>一个捕获组</small></span><input class="mono" placeholder={'__version__ = "([^"]+)"'} bind:value={f.rel_pattern}/></label>
      </div>
    </section>

    <div class="row actions"><button type="button" class="ghost" onclick={fill}>还原</button><button class="primary" type="submit">保存配置</button></div>
  </form>
{/if}

<style>
  header { margin-bottom: var(--s-4); }
  .hint { margin: 4px 0 0; }
  form { display: flex; flex-direction: column; gap: var(--s-4); max-width: 1000px; }
  h2 { font-size: var(--t-md); margin-bottom: var(--s-3); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: var(--s-4); }
  .three { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--s-4); }
  .radios { gap: var(--s-5); margin-bottom: var(--s-2); }
  .radios label { display: flex; align-items: center; gap: 6px; margin: 0; color: var(--ink); font-size: var(--t-md); }
  .radios input { width: auto; }
  summary { cursor: pointer; color: var(--ink-3); margin: var(--s-2) 0; }
  .actions { justify-content: flex-end; }
</style>
