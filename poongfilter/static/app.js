const TRACKED = [
  ["NeverSink-0toosoft-PoE2", "0-SOFT", "https://poe2.kakaogames.com/item-filter/LnlDQocB"],
  ["NeverSink-1regular-PoE2", "1-REGULAR", "https://poe2.kakaogames.com/item-filter/2gQ1Mofj"],
  ["NeverSink-2semistr-PoE2", "2-SEMI-STRICT", "https://poe2.kakaogames.com/item-filter/ER174xSj"],
  ["NeverSink-3strict-PoE2", "3-STRICT", "https://poe2.kakaogames.com/item-filter/XjNoVxsq"],
  ["NeverSink-4verystr-PoE2", "4-VERY-STRICT", "https://poe2.kakaogames.com/item-filter/nN3jOauR"],
  ["NeverSink-5uberstr-PoE2", "5-UBER-STRICT", "https://poe2.kakaogames.com/item-filter/A2Oe47SM"],
  ["NeverSink-6uberplu-poe2", "6-UBER-PLUS-STRICT", "https://poe2.kakaogames.com/item-filter/4pQrzmUJ"],
  ["Early Mapping", "fubgun-early", "https://poe2.kakaogames.com/item-filter/rXevKLIX"],
  ["Uber-Strict Filter", "fubgun-uber", "https://poe2.kakaogames.com/item-filter/YP1pMltR"],
  ["Endgame Mapping", "fubgun-end", "https://poe2.kakaogames.com/item-filter/vpoRlpHJ"],
];

const PATHS = [
  ["gameDir", "게임 폴더"],
  ["onlineDir", "온라인 필터"],
  ["soundDir", "사운드 확인"],
  ["outputDir", "저장 위치"],
];

const state = {
  settings: null,
  scan: null,
  versions: null,
  browseKey: null,
  browsePath: "",
  browseFiles: false,
  browseSounds: false,
  loadAlertShown: false,
  updateChoice: "",
  refreshAfterFollow: false,
  confirmRefresh: false,
  packageInfo: null,
  progressTimer: null,
};

