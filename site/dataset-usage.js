{
  const roleNames = {
    "post-training": "Post-training or co-training",
    transfer: "Pretraining for downstream transfer",
  };
  const controls = document.getElementById("dataset-controls");
  const role = document.getElementById("dataset-role");
  const period = document.getElementById("dataset-period");
  const status = document.getElementById("dataset-status");
  const chart = document.getElementById("dataset-chart");
  const evidence = document.getElementById("dataset-evidence");
  const overviewStatus = document.getElementById("dataset-overview-status");
  const trendSelect = document.getElementById("dataset-trend-select");
  const trendNote = document.getElementById("dataset-trend-note");
  const trendChart = document.getElementById("dataset-trend-chart");
  const trendDetail = document.getElementById("dataset-trend-detail");

  function renderRank({datasets, papers}, complete) {
    const totals = new Map();
    for (const paper of papers) {
      for (const datasetId of Object.keys(paper.datasets)) {
        totals.set(datasetId, (totals.get(datasetId) || 0) + 1);
      }
    }
    const ranks = [...totals.entries()].sort((a, b) =>
      b[1] - a[1] || datasets[a[0]].label.localeCompare(datasets[b[0]].label));
    document.getElementById("dataset-rank-note").textContent = complete
      ? "Distinct papers with a Jev-supported training use across all periods and roles."
      : "Distinct papers with a documented training use in the manual pilot.";
    const rankChart = document.getElementById("dataset-rank-chart");
    if (!ranks.length) {
      rankChart.innerHTML = '<p class="note">No qualifying training uses found.</p>';
      return;
    }
    rankChart.innerHTML = `<ol class="dataset-rank-list">${ranks.map(([id, count]) => `
      <li><a href="${escapeAttr(datasets[id].url)}">${escapeHtml(datasets[id].label)}</a>
        <span class="dataset-rank-track" aria-hidden="true"><i style="width:${100 * count / ranks[0][1]}%"></i></span>
        <span class="num">${count.toLocaleString()}</span></li>`).join("")}</ol>`;
  }

  function renderTrend(survey, complete) {
    const datasetId = trendSelect.value;
    const label = survey.datasets[datasetId].label;
    const months = Object.keys(survey.monthly).sort();
    const usage = new Map();
    for (const paper of survey.papers || []) {
      if (Object.hasOwn(paper.datasets, datasetId)) {
        usage.set(paper.month, (usage.get(paper.month) || 0) + 1);
      }
    }
    const series = [{label: "Named in full text", color: "#7A5195", counts: months.map(
      (month) => survey.monthly[month].mentions[datasetId] || 0,
    )}];
    if (complete) series.push({label: "Jev-supported training use", color: "#2258C3", counts: months.map(
      (month) => usage.get(month) || 0,
    )});
    const rates = series.map(({counts}) => counts.map(
      (count, i) => 100 * count / survey.monthly[months[i]].papers_scanned,
    ));
    const max = Math.max(0.25, Math.ceil(Math.max(...rates.flat()) * 4) / 4);
    const width = 1040, height = 330;
    const left = 60, right = 42, top = 22, bottom = 44;
    const span = width - left - right;
    const x = (i) => left + span * i / Math.max(months.length - 1, 1);
    const y = (value) => height - bottom - (height - top - bottom) * value / max;
    const axis = [];
    for (let tick = 0; tick <= 4; tick++) {
      const value = max * tick / 4;
      axis.push(`<line x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}" stroke="#e4ddd2"/>
        <text x="${left - 8}" y="${y(value) + 4}" text-anchor="end">${+value.toFixed(2)}%</text>`);
    }
    for (const i of chartTickIndices(months.length, span, 3)) {
      axis.push(`<text x="${x(i)}" y="${height - 19}" text-anchor="middle">${escapeHtml(months[i])}</text>`);
    }
    const lines = series.map(({label: seriesLabel, color, counts}, line) => {
      const points = rates[line].map((value, i) => `${x(i)},${y(value)}`).join(" ");
      const markers = counts.map((count, i) => {
        const total = survey.monthly[months[i]].papers_scanned;
        const detail = `${months[i]} · ${label} · ${seriesLabel} · ${count.toLocaleString()} of ${total.toLocaleString()} papers (${rates[line][i].toFixed(2)}%)`;
        return `<circle class="trend-point dataset-trend-point" data-detail="${escapeAttr(detail)}"
          aria-label="${escapeAttr(detail)}" tabindex="0" cx="${x(i)}" cy="${y(rates[line][i])}"
          r="3.5" fill="${color}"><title>${escapeHtml(detail)}</title></circle>`;
      });
      return `<polyline points="${points}" fill="none" stroke="${color}" stroke-width="2.5"/>${markers.join("")}`;
    });
    trendChart.innerHTML = `<div class="stack-scroll" tabindex="0" role="region" aria-label="Monthly dataset trends">
      <svg viewBox="0 0 ${width} ${height}" aria-label="${escapeAttr(label)} monthly paper shares"
        font-size="12" fill="#5c564c">${axis.join("")}${lines.join("")}</svg>
      </div><div class="dataset-key">${series.map((item) =>
        `<span><i class="swatch" style="background:${item.color}"></i>${item.label}</span>`).join("")}</div>`;
    trendDetail.hidden = false;
    trendDetail.textContent = "Hover, tap, or focus a point for the monthly paper count.";
    for (const point of trendChart.querySelectorAll("[data-detail]")) {
      for (const event of ["mouseenter", "click", "focus"]) {
        point.addEventListener(event, () => { trendDetail.textContent = point.dataset.detail; });
      }
    }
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
      (complete ? ` Jev classified ${survey.candidate_pairs.toLocaleString()} paper–dataset pairs.` : " Jev classification is pending. Training charts show the manual pilot.");
    trendNote.textContent = "Monthly shares use all successfully scanned cs.RO papers. Full-text matches include citations." +
      (complete ? "" : " The training-use series will appear after Jev classification.");
    trendSelect.innerHTML = ids.map((id) =>
      `<option value="${escapeAttr(id)}">${escapeHtml(survey.datasets[id].label)}</option>`).join("");
    document.getElementById("dataset-trend-control").hidden = false;
    trendSelect.addEventListener("change", () => renderTrend(survey, complete));
    renderTrend(survey, complete);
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
      <ul class="dataset-papers">${papers.map(({paper, uses}) => `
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
        const uses = Object.entries(stages).filter(([stage]) => role.value === "all" || role.value === stage);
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
      : `${scope} · No qualifying uses for this training role.`;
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
  readJson("analysis/dataset-survey.json").catch(() => null).then(async (survey) => {
    const complete = Array.isArray(survey?.papers);
    const data = complete ? survey : await readJson("dataset-usage.json");
    const months = complete ? Object.keys(survey.monthly) : data.papers.map((paper) => paper.month);
    loadOverview(survey, complete);
    renderRank(data, complete);
    render(data, complete, months);
    controls.hidden = !months.length;
    if (complete) document.getElementById("dataset-download").href = "analysis/dataset-survey.json";
    role.addEventListener("change", () => render(data, complete, months));
    period.addEventListener("change", () => render(data, complete, months));
  }).catch(() => {
    status.textContent = "Dataset usage records could not be loaded.";
    overviewStatus.textContent = "Dataset survey could not be loaded.";
  });
}
