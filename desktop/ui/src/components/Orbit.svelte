<script>
  // The signature view: Codex and Claude as a binary star around the sandbox core.
  // Each hand-off sends a beam of light between them; passing merges the two rings.
  let { status = null, active = false } = $props();

  const W = 800, H = 330, CX = 400, CY = 160, RX = 230, RY = 62;
  const reduce = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  let theta = $state(0);
  let spread = $state(1);           // 1 = full orbit, 0 = merged (passed)
  let beam = $state(null);          // {from, to, t0}
  let now = $state(0);
  let lastPhase = null;

  const phase = $derived(status?.phase || null);
  const state = $derived(status?.state || null);
  const passed = $derived(state === "passed" || state === "reviewed_only");
  const failed = $derived(state && state !== "running" && !passed);
  const rounds = $derived(status?.rounds || 3);
  const round = $derived(status?.round || 0);
  const running = $derived(state === "running");

  function pos(which) {
    if (which === "core") return { x: CX, y: CY, z: 0 };
    const a = theta + (which === "claude" ? 0 : Math.PI);
    const r = spread;
    return { x: CX + Math.cos(a) * RX * r, y: CY + Math.sin(a) * RY * r, z: Math.sin(a) };
  }

  // Who hands off to whom when the phase changes.
  function handoff(prev, next) {
    if (next === "implement") return [prev === "review" ? "claude" : "core", "codex"];
    if (next === "check") return ["codex", "core"];
    if (next === "review") return [prev === "check" ? "core" : "codex", "claude"];
    if (next === "final") return ["claude", "core"];
    return null;
  }

  $effect(() => {
    const p = phase;
    if (p && p !== lastPhase) {
      const pair = handoff(lastPhase, p);
      if (pair && !reduce) beam = { from: pair[0], to: pair[1], t0: performance.now() };
      lastPhase = p;
    }
    if (!status) lastPhase = null;
  });

  $effect(() => {
    let raf, prev = performance.now();
    const tick = (t) => {
      const dt = Math.min(64, t - prev); prev = t; now = t;
      if (!reduce) theta += dt * (running ? 0.00009 : 0.00003);
      const target = passed ? 0.17 : 1;
      spread += (target - spread) * Math.min(1, dt / 260);
      if (beam && t - beam.t0 > 1200) beam = null;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  });

  function beamPoints() {
    if (!beam) return [];
    const a = pos(beam.from), b = pos(beam.to);
    const c = { x: (a.x + b.x) / 2, y: Math.min(a.y, b.y) - 90 };
    const k = Math.min(1, (now - beam.t0) / 900);
    const at = (t) => ({ x: (1 - t) ** 2 * a.x + 2 * (1 - t) * t * c.x + t * t * b.x,
                         y: (1 - t) ** 2 * a.y + 2 * (1 - t) * t * c.y + t * t * b.y });
    return Array.from({ length: 14 }, (_, i) => ({ ...at(Math.max(0, k - i * 0.025)), o: (1 - i / 14) * (1 - Math.max(0, (now - beam.t0 - 900) / 300)), r: 5 - i * 0.28 }));
  }

  const busy = (who) => running && ((who === "codex" && phase === "implement") || (who === "claude" && phase === "review") ||
                                    (who === "core" && (phase === "check" || phase === "final")));
  const label = (who) => {
    if (passed) return "通过";
    if (failed) return "已停止";
    if (!running) return "待命";
    return busy(who) ? { codex: "实现中", claude: "审查中", core: phase === "final" ? "复测中" : "测试中" }[who] : "等待";
  };

  const stars = $derived.by(() => {
    void theta; void spread;
    return ["codex", "claude"].map((w) => ({ w, ...pos(w) })).sort((a, b) => a.z - b.z);
  });
  const arc = (i) => {
    const r = 46, seg = (2 * Math.PI) / rounds, gap = 0.12;
    const a0 = -Math.PI / 2 + i * seg + gap / 2, a1 = a0 + seg - gap;
    return `M ${CX + r * Math.cos(a0)} ${CY + r * Math.sin(a0)} A ${r} ${r} 0 0 1 ${CX + r * Math.cos(a1)} ${CY + r * Math.sin(a1)}`;
  };
</script>

<svg viewBox="0 0 {W} {H}" class:dim={failed} role="img" aria-label="Codex 与 Claude 的协作状态：{label('codex')}，{label('claude')}">
  <defs>
    {#each [["codex", "var(--codex)"], ["claude", "var(--claude)"], ["core", "var(--check)"]] as [id, c]}
      <radialGradient id="g-{id}">
        <stop offset="0" stop-color="#fff" stop-opacity=".95"/>
        <stop offset=".35" stop-color={c} stop-opacity=".95"/>
        <stop offset="1" stop-color={c} stop-opacity="0"/>
      </radialGradient>
    {/each}
  </defs>

  <ellipse cx={CX} cy={CY} rx={RX * spread} ry={RY * spread} class="orbit"/>
  {#each Array(rounds) as _, i}
    <path d={arc(i)} class="tick" class:done={i < round - (running ? 1 : 0) || (passed && i < round)} class:now={running && i === round - 1}/>
  {/each}

  <g class="core" class:busy={busy("core")}>
    {#if busy("core")}<circle cx={CX} cy={CY} r="30" class="halo core-halo"/>{/if}
    <circle cx={CX} cy={CY} r="20" fill="url(#g-core)"/>
    {#if spread > 0.6}<text x={CX} y={CY + 76} class="lbl">沙盒 · {label("core")}</text>{/if}
  </g>

  {#each stars as s (s.w)}
    {@const sc = 0.85 + 0.15 * (s.z + 1) / 2}
    <g class="star {s.w}" class:busy={busy(s.w)}>
      {#if busy(s.w)}
        <circle cx={s.x} cy={s.y} r={34 * sc} class="halo"/>
        <circle cx={s.x} cy={s.y} r={34 * sc} class="halo late"/>
      {/if}
      <circle cx={s.x} cy={s.y} r={46 * sc} fill="url(#g-{s.w})" opacity={0.35 + 0.65 * sc}/>
      <circle cx={s.x} cy={s.y} r={22 * sc} class="ring"/>
      {#if spread > 0.6}
        <text x={s.x} y={s.y + 62 * sc} class="name">{s.w === "codex" ? "Codex" : "Claude"}</text>
        <text x={s.x} y={s.y + 80 * sc} class="lbl">{label(s.w)}</text>
      {/if}
    </g>
  {/each}

  {#each beamPoints() as p}
    <circle cx={p.x} cy={p.y} r={Math.max(0.5, p.r)} class="beam" opacity={p.o}/>
  {/each}

  {#if passed && spread < 0.4}
    <circle cx={CX} cy={CY} r="64" class="meet"/>
    <text x={CX} y={CY + 108} class="name meet-t">{state === "passed" ? "双重验收通过" : "审查通过"}</text>
  {/if}
</svg>

<style>
  svg { width: 100%; height: auto; max-height: 340px; display: block; transition: opacity var(--slow); }
  svg.dim { opacity: .55; }
  .orbit { fill: none; stroke: var(--line); stroke-dasharray: 2 6; }
  .tick { fill: none; stroke: var(--line); stroke-width: 4; stroke-linecap: round; }
  .tick.done { stroke: var(--meet); }
  .tick.now { stroke: var(--check); animation: blink 1.4s infinite; }
  .ring { fill: none; stroke-width: 3; }
  .codex .ring { stroke: var(--codex); } .claude .ring { stroke: var(--claude); }
  .halo { fill: none; stroke-width: 2; transform-box: fill-box; transform-origin: center; animation: halo 1.8s var(--ease) infinite; }
  .halo.late { animation-delay: .9s; }
  .codex .halo { stroke: var(--codex); } .claude .halo { stroke: var(--claude); } .core-halo { stroke: var(--check); }
  .beam { fill: var(--meet); }
  .name { fill: var(--ink); font-size: 15px; font-weight: 600; text-anchor: middle; }
  .lbl { fill: var(--ink-3); font-size: 12px; text-anchor: middle; }
  .meet { fill: none; stroke: var(--meet); stroke-width: 2; transform-box: fill-box; transform-origin: center; animation: meet 2.4s var(--ease) infinite; }
  .meet-t { fill: var(--meet); }
  @keyframes halo { from { transform: scale(1); opacity: .9; } to { transform: scale(1.9); opacity: 0; } }
  @keyframes meet { 0% { transform: scale(.6); opacity: 1; } 100% { transform: scale(1.5); opacity: 0; } }
  @keyframes blink { 50% { opacity: .35; } }
</style>