const els = {
  paths: document.getElementById("paths"),
  filters: document.getElementById("filters"),
  packs: document.getElementById("packs"),
  planned: document.getElementById("planned"),
  result: document.getElementById("result"),
  updateBtn: document.getElementById("updateBtn"),
  programUpdateBtn: document.getElementById("programUpdateBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  programVersion: document.getElementById("programVersion"),
  authorLink: document.getElementById("authorLink"),
  progressWrap: document.getElementById("progressWrap"),
  progressLabel: document.getElementById("progressLabel"),
  progressBar: document.getElementById("progressBar"),
  progressPct: document.getElementById("progressPct"),
  updateDialog: document.getElementById("updateDialog"),
  updateTitle: document.getElementById("updateTitle"),
  updateBody: document.getElementById("updateBody"),
  updateNow: document.getElementById("updateNow"),
  updateLater: document.getElementById("updateLater"),
  updateCancel: document.getElementById("updateCancel"),
  doneConfirm: document.getElementById("doneConfirm"),
  rebaseBtn: document.getElementById("rebaseBtn"),
  browser: document.getElementById("browser"),
  browserPath: document.getElementById("browserPath"),
  browserList: document.getElementById("browserList"),
  browserUp: document.getElementById("browserUp"),
  browserUse: document.getElementById("browserUse"),
  onlineDate: document.getElementById("onlineDate"),
  poongDate: document.getElementById("poongDate"),
  doneDialog: document.getElementById("doneDialog"),
  doneTitle: document.getElementById("doneTitle"),
  doneBody: document.getElementById("doneBody"),
  followLinks: document.getElementById("followLinks"),
  versionNotice: document.getElementById("versionNotice"),
  customFilter: document.getElementById("customFilter"),
  customBrowse: document.getElementById("customBrowse"),
  customApply: document.getElementById("customApply"),
  customResult: document.getElementById("customResult"),
  soundFilter: document.getElementById("soundFilter"),
  soundFilterBrowse: document.getElementById("soundFilterBrowse"),
  soundLoad: document.getElementById("soundLoad"),
  soundBlock: document.getElementById("soundBlock"),
  soundFile: document.getElementById("soundFile"),
  soundFileBrowse: document.getElementById("soundFileBrowse"),
  soundVolume: document.getElementById("soundVolume"),
  soundConnect: document.getElementById("soundConnect"),
  soundResult: document.getElementById("soundResult"),
  tabs: document.querySelector(".tabs"),
};

function formatWhen(value) {
  if (!value) return "없음";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "없음";
  return new Intl.DateTimeFormat("ko-KR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function localPoongLabel(versions) {
  if (!versions || !versions.length) return "없음";
  return versions.join(", ");
}

function renderFollowLinks() {
  const remote = state.versions && state.versions.filters;
  const byName = new Map((remote || []).map((item) => [item.officialName, item]));
  const scanFilters = (state.scan && state.scan.filters) || [];
  els.followLinks.innerHTML = TRACKED.map(([name, label, url]) => {
    const info = byName.get(name);
    const present = scanFilters.some((item) => item.officialName === name || item.strictness === label) || !!(info && info.localOnlineVersion);
    const needed = info && (info.neverSinkUpdateNeeded || info.poongUpdateNeeded);
    const online = info ? (info.onlineVersion || (info.error ? "확인 실패" : "확인 중")) : "확인 중";
    const localOnline = info ? (info.localOnlineVersion || "없음") : "확인 중";
    const localPoong = info ? localPoongLabel(info.localPoongVersions) : "확인 중";
    let status = present ? "받아 둠" : "받아 두지 않음";
    if (present && info && info.error) status = "받아 둠";
    else if (info && info.error) status = "버전 확인 실패";
    else if (!present) status = "받아 두지 않음";
    else if (info && info.neverSinkUpdateNeeded) status = "온라인 필터 업데이트 필요";
    else if (info && info.poongUpdateNeeded) status = "풍필터 업데이트 필요";
    else if (info && info.onlineVersion) status = "최신";
    const missing = !present;
    const checkedLatest = !!(present && info && info.onlineVersion && !info.error && !needed);
    const tone = needed ? "needed" : checkedLatest ? "have" : "";
    return `<a class="${tone}" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" data-missing="${missing ? "1" : "0"}"><strong>${escapeHtml(label)}</strong><span class="status">${escapeHtml(status)}</span><span class="versions">온라인 버전 ${escapeHtml(online)}</span><span class="versions">로컬 온라인 ${escapeHtml(localOnline)}</span><span class="versions">로컬 풍필터 ${escapeHtml(localPoong)}</span></a>`;
  }).join("");
}

function renderVersionNotice() {
  const versions = state.versions;
  if (!versions) {
    els.versionNotice.innerHTML = empty("필터 페이지에서 버전을 읽는 중입니다.");
    return;
  }
  const lines = [];
  const downloaded = versions.filters.filter((item) => item.localOnlineVersion);
  if (versions.filters.some((item) => item.error)) {
    lines.push(`<div class="warn">일부 필터 페이지의 버전을 읽지 못했습니다.</div>`);
  }
  if (!downloaded.length) {
    lines.push(`<div class="warn">받은 온라인 필터가 없습니다. 팔로우한 뒤 게임에서 필터를 한 번 적용하세요.</div>`);
  } else if (versions.neverSinkUpdateNeeded) {
    lines.push(`<div class="warn">받아 둔 온라인 필터 업데이트가 필요합니다. 게임 안에서 해당 필터를 다시 적용하세요.</div>`);
  } else if (!versions.filters.some((item) => item.error)) {
    lines.push(`<div class="card ok">받아 둔 온라인 필터는 페이지 버전과 같습니다.</div>`);
  }
  if (versions.poongUpdateNeeded) {
    lines.push(`<div class="warn">풍필터 업데이트가 필요합니다. 온라인 필터를 게임에서 적용한 뒤 풍필터 업데이트를 누르세요.</div>`);
  } else if (downloaded.length && !versions.filters.some((item) => item.error) && !versions.neverSinkUpdateNeeded) {
    lines.push(`<div class="card ok">받아 둔 필터의 풍필터도 페이지 버전과 같습니다.</div>`);
  }
  els.versionNotice.innerHTML = lines.join("");
}

function loadAlert() {
  const versions = state.versions;
  const scan = state.scan;
  if (!scan || !scan.filters.length) {
    return ["온라인 필터를 받지 않았습니다", "팔로우한 뒤 게임에서 필터를 한 번 적용하고 페이지를 새로고침하세요."];
  }
  if (!versions) {
    return ["버전을 확인하지 못했습니다", "필터 페이지 버전을 읽지 못했습니다. 잠시 뒤 새로고침하세요."];
  }
  if (versions.filters.some((item) => item.error) && !versions.neverSinkUpdateNeeded && !versions.poongUpdateNeeded) {
    return ["일부 버전을 확인하지 못했습니다", "필터 페이지를 읽지 못한 항목이 있습니다. 받은 필터 상태는 화면에서 확인하세요."];
  }
  if (versions.neverSinkUpdateNeeded && versions.poongUpdateNeeded) {
    return ["업데이트가 필요합니다", "온라인 필터를 게임에서 다시 적용한 뒤, 풍필터 업데이트를 누르세요."];
  }
  if (versions.neverSinkUpdateNeeded) {
    return ["온라인 필터 업데이트가 필요합니다", "게임 안에서 해당 필터를 다시 적용하세요."];
  }
  if (versions.poongUpdateNeeded) {
    return ["풍필터 업데이트가 필요합니다", "온라인 필터는 최신입니다. 풍필터 업데이트를 누르세요."];
  }
  return ["확인했습니다", "받아 둔 온라인 필터와 풍필터는 페이지 버전과 같습니다."];
}

function packageLines() {
  const info = state.packageInfo;
  const lines = [];
  if (!info) {
    lines.push("프로그램 업데이트를 확인하지 못했습니다.");
  } else if (info.error) {
    lines.push(`프로그램: ${info.error}`);
  } else if (info.programUpdate) {
    lines.push(`풍필터 업데이터: 업데이트가 있습니다. 현재 ${info.currentVersion}, 최신 ${info.latestVersion}`);
  } else {
    lines.push(`풍필터 업데이터: ${info.currentVersion}, 최신입니다.`);
  }
  if (info && info.soundUpdate) lines.push("사운드: 없는 사운드 파일이 있습니다.");
  else if (info && info.hasSounds) lines.push("사운드: 최신입니다.");
  else if (info && !info.error) lines.push("사운드: 최신 릴리즈에 사운드 묶음이 없습니다.");
  if (info && info.filterUpdate) lines.push("배포 풍필터: 없는 필터 파일이 있습니다.");
  if (state.versions) {
    const [, filterBody] = loadAlert();
    lines.push(`풍필터: ${filterBody}`);
  }
  return lines.join("\n");
}

function packageNeedsUpdate() {
  const info = state.packageInfo || {};
  return !!(info.programUpdate || info.soundUpdate || info.filterUpdate);
}

function localVersionAhead() {
  const info = state.packageInfo || {};
  if (!info.currentVersion || !info.latestVersion) return false;
  return compareVersions(info.currentVersion, info.latestVersion) > 0;
}

function compareVersions(left, right) {
  const a = String(left || "").replace(/^[vV]/, "").split(/[.-]/).map((part) => Number.parseInt(part, 10) || 0);
  const b = String(right || "").replace(/^[vV]/, "").split(/[.-]/).map((part) => Number.parseInt(part, 10) || 0);
  const length = Math.max(a.length, b.length);
  for (let index = 0; index < length; index += 1) {
    const diff = (a[index] || 0) - (b[index] || 0);
    if (diff) return diff;
  }
  return 0;
}

function showLoadAlert() {
  if (state.loadAlertShown) return false;
  state.loadAlertShown = true;
  state.updateChoice = "";
  if ((state.packageInfo && state.packageInfo.localAhead) || localVersionAhead() || !packageNeedsUpdate()) return false;
  els.updateTitle.textContent = "업데이트가 필요합니다";
  els.updateBody.textContent = packageLines();
  els.updateNow.disabled = false;
  if (!els.updateDialog.open) els.updateDialog.showModal();
  return true;
}

function waitForUpdateDialog() {
  return new Promise((resolve) => {
    const onClose = () => {
      els.updateDialog.removeEventListener("close", onClose);
      resolve(state.updateChoice || "later");
    };
    els.updateDialog.addEventListener("close", onClose);
  });
}

async function handlePackageUpdateFirst() {
  if (!showLoadAlert()) return;
  const choice = await waitForUpdateDialog();
  if (choice === "update") await runProgramUpdate(true);
}

function renderPackage() {
  const info = state.packageInfo;
  if (!info) {
    els.programVersion.textContent = "프로그램 확인 실패";
    els.programUpdateBtn.hidden = true;
    return;
  }
  els.programVersion.textContent = info.latestVersion
    ? `프로그램 ${info.currentVersion} · 최신 ${info.latestVersion}`
    : `프로그램 ${info.currentVersion}`;
  const packageUpdate = !!(info.programUpdate || info.soundUpdate || info.filterUpdate);
  els.programUpdateBtn.hidden = !packageUpdate;
  els.programUpdateBtn.disabled = !packageUpdate;
  if (info.authorLink) {
    els.authorLink.hidden = false;
    els.authorLink.href = info.authorLink;
  } else {
    els.authorLink.hidden = true;
    els.authorLink.removeAttribute("href");
  }
}

async function refreshPackage() {
  try {
    state.packageInfo = await api("/api/package");
  } catch (error) {
    state.packageInfo = { error: error.message, programUpdate: false, currentVersion: "", latestVersion: "" };
  }
  renderPackage();
}

function setProgress(percent, label, active) {
  els.progressWrap.hidden = !active && percent <= 0;
  if (active || percent > 0) els.progressWrap.hidden = false;
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  els.progressLabel.textContent = label || "업데이트 중";
  els.progressBar.style.width = `${value}%`;
  els.progressPct.textContent = `${value}%`;
  if (!active) {
    window.setTimeout(() => {
      if (!state.progressTimer) els.progressWrap.hidden = true;
    }, 1200);
  }
}

function startProgress() {
  stopProgress(false);
  setProgress(1, "업데이트를 시작합니다", true);
  state.progressTimer = window.setInterval(async () => {
    try {
      const data = await api("/api/progress");
      setProgress(data.percent, data.label, data.active || data.percent < 100);
    } catch (error) {
      els.progressLabel.textContent = "런처가 업데이트를 진행하는 중";
    }
  }, 250);
}

function stopProgress(hide) {
  if (state.progressTimer) {
    window.clearInterval(state.progressTimer);
    state.progressTimer = null;
  }
  if (hide) els.progressWrap.hidden = true;
}

async function refreshVersions(showAlert) {
  try {
    state.versions = await api("/api/versions");
  } catch (error) {
    state.versions = {
      filters: TRACKED.map(([name, label, url]) => ({
        officialName: name,
        label,
        url,
        onlineVersion: "",
        localOnlineVersion: "",
        localPoongVersions: [],
        error: error.message,
        neverSinkUpdateNeeded: false,
        poongUpdateNeeded: false,
      })),
      downloadedCount: 0,
      neverSinkUpdateNeeded: false,
      poongUpdateNeeded: false,
    };
  }
  renderVersionNotice();
  renderFollowLinks();
  if (state.scan) renderScan();
}

function renderDates() {
  const dates = (state.scan && state.scan.dates) || {};
  els.onlineDate.textContent = formatWhen(dates.onlineUpdatedAt);
  els.poongDate.textContent = formatWhen(dates.poongUpdatedAt);
}

function showDone(title, body) {
  els.doneTitle.textContent = title;
  els.doneBody.textContent = body;
  if (!els.doneDialog.open) els.doneDialog.showModal();
}

function alertIfComplete(update) {
  if (!update) return;
  const saved = (update.written || []).length + (update.unchanged || []).length;
  if (!saved) return;
  showDone("업데이트가 완료되었습니다", `${saved}개 필터를 확인했습니다. 게임에서 아이템 필터를 새로고침하세요.`);
}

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
      <button class="ghost" type="button" data-open="${key}">폴더 열기</button>
    </div>
  `).join("");
}

function showTab(name) {
  for (const tab of els.tabs.querySelectorAll(".tab")) {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  }
  for (const panel of document.querySelectorAll(".tab-panel")) {
    panel.classList.toggle("active", panel.dataset.panel === name);
  }
}

function renderScan() {
  const scan = state.scan;
  renderDates();
  renderVersionNotice();
  renderFollowLinks();
  if (!scan.paths.onlineExists) {
    els.filters.innerHTML = empty("온라인 필터 폴더를 찾지 못했습니다. 경로를 확인하세요.");
  } else if (!scan.filters.length) {
    els.filters.innerHTML = empty("온라인 필터가 없습니다. 팔로우한 뒤 게임에서 필터를 한 번 적용하고 다시 검사하세요.");
  } else {
    els.filters.innerHTML = scan.filters.map((item) => {
      const tracked = TRACKED.find(([name, label]) => item.officialName === name || item.strictness === label);
      const info = tracked && state.versions ? state.versions.filters.find((entry) => entry.officialName === tracked[0]) : null;
      const needed = info && (info.neverSinkUpdateNeeded || info.poongUpdateNeeded);
      const checkedLatest = !!(info && info.onlineVersion && !info.error && !needed);
      const status = needed
        ? (info.neverSinkUpdateNeeded ? "온라인 필터 업데이트 필요" : "풍필터 업데이트 필요")
        : checkedLatest ? "최신" : "받아 둠";
      const tone = needed ? "needed" : checkedLatest ? "have" : "";
      return `
      <div class="card ${tone}">
        <strong>${escapeHtml(item.officialName)}</strong>
        <div class="meta">${escapeHtml(status)} · ${escapeHtml(item.strictness)} · ${escapeHtml(item.version || "버전 없음")}</div>
        <div class="meta">업데이트 ${escapeHtml(formatWhen(item.updatedAt))}</div>
        <div class="meta">파일 ${escapeHtml(item.fileName)}</div>
      </div>`;
    }).join("");
  }

  if (!scan.existing.length) {
    els.packs.innerHTML = empty("사운드 링크가 있는 기존 필터가 없습니다. 풍1 - 4-VERY-STRICT.filter 같은 파일을 저장 위치에 두세요.");
  } else {
    els.packs.innerHTML = scan.existing.map((item) => `
      <div class="card">
        <strong>${escapeHtml(item.fileName)}</strong>
        <div class="meta">${escapeHtml(item.strictness)} · 사운드 링크 ${item.links.length}개</div>
        <div class="meta">업데이트 ${escapeHtml(formatWhen(item.updatedAt))}</div>
        <div class="chips">${item.links.slice(0, 8).map((link) => `<span class="chip">${escapeHtml(link)}</span>`).join("")}</div>
      </div>
    `).join("");
  }

  const warnings = [...scan.warnings, ...(scan.skipped || [])];
  const warningHtml = warnings.map((item) => `<div class="warn">${escapeHtml(item)}</div>`).join("");

  if (!scan.planned.length) {
    els.planned.innerHTML = warningHtml + empty("받은 온라인 필터가 있어야 풍필터를 만들거나 업데이트합니다.");
  } else {
    els.planned.innerHTML = warningHtml + scan.planned.map((item) => `
      <div class="card">
        <strong>${escapeHtml(item.outputName)}</strong>
        <div class="meta">${item.created ? "새로 만듦 · " : ""}${escapeHtml(item.officialName)} 내용 + 기존 사운드 링크 ${item.links.length}개</div>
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
  if (update.copied.length) lines.push(`<div class="card ok">다시 받은 사운드: ${update.copied.length}개</div>`);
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
  refreshVersions();
}

async function load(showAlert) {
  renderFollowLinks();
  els.result.innerHTML = empty("폴더를 검사하는 중입니다.");
  try {
    const data = await api("/api/state");
    state.settings = data.settings;
    state.scan = data.scan;
    renderPaths();
    renderScan();
    renderResult(data.lastUpdate);
    if (showAlert) state.loadAlertShown = false;
    await refreshPackage();
    if (showAlert) await handlePackageUpdateFirst();
    await refreshVersions(false);
    if (data.lastError) {
      els.result.innerHTML = `<div class="warn">${escapeHtml(data.lastError)}</div>` + els.result.innerHTML;
    }
  } catch (error) {
    els.onlineDate.textContent = "확인 실패";
    els.poongDate.textContent = "확인 실패";
    renderFollowLinks();
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
    if (showAlert && !state.loadAlertShown) {
      state.loadAlertShown = true;
      showDone("확인하지 못했습니다", error.message);
    }
  }
}

async function refreshFilters(showAlert) {
  els.refreshBtn.disabled = true;
  els.refreshBtn.textContent = "새로 고침 중";
  try {
    await load(showAlert);
  } finally {
    els.refreshBtn.disabled = false;
    els.refreshBtn.textContent = "새로 고침";
  }
}

async function openBrowser(key, files, sounds) {
  state.browseKey = key;
  state.browseFiles = !!files;
  state.browseSounds = !!sounds;
  const input = document.getElementById(key);
  const raw = input ? input.value.trim() : "";
  const picking = files || sounds;
  state.browsePath = picking && state.settings ? (state.settings.gameDir || raw) : raw;
  if (picking && raw && !/^https?:\/\//i.test(raw) && (raw.includes("\\") || raw.includes("/"))) {
    state.browsePath = raw;
  }
  await refreshBrowser();
  els.browser.showModal();
}

async function refreshBrowser() {
  const files = state.browseSounds ? "&sounds=1" : state.browseFiles ? "&files=1" : "";
  const data = await api(`/api/browse?path=${encodeURIComponent(state.browsePath)}${files}`);
  state.browsePath = data.path;
  els.browserPath.textContent = data.path || "드라이브 또는 홈";
  els.browserUp.disabled = !data.parent && !!data.path;
  els.browserUp.dataset.parent = data.parent || "";
  const names = data.dirs || [];
  const fileNames = data.files || [];
  const dirButtons = names.map((name) => `<button type="button" class="ghost" data-dir="${escapeHtml(name)}">${escapeHtml(name)}</button>`);
  const fileButtons = fileNames.map((name) => `<button type="button" class="ghost" data-file="${escapeHtml(name)}">${escapeHtml(name)}</button>`);
  const buttons = [...dirButtons, ...fileButtons];
  els.browserList.innerHTML = buttons.length ? buttons.join("") : empty("하위 폴더가 없습니다.");
}

els.paths.addEventListener("click", (event) => {
  const browse = event.target.closest("[data-browse]");
  if (browse) openBrowser(browse.dataset.browse);
  const open = event.target.closest("[data-open]");
  if (!open) return;
  const input = document.getElementById(open.dataset.open);
  api("/api/open-folder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path: input ? input.value.trim() : "" }),
  }).catch((error) => {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  });
});

