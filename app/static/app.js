const form = document.querySelector("#search-form");
const queryInput = document.querySelector("#query");
const clearButton = document.querySelector("#clear-query");
const statusBox = document.querySelector("#status");
const summary = document.querySelector("#summary");
const analysis = document.querySelector("#analysis");
const resultsSection = document.querySelector("#results-section");
const results = document.querySelector("#results");
const externalSection = document.querySelector("#external-section");
const relatedAiSection = document.querySelector("#related-ai-section");
const topAiKeywords = document.querySelector("#top-ai-keywords");

function syncActiveTopKeyword(value) {
  if (!topAiKeywords) return;
  const normalized = (value || "").trim().toLowerCase();
  topAiKeywords.querySelectorAll(".top-ai-chip").forEach((chip) => {
    const trigger = chip.querySelector(".top-ai-trigger");
    const matches = trigger && trigger.dataset.keyword.trim().toLowerCase() === normalized;
    chip.classList.toggle("is-active", Boolean(matches));
  });
}

function formatHeatScore(value) {
  const num = Number(value) || 0;
  if (num >= 1000) return `${(num / 1000).toFixed(num >= 10000 ? 0 : 1)}k`;
  return String(num);
}

function renderTopAiKeywords(items) {
  if (!topAiKeywords || !Array.isArray(items) || !items.length) return;
  topAiKeywords.innerHTML = items.map((item, index) => {
    const count = Number(item.count) || 0;
    const hasWebScore = typeof item.web_score === "number" && Number.isFinite(item.web_score);
    let badge = "";
    if (hasWebScore) {
      const tip = count > 0
        ? `近 30 天 HN 討論數：${item.web_score}（站內搜尋：${count}）`
        : `近 30 天 HN 討論數：${item.web_score}`;
      badge = `<span class="top-ai-count" title="${tip}">${formatHeatScore(item.web_score)}</span>`;
    } else if (count > 0) {
      badge = `<span class="top-ai-count" title="站內搜尋次數">${count}</span>`;
    }
    const term = escapeHtml(item.term);
    const url = escapeHtml(item.url);
    return `
      <div class="top-ai-chip">
        <button type="button" class="top-ai-trigger" data-keyword="${term}">
          <span class="top-ai-rank">${index + 1}</span>
          <span class="top-ai-term">${term}</span>
          ${badge}
        </button>
        <a class="top-ai-ext" href="${url}" data-keyword="${term}" target="_blank" rel="noopener noreferrer" aria-label="直接以 Google 搜尋 ${term}" title="直接 Google 搜尋">↗</a>
      </div>
    `;
  }).join("");
  syncActiveTopKeyword(queryInput.value);
}

async function refreshTopAiKeywords() {
  if (!topAiKeywords) return;
  try {
    const response = await fetch("/api/top-ai-keywords");
    if (!response.ok) return;
    const data = await response.json();
    if (Array.isArray(data.items)) renderTopAiKeywords(data.items);
  } catch {
    // Keep server-rendered fallback order
  }
}

async function recordExternalKeywordHit(keyword) {
  if (!keyword) return;
  try {
    const response = await fetch(
      `/api/top-ai-keywords/hit?q=${encodeURIComponent(keyword)}`,
      { method: "POST", keepalive: true }
    );
    if (!response.ok) return;
    const data = await response.json();
    if (Array.isArray(data.items)) renderTopAiKeywords(data.items);
  } catch {
    // Ignore transient tracking failures
  }
}

if (topAiKeywords) {
  syncActiveTopKeyword(queryInput.value);
  refreshTopAiKeywords();
  topAiKeywords.addEventListener("click", (event) => {
    const extLink = event.target.closest(".top-ai-ext");
    if (extLink) {
      recordExternalKeywordHit(extLink.dataset.keyword || "");
      return;
    }
    const trigger = event.target.closest(".top-ai-trigger");
    if (!trigger) return;
    const keyword = trigger.dataset.keyword || "";
    queryInput.value = keyword;
    updateClearButton();
    syncActiveTopKeyword(keyword);
    if (typeof form.requestSubmit === "function") {
      form.requestSubmit();
    } else {
      form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
    }
  });
}

function updateClearButton() {
  if (clearButton) clearButton.disabled = !queryInput.value;
}

if (clearButton) {
  updateClearButton();
  queryInput.addEventListener("input", () => {
    updateClearButton();
    syncActiveTopKeyword(queryInput.value);
  });
  clearButton.addEventListener("click", () => {
    queryInput.value = "";
    updateClearButton();
    syncActiveTopKeyword("");
    queryInput.focus();
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = queryInput.value.trim();
  const selected = [...document.querySelectorAll('input[name="source"]:checked')]
    .map((input) => input.value);
  const showExternalZh = selected.includes("external_zh");
  const sources = selected.filter((value) => value !== "external_zh");
  statusBox.hidden = false;
  statusBox.textContent = "正在搜尋各來源…";
  summary.hidden = true;
  analysis.hidden = true;
  resultsSection.hidden = true;
  externalSection.hidden = true;
  relatedAiSection.hidden = true;

  if (!sources.length && showExternalZh) {
    statusBox.hidden = true;
    externalSection.hidden = false;
    renderExternalLinks(query);
    renderRelatedAiOnly(query);
    return;
  }

  try {
    const params = new URLSearchParams({ q: query, limit: "10" });
    if (sources.length) params.set("sources", sources.join(","));
    const response = await fetch(`/api/search?${params}`);
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "搜尋失敗");
    render(data, query, showExternalZh);
  } catch (error) {
    statusBox.textContent = error.message;
  }
});

