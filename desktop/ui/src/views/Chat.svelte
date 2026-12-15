<script module>
  import { SvelteMap } from "svelte/reactivity";

  // A reply can outlive the page. Keep the pending turn until the core finishes.
  const sends = new SvelteMap();
  const keyFor = (project, session) => JSON.stringify([project, session]);
</script>

<script>
  import { onDestroy, tick } from "svelte";
  import { app, chooseProject, go, notice, startRun } from "../lib/app.svelte.js";
  import { ask, call } from "../lib/core.js";

  const encoder = new TextEncoder();
  const date = new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "short" });
  const fields = [["changes", "改动"], ["acceptance", "验收标准"], ["out_of_scope", "不做的事"]];
  let sessions = $state([]);
  let selected = $state(null);
  let messages = $state([]);
  let drafts = $state({});
  let loading = $state(false);
  let loadError = $state("");
  let busy = $state(false);
  let revision = $state(0);
  let retry = $state(0);
  let stream = $state();
  let input = $state();
  let mounted = true;
  onDestroy(() => { mounted = false; });
  const current = (project) => mounted && app.project === project;
  const pending = $derived(sends.get(keyFor(app.project?.path, selected)));
  const locked = $derived(busy || loading || !!loadError || !!pending);
  const draft = $derived(drafts[selected ?? ""] ?? "");
  const bytes = $derived(encoder.encode(draft).length);
  const canSend = $derived(!locked && !!draft.trim() && bytes <= 8000);
  const latestReady = $derived(messages.filter((m) => m.card?.ready && m.card.spec).at(-1)?.id);

  $effect(() => {
    void app.project;
    sessions = [];
    selected = null;
    drafts = {};
    busy = false;
  });

  $effect(() => {
    const project = app.project?.path;
    void revision;
    void sends.size;
    if (!project) return;
    let stale = false;
    call("chat-list", { project }).then((rows) => {
      if (!stale) sessions = rows;
    }).catch((e) => { if (!stale) notice(e); });
    return () => { stale = true; };
  });

  $effect(() => {
    const project = app.project?.path;
    const session = selected;
    void retry;
    loadError = "";
    messages = pending ?? [];
    loading = !!session && !pending;
    if (!project || !session || pending) return;
    let stale = false;
    call("chat-get", { project, session }).then((row) => {
      if (!stale) messages = row.messages;
    }).catch((e) => {
      if (!stale) loadError = "无法读取会话：" + e;
    }).finally(() => { if (!stale) loading = false; });
    return () => { stale = true; };
  });

  $effect(() => {
    void messages;
    if (stream) stream.scrollTop = stream.scrollHeight;
  });

  async function create(project, title) {
    const row = await call("chat-new", { project: project.path, title });
    if (!current(project)) return;
    selected = row.id;
    drafts[row.id] = drafts[""] ?? "";
    drafts[""] = "";
    revision++;
    return row.id;
  }

  async function newSession() {
    if (busy) return;
    const project = app.project;
    busy = true;
    try { await create(project); }
    catch (e) { if (current(project)) notice(e); }
    finally { if (current(project)) busy = false; }
  }

  async function remove(row) {
    const project = app.project;
    if (busy || sends.has(keyFor(project.path, row.id))) return;
    busy = true;
    try {
      const ok = await ask(`删除会话「${row.title}」及其全部消息？`,
        { title: "删除会话", kind: "warning", okLabel: "删除", cancelLabel: "取消" });
      if (!ok || !current(project)) return;
      await call("chat-delete", { project: project.path, session: row.id });
      if (!current(project)) return;
      if (selected === row.id) selected = null;
      delete drafts[row.id];
      revision++;
    } catch (e) { if (current(project)) notice(e); }
    finally { if (current(project)) busy = false; }
  }

  async function send() {
    if (!canSend) return;
    const project = app.project;
    const text = draft;
    let session = selected;
    if (!session) {
      busy = true;
      try { session = await create(project, Array.from(text.trim()).slice(0, 30).join("")); }
      catch (e) { if (current(project)) notice(e); return; }
      finally { if (current(project)) busy = false; }
      if (!session || !current(project)) return;
    }
    const key = keyFor(project.path, session);
    if (sends.has(key)) return;
    sends.set(key, [...messages, { id: "pending", role: "user", text }]);
    drafts[session] = "";
    try {
      await call("chat-send", { project: project.path, session, text });
    } catch (e) {
      if (current(project)) {
        drafts[session] = text;
        if (selected === session) notice(e);
      }
    } finally {
      // chat-send can persist the user message even when Claude fails.
      // Removing the pending turn reloads only the currently selected session.
      sends.delete(key);
    }
  }

  function shortcut(event) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !event.isComposing) {
      event.preventDefault();
      if (!event.repeat) send();
    }
  }

  async function answer(question) {
    drafts[selected] = (draft.trim() ? draft + "\n" : "") + "问题：" + question + "\n";
    await tick();
    input?.focus();
  }

  async function accept(id, run) {
    if (locked || id !== latestReady || !selected || (run && (app.job || app.starting))) return;
    const project = app.project;
    const session = selected;
    busy = true;
    try {
      const { task } = await call("chat-accept", { project: project.path, session });
      if (app.project !== project) return;
      app.task = task;
      if (!mounted || selected !== session) return;
      revision++;
      notice("已写入任务", "info");
      if (run) await startRun(false);
      else go("task");
    } catch (e) { if (current(project)) notice(e); }
    finally { if (current(project)) busy = false; }
  }
