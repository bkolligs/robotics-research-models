function loadDatasetLifecycle(summary) {
  const get = (name) => document.getElementById(`dataset-lifecycle-${name}`);
  const section = document.getElementById("dataset-lifecycle");
  const role = get("role"), axis = get("axis"), metric = get("metric"), windowSize = get("window");
  const chart = get("chart"), picker = get("picker"), detail = get("detail");
  const totalPapers = (rows) => rows.reduce((sum, row) => sum + (row.papers ?? 0), 0);
  const datasets = Object.entries(summary.datasets).map(([id, release], index) => ({
    id, ...release,
    color: COLORS[index] ?? `hsl(${(index * 137.508) % 360} 60% 38%)`,
    counts: Object.fromEntries(Object.entries(release.roles).map(([use, rows]) => [use, totalPapers(rows)])),
  }));
  if (!datasets.length) return;
  const selected = new Set(selectedFirst(datasets, () => false, (dataset) => dataset.counts.training)
    .slice(0, 5).map(({id}) => id));
  const monthIndex = (month) => {
    const [year, number] = month.split("-").map(Number);
    return year * 12 + number - 1;
  };

  function drawChart(active) {
    if (!active.length) {
      chart.innerHTML = '<p class="stack-detail">Choose a dataset to show its use over time.</p>';
      detail.textContent = "";
      detail.hidden = true;
      return;
    }
    const smoothed = windowSize.value === "3";
    const share = metric.value === "share";
    const byAge = axis.value === "age";
    const series = active.map((dataset) => ({...dataset, points: dataset.roles[role.value].map((row) => {
      const papers = smoothed ? row.window_papers : row.papers;
      const population = smoothed ? row.window_population : row.population;
      const months = smoothed ? row.window_months : 1;
      const value = share ? (population ? 100 * papers / population : null) : (papers === null ? null : papers / months);
      return {...row, xValue: byAge ? row.age : monthIndex(row.month), value};
    })}));
    const points = series.flatMap(({points}) => points);
    if (!points.some(({value}) => value !== null)) {
      chart.innerHTML = '<p class="stack-detail">No observations for the selected datasets and measure.</p>';
      detail.textContent = "";
      detail.hidden = true;
      return;
    }

    const minX = byAge ? 0 : Math.min(...points.map(({xValue}) => xValue));
    const maxX = Math.max(...points.map(({xValue}) => xValue));
    const rawMax = Math.max(1, ...points.map(({value}) => value ?? 0));
    const magnitude = 10 ** Math.floor(Math.log10(rawMax));
    const maxY = Math.ceil(2 * rawMax / magnitude) * magnitude / 2;
    const width = 1040, height = 380;
    const left = 63, right = 36, top = 28, bottom = 53;
    const span = width - left - right;
    const x = (value) => left + span * (value - minX) / Math.max(1, maxX - minX);
    const y = (value) => height - bottom - (height - top - bottom) * value / maxY;
    const yLabel = share ? `Share of papers with ${role.value} use` :
      `${role.value === "training" ? "Training" : "Evaluation"} papers per month${smoothed ? " (trailing average)" : ""}`;
    const xLabel = byAge ? "Months after release reference (release month = 0)" : "Paper first-submission month";
    const axes = [];
    for (let tick = 0; tick <= 5; tick++) {
      const value = maxY * tick / 5;
      axes.push(`<line x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}" stroke="#e4ddd2"/>
        <text x="${left - 8}" y="${y(value) + 4}" text-anchor="end">${value.toLocaleString()}${share ? "%" : ""}</text>`);
    }
    for (const offset of chartTickIndices(maxX - minX + 1, span, Math.max(1, Math.ceil((maxX - minX) / 10)))) {
      const value = minX + offset;
      const label = byAge ? value : `${Math.floor(value / 12)}-${String(value % 12 + 1).padStart(2, "0")}`;
      axes.push(`<text x="${x(value)}" y="${height - 32}" text-anchor="middle">${label}</text>`);
    }

    const marks = series.map(({id, label, color, points}) => {
      const path = points.map((row, i) => row.value === null ? "" :
        `${i && points[i - 1].value !== null ? "L" : "M"}${x(row.xValue)},${y(row.value)}`).join(" ");
      const visible = points.filter(({value}) => value !== null);
      const focusPoint = visible.findLast(({papers}) => papers > 0) ?? visible.at(-1);
      const dots = visible.map((row) => {
        const percent = row.window_population ? (100 * row.window_papers / row.window_population).toFixed(1) + "%" : "share unavailable";
        const monthlyShare = row.population ? ` (${(100 * row.papers / row.population).toFixed(1)}%)` : "";
        const monthly = `${row.papers} of ${row.population} papers this month${monthlyShare}`;
        const window = smoothed ? ` · ${row.window_months}-month window, ${row.window_papers} of ${row.window_population} papers (${percent})` : "";
        const text = `${label} · ${row.month} · month ${row.age} after release · ${monthly}${window}`;
        return `<circle class="trend-point" data-lifecycle-point="${escapeAttr(id)}" data-detail="${escapeAttr(text)}"
          aria-label="${escapeAttr(text)}" tabindex="${row === focusPoint ? 0 : -1}" cx="${x(row.xValue)}" cy="${y(row.value)}"
          r="3.5" fill="${color}"><title>${escapeHtml(text)}</title></circle>`;
      }).join("");
      return `<path d="${path}" fill="none" stroke="${color}" stroke-width="2.5"/>${dots}`;
    }).join("");
    chart.innerHTML = `<div class="stack-scroll" tabindex="0" role="region" aria-label="Dataset use after release chart">
      <svg viewBox="0 0 ${width} ${height}" font-size="12" fill="#5c564c">
      <text x="${left}" y="17">${escapeHtml(yLabel)}</text>${axes.join("")}${marks}
      <text x="${width / 2}" y="${height - 8}" text-anchor="middle">${xLabel}</text></svg></div>`;
    detail.textContent = "Hover, tap, or focus a point for paper counts. Use the arrow keys to move between months.";
    detail.hidden = false;
  }

  function render() {
    const use = role.value;
    const active = datasets.filter(({id}) => selected.has(id));
    const older = active.some(({released}) => released.slice(0, 7) < summary.corpus_start);
    get("coverage").textContent = `Observed corpus from ${summary.corpus_start} through ${summary.through}.` +
      (older ? " Early months are unobserved for datasets released before this period." : "");
    get("key").innerHTML = active.map(({label, color}) =>
      `<span><i class="swatch" style="background:${color}"></i>${escapeHtml(label)}</span>`).join("");
    picker.innerHTML = selectedFirst(datasets, ({id}) => selected.has(id), ({counts}) => counts[use])
      .map(({id, label, color, counts}) => `<button type="button" data-dataset-release="${escapeAttr(id)}"
        aria-pressed="${selected.has(id)}" class="${selected.has(id) ? "" : "off"}">
        <span class="swatch" style="background:${color}"></span>
        <span><strong>${escapeHtml(label)}</strong><small>${counts[use].toLocaleString()} post-release papers</small></span></button>`)
      .join("");
    get("table").innerHTML = active.map(({label, released, source, basis, roles, counts}) => {
      const last = roles[use].findLast(({papers}) => papers > 0);
      const latest = roles[use].at(-1);
      const recent = latest?.window_papers;
      return `<tr><td>${escapeHtml(label)}<small>${counts[use].toLocaleString()} total post-release papers</small></td>
        <td><a href="${escapeAttr(source)}">${released}</a><small>${escapeHtml(basis)}</small></td>
        <td>${last ? `${last.month}<small>${last.age} months after release</small>` : "None observed"}</td>
        <td>${recent ?? "—"}${recent != null && latest.window_months < 3 ? `<small>${latest.window_months} observed months</small>` : ""}</td></tr>`;
    }).join("");
    const {pre_release = 0, introduction = 0} = summary.exclusions[use];
    get("exclusions").textContent = `Excluded from the ${use} curves: ${pre_release} pre-release and ${introduction} introducing paper–dataset pairs.` +
      (summary.undated.length ? ` No sourced dates for ${summary.undated.join(", ")}. Their papers still count in the monthly share denominator.` : "");
    drawChart(active);
  }

  picker.addEventListener("click", (event) => {
    const button = event.target.closest("[data-dataset-release]");
    if (!button) return;
    const id = button.dataset.datasetRelease;
    if (selected.has(id)) selected.delete(id);
    else selected.add(id);
    render();
    picker.querySelector(`[data-dataset-release="${CSS.escape(id)}"]`).focus({preventScroll: true});
  });
  function showDetail(event) {
    const point = event.target.closest("[data-lifecycle-point]");
    if (point) detail.textContent = point.dataset.detail;
  }
  for (const event of ["pointerover", "focusin", "click"]) chart.addEventListener(event, showDetail);
  chart.addEventListener("keydown", (event) => {
    const point = event.target.closest("[data-lifecycle-point]");
    const offset = {ArrowLeft: -1, ArrowRight: 1}[event.key];
    if (!point || !offset) return;
    event.preventDefault();
    const points = [...chart.querySelectorAll(`[data-lifecycle-point="${CSS.escape(point.dataset.lifecyclePoint)}"]`)];
    const next = points[points.indexOf(point) + offset];
    if (next) {
      point.setAttribute("tabindex", "-1");
      next.setAttribute("tabindex", "0");
      next.focus();
    }
  });
  for (const control of [role, axis, metric, windowSize]) control.addEventListener("change", render);
  render();
  section.hidden = false;
}
