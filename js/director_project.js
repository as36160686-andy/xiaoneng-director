// 小能导演台 · 全局项目管理（标题后：新建项目 / 保存项目 / 打开项目）
// ------------------------------------------------------------------
// 项目是跨模块的全局概念：
//   · 新建项目：弹出原生文件夹选择框选项目保存目录 → 清空所有模块页面资源 →
//     各模块保存路径跟随到项目目录（后端把 ComfyUI 输出目录切到项目目录）；
//   · 保存项目：把各模块状态（生成模块参数/预设提示词/视频时间线/故事看板选择等）
//     写入 <项目目录>/xiaoneng_project.json，视频引用的素材复制进 <项目目录>/_media；
//   · 打开项目：清空所有页面现有资源 → 读取项目文件与 _media → 恢复各模块状态。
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

  async function pickDir(title) {
    const payload = await postJson("/xiaoneng-director/project/pick-dir", { title });
    if (!payload?.ok) {
      if (payload?.error) toast(t("无法打开文件夹选择框：", "Cannot open folder picker: ") + payload.error, true);
      return "";
    }
    return String(payload.path || "").trim();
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
    const dir = await pickDir(t("选择新项目的保存目录", "Choose a folder for the new project"));
    if (!dir) return false;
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
      const dir = await pickDir(t("选择项目保存目录", "Choose a folder to save the project"));
      if (!dir) return false;
      const created = await postJson("/xiaoneng-director/project/new", { dir });
      if (!created?.ok) {
        toast(t("设置项目目录失败：", "Cannot set project folder: ") + (created?.error || "unknown"), true);
        return false;
      }
      info = { dir: created.dir, name: created.name };
      writeActive(info);
      updatePill();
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
    const dir = await pickDir(t("选择要打开的项目目录", "Choose the project folder to open"));
    if (!dir) return false;
    const opened = await postJson("/xiaoneng-director/project/open", { dir });
    if (!opened?.ok) {
      toast(t("打开项目失败：", "Open project failed: ") + (opened?.error || "unknown"), true);
      return false;
    }
    writeActive({ dir: opened.dir, name: opened.name });
    applySnapshot(opened.snapshot || {});
    updatePill();
    toast(t("已打开项目：", "Opened project: ") + (opened.name || opened.dir));
    return true;
  }

  btnNew?.addEventListener("click", () => { newProject(); });
  btnSave?.addEventListener("click", () => { saveProject(); });
  btnOpen?.addEventListener("click", () => { openProject(); });

  syncActiveFromServer();
  updatePill();

  return {
    newProject,
    saveProject,
    openProject,
    isActive: isProjectActive,
    refreshPill: updatePill,
  };
}