els.paths.addEventListener("change", () => {
  saveAndScan().catch((error) => {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  });
});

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
    refreshVersions(false);
  } catch (error) {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  }
});

els.followLinks.addEventListener("click", (event) => {
  const link = event.target.closest("a");
  if (!link || link.dataset.missing !== "1") return;
  state.refreshAfterFollow = true;
  showDone("필터를 업데이트해야 합니다", "팔로우하고 인게임에서 적용을 해서 필터를 업데이트해야 합니다.");
});

els.doneDialog.querySelector("form").addEventListener("submit", () => {
  state.confirmRefresh = state.refreshAfterFollow;
});

els.doneDialog.addEventListener("close", () => {
  const shouldRefresh = state.confirmRefresh;
  state.confirmRefresh = false;
  state.refreshAfterFollow = false;
  if (shouldRefresh) refreshFilters(true);
});

els.refreshBtn.addEventListener("click", () => {
  refreshFilters(true);
});

els.tabs.addEventListener("click", (event) => {
  const tab = event.target.closest("[data-tab]");
  if (tab) showTab(tab.dataset.tab);
});

async function runFilterUpdate() {
  const data = await api("/api/update", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  state.scan = data.scan;
  renderScan();
  refreshVersions(false);
  renderResult(data.update);
  showTab("result");
  return data.update;
}

els.updateBtn.addEventListener("click", async () => {
  els.updateBtn.disabled = true;
  els.updateBtn.classList.add("busy");
  els.updateBtn.textContent = "업데이트 중";
  startProgress();
  try {
    await saveAndScan();
    const update = await runFilterUpdate();
    const saved = (update.written || []).length + (update.unchanged || []).length;
    if (saved) {
      alertIfComplete(update);
    } else {
      showDone("업데이트가 완료되지 않았습니다", "저장된 필터가 없습니다. 폴더와 기존 풍필터를 확인하세요.");
    }
  } catch (error) {
    els.result.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
    showTab("result");
    showDone("업데이트가 완료되지 않았습니다", error.message);
  } finally {
    stopProgress(false);
    setProgress(100, "풍필터 업데이트를 마쳤습니다", false);
    els.updateBtn.disabled = false;
    els.updateBtn.classList.remove("busy");
    els.updateBtn.textContent = "풍필터 업데이트";
  }
});

async function runProgramUpdate(includeFilters) {
  els.programUpdateBtn.disabled = true;
  els.programUpdateBtn.classList.add("busy");
  els.updateBtn.disabled = true;
  startProgress();
  try {
    await saveAndScan();
    const info = state.packageInfo || {};
    if (info.programUpdate) {
      setProgress(2, "런처가 업데이트를 진행하는 중", true);
      try {
        await api("/api/launcher-update", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ includeFilters: !!includeFilters }),
        });
      } catch (error) {
        // 런처로 넘기는 동안 연결이 끊기면 다시 켜질 때까지 기다린다.
      }
      await waitForRestart();
      return;
    }
    let packageResult = null;
    if (info.soundUpdate || info.filterUpdate) {
      const data = await api("/api/package-update", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      packageResult = data.package;
      state.scan = data.scan;
      renderScan();
    }
    let update = null;
    if (includeFilters && state.versions && state.versions.poongUpdateNeeded) {
      update = await runFilterUpdate();
    }
    await refreshPackage();
    const parts = [];
    if (packageResult) {
      parts.push(`릴리즈 ${packageResult.release}`);
      if ((packageResult.sounds || []).length) parts.push(`사운드 ${packageResult.sounds.length}개`);
      if ((packageResult.filters || []).length) parts.push(`풍필터 ${packageResult.filters.length}개`);
      if (packageResult.exe) parts.push("새 업데이터를 받았습니다");
    }
    if (update) {
      const saved = (update.written || []).length + (update.unchanged || []).length;
      parts.push(`풍필터 ${saved}개`);
    }
    showDone("업데이트를 마쳤습니다", parts.join(" · ") || "적용할 업데이트가 없습니다.");
  } catch (error) {
    showDone("업데이트가 완료되지 않았습니다", error.message);
  } finally {
    stopProgress(false);
    setProgress(100, "업데이트를 마쳤습니다", false);
    els.programUpdateBtn.classList.remove("busy");
    els.updateBtn.disabled = false;
    renderPackage();
  }
}

