const PATHS = [
  ["gameDir", "게임 폴더"],
  ["onlineDir", "온라인 필터"],
  ["soundDir", "사운드"],
  ["outputDir", "저장 위치"],
];

const state = {
  settings: null,
  scan: null,
  browseKey: null,
  browsePath: "",
};

const els = {
  paths: document.getElementById("paths"),
  filters: document.getElementById("filters"),
  packs: document.getElementById("packs"),
  planned: document.getElementById("planned"),
  result: document.getElementById("result"),
  updateBtn: document.getElementById("updateBtn"),
  rebaseBtn: document.getElementById("rebaseBtn"),
  autoLaunch: document.getElementById("autoLaunch"),
  watch: document.getElementById("watch"),
  removeStale: document.getElementById("removeStale"),
  browser: document.getElementById("browser"),
  browserPath: document.getElementById("browserPath"),
  browserList: document.getElementById("browserList"),
  browserUp: document.getElementById("browserUp"),
  browserUse: document.getElementById("browserUse"),
};

function empty(text) {
  return `<div class="empty">${escapeHtml(text)}</div>`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "요청에 실패했습니다.");
  return data;
}

function renderPaths() {
  els.paths.innerHTML = PATHS.map(([key, label]) => `
    <div class="path-row">
      <label for="${key}">${label}</label>
      <input id="${key}" value="${escapeHtml(state.settings[key] || "")}" />
      <button class="ghost" type="button" data-browse="${key}">찾아보기</button>
    </div>
  `).join("");
  els.autoLaunch.checked = !!state.settings.autoUpdateOnLaunch;
  els.watch.checked = !!state.settings.watchOnlineFilters;
  els.removeStale.checked = !!state.settings.removeStale;
}

function renderScan() {
  const scan = state.scan;
  if (!scan.paths.onlineExists) {
    els.filters.innerHTML = empty("온라인 필터 폴더를 찾지 못했습니다. 경로를 확인하세요.");
  } else if (!scan.filters.length) {
    els.filters.innerHTML = empty("온라인 필터가 없습니다. 게임에서 필터를 팔로우한 뒤 다시 검사하세요.");
  } else {
    els.filters.innerHTML = scan.filters.map((item) => `
      <div class="card">
        <strong>${escapeHtml(item.officialName)}</strong>
        <div class="meta">${escapeHtml(item.strictness)} · ${escapeHtml(item.version || "버전 없음")}</div>
        <div class="meta">파일 ${escapeHtml(item.fileName)}</div>
      </div>
    `).join("");
  }

  if (!scan.paths.soundExists) {
    els.packs.innerHTML = empty("사운드 폴더를 찾지 못했습니다.");
  } else if (!scan.packs.length) {
    els.packs.innerHTML = empty("사운드 묶음이 없습니다. 풍1-1.mp3 또는 풍1.mp3처럼 넣어 주세요.");
  } else {
    els.packs.innerHTML = scan.packs.map((pack) => `
      <div class="card">
        <strong>${escapeHtml(pack.name)}</strong>
        <div class="meta">${escapeHtml(pack.summary)}</div>
        <div class="chips">${pack.files.map((file) => `<span class="chip">${escapeHtml(file)}</span>`).join("")}</div>
      </div>
    `).join("");
  }

  const warnings = [...scan.warnings];
  if (scan.ignoredSounds.length) {
    warnings.push(`이름 규칙에 맞지 않아 건너뛴 사운드: ${scan.ignoredSounds.join(", ")}`);
  }
  const warningHtml = warnings.map((item) => `<div class="warn">${escapeHtml(item)}</div>`).join("");

  if (!scan.planned.length) {
    els.planned.innerHTML = warningHtml + empty("온라인 필터와 사운드 묶음이 모두 있어야 필터를 만듭니다.");
  } else {
    els.planned.innerHTML = warningHtml + scan.planned.map((item) => `
      <div class="card">
        <strong>${escapeHtml(item.outputName)}</strong>
        <div class="meta">${escapeHtml(item.officialName)} → ${escapeHtml(item.pack)}</div>
      </div>
    `).join("");
  }
}

