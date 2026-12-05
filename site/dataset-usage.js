(() => {
  const roleNames = {
    "post-training": "Post-training or co-training",
    transfer: "Pretraining for downstream transfer",
    evaluation: "Evaluation on the dataset or its benchmark",
  };
  const controls = document.getElementById("dataset-controls");
  const role = document.getElementById("dataset-role");
  const period = document.getElementById("dataset-period");
  const status = document.getElementById("dataset-status");
  const chart = document.getElementById("dataset-chart");
  const evidence = document.getElementById("dataset-evidence");
  const overviewStatus = document.getElementById("dataset-overview-status");
  const trendSelect = document.getElementById("dataset-trend-select");
  const trendMeasure = document.getElementById("dataset-trend-measure");
  const trendNote = document.getElementById("dataset-trend-note");
  const trendChart = document.getElementById("dataset-trend-chart");
  const trendDetail = document.getElementById("dataset-trend-detail");
  const rankSelect = document.getElementById("dataset-rank-select");

  function matchesRole(stage, selection) {
    return selection === "all" ? stage !== "evaluation" : stage === selection;
  }

  function renderRank({datasets, papers}, complete) {
    const totals = new Map();
    for (const paper of papers) {
      for (const [datasetId, stages] of Object.entries(paper.datasets)) {
        if (!Object.keys(stages).some(stage => matchesRole(stage, rankSelect.value))) continue;
        totals.set(datasetId, (totals.get(datasetId) || 0) + 1);
      }
    }
    const ranks = [...totals.entries()].sort((a, b) =>
      b[1] - a[1] || datasets[a[0]].label.localeCompare(datasets[b[0]].label));
    const roleLabel = rankSelect.value === "evaluation" ? "evaluation" : "training";
    document.getElementById("dataset-rank-note").textContent = complete
      ? `Distinct papers with Jev-supported ${roleLabel} use across all periods.`
      : "Distinct papers with a documented training use in the manual pilot.";
    const rankChart = document.getElementById("dataset-rank-chart");
    if (!ranks.length) {
      rankChart.innerHTML = '<p class="note">No qualifying uses found.</p>';
      return;
    }
    rankChart.innerHTML = `<ol class="dataset-rank-list">${ranks.map(([id, count]) => `
      <li><a href="${escapeAttr(datasets[id].url)}">${escapeHtml(datasets[id].label)}</a>
        <span class="dataset-rank-track" aria-hidden="true"><i style="width:${100 * count / ranks[0][1]}%"></i></span>
        <span class="num">${count.toLocaleString()}</span></li>`).join("")}</ol>`;
  }

  function renderTrend({monthly, labels, metric, measure, label, graph, detail, hidden, stacked}) {
    const months = Object.keys(monthly).sort();
    const showCounts = measure === "count";
    const population = months.map(month => monthly[month].papers_scanned ?? monthly[month].papers);
    const series = Object.entries(labels).map(([id, name], index) => {
      const color = index < COLORS.length ? COLORS[index] : `hsl(${(index * 137.508) % 360} 60% 43%)`;
      const counts = months.map(month => monthly[month][metric]?.[id] || 0);
      const values = showCounts ? counts : counts.map((count, i) => population[i] ? 100 * count / population[i] : null);
      return {id, label: name, color, counts, values};
    });
    const active = series.filter(item => !hidden.has(item.id));
    const scale = stacked
      ? months.map((_, i) => active.reduce((sum, item) => sum + (item.values[i] ?? 0), 0))
      : active.flatMap(item => item.values);
    const peak = Math.max(1, ...scale);
    const tickUnit = showCounts ? Math.max(1, 10 ** Math.floor(Math.log10(peak / 5))) : 2;
    const tickSize = Math.ceil(peak / (5 * tickUnit)) * tickUnit;
    const max = tickSize * 5;
    const width = 1040, height = 380;
    const left = 60, right = 42, top = 32, bottom = 44;
    const span = width - left - right;
    const step = span / months.length;
    const x = (i) => left + (i + 0.5) * step;
    const y = (value) => height - bottom - (height - top - bottom) * value / max;
    const unit = showCounts ? "Papers per month" : "Percentage share";
    const axis = [`<text x="${left}" y="16">${unit}</text>`];
    for (let tick = 0; tick <= 5; tick++) {
      const value = tickSize * tick;
      axis.push(`<line x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}" stroke="#e4ddd2"/>
        <text x="${left - 8}" y="${y(value) + 4}" text-anchor="end">${value.toLocaleString()}${showCounts ? "" : "%"}</text>`);
    }
    for (const i of chartTickIndices(months.length, span, 3)) {
      axis.push(`<text x="${x(i)}" y="${height - 19}" text-anchor="middle">${escapeHtml(months[i])}</text>`);
    }
    const pointDetail = (item, i) => {
      const count = item.counts[i];
      const total = population[i];
      const papers = total
        ? `${count.toLocaleString()} of ${total.toLocaleString()} papers (${(100 * count / total).toFixed(2)}%)`
        : `${count.toLocaleString()} papers`;
      return `${months[i]} · ${item.label} · ${label} · ${papers}`;
    };
    const marks = stacked ? months.flatMap((_, i) => {
      let bottom = 0;
      return active.filter(item => item.values[i] > 0).map(item => {
        const value = item.values[i];
        const topOfBar = y(bottom + value);
        const barHeight = y(bottom) - topOfBar;
        bottom += value;
        const text = pointDetail(item, i);
        return `<rect class="stack-segment" data-series-id="${escapeAttr(item.id)}" data-detail="${escapeAttr(text)}"
          aria-label="${escapeAttr(text)}" tabindex="0" x="${x(i) - step * 0.42}" y="${topOfBar}"
          width="${step * 0.84}" height="${barHeight}" fill="${item.color}"><title>${escapeHtml(text)}</title></rect>`;
      });
    }) : active.map(item => {
      const path = item.values.map((value, i) => value === null ? "" :
        `${i && item.values[i - 1] !== null ? "L" : "M"}${x(i)},${y(value)}`).join(" ");
      const last = item.values.findLastIndex(value => value > 0);
      const points = item.values.map((value, i) => {
        if (!(value > 0)) return "";
        const text = pointDetail(item, i);
        return `<circle class="trend-point" data-series-id="${escapeAttr(item.id)}" data-detail="${escapeAttr(text)}"
          aria-label="${escapeAttr(text)}" tabindex="${i === last ? 0 : -1}" cx="${x(i)}" cy="${y(value)}"
          r="4" fill="${item.color}"><title>${escapeHtml(text)}</title></circle>`;
      }).join("");
      return `<path d="${path}" fill="none" stroke="${item.color}" stroke-width="2.5"/>${points}`;
    });
    graph.innerHTML = `<div class="stack-scroll" tabindex="0" role="region" aria-label="Monthly trends">
      <svg viewBox="0 0 ${width} ${height}" aria-label="${escapeAttr(label)} · ${unit}"
        font-size="12" fill="#5c564c">${axis.join("")}${marks.join("")}</svg>
      </div><div class="legend">${series.map(({id, label, color}) =>
        `<button type="button" data-dataset-series="${escapeAttr(id)}" aria-pressed="${!hidden.has(id)}"
          class="${hidden.has(id) ? "off" : ""}"><i class="swatch" style="background:${color}"></i>
          <strong>${escapeHtml(label)}</strong></button>`).join("")}</div>`;
    detail.hidden = false;
    detail.textContent = active.length
      ? `Select a series in the legend to hide or show it. Hover, tap, or focus a ${stacked ? "bar segment" : "point"} for the paper count.`
      : "Select a series in the legend to show its trend.";
  }

  function bindTrend(graph, detail, redraw) {
    const hidden = new Set();
    function showPoint(event) {
      const point = event.target.closest("[data-detail]");
      if (point) detail.textContent = point.dataset.detail;
    }
    graph.addEventListener("pointerover", showPoint);
    graph.addEventListener("focusin", showPoint);
    graph.addEventListener("click", (event) => {
      showPoint(event);
      const toggle = event.target.closest("[data-dataset-series]");
      if (!toggle) return;
      const id = toggle.dataset.datasetSeries;
      if (hidden.has(id)) hidden.delete(id);
      else hidden.add(id);
      redraw(hidden);
      graph.querySelector(`[data-dataset-series="${CSS.escape(id)}"]`).focus({preventScroll: true});
    });
    return () => redraw(hidden);
  }

  function loadOverview(survey, complete) {
    if (!survey) {
      overviewStatus.textContent = "Showing the manual pilot. The full-text survey is pending.";
      trendNote.textContent = "Monthly trends will appear after the full-text scan.";
      return;
    }
    const months = Object.keys(survey.monthly).sort();
    const ids = Object.keys(survey.datasets);
    const totals = Object.fromEntries(ids.map((id) => [id,
      months.reduce((sum, month) => sum + (survey.monthly[month].mentions[id] || 0), 0),
    ]));
    ids.sort((a, b) => totals[b] - totals[a] || survey.datasets[a].label.localeCompare(survey.datasets[b].label));
    overviewStatus.textContent = `${survey.papers_scanned.toLocaleString()} full-text cs.RO papers scanned for ${ids.length} named datasets through ${months.at(-1)}.` +
      (complete ? ` Jev classified ${survey.candidate_pairs.toLocaleString()} paper–dataset pairs.` : " Jev classification is pending. Usage charts show the manual training pilot.");
    document.getElementById("dataset-trend-control").hidden = false;
    const labels = Object.fromEntries(ids.map(id => [id, survey.datasets[id].label]));
    const redraw = bindTrend(trendChart, trendDetail, hidden => {
      trendNote.textContent = (trendMeasure.value === "count"
        ? "Each dataset counts distinct papers per month. The stack counts a paper again for each additional dataset."
        : "Monthly shares use all successfully scanned cs.RO papers. Papers can count for several datasets, so a stack can exceed 100%.") +
        " Full-text mentions include citations." +
        (complete ? "" : " Training and evaluation trends will appear after Jev classification.");
      renderTrend({
        monthly: survey.monthly, labels, metric: trendSelect.value, measure: trendMeasure.value,
        label: trendSelect.selectedOptions[0].textContent, graph: trendChart, detail: trendDetail, hidden, stacked: true,
      });
    });
    trendSelect.addEventListener("change", redraw);
    trendMeasure.addEventListener("change", redraw);
    redraw();
  }

  function loadCharacteristics(data) {
    const section = document.getElementById("dataset-characteristics");
    const graph = document.getElementById("characteristics-chart");
    const detail = document.getElementById("characteristics-detail");
    const group = document.getElementById("characteristics-group");
    const role = document.getElementById("characteristics-role");
    const measure = document.getElementById("characteristics-measure");
    const note = document.getElementById("characteristics-note");
    const redraw = bindTrend(graph, detail, hidden => {
      note.textContent = (measure.value === "count"
        ? "Distinct papers with the selected use per characteristic each month."
        : "Share of papers with the selected use each month.") +
        " Tags describe documented dataset fields and can overlap. Papers may use a subset of those fields.";
      renderTrend({
        monthly: data.monthly[role.value], labels: data.groups[group.value].tags, metric: group.value,
        measure: measure.value, label: `${data.groups[group.value].label} · ${role.selectedOptions[0].textContent}`,
        graph, detail, hidden, stacked: false,
      });
    });
    group.addEventListener("change", redraw);
    role.addEventListener("change", redraw);
    measure.addEventListener("change", redraw);

    const groups = Object.entries(data.groups);
    const unprofiled = Object.values(data.unprofiled_datasets);
    const profileCount = Object.keys(data.datasets).length;
    document.getElementById("characteristics-coverage").textContent = unprofiled.length
      ? `${profileCount} datasets profiled. Pending profiles for ${unprofiled.join(", ")}.`
      : `Release sources for all ${profileCount} tracked datasets. Fields may vary by subset or configuration.`;
    document.getElementById("characteristics-profiles").innerHTML = `<table class="characteristics-profiles">
      <thead><tr><th scope="col">Dataset</th>${groups.map(([, info]) => `<th scope="col">${escapeHtml(info.label)}</th>`).join("")}
        <th scope="col">Release evidence</th></tr></thead>
      <tbody>${Object.values(data.datasets).map(profile => `<tr>
        <th scope="row">${escapeHtml(profile.label)}</th>
        ${groups.map(([key, info]) => `<td>${profile[key].map(tag => escapeHtml(info.tags[tag])).join(", ") || "—"}</td>`).join("")}
        <td>${escapeHtml(profile.note)}<small>${Object.entries(profile.sources).map(([name, url]) =>
          `<a href="${escapeAttr(url)}">${escapeHtml(name)}</a>`).join(" · ")}</small></td>
      </tr>`).join("")}</tbody></table>`;
    section.hidden = false;
    redraw();
  }

  function periodIndex(month) {
    const [year, number] = month.split("-").map(Number);
    return period.value === "year" ? year : year * 4 + Math.floor((number - 1) / 3);
  }

  function periodLabel(index) {
    return period.value === "year" ? String(index) : `${Math.floor(index / 4)} Q${index % 4 + 1}`;
  }

  function showEvidence(dataset, label, papers) {
    const count = papers.length;
    evidence.innerHTML = `
      <h3>${escapeHtml(dataset.label)} · ${label} · ${count} ${count === 1 ? "paper" : "papers"}</h3>
      <ul class="dataset-papers" tabindex="0" aria-label="Supporting papers">${papers.map(({paper, uses}) => `
        <li>
          <a href="https://arxiv.org/abs/${escapeAttr(paper.version)}">${escapeHtml(paper.title)}</a>
          <span class="meta">${escapeHtml(paper.month)}</span>
          ${uses.map(([stage, use]) => `
            <p class="note"><strong>${roleNames[stage]}</strong> · ${escapeHtml(use.section)}
              <span class="${use.section.startsWith("Jev-selected") ? "dataset-excerpt" : ""}">${escapeHtml(use.evidence)}</span></p>
          `).join("")}
        </li>
      `).join("")}</ul>`;
  }

  function render({datasets, papers}, complete, months) {
    if (!months.length) {
      status.textContent = "No dataset evidence is available.";
      return;
    }

    const indexes = months.map(periodIndex);
    const scannedBins = new Set(indexes);
    const start = Math.min(...indexes);
    const end = Math.max(...indexes);
    const bins = Array.from({length: end - start + 1}, (_, offset) => start + offset);
    const cells = new Map();
    const matchingPapers = new Set();
    for (const paper of papers) {
      for (const [datasetId, stages] of Object.entries(paper.datasets)) {
        const uses = Object.entries(stages).filter(([stage]) => matchesRole(stage, role.value));
        if (!uses.length) continue;
        const key = `${datasetId}:${periodIndex(paper.month)}`;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push({paper, uses});
        matchingPapers.add(paper.version);
      }
    }

    const count = matchingPapers.size;
    const scope = complete ? "Jev survey" : "Manual pilot";
    status.textContent = count
      ? `${scope} · ${count.toLocaleString()} cs.RO ${count === 1 ? "paper" : "papers"}. Select a count to see the supporting evidence.`
      : `${scope} · No qualifying uses for this role.`;
    const max = Math.max(1, ...[...cells.values()].map((rows) => rows.length));
    chart.innerHTML = `
      <div class="table-wrap dataset-scroll" tabindex="0" role="region" aria-label="Dataset usage by first submission date">
        <table class="dataset-table">
          <thead><tr><th scope="col">Dataset</th>${bins.map((bin) =>
            `<th scope="col">${periodLabel(bin)}</th>`).join("")}</tr></thead>
          <tbody>${Object.entries(datasets).map(([datasetId, dataset]) => `
            <tr>
              <th scope="row">
                <a href="${escapeAttr(dataset.url)}">${escapeHtml(dataset.label)}</a>
                <small>${escapeHtml(dataset.modality)}</small>
              </th>
              ${bins.map((bin) => {
                const key = `${datasetId}:${bin}`;
                const count = cells.get(key)?.length;
                if (!count) return complete && scannedBins.has(bin)
                  ? '<td>0</td>'
                  : '<td aria-label="No documented examples">—</td>';
                const label = `${dataset.label}, ${periodLabel(bin)}, ${count} ${count === 1 ? "paper" : "papers"}`;
                const shade = Math.round(9 + 17 * count / max);
                return `<td><button type="button" class="dataset-count" data-cell="${escapeAttr(key)}"
                  aria-pressed="false" aria-controls="dataset-evidence" aria-label="${escapeAttr(label)}"
                  style="--dataset-shade:${shade}%">${count}</button></td>`;
              }).join("")}
            </tr>`).join("")}</tbody>
        </table>
      </div>`;
    evidence.replaceChildren();
    chart.onclick = (event) => {
      const button = event.target.closest("[data-cell]");
      if (!button) return;
      chart.querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
      button.setAttribute("aria-pressed", "true");
      const [datasetId, bin] = button.dataset.cell.split(":");
      showEvidence(datasets[datasetId], periodLabel(Number(bin)), cells.get(button.dataset.cell));
    };
  }

  const readJson = (url) => fetch(url).then((response) => {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  });
  async function loadDatasetCharts() {
    const survey = await readJson("analysis/dataset-survey.json").catch(() => null);
    const complete = survey?.schema === 2 && Array.isArray(survey.papers);
    const data = complete ? survey : await readJson("dataset-usage.json");
    const months = complete ? Object.keys(survey.monthly) : data.papers.map((paper) => paper.month);
    loadOverview(survey, complete);
    renderRank(data, complete);
    render(data, complete, months);
    controls.hidden = !months.length;
    if (complete) {
      document.getElementById("dataset-download").href = "analysis/dataset-survey.json";
      document.getElementById("dataset-corpus-link").hidden = false;
      document.getElementById("dataset-rank-control").hidden = false;
      trendSelect.querySelector('[value="training"]').disabled = false;
      for (const select of [trendSelect, rankSelect, role]) {
        select.querySelector('[value="evaluation"]').disabled = false;
      }
      rankSelect.addEventListener("change", () => renderRank(data, complete));
    }
    role.addEventListener("change", () => render(data, complete, months));
    period.addEventListener("change", () => render(data, complete, months));
    if (complete) {
      const loadAnalysis = async (name, renderAnalysis) => {
        const analysis = await readJson(`analysis/dataset-${name}.json`).catch(() => null);
        if (analysis?.source_database_sha256 === survey.source_database_sha256) renderAnalysis(analysis);
      };
      await Promise.all([
        loadAnalysis("characteristics", loadCharacteristics),
        loadAnalysis("lifecycle", loadDatasetLifecycle),
      ]);
    }
  }

  const panel = document.getElementById("datasets-panel");
  function loadWhenVisible() {
    if (panel.hidden) return;
    observer.disconnect();
    loadDatasetCharts().catch(() => {
      status.textContent = "Dataset usage records could not be loaded.";
      overviewStatus.textContent = "Dataset survey could not be loaded.";
    });
  }
  const observer = new MutationObserver(loadWhenVisible);
  observer.observe(panel, {attributes: true, attributeFilter: ["hidden"]});
  loadWhenVisible();
})();