async function waitForRestart() {
  const started = Date.now();
  let sawHandoff = false;
  while (Date.now() - started < 300000) {
    try {
      const session = await fetch("/api/session", { cache: "no-store" });
      if (session.ok) {
        const data = await session.json();
        if (data.mode === "launcher") {
          sawHandoff = true;
          els.progressLabel.textContent = "런처가 업데이트를 진행하는 중";
        } else if (sawHandoff && data.mode === "app") {
          window.location.reload();
          return;
        }
      } else if (sawHandoff && session.status === 404) {
        // 다시 켜진 프로그램이 이전 릴리즈이면 /api/session이 없을 수 있다.
        const progress = await fetch("/api/progress", { cache: "no-store" });
        if (progress.ok) {
          window.location.reload();
          return;
        }
      }
    } catch (error) {
      sawHandoff = true;
    }
    await new Promise((resolve) => window.setTimeout(resolve, 400));
  }
  throw new Error("프로그램이 다시 시작되지 않았습니다. 업데이터를 직접 다시 실행해 주세요.");
}

els.programUpdateBtn.addEventListener("click", () => {
  runProgramUpdate(false);
});

els.updateNow.addEventListener("click", () => {
  state.updateChoice = "update";
  els.updateDialog.close();
});

els.updateLater.addEventListener("click", () => {
  state.updateChoice = "later";
  els.updateDialog.close();
});

