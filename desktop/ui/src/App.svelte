<script>
  import { app, boot } from "./lib/app.svelte.js";
  import { checkUpdate, autoUpdateEnabled } from "./lib/update.js";
  import Sidebar from "./components/Sidebar.svelte";
  import Notice from "./components/Notice.svelte";
  import Chat from "./views/Chat.svelte";
  import Task from "./views/Task.svelte";
  import Run from "./views/Run.svelte";
  import History from "./views/History.svelte";
  import Iterate from "./views/Iterate.svelte";
  import Config from "./views/Config.svelte";
  import Agents from "./views/Agents.svelte";
  import Settings from "./views/Settings.svelte";

  const VIEWS = { chat: Chat, task: Task, run: Run, history: History, iterate: Iterate, config: Config, agents: Agents, settings: Settings };
  const View = $derived(VIEWS[app.view]);

  document.documentElement.dataset.theme = "dark";
  boot().then(async () => {
    if (app.frozen && (await autoUpdateEnabled())) checkUpdate({ quiet: true });
  });
</script>

<div class="shell">
  <Sidebar />
  <main>
    <Notice />
    <div class="page"><View /></div>
  </main>
</div>

<style>
  .shell { display: flex; height: 100%; }
  main { flex: 1; min-width: 0; display: flex; flex-direction: column; padding-top: var(--s-4);
    background: radial-gradient(1200px 600px at 70% -10%, rgba(43, 212, 196, .05), transparent 60%),
                radial-gradient(900px 500px at 110% 40%, rgba(255, 138, 61, .04), transparent 60%); }
  .page { flex: 1; overflow: auto; padding: var(--s-2) var(--s-5) var(--s-6); }
</style>
