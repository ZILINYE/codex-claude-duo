<script>
  import { app, loadAgents, notice } from "../lib/app.svelte.js";
  import { call, ask } from "../lib/core.js";

  let edit = $state(null);
  const blank = (cli) => ({ id: "", name: "", cli, model: cli === "claude" ? "sonnet" : "", effort: "high", builtin: 0, isNew: true });

  async function save() {
    try {
      const saved = await call("agent-save", { id: edit.isNew ? (edit.id.trim() || null) : edit.id, name: edit.name, cli: edit.cli,
        model: edit.model.trim() || null, effort: edit.effort });
      await loadAgents();
      edit = null;
      notice("已保存 " + saved.name + "。", "info");
    } catch (e) { notice(e); }
  }
  async function remove(a) {
    if (!(await ask(`删除配置档「${a.name}」？使用它的项目需要改选其他配置档。`, { title: "删除 Agent", kind: "warning", okLabel: "删除", cancelLabel: "取消" }))) return;
    try { await call("agent-delete", { id: a.id }); await loadAgents(); } catch (e) { notice(e); }
  }
</script>

<header class="row">
  <div class="grow"><h1>Agent</h1><p class="hint">配置档 = 命令行工具 + 模型 + 推理强度。每个项目在「项目配置」里选择实现方和审查方。保存在本机，所有项目共用。</p></div>
  <button onclick={() => (edit = blank("codex"))}>新建 Codex 配置档</button>
  <button onclick={() => (edit = blank("claude"))}>新建 Claude 配置档</button>
</header>

<div class="cols">
  {#each [["codex", "Codex · 实现"], ["claude", "Claude · 审查"]] as [cli, title]}
    <section>
      <h2 class={cli}>{title}</h2>
      {#each app.agents.filter((a) => a.cli === cli) as a (a.id)}
        <div class="agent card {cli}">
          <div class="grow">
            <b>{a.name}</b>{#if a.builtin}<span class="tag">内置</span>{/if}
            <div class="hint mono">{a.id} · {a.model || "CLI 默认模型"} · {a.effort}</div>
          </div>
          <button class="ghost" onclick={() => (edit = { ...a, model: a.model || "", isNew: false })}>编辑</button>
          {#if !a.builtin}<button class="ghost" onclick={() => remove(a)}>删除</button>{/if}
        </div>
      {/each}
    </section>
  {/each}
</div>

{#if edit}
  <div class="sheet" role="dialog" aria-label="编辑 Agent">
    <form class="card" onsubmit={(e) => { e.preventDefault(); save(); }}>
      <h2>{edit.isNew ? "新建" : "编辑"} {edit.cli === "codex" ? "Codex" : "Claude"} 配置档</h2>
      <label><span>名称</span><input bind:value={edit.name} placeholder="例如：Codex 快速"/></label>
      {#if edit.isNew}<label><span>ID <small>可选，小写字母、数字、- 和 _；留空自动生成</small></span><input class="mono" bind:value={edit.id}/></label>{/if}
      <label><span>模型 {#if edit.cli === "codex"}<small>留空使用 CLI 默认</small>{/if}</span>
        <input class="mono" bind:value={edit.model} placeholder={edit.cli === "codex" ? "gpt-6.3-astra" : "claude-opus-5-5"}/></label>
      <label><span>推理强度</span><select bind:value={edit.effort}><option>low</option><option>medium</option><option>high</option></select></label>
      <div class="row end"><button type="button" class="ghost" onclick={() => (edit = null)}>取消</button><button class="primary" type="submit">保存</button></div>
    </form>
  </div>
{/if}

<style>
  header { margin-bottom: var(--s-4); gap: var(--s-2); }
  .hint { margin: 4px 0 0; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: var(--s-5); }
  h2 { font-size: var(--t-md); margin-bottom: var(--s-3); }
  h2.codex { color: var(--codex); } h2.claude { color: var(--claude); }
  .agent { display: flex; align-items: center; gap: var(--s-2); margin-bottom: var(--s-2); }
  .agent.codex { border-left: 3px solid var(--codex); } .agent.claude { border-left: 3px solid var(--claude); }
  .tag { font-size: var(--t-xs); color: var(--ink-3); border: 1px solid var(--line); border-radius: 99px; padding: 0 6px; margin-left: 6px; }
  .sheet { position: fixed; inset: 0; background: rgba(5, 8, 22, .6); display: grid; place-items: center; z-index: 10; }
  .sheet form { width: 440px; display: flex; flex-direction: column; gap: var(--s-2); }
  .end { justify-content: flex-end; }
</style>