els.updateCancel.addEventListener("click", () => {
  state.updateChoice = "later";
  els.updateDialog.close();
});

els.customBrowse.addEventListener("click", () => {
  openBrowser("customFilter", true);
});

els.soundFilterBrowse.addEventListener("click", () => {
  openBrowser("soundFilter", true);
});

els.soundFileBrowse.addEventListener("click", () => {
  openBrowser("soundFile", false, true);
});

async function loadSoundBlocks() {
  const data = await api("/api/filter-blocks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filter: els.soundFilter.value.trim() }),
  });
  els.soundBlock.innerHTML = data.blocks.length
    ? data.blocks.map((block) => `<option value="${block.index}">${escapeHtml(block.header)}${block.sound ? " · " + escapeHtml(block.sound) : ""}</option>`).join("")
    : `<option value="">규칙이 없습니다</option>`;
  els.soundResult.innerHTML = `<div class="meta">${escapeHtml(data.fileName)} · 규칙 ${data.blocks.length}개</div>`;
}

els.soundLoad.addEventListener("click", () => {
  loadSoundBlocks().catch((error) => {
    els.soundResult.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
  });
});

els.soundConnect.addEventListener("click", async () => {
  els.soundConnect.disabled = true;
  try {
    const data = await api("/api/connect-sound", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filter: els.soundFilter.value.trim(),
        blockIndex: Number(els.soundBlock.value),
        sound: els.soundFile.value.trim(),
        volume: Number(els.soundVolume.value),
      }),
    });
    const connected = data.connected;
    await loadSoundBlocks();
    els.soundResult.innerHTML = `<div class="card ok">${escapeHtml(connected.fileName)}에 연결한 소리: ${escapeHtml(connected.sound)}</div><div class="meta">${escapeHtml(connected.header)}</div>`;
    showDone("소리를 연결했습니다", `${connected.fileName}의 규칙에 ${connected.soundFile} 파일을 연결했습니다.`);
  } catch (error) {
    els.soundResult.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
    showDone("소리를 연결하지 못했습니다", error.message);
  } finally {
    els.soundConnect.disabled = false;
  }
});