function renderResult(update) {
  if (!update) {
    els.result.innerHTML = empty("아직 업데이트하지 않았습니다.");
    return;
  }
  const lines = [];
  if (update.written.length) lines.push(`<div class="card ok">새로 저장: ${update.written.map(escapeHtml).join(", ")}</div>`);
  if (update.unchanged.length) lines.push(`<div class="card">이미 최신: ${update.unchanged.map(escapeHtml).join(", ")}</div>`);
  if (update.removed.length) lines.push(`<div class="card">삭제한 이전 필터: ${update.removed.map(escapeHtml).join(", ")}</div>`);
  if (update.copied.length) lines.push(`<div class="card">복사한 사운드: ${update.copied.map(escapeHtml).join(", ")}</div>`);
  for (const warning of update.warnings) lines.push(`<div class="warn">${escapeHtml(warning)}</div>`);
  if (!update.written.length && !update.unchanged.length) {
    lines.push(empty("저장된 필터가 없습니다."));
  } else {
    lines.push(`<div class="card">게임에서 아이템 필터를 새로고침한 뒤, 만든 필터 이름을 선택하세요.</div>`);
  }
  els.result.innerHTML = lines.join("");
}

function collectSettings() {
  const next = { ...state.settings };
  for (const [key] of PATHS) {
    const input = document.getElementById(key);
    if (input) next[key] = input.value.trim();
  }
  next.autoUpdateOnLaunch = els.autoLaunch.checked;
  next.watchOnlineFilters = els.watch.checked;
  next.removeStale = els.removeStale.checked;
  return next;
}

async function saveAndScan() {
  const data = await api("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(collectSettings()),
  });
  state.settings = data.settings;
  state.scan = data.scan;
  renderPaths();
  renderScan();
}

async function load() {
  els.result.innerHTML = empty("폴더를 검사하는 중입니다.");
  try {
    const data = await api("/api/state");
    state.settings = data.settings;
    state.scan = data.scan;
    renderPaths();
    renderScan();
    renderResult(data.lastUpdate);
    if (data.lastError) {
      els.result.innerHTML = `<div class="warn">${escapeHtml(data.lastError)}</div>` + els.result.innerHTML;
    }
  } catch (error) {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  }
}

async function openBrowser(key) {
  state.browseKey = key;
  const input = document.getElementById(key);
  state.browsePath = input ? input.value.trim() : "";
  await refreshBrowser();
  els.browser.showModal();
}

async function refreshBrowser() {
  const data = await api(`/api/browse?path=${encodeURIComponent(state.browsePath)}`);
  state.browsePath = data.path;
  els.browserPath.textContent = data.path || "드라이브 또는 홈";
  els.browserUp.disabled = !data.parent && !!data.path;
  els.browserUp.dataset.parent = data.parent || "";
  const names = data.dirs || [];
  els.browserList.innerHTML = names.length
    ? names.map((name) => `<button type="button" class="ghost" data-dir="${escapeHtml(name)}">${escapeHtml(name)}</button>`).join("")
    : empty("하위 폴더가 없습니다.");
}

els.paths.addEventListener("click", (event) => {
  const button = event.target.closest("[data-browse]");
  if (button) openBrowser(button.dataset.browse);
});

els.paths.addEventListener("change", () => {
  saveAndScan().catch((error) => {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  });
});

for (const box of [els.autoLaunch, els.watch, els.removeStale]) {
  box.addEventListener("change", () => {
    saveAndScan().catch((error) => {
      els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
    });
  });
}

els.rebaseBtn.addEventListener("click", async () => {
  const game = document.getElementById("gameDir").value.trim();
  try {
    const data = await api("/api/rebase", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gameDir: game }),
    });
    state.settings = data.settings;
    state.scan = data.scan;
    renderPaths();
    renderScan();
  } catch (error) {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  }
});

els.updateBtn.addEventListener("click", async () => {
  els.updateBtn.disabled = true;
  els.updateBtn.textContent = "업데이트 중";
  try {
    await saveAndScan();
    const data = await api("/api/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    state.scan = data.scan;
    renderScan();
    renderResult(data.update);
  } catch (error) {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  } finally {
    els.updateBtn.disabled = false;
    els.updateBtn.textContent = "풍필터 업데이트";
  }
});

els.browserList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-dir]");
  if (!button) return;
  const base = state.browsePath.replace(/[\\/]+$/, "");
  state.browsePath = base ? `${base}/${button.dataset.dir}` : button.dataset.dir;
  await refreshBrowser();
});

els.browserUp.addEventListener("click", async () => {
  state.browsePath = els.browserUp.dataset.parent || "";
  await refreshBrowser();
});

els.browserUse.addEventListener("click", async () => {
  const input = document.getElementById(state.browseKey);
  if (input) input.value = state.browsePath;
  els.browser.close();
  await saveAndScan();
});

load();
setInterval(async () => {
  if (!state.settings || !state.settings.watchOnlineFilters) return;
  try {
    const data = await api("/api/state");
    state.scan = data.scan;
    renderScan();
    if (data.lastUpdate) renderResult(data.lastUpdate);
  } catch (_error) {
    /* 감시 중 일시 오류는 다음 주기에 다시 본다 */
  }
}, 4000);
