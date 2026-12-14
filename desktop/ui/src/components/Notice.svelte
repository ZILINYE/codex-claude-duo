<script>
  import { app, notice } from "../lib/app.svelte.js";
</script>

{#if app.notice}
  <div class="notice {app.notice.kind}" role={app.notice.kind === "error" ? "alert" : "status"}>
    <p>{app.notice.text}</p>
    <button class="ghost" aria-label="关闭" onclick={() => notice(null)}>×</button>
  </div>
{/if}

<style>
  .notice {
    display: flex; gap: var(--s-3); align-items: flex-start;
    margin: 0 var(--s-5) var(--s-3); padding: var(--s-2) var(--s-3);
    border-radius: var(--r-sm); border: 1px solid var(--bad); background: var(--bad-dim);
  }
  .notice.info { border-color: var(--codex); background: var(--codex-dim); }
  p { margin: 0; flex: 1; white-space: pre-wrap; }
  button { padding: 0 8px; border: 0; font-size: var(--t-lg); line-height: 1.2; }
</style>