els.customApply.addEventListener("click", async () => {
  els.customApply.disabled = true;
  els.customApply.textContent = "복사 중";
  try {
    const data = await api("/api/custom-apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filter: els.customFilter.value.trim(),
      }),
    });
    state.scan = data.scan;
    renderScan();
    const custom = data.custom;
    const kind = custom.kind === "online" ? "온라인 필터" : "로컬 필터";
    const cards = (custom.filters || []).map((item) => `<div class="card ok">${escapeHtml(item.outputName)}에 ${escapeHtml(item.pack)} 소리를 붙였습니다.</div><div class="meta">${escapeHtml(kind)} · ${escapeHtml(custom.officialName)} · 소리 ${item.applied}개 · ${escapeHtml(item.soundFrom)}</div>`).join("");
    const warnings = (custom.warnings || []).map((item) => `<div class="warn">${escapeHtml(item)}</div>`).join("");
    els.customResult.innerHTML = cards + warnings;
    showDone("커스텀 필터를 만들었습니다", `${(custom.written || []).join(", ")} 파일을 저장했습니다. 게임에서 아이템 필터를 새로고침하세요.`);
  } catch (error) {
    els.customResult.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
    showDone("커스텀 필터를 만들지 못했습니다", error.message);
  } finally {
  els.customApply.disabled = false;
  els.customApply.textContent = "소리 복사";
  }
});