function render(data, query, showExternalZh = true) {
  statusBox.hidden = true;
  summary.hidden = false;
  analysis.hidden = false;
  resultsSection.hidden = false;
  externalSection.hidden = !showExternalZh;
  relatedAiSection.hidden = false;

  summary.innerHTML = `
    <div class="metric"><strong>${data.summary.total}</strong>結果數</div>
    <div class="metric"><strong>${data.summary.sources_ok}</strong>成功來源</div>
    <div class="metric"><strong>${data.summary.sources_unavailable}</strong>未完成來源</div>
  `;

  const unavailable = data.sources.filter((source) => source.status !== "ok");
  if (unavailable.length) {
    statusBox.hidden = false;
    statusBox.textContent = unavailable
      .map((source) => `${source.source}: ${source.error || source.status}`)
      .join("；");
  }

  renderTrend(data.trend);
  renderSkills(data.skills);
  renderRelatedAiSearches(data.related_ai_searches, query);
  renderTopAiKeywords(data.top_ai_keywords);
  renderResults(data.items);
  if (showExternalZh) renderExternalLinks(query);
}

function renderRelatedAiSearches(items, query) {
  document.querySelector("#related-ai-query").textContent = query;
  const container = document.querySelector("#related-ai-links");
  container.innerHTML = "";
  if (!items || !items.length) {
    container.textContent = "目前沒有取得 AI 相關搜尋建議。";
    return;
  }
  container.innerHTML = items.map((item, index) => `
    <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">
      <span class="related-rank">${index + 1}</span>
      <span>${escapeHtml(item.term)}</span>
    </a>
  `).join("");
}

async function renderRelatedAiOnly(query) {
  relatedAiSection.hidden = false;
  document.querySelector("#related-ai-query").textContent = query;
  const container = document.querySelector("#related-ai-links");
  container.textContent = "正在取得熱門搜尋建議…";
  try {
    const response = await fetch(`/api/related-ai-searches?q=${encodeURIComponent(query)}`);
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "無法取得搜尋建議");
    renderRelatedAiSearches(data.items, query);
    renderTopAiKeywords(data.top_ai_keywords);
  } catch (error) {
    container.textContent = error.message;
  }
}

function renderExternalLinks(query) {
  const encoded = encodeURIComponent(query);
  const links = [
    ["Google 搜尋", `https://www.google.com/search?q=${encoded}`],
    ["YouTube", `https://www.youtube.com/results?search_query=${encoded}`],
    ["聯合新聞網", `https://news.google.com/search?q=${encoded}%20site%3Audn.com&hl=zh-TW&gl=TW&ceid=TW%3Azh-Hant`],
    ["科技報橘", `https://techorange.com/?s=${encoded}`],
    ["Dcard", `https://www.dcard.tw/search?query=${encoded}`]
  ];
  document.querySelector("#external-links").innerHTML = links
    .map(([label, url]) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${label} →</a>`)
    .join("");
}

function renderTrend(trend) {
  const chart = document.querySelector("#trend-chart");
  chart.innerHTML = "";
  if (!trend.length) {
    chart.textContent = "目前沒有可用的發布日期。";
    return;
  }
  const max = Math.max(...trend.map((item) => item.count), 1);
  trend.forEach((item) => {
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.style.height = `${Math.max(8, item.count / max * 150)}px`;
    bar.title = `${item.period}: ${item.count}`;
    bar.innerHTML = `<span>${item.period.slice(5)}</span>`;
    chart.appendChild(bar);
  });
}

function renderSkills(skills) {
  const chart = document.querySelector("#skill-chart");
  chart.innerHTML = "";
  if (!skills.length) {
    chart.textContent = "沒有抽取到技能關鍵字。";
    return;
  }
  const max = skills[0].count;
  skills.forEach((item) => {
    const row = document.createElement("div");
    row.className = "skill-row";
    row.innerHTML = `
      <span>${item.skill}</span>
      <div class="skill-track"><div class="skill-fill" style="width:${item.count / max * 100}%"></div></div>
      <strong>${item.count}</strong>
    `;
    chart.appendChild(row);
  });
}

function renderResults(items) {
  results.innerHTML = "";
  document.querySelector("#result-count").textContent = `${items.length} 筆`;
  if (!items.length) {
    results.textContent = "沒有找到結果。";
    return;
  }
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "result-card";
    const date = item.published_at
      ? new Date(item.published_at).toLocaleDateString("zh-TW")
      : "日期未提供";
    card.innerHTML = `
      <div>
        <span class="source-tag">${item.source_label}</span>
        <div class="result-meta">${item.content_type}</div>
      </div>
      <div>
        <h3><a href="${item.url}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a></h3>
        <p>${escapeHtml(item.description)}</p>
        <div class="result-meta">${date}</div>
      </div>
    `;
    results.appendChild(card);
  });
}

function escapeHtml(value) {
  const element = document.createElement("div");
  element.textContent = value || "";
  return element.innerHTML;
}

