// 小能导演台 · 全局项目管理（标题后：新建项目 / 保存项目 / 项目管理）
// ------------------------------------------------------------------
// 项目是跨模块的全局概念：
//   · 新建项目：弹出原生文件夹选择框选项目保存目录 → 清空所有模块页面资源 →
//     各模块保存路径跟随到项目目录（后端把 ComfyUI 输出目录切到项目目录）；
//   · 保存项目：把各模块状态（生成模块参数/预设提示词/视频时间线/故事看板选择等）
//     写入 <项目目录>/xiaoneng_project.json，视频引用的素材复制进 <项目目录>/_media；
//   · 项目管理（v0.46.0）：一个项目一个故事——弹窗列出全部注册项目
//     （名称/目录/绑定看板/最近打开），支持打开、单个删除、勾选批量删除；
//     共享库里未绑定任何项目的看板列为孤儿，可导入到当前项目或批量删除。
const PROJECT_ACTIVE_KEY = "xnd.project.active.v1";
const STYLE_ID = "xnd-project-style";
const MODULE_STORAGE_KEYS = [
  "xnd.gen.params.v1",
  "xnd.gen.tools.v1",
  "xnd.gen.imported.v1",
  "xnd.gen.sourceVideos.v1",
  "xnd.gen.presets.v1",
  "xnd.gen.mode.v1",
  "xnd.gen.runlog.v1",
  // v0.44.27：视频产物来源登记（成片/插帧放大产物）随项目快照保存与恢复
  "xnd.gen.finalVideos.v1",
  "xnd.gen.enhanceOutputs.v1",
  "xnd.storyboard.selected.v1",
];
const SNAPSHOT_STORAGE_KEYS = [
  ...MODULE_STORAGE_KEYS,
  "xnd.gen.imageModels.v1",
  "xnd.standalone.settings.v1",
  "xnd.standalone.directorModelRoot.v1",
];

function isZh() {
  try { return (navigator.language || "zh").toLowerCase().startsWith("zh"); } catch (_) { return true; }
}
const t = (zh, en) => (isZh() ? zh : en);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function projectCss() {
  return `
    #xnd-shell .xnd-project-bar { display:flex; align-items:center; gap:5px; flex:none; min-width:0; }
    #xnd-shell .xnd-project-btn { height:26px; flex:none; padding:0 10px; border-radius:7px; border:1px solid var(--xl2);
      background:var(--xbtn); color:var(--xt); font:inherit; font-size:11px; cursor:pointer; white-space:nowrap;
      transition:background .12s,border-color .12s; }
    #xnd-shell .xnd-project-btn:hover { background:var(--xbtn-h); border-color:var(--xnd-cyan); }
    #xnd-shell .xnd-project-btn.primary { border-color:var(--xnd-cyan); color:var(--xnd-cyan); }
    #xnd-shell .xnd-project-pill { display:inline-flex; align-items:center; gap:6px; height:26px; max-width:180px;
      padding:0 10px; border-radius:13px; border:1px solid var(--xl); background:var(--xb3); color:var(--xm);
      font-size:11px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; flex:0 1 auto; }
    #xnd-shell .xnd-project-pill.has { color:var(--xt); border-color:var(--xl2); }
    #xnd-shell .xnd-project-pill b { color:var(--xnd-cyan); font-weight:600; max-width:150px; overflow:hidden;
      text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-project-toast { position:fixed; left:50%; bottom:22px; transform:translateX(-50%); z-index:5000;
      max-width:70vw; padding:8px 16px; border-radius:8px; background:#1c2534; border:1px solid var(--xl2);
      color:var(--xt); font-size:12px; box-shadow:0 10px 26px rgba(0,0,0,.4); opacity:0; transition:opacity .18s;
      pointer-events:none; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    #xnd-shell .xnd-project-toast.show { opacity:1; }
    #xnd-shell .xnd-project-toast.err { border-color:#a64250; color:#ffd7dc; background:#3a1f25; }
    /* v0.46.0：项目管理器弹窗 */
    #xnd-shell .xnd-proj-overlay { position:fixed; inset:0; z-index:4000; display:flex; align-items:center;
      justify-content:center; background:rgba(8,12,20,.55); }
    #xnd-shell .xnd-proj-dialog { width:min(1100px,94vw); max-height:84vh; display:flex; flex-direction:column;
      border:1px solid var(--xl2); border-radius:12px; background:var(--xb2); color:var(--xt);
      box-shadow:0 18px 50px rgba(0,0,0,.5); overflow:hidden; }
    #xnd-shell .xnd-proj-head { flex:none; display:flex; align-items:center; gap:8px; padding:10px 14px;
      border-bottom:1px solid var(--xl); }
    #xnd-shell .xnd-proj-head b { font-size:13px; color:var(--xnd-cyan); white-space:nowrap; }
    #xnd-shell .xnd-proj-head .spacer { flex:1 1 0; }
    #xnd-shell .xnd-proj-body { flex:1 1 0; min-height:0; overflow:auto; padding:10px 14px 14px;
      display:flex; flex-direction:column; gap:10px; }
    #xnd-shell .xnd-proj-toolbar { display:flex; align-items:center; gap:8px; flex-wrap:wrap;
      font-size:11px; color:var(--xm); }
    #xnd-shell .xnd-proj-table { width:100%; border-collapse:collapse; font-size:12px; }
    #xnd-shell .xnd-proj-table th { text-align:left; font-weight:600; color:var(--xm); font-size:11px;
      padding:4px 6px; border-bottom:1px solid var(--xl); white-space:nowrap; }
    #xnd-shell .xnd-proj-table td { padding:6px; border-bottom:1px solid var(--xl); vertical-align:middle; }
    #xnd-shell .xnd-proj-table tr.sel td { background:var(--xb3); }
    #xnd-shell .xnd-proj-name { font-weight:600; color:var(--xt); }
    #xnd-shell .xnd-proj-dir { font-size:10px; color:var(--xm); max-width:420px; overflow:hidden;
      text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-proj-story { color:var(--xnd-cyan); }
    #xnd-shell .xnd-proj-none { color:var(--xm); font-weight:400; }
    #xnd-shell .xnd-proj-sec { font-size:11px; font-weight:600; color:var(--xm); margin-top:4px; }
    #xnd-shell .xnd-proj-empty { padding:18px; text-align:center; color:var(--xm); font-size:12px;
      border:1px dashed var(--xl2); border-radius:8px; }
    #xnd-shell[data-theme="light"] .xnd-proj-overlay { background:rgba(60,70,90,.35); }
  `;
}