els.browserList.addEventListener("click", async (event) => {
  const file = event.target.closest("[data-file]");
  if (file) {
    const input = document.getElementById(state.browseKey);
    if (input) input.value = joinBrowse(state.browsePath, file.dataset.file);
    els.browser.close();
    if (state.browseKey === "soundFilter") {
      loadSoundBlocks().catch((error) => {
        els.soundResult.innerHTML = `<div class="warn bad">${escapeHtml(error.message)}</div>`;
      });
    }
    return;
  }
  const button = event.target.closest("[data-dir]");
  if (!button) return;
  state.browsePath = joinBrowse(state.browsePath, button.dataset.dir);
  await refreshBrowser();
});

function joinBrowse(parent, name) {
  if (!parent) return name;
  if (parent === "/") return `/${name}`;
  const trimmed = parent.replace(/[\\/]+$/, "");
  const sep = parent.includes("\\") ? "\\" : "/";
  return `${trimmed}${sep}${name}`;
}

els.browserUp.addEventListener("click", async () => {
  state.browsePath = els.browserUp.dataset.parent || "";
  await refreshBrowser();
});

els.browserUse.addEventListener("click", async () => {
  const input = document.getElementById(state.browseKey);
  if (input) input.value = state.browsePath;
  els.browser.close();
  if (state.browseKey === "customFilter" || state.browseKey === "soundFilter" || state.browseKey === "soundFile") return;
  await saveAndScan();
});

load(true);
