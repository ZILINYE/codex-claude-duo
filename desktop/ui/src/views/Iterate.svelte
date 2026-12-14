<script>
  // Version iteration on a Git project: branch → run → write back → commit and push → PR → release.
  import { app, notice, go } from "../lib/app.svelte.js";
  import { call, ask, openUrl } from "../lib/core.js";

  let git = $state(null);
  let branchName = $state("");
  let runs = $state([]);
  let runId = $state("");
  let message = $state("");
  let prTitle = $state("");
  let prBody = $state("");
  let pr = $state(null);
  let release = $state(null);
  let busy = $state("");

  const firstLine = (t) => /把这里替换成/.test(t || "") ? "" :
    String(t || "").split(/\r?\n/).map((s) => s.replace(/^#+\s*/, "").trim()).find((s) => s && !/^本阶段交付目标$/.test(s)) || "";

  async function refresh() {
    if (!app.project) return;
    try {
      git = await call("git-status", { project: app.project.path });
      const all = await call("runs", { project: app.project.path, limit: 30 });
      runs = all.filter((r) => r.state === "已写回");
      if (!runs.some((r) => r.id === runId)) runId = runs[0]?.id || "";
      if (!message) message = firstLine(app.task);
      if (!prTitle) prTitle = message;
    } catch (e) { git = null; notice(e); }
  }
  $effect(() => { void app.project?.path; void app.job; refresh(); });

  async function step(name, fn) {
    busy = name;
    try { await fn(); } catch (e) { notice(e); }
    busy = "";
    await refresh();
  }
  const newBranch = () => step("branch", async () => {
    await call("git-branch", { project: app.project.path, name: branchName.trim() });
    notice("已新建分支 " + branchName.trim() + "。", "info");
    branchName = ""; pr = null;
  });
  const commit = () => step("commit", async () => {
    const r = await call("git-commit", { project: app.project.path, message, run: runId || null });
    notice(`已提交 ${r.commit}（${r.files.length} 个文件）` + (r.pushed ? "并推送。" : "。没有 origin，未推送。"), "info");
  });
  const openPr = () => step("pr", async () => {
    pr = await call("git-pr", { project: app.project.path, title: prTitle, body: prBody });
    await openUrl(pr.url);
  });
  const checkRelease = () => step("release-info", async () => { release = await call("release-info", { project: app.project.path }); });
  const doRelease = () => step("release", async () => {
    const ok = await ask(`把 ${git.base} 的最新提交 ${release.commit} 打上标签 ${release.tag} 并推送？\n\n推送后由仓库的 CI（例如 GitHub Actions）构建并发布。标签推送后不会自动撤回。`,
      { title: "发布版本", kind: "warning", okLabel: "发布", cancelLabel: "取消" });
    if (!ok) return;
    release = await call("release", { project: app.project.path, tag: release.tag });
    notice(`已推送 ${release.tag}。构建约 6 分钟。`, "info");
    if (release.actions) await openUrl(release.actions);
  });
  const onBase = $derived(git?.repo && git.branch === git.base);
</script>

<header class="row">
  <div class="grow"><h1>版本迭代</h1><p class="hint">在开发分支上运行 Duo，写回后提交、推送并开 PR；合并后一键发版。</p></div>
  <button class="ghost" onclick={refresh}>刷新</button>
</header>

{#if !app.project}
  <p class="empty">先选择项目。</p>
{:else if git && !git.repo}
  <div class="card">这个项目不是 Git 仓库。版本迭代需要 Git。</div>
{:else if git}
  <div class="status card row">
    <span>分支 <b class="mono">{git.branch || "（分离头指针）"}</b></span>
    <span>基准 <b class="mono">{git.base}</b></span>
    <span>{git.github ? "GitHub · " + git.github : git.remote || "没有 origin"}</span>
    <span class:warn={git.dirty.length}>{git.dirty.length ? git.dirty.length + " 个未提交改动" : "工作区干净"}</span>
    <span class="hint">{git.gh ? "已安装 gh" : "未安装 gh：PR 将在浏览器中创建"}</span>
  </div>

  <ol class="steps">
    <li class="card" class:done={!onBase}>
      <h2>新建开发分支</h2>
      <p class="hint">从 origin/{git.base} 拉出新分支。需要工作区没有未提交改动。</p>
      <div class="row"><input class="grow" placeholder="例如 feat/json-output" bind:value={branchName}/>
        <button class="primary" disabled={!branchName.trim() || busy || git.dirty.length} onclick={newBranch}>新建分支</button></div>
    </li>
    <li class="card">
      <h2>运行并写回</h2>
      <p class="hint">在「任务」写需求并运行，通过后在「历史」写回。</p>
      <div class="row"><button onclick={() => go("task")}>去写任务</button><button class="ghost" onclick={() => go("history")}>去历史写回</button></div>
    </li>
    <li class="card">
      <h2>提交并推送</h2>
      <p class="hint">只提交所选运行写回的文件。</p>
      <label><span>写回的运行</span>
        <select bind:value={runId}>
          {#each runs as r}<option value={r.id}>{r.id} · {r.files?.length || 0} 个文件</option>{/each}
          <option value="">不指定：提交所有已跟踪文件的改动</option>
        </select></label>
      <label><span>提交说明</span><input bind:value={message}/></label>
      <button class="primary" disabled={onBase || !message.trim() || busy} onclick={commit}>提交并推送</button>
      {#if onBase}<span class="hint">当前在 {git.base}，请先新建开发分支。</span>{/if}
    </li>
    <li class="card">
      <h2>创建 Pull Request</h2>
      <label><span>标题</span><input bind:value={prTitle}/></label>
      <label><span>说明</span><textarea rows="3" bind:value={prBody}></textarea></label>
      <div class="row"><button class="primary" disabled={onBase || !git.github || !prTitle.trim() || busy} onclick={openPr}>{git.gh ? "创建 PR" : "在浏览器中创建 PR"}</button>
        {#if pr}<button class="ghost" onclick={() => openUrl(pr.url)}>打开 {pr.created ? "新" : ""}PR</button>{/if}</div>
    </li>
    <li class="card">
      <h2>发布版本</h2>
      {#if !git.release}
        <p class="hint">在「项目配置」填写发版规则（版本号所在文件和匹配规则）后可用。</p>
      {:else}
        <p class="hint">PR 合并后，读取 origin/{git.base} 上的版本号，打标签并推送。</p>
        <div class="row">
          <button disabled={busy} onclick={checkRelease}>读取版本号</button>
          {#if release}
            <span class="mono">{release.tag} · {release.commit}</span>
            {#if release.exists}<span class="hint">已发布</span>
              {#if release.releases}<button class="ghost" onclick={() => openUrl(release.releases)}>查看发布</button>{/if}
            {:else}<button class="primary" disabled={busy} onclick={doRelease}>发布 {release.tag}…</button>{/if}
          {/if}
        </div>
      {/if}
    </li>
  </ol>
  {#if busy}<p class="hint">正在执行…</p>{/if}
{/if}

<style>
  header { margin-bottom: var(--s-4); }
  .hint { margin: 4px 0 var(--s-2); }
  .status { gap: var(--s-5); margin-bottom: var(--s-4); font-size: var(--t-sm); color: var(--ink-2); }
  .status b { color: var(--ink); }
  .warn { color: var(--claude); }
  .steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: var(--s-4); counter-reset: s; }
  .steps li { counter-increment: s; position: relative; padding-left: 52px; }
  .steps li::before { content: counter(s); position: absolute; left: 16px; top: 16px; width: 24px; height: 24px; border-radius: 50%;
    display: grid; place-items: center; font-size: var(--t-sm); border: 1px solid var(--line); color: var(--ink-2); }
  .steps li.done::before { background: var(--codex); color: #0b1026; border-color: var(--codex); }
  h2 { font-size: var(--t-md); }
  label { margin-top: var(--s-2); }
</style>