function installStyle() {
  let style = document.getElementById(STYLE_ID);
  if (!style) {
    style = document.createElement("style");
    style.id = STYLE_ID;
    document.head.appendChild(style);
  }
  style.textContent = projectCss();
}

function readActive() {
  try {
    const info = JSON.parse(localStorage.getItem(PROJECT_ACTIVE_KEY) || "null");
    return info && info.dir ? info : null;
  } catch (_) { return null; }
}

function writeActive(info) {
  try {
    if (info && info.dir) localStorage.setItem(PROJECT_ACTIVE_KEY, JSON.stringify({ dir: info.dir, name: info.name || "" }));
    else localStorage.removeItem(PROJECT_ACTIVE_KEY);
  } catch (_) {}
}

async function postJson(url, body) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  let payload = {};
  try { payload = await resp.json(); } catch (_) {}
  if (!resp.ok) payload = { ok: false, error: payload?.error || `HTTP ${resp.status}`, ...payload };
  return payload;
}

export function isProjectActive() {
  return !!readActive();
}

export function installProjectManager({ shell, getDirectorUI, generationCtl }) {
  if (!shell) return null;
  installStyle();

  const bar = shell.querySelector('[data-role="project-bar"]');
  if (!bar) return null;
  const btnNew = bar.querySelector('[data-action="project-new"]');
  const btnSave = bar.querySelector('[data-action="project-save"]');
  const btnOpen = bar.querySelector('[data-action="project-open"]');
  const pill = bar.querySelector('[data-role="project-pill"]');

  let toastEl = shell.querySelector('[data-role="project-toast"]');
  if (!toastEl) {
    toastEl = document.createElement("div");
    toastEl.className = "xnd-project-toast";
    toastEl.setAttribute("data-role", "project-toast");
    shell.appendChild(toastEl);
  }
  let toastTimer = 0;
  function toast(message, isError = false) {
    if (!toastEl) return;
    toastEl.textContent = String(message || "");
    toastEl.className = "xnd-project-toast show" + (isError ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = "xnd-project-toast" + (isError ? " err" : ""); }, 3200);
  }

  // ── v0.46.0：项目管理器弹窗（一个项目一个故事）──────────────────────────
  const overlay = document.createElement("div");
  overlay.className = "xnd-proj-overlay";
  // v0.46.2：定位/尺寸改为内联样式直写——不再依赖 hidden 属性与类选择器作用域，
  // 保证视口居中、遮罩生效、大尺寸弹窗稳定渲染；显隐用 style.display 切换。
  overlay.style.cssText = "position:fixed;inset:0;z-index:4200;display:none;align-items:center;justify-content:center;background:rgba(8,12,20,.55);";
  overlay.innerHTML = `
    <div class="xnd-proj-dialog">
      <div class="xnd-proj-head">
        <b>${esc(t("项目管理", "Projects"))}</b>
        <span class="spacer"></span>
        <button class="xnd-project-btn" type="button" data-act="refresh">${esc(t("刷新", "Refresh"))}</button>
        <button class="xnd-project-btn" type="button" data-act="browse" title="${esc(t("浏览其他位置的项目目录；不是项目时可就地新建", "Browse another folder; create a project there if it isn't one"))}">${esc(t("浏览其他位置…", "Browse…"))}</button>
        <button class="xnd-project-btn" type="button" data-act="close" title="${esc(t("关闭", "Close"))}">×</button>
      </div>
      <div class="xnd-proj-body" data-role="proj-listview">
        <div class="xnd-proj-toolbar">
          <label><input type="checkbox" data-role="proj-all"> ${esc(t("全选", "All"))}</label>
          <button class="xnd-project-btn" type="button" data-act="del-sel" disabled>${esc(t("删除选中项目", "Delete selected"))}</button>
          <span data-role="proj-count"></span>
        </div>
        <table class="xnd-proj-table">
          <thead><tr><th></th><th>${esc(t("项目 / 目录", "Project / folder"))}</th><th>${esc(t("故事看板", "Storyboard"))}</th><th>${esc(t("最近打开", "Last opened"))}</th><th></th><th></th></tr></thead>
          <tbody data-role="proj-tbody"></tbody>
        </table>
        <div data-role="proj-orphans-wrap" hidden>
          <div class="xnd-proj-sec">${esc(t("未绑定项目的看板（可导入到当前项目，或删除）", "Unbound boards (import into the current project, or delete)"))}</div>
          <div class="xnd-proj-toolbar">
            <label><input type="checkbox" data-role="orphan-all"> ${esc(t("全选", "All"))}</label>
            <button class="xnd-project-btn" type="button" data-act="import" disabled>${esc(t("导入到当前项目", "Import into current project"))}</button>
            <button class="xnd-project-btn" type="button" data-act="orphan-del" disabled>${esc(t("删除选中看板", "Delete selected"))}</button>
          </div>
          <table class="xnd-proj-table"><tbody data-role="orphan-tbody"></tbody></table>
        </div>
      </div>
      <div data-role="proj-browse" style="display:none;flex-direction:column;flex:1;min-height:0;">
        <div class="xnd-proj-toolbar">
          <button class="xnd-project-btn" type="button" data-act="browse-back">${esc(t("← 返回项目列表", "← Projects"))}</button>
          <button class="xnd-project-btn" type="button" data-act="browse-up">${esc(t("上一级", "Up"))}</button>
          <span data-role="browse-crumb" style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"></span>
          <button class="xnd-project-btn" type="button" data-act="browse-pick" disabled>${esc(t("选择此目录", "Select this folder"))}</button>
        </div>
        <div data-role="browse-list" style="flex:1;min-height:0;overflow:auto;padding:4px 8px;"></div>
        <div data-role="browse-hint" style="padding:6px 12px;font-size:12px;color:var(--xm,#8b96ad);">${esc(t("点击文件夹进入；到达目标目录后点右侧「选择此目录」。", "Click a folder to enter it, then use Select this folder."))}</div>
      </div>
    </div>`;
  const dlgEl = overlay.querySelector(".xnd-proj-dialog");
  if (dlgEl) {
    dlgEl.style.cssText = "width:min(1500px,96vw);height:min(840px,88vh);display:flex;flex-direction:column;" +
      "border:1px solid var(--xl2,#2a3550);border-radius:12px;background:var(--xb2,#141a2a);color:var(--xt,#e8ecf5);" +
      "box-shadow:0 18px 50px rgba(0,0,0,.5);overflow:hidden;font-size:13px;";
  }
  shell.appendChild(overlay);
  let projData = { projects: [], orphans: [] };

  // v0.46.3：页内目录浏览器（替代原生文件夹选择框）。原生对话框由子进程弹出，
  // 引擎不在用户当前桌面时对话框落在看不见的桌面上，前端表现为「点了没反应」。
  if (!shell.querySelector("#xnd-browse-style")) {
    const st = document.createElement("style");
    st.id = "xnd-browse-style";
    st.textContent = ".xnd-browse-row{display:flex;align-items:center;gap:8px;padding:6px 10px;border-radius:6px;cursor:pointer;}" +
      ".xnd-browse-row:hover{background:#1c2740;}" +
      ".xnd-browse-row .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}" +
      ".xnd-browse-crumb{border:0;background:none;color:inherit;cursor:pointer;padding:0 2px;font:inherit;}" +
      ".xnd-browse-crumb:hover{text-decoration:underline;}";
    shell.appendChild(st);
  }
  let browseState = null; // { mode: "open"|"new"|"save", path, parent }

  function showListView(show) {
    const lv = overlay.querySelector('[data-role="proj-listview"]');
    const bv = overlay.querySelector('[data-role="proj-browse"]');
    if (lv) lv.style.display = show ? "" : "none";
    if (bv) bv.style.display = show ? "none" : "flex";
  }

  function renderCrumb(p) {
    const el = overlay.querySelector('[data-role="browse-crumb"]');
    if (!el) return;
    if (!p) { el.innerHTML = `<b>${esc(t("此电脑", "This PC"))}</b>`; return; }
    const parts = p.replace(/\\/g, "/").split("/").filter(Boolean);
    let acc = "";
    const segs = [];
    for (const seg of parts) {
      if (!acc && /^[A-Za-z]:$/.test(seg)) { acc = seg + "\\"; segs.push({ label: seg + "\\", path: acc }); continue; }
      acc = acc ? acc + "\\" + seg : seg;
      segs.push({ label: seg, path: acc });
    }
    el.innerHTML = segs.map((s, i) =>
      `${i ? '<span style="opacity:.5">\\</span>' : ""}<button type="button" class="xnd-browse-crumb" data-bpath="${esc(s.path)}">${esc(s.label)}</button>`
    ).join("");
  }

  async function loadBrowse(path) {
    const listEl = overlay.querySelector('[data-role="browse-list"]');
    const pickBtn = overlay.querySelector('[data-act="browse-pick"]');
    const hintEl = overlay.querySelector('[data-role="browse-hint"]');
    if (!listEl) return;
    listEl.innerHTML = `<div class="xnd-proj-empty">${esc(t("加载中…", "Loading…"))}</div>`;
    try {
      const resp = await fetch("/xiaoneng-director/project/browse?path=" + encodeURIComponent(path || ""), { cache: "no-store" });
      const payload = await resp.json().catch(() => null);
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      if (!browseState) return;
      browseState.path = String(payload.path || "");
      browseState.parent = String(payload.parent || "");
      renderCrumb(browseState.path);
      const rows = [];
      if (browseState.parent) rows.push({ icon: "⬆", name: t("上一级", ".."), path: browseState.parent });
      for (const d of Array.isArray(payload.drives) ? payload.drives : []) rows.push({ icon: "💽", name: d.name, path: d.path });
      for (const d of Array.isArray(payload.dirs) ? payload.dirs : []) rows.push({ icon: "📁", name: d.name, path: d.path });
      if (!rows.length) {
        listEl.innerHTML = `<div class="xnd-proj-empty">${esc(t("此目录下没有子文件夹。", "No subfolders here."))}</div>`;
      } else {
        listEl.innerHTML = rows.map((r) => `<div class="xnd-browse-row" data-brow-path="${esc(r.path)}"><span>${r.icon}</span><span class="nm">${esc(r.name)}</span></div>`).join("");
      }
      if (pickBtn) pickBtn.disabled = !browseState.path;
      if (hintEl) hintEl.textContent = payload.error
        ? String(payload.error)
        : t("点击文件夹进入；到达目标目录后点右侧「选择此目录」。", "Click a folder to enter it, then use Select this folder.");
    } catch (err) {
      listEl.innerHTML = `<div class="xnd-proj-empty">${esc(String(err?.message || err))}</div>`;
    }
  }

  async function openBrowse(mode, startPath = "") {
    browseState = { mode, path: startPath, parent: "" };
    showListView(false);
    await loadBrowse(startPath);
  }

  function fmtTime(value) {
    return String(value || "").replace("T", " ").slice(0, 16);
  }

  function checkedDirs() {
    return Array.from(overlay.querySelectorAll('input[data-kind="proj"]:checked'))
      .map((el) => el.getAttribute("data-dir") || "").filter(Boolean);
  }

  function checkedOrphanIds() {
    return Array.from(overlay.querySelectorAll('input[data-kind="orphan"]:checked'))
      .map((el) => el.getAttribute("data-id") || "").filter(Boolean);
  }

  function updateSelState() {
    const dirs = checkedDirs();
    const delBtn = overlay.querySelector('[data-act="del-sel"]');
    if (delBtn) {
      delBtn.disabled = !dirs.length;
      delBtn.textContent = dirs.length ? t(`删除选中（${dirs.length}）`, `Delete (${dirs.length})`) : t("删除选中项目", "Delete selected");
    }
    const ids = checkedOrphanIds();
    const active = readActive();
    const impBtn = overlay.querySelector('[data-act="import"]');
    const orphDel = overlay.querySelector('[data-act="orphan-del"]');
    if (impBtn) impBtn.disabled = !ids.length || !active?.dir;
    if (orphDel) {
      orphDel.disabled = !ids.length;
      orphDel.textContent = ids.length ? t(`删除选中（${ids.length}）`, `Delete (${ids.length})`) : t("删除选中看板", "Delete selected");
    }
    for (const row of overlay.querySelectorAll("tr[data-dir], tr[data-orphan]")) {
      const box = row.querySelector("input[type=checkbox]");
      row.classList.toggle("sel", !!(box && box.checked));
    }
  }

  function renderProjects() {
    const tbody = overlay.querySelector('[data-role="proj-tbody"]');
    if (!tbody) return;
    if (!projData.projects.length) {
      tbody.innerHTML = `<tr><td colspan="6"><div class="xnd-proj-empty">${esc(t("还没有注册的项目。用顶栏「新建项目」或上方「浏览其他位置…」创建。", "No projects yet. Use New project, or Browse… above to create one."))}</div></td></tr>`;
      return;
    }
    tbody.innerHTML = projData.projects.map((p) => {
      const story = p.storyboard
        ? esc(p.storyboard.title || p.storyboard.id)
        : `<span class="xnd-proj-none">—</span>`;
      const missing = p.exists ? "" : ` <span class="xnd-proj-none">(${esc(t("目录缺失", "missing"))})</span>`;
      return `<tr data-dir="${esc(p.dir)}">
        <td><input type="checkbox" data-kind="proj" data-dir="${esc(p.dir)}"></td>
        <td><div class="xnd-proj-name">${esc(p.name)}${missing}</div><div class="xnd-proj-dir" title="${esc(p.dir)}">${esc(p.dir)}</div></td>
        <td class="xnd-proj-story">${story}</td>
        <td>${esc(fmtTime(p.lastOpened))}</td>
        <td><button class="xnd-project-btn" type="button" data-act="open" data-dir="${esc(p.dir)}"${p.exists ? "" : " disabled"}>${esc(t("打开", "Open"))}</button></td>
        <td><button class="xnd-project-btn xnd-story-del" type="button" data-act="del" data-dir="${esc(p.dir)}">${esc(t("删除", "Delete"))}</button></td>
      </tr>`;
    }).join("");
  }

  function renderOrphans() {
    const wrap = overlay.querySelector('[data-role="proj-orphans-wrap"]');
    const tbody = overlay.querySelector('[data-role="orphan-tbody"]');
    if (!wrap || !tbody) return;
    if (!projData.orphans.length) { wrap.hidden = true; return; }
    wrap.hidden = false;
    tbody.innerHTML = projData.orphans.map((o) => `<tr data-orphan="${esc(o.id)}">
      <td><input type="checkbox" data-kind="orphan" data-id="${esc(o.id)}"></td>
      <td><div class="xnd-proj-name">${esc(o.title || o.boardTitle || o.id)}</div><div class="xnd-proj-dir">${esc(t("未绑定任何项目", "Unbound"))}</div></td>
    </tr>`).join("");
  }

  async function loadProjects() {
    const tbody = overlay.querySelector('[data-role="proj-tbody"]');
    const orphanWrap = overlay.querySelector('[data-role="proj-orphans-wrap"]');
    try {
      const resp = await fetch("/xiaoneng-director/projects", { cache: "no-store" });
      const payload = await resp.json().catch(() => null);
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      projData = {
        projects: Array.isArray(payload.projects) ? payload.projects : [],
        orphans: Array.isArray(payload.orphans) ? payload.orphans : [],
      };
    } catch (err) {
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="6"><div class="xnd-proj-empty">${esc(t("项目列表接口未就绪（旧版后端）。重启一次 ComfyUI 即可加载 v0.46.0。", "Projects API unavailable — restart ComfyUI once to load v0.46.0."))}</div></td></tr>`;
      }
      if (orphanWrap) orphanWrap.hidden = true;
      return;
    }
    renderProjects();
    renderOrphans();
    updateSelState();
  }

  function openProjectsDialog() {
    overlay.style.display = "flex";
    browseState = null;
    showListView(true);
    loadProjects();
  }

  function closeProjectsDialog() {
    overlay.style.display = "none";
  }

  /** 打开项目的公共收尾：写活动项目 → 应用快照 → 刷新顶栏 → toast */
  function applyOpenResult(opened) {
    writeActive({ dir: opened.dir, name: opened.name });
    applySnapshot(opened.snapshot || {});
    updatePill();
    toast(t("已打开项目：", "Opened project: ") + (opened.name || opened.dir));
  }

  overlay.addEventListener("change", (e) => {
    const el = e.target;
    if (el.matches('input[data-kind="proj"], input[data-kind="orphan"]')) { updateSelState(); return; }
    if (el.matches('[data-role="proj-all"]')) {
      for (const box of overlay.querySelectorAll('input[data-kind="proj"]')) box.checked = el.checked;
      updateSelState();
      return;
    }
    if (el.matches('[data-role="orphan-all"]')) {
      for (const box of overlay.querySelectorAll('input[data-kind="orphan"]')) box.checked = el.checked;
      updateSelState();
    }
  });

  overlay.addEventListener("click", async (e) => {
    if (e.target === overlay) { closeProjectsDialog(); return; }
    const crumbBtn = e.target.closest("[data-bpath]");
    if (crumbBtn) { await loadBrowse(crumbBtn.getAttribute("data-bpath") || ""); return; }
    const rowEl = e.target.closest("[data-brow-path]");
    if (rowEl) { await loadBrowse(rowEl.getAttribute("data-brow-path") || ""); return; }
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.getAttribute("data-act");
    try {
      if (act === "close") { closeProjectsDialog(); return; }
      if (act === "refresh") { await loadProjects(); toast(t("已刷新项目列表", "Projects list refreshed")); return; }
      if (act === "browse-back") { browseState = null; showListView(true); return; }
      if (act === "browse-up") { if (browseState?.parent) await loadBrowse(browseState.parent); return; }
      if (act === "browse-pick") {
        const dir = browseState?.path || "";
        const mode = browseState?.mode || "open";
        if (!dir) return;
        browseState = null;
        showListView(true);
        if (mode === "open") {
          const opened = await postJson("/xiaoneng-director/project/open", { dir });
          if (opened?.ok) { closeProjectsDialog(); applyOpenResult(opened); return; }
          const msg = String(opened?.error || "");
          if (/项目文件|project file/i.test(msg)) {
            const ok = window.confirm(t(
              `「${dir}」还不是项目。\n要在这里新建项目吗？`,
              `"${dir}" is not a project yet.\nCreate a new project here?`));
            if (ok) { closeProjectsDialog(); await newProjectIn(dir); }
          } else {
            toast(t("打开项目失败：", "Open project failed: ") + (msg || "unknown"), true);
          }
          return;
        }
        if (mode === "new") { closeProjectsDialog(); await newProjectIn(dir); return; }
        const created = await postJson("/xiaoneng-director/project/new", { dir });
        if (!created?.ok) { toast(t("设置项目目录失败：", "Cannot set project folder: ") + (created?.error || "unknown"), true); return; }
        writeActive({ dir: created.dir, name: created.name });
        updatePill();
        const snapshot = buildSnapshot();
        snapshot.name = created.name;
        const saved = await postJson("/xiaoneng-director/project/save", { snapshot });
        toast(saved?.ok
          ? t("项目已保存：", "Project saved: ") + (saved.dir || dir)
          : t("保存项目失败：", "Save project failed: ") + (saved?.error || "unknown"), !saved?.ok);
        return;
      }
      if (act === "browse") {
        await openBrowse("open", "");
        return;
      }
      if (act === "open") {
        const dir = btn.getAttribute("data-dir") || "";
        const ok = window.confirm(t(
          "打开项目会清空当前所有页面的内容，然后加载所选项目的资源。\n确定继续吗？",
          "Opening a project clears everything on this page, then loads the selected project.\nContinue?"));
        if (!ok) return;
        const opened = await postJson("/xiaoneng-director/project/open", { dir });
        if (!opened?.ok) { toast(t("打开项目失败：", "Open project failed: ") + (opened?.error || "unknown"), true); return; }
        closeProjectsDialog();
        applyOpenResult(opened);
        return;
      }
      if (act === "del" || act === "del-sel") {
        const dirs = act === "del" ? [btn.getAttribute("data-dir") || ""].filter(Boolean) : checkedDirs();
        if (!dirs.length) return;
        const names = dirs.map((d) => projData.projects.find((p) => p.dir === d)?.name || d).join("、");
        const ok = window.confirm(t(
          `将从硬盘永久删除 ${dirs.length} 个项目？\n${names}\n项目目录与其绑定的故事看板将一并永久删除，此操作不可撤销。`,
          `Permanently delete ${dirs.length} project(s) from disk?\n${names}\nTheir folders and bound storyboards will be permanently removed. This cannot be undone.`));
        if (!ok) return;
        const res = await postJson("/xiaoneng-director/project/delete", { dirs });
        if (!res?.ok) { toast(t("删除失败：", "Delete failed: ") + (res?.error || "unknown"), true); return; }
        const activeDir = readActive()?.dir || "";
        if (activeDir && Array.isArray(res.deleted) && res.deleted.includes(activeDir)) {
          writeActive(null);
          updatePill();
          clearModuleStorage();
          try { generationCtl?.resetAllState?.(); } catch (_) {}
          applyVideoSnapshot({ timeline: {}, widgets: {} });
          try { generationCtl?.storyboard?.reload?.(); } catch (_) {}
        }
        const errs = Array.isArray(res.errors) ? res.errors : [];
        toast((errs.length ? t("部分项目删除失败（仍留在硬盘）：", "Some projects failed to delete (still on disk): ") + errs.join("; ")
          + "\n" : "")
          + t("已从硬盘永久删除项目：", "Permanently deleted projects from disk: ") + String((res.deleted || []).length)
          + ((res.boardsRemoved || []).length ? t(` · 移除看板 ${res.boardsRemoved.length} 个`, ` · boards removed: ${res.boardsRemoved.length}`) : ""), !!errs.length);
        await loadProjects();
        return;
      }
      if (act === "import") {
        const active = readActive();
        if (!active?.dir) { toast(t("请先打开一个项目，再导入看板", "Open a project first, then import boards into it"), true); return; }
        const ids = checkedOrphanIds();
        if (!ids.length) return;
        let failed = 0;
        for (const id of ids) {
          const res = await postJson("/xiaoneng-director/project/import-board", { id, dir: active.dir });
          if (!res?.ok) failed += 1;
        }
        if (failed) toast(t("导入失败：", "Import failed: ") + String(failed), true);
        else toast(t(`已导入 ${ids.length} 个看板到项目「${active.name || active.dir}」`, `Imported ${ids.length} board(s) into "${active.name || active.dir}"`));
        await loadProjects();
        return;
      }
      if (act === "orphan-del") {
        const ids = checkedOrphanIds();
        if (!ids.length) return;
        const ok = window.confirm(t(
          `将从硬盘永久删除 ${ids.length} 个未绑定看板（含各项目内的同 id 副本）？此操作不可撤销。`,
          `Permanently delete ${ids.length} unbound board(s) from disk (including matching copies inside projects)? This cannot be undone.`));
        if (!ok) return;
        const res = await postJson("/xiaoneng-director/project/delete-boards", { ids });
        if (!res?.ok) { toast(t("删除失败：", "Delete failed: ") + (res?.error || "unknown"), true); return; }
        const errs = Array.isArray(res.errors) ? res.errors : [];
        toast((errs.length ? t("部分看板删除失败（仍留在硬盘）：", "Some boards failed to delete (still on disk): ") + errs.join("; ") + "\n" : "")
          + t("已从硬盘永久删除看板：", "Permanently deleted boards from disk: ") + String((res.removed || []).length), !!errs.length);
        await loadProjects();
        return;
      }
    } catch (err) {
      toast(String(err?.message || err), true);
    }
  });

  function updatePill() {
    const info = readActive();
    if (!pill) return;
    if (info?.dir) {
      pill.classList.add("has");
      // v0.33.0（用户指令）：顶栏不再显示项目名称；项目名以故事看板命名为准
      pill.textContent = t("项目已打开", "Project open");
      pill.title = info.dir;
    } else {
      pill.classList.remove("has");
      pill.textContent = t("未打开项目", "No project");
      pill.title = t("点击「新建项目」或「打开项目」选择项目目录", "Click New project or Open project to pick a folder");
    }
  }

  async function syncActiveFromServer() {
    let changed = false;
    try {
      const resp = await fetch("/xiaoneng-director/project/active", { cache: "no-store" });
      const payload = await resp.json();
      if (resp.ok && payload?.ok) {
        if (payload.active?.dir) {
          changed = readActive()?.dir !== payload.active.dir;
          writeActive(payload.active);
        } else {
          writeActive(null);
        }
      }
    } catch (_) { /* 后端未就绪时沿用本地缓存 */ }
    updatePill();
    // 引擎重启后仍记忆着活动项目：刷新一次结果列表，直接展示项目目录里的生成产物
    if (changed && readActive()?.dir) {
      try { generationCtl?.reloadFromStorage?.(); } catch (_) {}
    }
  }

  function clearModuleStorage() {
    for (const key of MODULE_STORAGE_KEYS) {
      try { localStorage.removeItem(key); } catch (_) {}
    }
    try { localStorage.removeItem("xnd.finalVideo.v1"); } catch (_) {}
  }

  function applyVideoSnapshot(video) {
    const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
    if (!ui) return false;
    try { ui.previewVideo?.pause?.(); } catch (_) {}
    const node = ui.node;
    const widgets = video && typeof video.widgets === "object" && video.widgets ? video.widgets : {};
    if (node?.widgets) {
      for (const [name, value] of Object.entries(widgets)) {
        if (name === "timeline_data") continue;
        const widget = node.widgets.find((w) => w?.name === name);
        if (!widget) continue;
        try {
          widget.value = value;
          widget.callback?.(value);
        } catch (_) {}
      }
    }
    const timeline = video && video.timeline && typeof video.timeline === "object" ? video.timeline : {};
    try {
      ui.applyPresetPayload?.({
        timeline,
        width: widgets.width,
        height: widgets.height,
        generation_seconds: widgets.generation_seconds,
        name: "project",
      });
      ui.sync?.(false);
      ui.render?.();
    } catch (err) {
      console.warn("[XiaonengDirector] restore video project state failed", err);
      return false;
    }
    return true;
  }

  /**
   * 清空 ComfyUI 服务端 /history 的全部记录（v0.32.3）。
   * 各模块结果画廊（图像/音频/插帧/成片）都从 /history 拉取，新建项目若不清它，
   * 旧项目的成品图/视频会继续挂在画廊里，看起来像「没被清空」。
   */
  async function clearServerHistory() {
    try {
      const resp = await fetch("/history?max_items=1000", { cache: "no-store" });
      const hist = await resp.json();
      const ids = Object.keys(hist && typeof hist === "object" ? hist : {});
      if (!ids.length) return 0;
      await fetch("/history", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ delete: ids }),
      });
      return ids.length;
    } catch (_) {
      return 0;
    }
  }

  function buildSnapshot() {
    const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
    try { ui?.sync?.(false); } catch (_) {}
    const storage = {};
    for (const key of SNAPSHOT_STORAGE_KEYS) {
      try {
        const raw = localStorage.getItem(key);
        if (raw !== null) storage[key] = raw;
      } catch (_) {}
    }
    const video = { timeline: {}, widgets: {} };
    if (ui?.state) {
      try { video.timeline = JSON.parse(JSON.stringify(ui.state)); } catch (_) { video.timeline = {}; }
    }
    const node = ui?.node;
    for (const widget of node?.widgets || []) {
      const name = widget?.name;
      if (!name || name === "timeline_data") continue;
      const value = widget.value;
      if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
        video.widgets[name] = value;
      }
    }
    return {
      format: "xiaoneng-director-project",
      version: 1,
      // v0.33.0：项目名以当前选中的故事看板标题为准，其次沿用已有名称
      name: generationCtl?.storyboard?.getSelected?.()?.title || readActive()?.name || "",
      storage,
      video,
      storyboard: generationCtl?.storyboard?.getSelected?.() || null,
    };
  }

  function applySnapshot(snapshot) {
    clearModuleStorage();
    const storage = snapshot && typeof snapshot.storage === "object" && snapshot.storage ? snapshot.storage : {};
    for (const key of SNAPSHOT_STORAGE_KEYS) {
      if (typeof storage[key] === "string") {
        try { localStorage.setItem(key, storage[key]); } catch (_) {}
      }
    }
    generationCtl?.reloadFromStorage?.();
    applyVideoSnapshot(snapshot?.video || { timeline: {}, widgets: {} });
    try { generationCtl?.storyboard?.reload?.(); } catch (_) {}
    generationCtl?.setMode?.("storyboard");
  }

  async function newProject() {
    const ok = window.confirm(t(
      "新建项目会清空当前所有模块的页面内容，然后让你选择项目保存目录。\n确定继续吗？",
      "Creating a new project clears every module on this page and asks for a project folder.\nContinue?"));
    if (!ok) return false;
    openProjectsDialog();
    await openBrowse("new", "");
    return true;
  }

  /** v0.46.0：在指定目录新建项目（项目管理器「浏览其他位置…」也走这里） */
  async function newProjectIn(dir) {
    const created = await postJson("/xiaoneng-director/project/new", { dir });
    if (!created?.ok) {
      toast(t("新建项目失败：", "New project failed: ") + (created?.error || "unknown"), true);
      return false;
    }
    writeActive({ dir: created.dir, name: created.name });
    // 清空所有模块页面资源
    clearModuleStorage();
    generationCtl?.resetAllState?.();
    // v0.32.3：导演台节点可能尚未挂载（getDirectorUI 为 null），重试等待挂载完成，
    // 否则视频生成的资产/提示词/时间线会原样留在节点 widget 里。
    let videoCleared = applyVideoSnapshot({ timeline: {}, widgets: {} });
    for (let i = 0; i < 10 && !videoCleared; i++) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      videoCleared = applyVideoSnapshot({ timeline: {}, widgets: {} });
    }
    // v0.32.3：服务端生成历史一并清空（画廊里的旧成品），并刷新结果列表
    await clearServerHistory();
    try { generationCtl?.refreshResults?.(); } catch (_) {}
    try { generationCtl?.storyboard?.reload?.(); } catch (_) {}
    updatePill();
    // 立即写入初始项目文件，保证目录里马上有项目索引
    const snapshot = buildSnapshot();
    snapshot.name = created.name;
    const saved = await postJson("/xiaoneng-director/project/save", { snapshot });
    if (!saved?.ok) {
      toast(t("项目已建立，但初始保存失败：", "Project created, initial save failed: ") + (saved?.error || "unknown"), true);
    } else {
      toast(t("已新建项目：", "New project created: ") + created.name + "  ·  " + created.dir + t("（资产 / 提示词 / 时间线 / 画廊已清空）", " (assets / prompts / timeline / gallery cleared)"));
    }
    generationCtl?.setMode?.("storyboard");
    return true;
  }

  async function saveProject({ silent = false } = {}) {
    let info = readActive();
    if (!info?.dir) {
      if (silent) return false;
      openProjectsDialog();
      await openBrowse("save", "");
      return false;
    }
    const snapshot = buildSnapshot();
    snapshot.name = info.name;
    const saved = await postJson("/xiaoneng-director/project/save", { snapshot });
    if (!saved?.ok) {
      toast(t("保存项目失败：", "Save project failed: ") + (saved?.error || "unknown"), true);
      return false;
    }
    writeActive({ dir: saved.dir || info.dir, name: saved.name || info.name });
    updatePill();
    toast(t("项目已保存：", "Project saved: ") + (saved.dir || info.dir));
    return true;
  }

  async function openProject() {
    const ok = window.confirm(t(
      "打开项目会清空当前所有页面的内容，然后加载所选项目的资源。\n确定继续吗？",
      "Opening a project clears everything on this page, then loads the selected project.\nContinue?"));
    if (!ok) return false;
    openProjectsDialog();
    await openBrowse("open", "");
    return true;
  }

  btnNew?.addEventListener("click", () => { newProject(); });
  btnSave?.addEventListener("click", () => { saveProject(); });
  // v0.46.0：顶栏「项目管理」→ 弹窗列表（一个项目一个故事，支持批量管理）
  btnOpen?.addEventListener("click", () => { openProjectsDialog(); });

  syncActiveFromServer();
  updatePill();

  return {
    newProject,
    saveProject,
    openProject,
    openProjectsDialog,
    closeProjectsDialog,
    isActive: isProjectActive,
    refreshPill: updatePill,
  };
}
