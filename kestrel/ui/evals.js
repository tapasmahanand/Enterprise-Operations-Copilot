// Evals tab: the latest committed `make eval` report (GET /evals). Every number arrives as a
// display string formatted by the same code that writes reports/eval.md; this file only lays
// them out and never formats, rounds or recomputes a number. Nothing here calls a model.
(function () {
  const el = (id) => document.getElementById(id);
  const e = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c]));
  const table = (cols, rows, plain = []) =>
    `<table><thead><tr>${cols.map(c => `<th>${e(c)}</th>`).join("")}</tr></thead><tbody>` +
    rows.map(r => `<tr>${r.map((v, i) => `<td${i && !plain.includes(i) ? ' class="mono"' : ""}>${e(v)}</td>`).join("")}</tr>`).join("") +
    `</tbody></table>`;

  async function loadEvals() {
    const box = el("evals-body");
    box.innerHTML = '<div class="card muted">Loading the latest eval report…</div>';
    const r = await fetch("/evals");
    const v = await r.json().catch(() => ({}));
    if (r.status !== 200) { box.innerHTML = `<div class="card">${e(v.detail || "Could not load the eval report")}</div>`; return; }

    const models = v.configs.map(c =>
      `<li><b>${e(c.label)}</b>: profile <span class="mono">${e(c.profile)}</span>, supervisor + composer ` +
      `<span class="mono">${e(c.supervisor)}</span>${c.composer !== c.supervisor ? ` / <span class="mono">${e(c.composer)}</span>` : ""}, ` +
      `query rewrite <span class="mono">${e(c.rewrite)}</span></li>`).join("");
    const cp = v.console_profile || {};
    const head = `<div class="card"><h2>Latest eval run (make eval)</h2>
      <div class="row"><span>Run on <b id="evals-date">${e(v.generated_on || "unknown date")}</b></span>
        <span class="muted">· ${e(v.n_scenarios)} scenarios × ${e(v.repeats)} repeats per model · judge <span class="mono">${e(v.judge_model)}</span>
        · source <span class="mono">reports/${e(v.source)}</span> · commit <span class="mono">${e(v.git_commit || "not recorded for this run")}</span></span></div>
      <ul style="margin:8px 0 4px 18px;padding:0">${models}</ul>
      <div class="muted">This console is running profile <span class="mono">${e(cp.profile)}</span> (supervisor <span class="mono">${e(cp.supervisor)}</span>).
        A static read of the committed report: nothing on this tab calls a model or re-runs an eval.</div></div>`;

    const tiles = `<div class="card"><h2>Headline, ${e(v.highlights[0]?.config || "")}</h2><div class="evals-tiles">` +
      v.highlights.map(h => `<div class="evals-tile" title="${e(h.metric)}"><div class="muted">${e(h.title)}</div><div class="evals-num">${e(h.value)}</div></div>`).join("") +
      `</div></div>`;

    const comp = `<div class="card"><h2>Model comparison (supervisor + composer)</h2>` +
      table(["Metric", ...v.comparison.columns], v.comparison.rows.map(r => [r.metric, ...r.values])) + `</div>`;

    const ops = v.ops.length ? `<div class="card"><h2>Ops and compliance (production config)</h2>` +
      table(["Metric", "Value", "How measured"], v.ops.map(o => [o.metric, o.value, o.how]), [2]) + `</div>` : "";

    const retr = v.retrieval ? `<div class="card"><h2>Retrieval ablation (${e(v.retrieval.n_queries)} gold queries)</h2>` +
      table(v.retrieval.columns, v.retrieval.rows) + `</div>` : "";

    const fails = `<div class="card"><h2>Scenarios that failed at least one repeat</h2>` +
      (v.failing_scenarios.length
        ? table(["Model", "Scenario", "Passes", "Checks failed"], v.failing_scenarios.map(f => [f.config, f.id + (f.held_out ? " (held-out)" : ""), f.passes, f.failed_checks]))
        : '<span class="muted">None.</span>') +
      `<div class="muted" style="margin-top:6px">Full per-scenario detail: <span class="mono">reports/eval.md</span>.</div></div>`;

    box.innerHTML = head + tiles + comp + ops + retr + fails;
  }
  window.loadEvals = loadEvals;
})();