</script>

<div class="chat">
  <header>
    <h1>需求</h1>
    <p class="hint">和 Claude 说说你想做什么，确认规格后就能写入任务。</p>
  </header>
  {#if !app.project}
    <div class="card row">
      <p class="grow">先选择要让 Duo 修改的项目文件夹。</p>
      <button class="primary" onclick={chooseProject}>选择文件夹…</button>
    </div>
  {:else}
    <div class="columns">
      <aside aria-label="项目会话">
        <button class="new" disabled={busy} onclick={newSession}>新建会话</button>
        <ul class="sessions">
          {#each sessions as row (row.id)}
            {@const waiting = sends.has(keyFor(app.project.path, row.id))}
            <li class:active={selected === row.id}>
              <button class="select ghost" aria-pressed={selected === row.id} disabled={busy}
                onclick={() => selected = row.id}>
                <strong title={row.title}>{row.title}</strong>
                <span class="hint">
                  <span class:accepted={row.state === "accepted"}>{row.state === "accepted" ? "已确认" : "进行中"}</span>
                  <time datetime={row.updated_at}>{date.format(new Date(row.updated_at))}</time>
                  {#if waiting}<span class="author">思考中…</span>{/if}
                </span>
              </button>
              <button class="ghost remove" aria-label={"删除会话 " + row.title} title="删除会话"
                disabled={busy || waiting} onclick={() => remove(row)}>×</button>
            </li>
          {:else}
            <li class="empty">还没有会话。</li>
          {/each}
        </ul>
      </aside>

      <div class="conversation card">
        <div class="stream" role="log" aria-label="对话消息" bind:this={stream}>
          {#if loading}
            <p class="empty">正在读取会话…</p>
          {:else if loadError}
            <div class="row" role="alert">
              <p>{loadError}</p>
              <button onclick={() => retry++}>重试</button>
            </div>
          {:else if !messages.length}
            <p class="empty">直接发送第一条需求，Claude 会帮你梳理目标和验收标准。</p>
          {/if}
          {#each messages as message (message.id)}
            {#if message.role === "user"}
              <p class="user">{message.text}</p>
            {:else if message.card}
              {@const card = message.card}
              <article>
                <strong class="author">Claude</strong>
                <p>{card.reply}</p>
                {#if card.questions.length}
                  <ol>
                    {#each card.questions as question, index}
                      <li><button class="ghost question" disabled={locked} aria-label={`回答第 ${index + 1} 个问题：${question}`}
                        onclick={() => answer(question)}>{question}</button></li>
                    {/each}
                  </ol>
                {/if}
                {#if card.spec}
                  {@const spec = card.spec}
                  <section class="spec card" class:ready={card.ready}>
                    <div class="row">
                      <h2 class="grow">{spec.title}</h2>
                      <span class:accepted={card.ready}>{!card.ready ? "草稿" : message.id === latestReady ? "可确认" : "已有新版"}</span>
                    </div>
                    <h3>目标</h3>
                    <p>{spec.goal}</p>
                    {#each fields as [field, label]}
                      <h3>{label}</h3>
                      <ul>
                        {#each spec[field] as item}
                          <li>{item}</li>
                        {:else}
                          <li>无</li>
                        {/each}
                      </ul>
                    {/each}
                    {#if card.ready}
                      {@const unavailable = locked || message.id !== latestReady}
                      <div class="row actions">
                        <button disabled={unavailable} onclick={() => accept(message.id, false)}>确认并写入任务</button>
                        <button class="run" disabled={unavailable || !!app.job || app.starting}
                          onclick={() => accept(message.id, true)}>确认并开始运行</button>
                      </div>
                    {/if}
                  </section>
                {/if}
              </article>
            {/if}
          {/each}
          {#if pending}<p class="author" role="status">Claude 正在思考…</p>{/if}
        </div>

        <div class="composer">
          <textarea aria-label="需求消息" aria-describedby="message-limit" bind:this={input}
            placeholder="描述需求或补充细节…" rows="3" disabled={locked} value={draft}
            oninput={(event) => drafts[selected ?? ""] = event.currentTarget.value} onkeydown={shortcut}></textarea>
          <div class="row">
            <span id="message-limit" class="hint grow">
              {#if bytes > 8000}
                <span class="over" role="alert">消息超过 8000 字节，请精简后发送。</span>
              {:else}
                {bytes} / 8000 字节
              {/if}
            </span>
            <span class="hint">Ctrl / ⌘ + Enter</span>
            <button class="primary" disabled={!canSend} onclick={send}>发送</button>
          </div>
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .chat, aside, .conversation { display: flex; flex-direction: column; min-height: 0; gap: var(--s-3); }
  .chat { height: 100%; }
  p, ul, ol { margin: 0; }
  .columns { display: grid; grid-template-columns: minmax(0, 25%) minmax(0, 1fr); gap: var(--s-4); flex: 1; min-height: 0; }
  .new { color: var(--codex); border-color: var(--codex); }
  .sessions { list-style: none; padding: 0; overflow-y: auto; }
  .sessions li { display: flex; align-items: center; border-radius: var(--r-sm); }
  .sessions li:hover, .active { background: var(--panel-2); }
  .active { box-shadow: inset 2px 0 var(--codex); }
  .sessions button { padding: var(--s-2); border: 0; }
  .sessions .select { min-width: 0; flex: 1; text-align: left; padding-left: var(--s-3); }
  .select strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .select .hint { display: flex; flex-wrap: wrap; column-gap: var(--s-2); }
  .remove { color: var(--ink-3); font-size: var(--t-lg); }
  .remove:hover, .over { color: var(--bad); }
  .stream { flex: 1; overflow-y: auto; overflow-wrap: anywhere; padding-right: var(--s-2); }
  .stream > * + * { margin-top: var(--s-4); }
  .stream p, .spec li { white-space: pre-wrap; }
  .user { width: fit-content; max-width: 85%; margin-left: auto; background: var(--codex-dim);
    border-radius: var(--r-md); padding: var(--s-2) var(--s-3); }
  article { border-left: 2px solid var(--claude); padding-left: var(--s-3); }
  .author { color: var(--claude); }
  ol, .spec ul { padding-left: var(--s-5); }
  .question { white-space: pre-wrap; overflow-wrap: anywhere; color: var(--codex); text-align: left; padding: 0; border: 0; }
  .question:hover { text-decoration: underline; }
  .spec { background: var(--sky-2); }
  .spec, .actions, h3 { margin-top: var(--s-3); }
  h3 { margin-bottom: 0; }
  .ready { border-color: var(--meet); }
  .accepted { color: var(--meet); }
  .run { background: var(--meet); border-color: var(--meet); color: var(--sky); font-weight: 600; }
  .composer textarea { display: block; margin-bottom: var(--s-2); max-height: 25vh; }
</style>
