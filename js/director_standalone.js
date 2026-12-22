// 小能导演台 · 独立软件模式（Standalone Workbench）
// ------------------------------------------------------------------
// ComfyUI 仍作为引擎在后台运行（出图/出片都走它），但用户看到的只是一个
// 铺满全屏、按「工作台」重新编排的导演台窗口：顶部品牌 + 引擎状态栏，
// 下方三栏 —— 左：素材库 / 分段与提示词；中：主舞台（设置、时间线、
// 生成预览）；右：成片与提示词标签。
//
// 触发方式：URL 带参数  /?xiaoneng_director=1   （由 /xiaoneng-director
// 独立启动页内嵌，或启动器 EXE 直接打开）。
//
// 做法：找到图里的导演台节点（没有就新建一个），把它已经渲染好的面板
// DOM 整体"搬"进工作台布局。面板代码与功能保持原样，只在独立模式下
// 叠加一套工作台样式。
import { app } from "/scripts/app.js";
import { api } from "/scripts/api.js";

const PARAM = "xiaoneng_director";
const SHELL_ID = "xnd-shell";
const STYLE_ID = "xnd-standalone-style";
const PLANNER_TYPE = "MiniMaxH3TimelinePlanner";

const isZh = () => {
  try { return (navigator.language || "zh").toLowerCase().startsWith("zh"); } catch (_) { return true; }
};
const t = (zh, en) => (isZh() ? zh : en);

function isRequested() {
  try {
    if (new URLSearchParams(location.search).get(PARAM) === "1") return true;
    return sessionStorage.getItem("xnd.standalone") === "1";
  } catch (_) { return false; }
}

// ── 工作台样式 ────────────────────────────────────────────────────────────
function workbenchCss() {
  return `
    html.xnd-standalone, html.xnd-standalone body { overflow:hidden !important; background:#0a0d13 !important;
      max-width:100vw !important; width:100vw !important; }
    /* 外壳压住 ComfyUI 自带界面；弹窗/右键菜单的层级都高于它，不受影响 */
    #xnd-shell {
      position:fixed; inset:0; z-index:10; display:flex; flex-direction:column;
      max-width:100vw; overflow:hidden;
      background:radial-gradient(1200px 620px at 50% -18%,#1c2537 0%,#0f131b 55%,#0a0d13 100%);
      color:#e9eef8; font:12px/1.45 Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif;
      --xnd-line:#242c3d; --xnd-cyan:#4fe0d8; --xnd-blue:#5b8cff; --xnd-muted:#8e9bb3;
    }
    #xnd-shell * { box-sizing:border-box; }
    /* 独立模式下，面板宿主（.dom-widget）里残留的节点尺寸内联样式一律失效。
       注意：面板原始宿主（.m3td-widget-host）会被搬进工作台当主容器用——它正是 .xnd-main，
       所以这里绝不能给它加 m3td-widget-host 类；其余情况（外壳本身不是宿主）才按宿主处理。 */
    #xnd-shell .m3td-standalone-host, .m3td-widget-host:not(#xnd-shell):has(> .m3td-standalone) {
      width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }
    #xnd-shell.xnd-main-host, body.xnd-main-host, html body.xnd-main-host { width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }
    html.xnd-standalone body.xnd-main-host { max-width:none !important; overflow:hidden !important; }
    #xnd-shell.xnd-main-host { max-width:100vw !important; overflow:hidden !important; pointer-events:auto !important; }
    /* 面板被 Node 布局逻辑套上 .m3td-widget-host（宿主去重后，外壳 #xnd-shell 自己可能被选中）时，
       它被写入的内联 width/min-width/height !important 会把工作台钉成节点宽度（840px）。 */
    #xnd-shell.m3td-widget-host { width:100vw !important; min-width:0 !important; max-width:100vw !important;
      height:100vh !important; min-height:0 !important; max-height:none !important; overflow:hidden !important; pointer-events:auto !important; }
    /* .xnd-main 成为面板宿主后会继承 .m3td-widget-host 的 pointer-events:none，这里恢复可点击 */
    #xnd-shell .xnd-main.m3td-widget-host { pointer-events:auto !important; overflow:auto !important; }
    body.m3td-widget-host:has(#xnd-shell) { width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }

    /* 顶栏（品牌 + 状态） */
    .xnd-top { display:flex; align-items:center; gap:12px; height:48px; padding:0 16px; flex:none;
      background:linear-gradient(180deg,#1b2334,#151b28); border-bottom:1px solid var(--xnd-line); min-width:0; overflow:hidden; }
    .xnd-logo { width:28px; height:28px; border-radius:8px; flex:none; display:flex; align-items:center; justify-content:center;
      font-weight:800; font-size:15px; color:#0b0e14;
      background:linear-gradient(135deg,#5fe3da 0%,#5b8cff 100%); box-shadow:0 0 14px rgba(91,140,255,.38); }
    .xnd-brand { display:flex; align-items:baseline; gap:8px; min-width:0; flex:0 1 auto; overflow:hidden; }
    .xnd-brand b { font-size:14px; letter-spacing:.5px; color:#fff; white-space:nowrap; flex:none; }
    .xnd-brand .xnd-brand-sub { font-size:11px; color:#7f8aa0; letter-spacing:.8px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0; }
    .xnd-spacer { flex:1 1 0; min-width:0; }
    .xnd-pill { display:inline-flex; align-items:center; gap:6px; height:26px; padding:0 11px; border-radius:13px;
      font-size:12px; color:#aab4c8; background:#11151e; border:1px solid var(--xnd-line); white-space:nowrap; flex:none; }
    .xnd-pill > span { overflow:hidden; text-overflow:ellipsis; min-width:0; }
    .xnd-pill i { width:8px; height:8px; border-radius:50%; background:#3a4050; transition:all .25s; flex:none; }
    .xnd-pill.on i { background:var(--xnd-cyan); box-shadow:0 0 8px var(--xnd-cyan); }
    .xnd-pill.busy { color:#f3af4e; border-color:#6b4a1c; }
    .xnd-pill.busy i { background:#f3af4e; box-shadow:0 0 8px #f3af4e; }
    .xnd-btn { height:30px; padding:0 13px; border-radius:7px; border:1px solid #3b4558; background:#232b3a;
      color:#dce5f5; font:inherit; cursor:pointer; transition:all .12s; flex:none; white-space:nowrap; }
    .xnd-btn:hover { background:#2f394c; border-color:#516079; }
    /* 窄窗口顶栏：次要文字依次收起，保证品牌名不竖排 */
    @media (max-width:1100px) { .xnd-top { gap:8px; padding:0 10px; } .xnd-brand .xnd-brand-sub { display:none; } }
    @media (max-width:720px) { .xnd-top [data-role="queue"] { display:none; } }
    @media (max-width:520px) { .xnd-top [data-role="conn"] .xnd-pill-text { display:none; } .xnd-top [data-role="conn"] { padding:0 8px; } }

    /* 工作台主体（水平滚动） */
    .xnd-main { flex:1 1 0; min-height:0; overflow:auto; overflow-x:hidden; width:100%; max-width:100%; min-width:0;
      align-self:stretch; scrollbar-color:#3a4560 transparent; scrollbar-width:thin;
      display:flex; flex-direction:column; align-items:stretch; }
    .xnd-wait { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; color:#7f8aa0; padding:60px 0; }
    .xnd-wait .xnd-spin { width:34px; height:34px; border-radius:50%; border:3px solid #2b3241; border-top-color:var(--xnd-cyan); animation:xnd-rot 1s linear infinite; }
    @keyframes xnd-rot { to { transform:rotate(360deg); } }

    /* 面板根节点 → 工作台三栏（flex 列容器；避开 grid 的最小内容宽度撑爆） */
    #xnd-shell .m3td.m3td-standalone {
      display:flex; flex-direction:row; align-items:flex-start; gap:12px;
      padding:12px 14px 14px; border:0; border-radius:0; background:transparent;
      overflow:hidden; min-height:0; height:auto; width:100%; min-width:0; max-width:100%;
      flex:1 0 auto;
    }
    #xnd-shell .m3td-col { display:flex; flex-direction:column; gap:10px; min-width:0 !important; min-height:0; }
    #xnd-shell .m3td-col.left { flex:0 0 250px; width:250px; }
    #xnd-shell .m3td-col.center { flex:1 1 0; width:auto; min-width:0 !important; overflow:hidden; }
    #xnd-shell .m3td-col.right { flex:0 0 350px; width:350px; }
    #xnd-shell .m3td-col > * { min-width:0; max-width:100%; }
    /* 工具栏 / 设置区在窄中列里允许换行，避免 nowrap 的读数与下拉把卡片撑破 */
    #xnd-shell .m3td-col > .m3td-head, #xnd-shell .m3td-col > .m3td-settings { flex-wrap:wrap !important; }
    #xnd-shell .m3td-col .m3td-resolution-readout, #xnd-shell .m3td-col .m3td-accel-status,
    #xnd-shell .m3td-col .m3td-status, #xnd-shell .m3td-col .m3td-help {
      white-space:normal !important; overflow-wrap:anywhere; max-width:100%; }
    #xnd-shell .m3td-col .m3td-field { min-width:0; max-width:100%; flex-wrap:wrap; }
    #xnd-shell .m3td-col .m3td-field .m3td-upscaler-select { width:auto; min-width:0; max-width:100%; flex:1 1 120px; }
    /* 防止内容把网格列撑爆（textarea/input/长文本） */
    #xnd-shell .m3td-col textarea, #xnd-shell .m3td-col input, #xnd-shell .m3td-col select { max-width:100%; min-width:0; }
    #xnd-shell .m3td-col .m3td-segment-prompt { width:100%; max-width:100%; }
    #xnd-shell .m3td-col .m3td-timeline-shell, #xnd-shell .m3td-col .m3td-stage { min-width:0 !important; max-width:100% !important; }
    #xnd-shell .m3td-col .m3td-viewport { min-width:0; max-width:100%; overflow:hidden; }
    #xnd-shell .m3td-col .m3td-assets, #xnd-shell .m3td-col .m3td-segments { max-width:100%; }
    /* 原面板各区块 → 卡片化（只作用于三列容器内的直接子元素） */
    #xnd-shell .m3td-col > .m3td-head,
    #xnd-shell .m3td-col > .m3td-settings,
    #xnd-shell .m3td-col > .m3td-timeline-shell,
    #xnd-shell .m3td-col > .m3td-inspector,
    #xnd-shell .m3td-col > .m3td-preview,
    #xnd-shell .m3td-col > .m3td-preview-final,
    #xnd-shell .m3td-col > .m3td-assets,
    #xnd-shell .m3td-col > .m3td-segments,
    #xnd-shell .m3td-col > .m3td-foot {
      background:#131924; border:1px solid #242c3d; border-radius:12px;
      box-shadow:0 10px 26px rgba(0,0,0,.28); margin:0; min-width:0;
    }
    #xnd-shell .m3td-col > .m3td-head { padding:9px 12px; gap:6px;
      background:linear-gradient(180deg,#202737,#19202d); border-bottom:1px solid #242c3d; }
    #xnd-shell .m3td-col > .m3td-head .m3td-brand { display:none; }
    #xnd-shell .m3td-col > .m3td-settings { padding:7px 12px; gap:6px 10px; }
    #xnd-shell .m3td-col > .m3td-timeline-shell { border-bottom:1px solid #242c3d; border-radius:0; box-shadow:none; }
    #xnd-shell .m3td-col > .m3td-inspector { padding:6px 12px; font-size:11px; border-radius:0 0 12px 12px;
      box-shadow:none; border-top:1px solid #242c3d; }
    #xnd-shell .m3td-col > .m3td-preview { grid-template-columns:minmax(0,1fr) minmax(200px,34%) !important;
      gap:10px; padding:10px 12px; min-height:0; }
    #xnd-shell .m3td-col > .m3td-preview-final { padding:10px 12px; }
    #xnd-shell .m3td-col > .m3td-assets { display:flex; flex-direction:column; gap:8px; padding:10px 12px;
      height:auto; background:transparent; }
    #xnd-shell .m3td-col > .m3td-segments { padding:2px 12px 10px; }
    #xnd-shell .m3td-col > .m3td-segments[hidden] { display:none; }
    #xnd-shell .m3td-col > .m3td-foot { padding:6px 12px 10px; font-size:10px; }

    /* 卡片内部细节 */
    #xnd-shell .m3td-col .m3td-bin { background:#10151d; border:1px solid #242c3d; border-radius:10px; padding:8px; }
    #xnd-shell .m3td-col .m3td-preview-note { display:none; }
    #xnd-shell .m3td-col .m3td-preview-screen { height:auto; min-height:150px; border-radius:8px; overflow:hidden; }
    #xnd-shell .m3td-col .m3td-final-screen { height:auto; min-height:150px; border-radius:8px; overflow:hidden; }
    #xnd-shell .m3td-col .m3td-segment-head { margin-bottom:6px; }
    #xnd-shell .m3td-col .m3td-gen-stage { display:none; }
    #xnd-shell .m3td-col .m3td-preview-side { gap:5px; }
    #xnd-shell .m3td-col .m3td-preview-time { font-size:15px; }
    #xnd-shell .m3td-col .m3td-preview-title { font-size:11px; font-weight:600; color:#9fb0c6; }

    @media (max-width:1100px) {
      #xnd-shell .m3td-col.left { flex:0 0 220px; width:220px; }
      #xnd-shell .m3td-col.right { flex:0 0 280px; width:280px; }
      #xnd-shell .m3td-col > .m3td-preview { grid-template-columns:minmax(0,1fr) !important; }
    }
    @media (max-width:820px) {
      #xnd-shell .m3td-col.left { flex:0 0 200px; width:200px; }
      #xnd-shell .m3td-col.right { flex:0 0 260px; width:260px; }
    }
    /* 很窄的视口（内嵌预览面板 / 窄窗口）：左右两组合并后换行，中列独占一行 */
    @media (max-width:800px) {
      #xnd-shell .m3td.m3td-standalone { flex-wrap:wrap; }
      #xnd-shell .m3td-col.left { flex:1 1 200px; width:auto; }
      #xnd-shell .m3td-col.right { flex:1 1 260px; width:auto; }
      #xnd-shell .m3td-col.center { flex:1 1 100%; width:100%; order:-1; }
    }
    @media (max-width:560px) {
      #xnd-shell .m3td-standalone { flex-wrap:wrap; }
      #xnd-shell .m3td-col.left, #xnd-shell .m3td-col.center, #xnd-shell .m3td-col.right {
        flex:1 1 100%; width:100%; min-width:0; }
    }
  `;
}

function installShellStyle() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = workbenchCss();
  document.head.appendChild(style);
}

// ── 外壳骨架 ────────────────────────────────────────────────────────────
function buildShell() {
  let shell = document.getElementById(SHELL_ID);
  if (shell) return shell;
  installShellStyle();
  document.documentElement.classList.add("xnd-standalone");
  shell = document.createElement("div");
  shell.id = SHELL_ID;
  shell.innerHTML = `
    <header class="xnd-top">
      <div class="xnd-logo">导</div>
      <div class="xnd-brand"><b>${t("小能导演台", "Xiaoneng Director")}</b><span class="xnd-brand-sub">MiniMax H3 · Workbench</span></div>
      <div class="xnd-spacer"></div>
      <span class="xnd-pill on" data-role="conn"><i></i><span class="xnd-pill-text">${t("引擎已连接", "Engine connected")}</span></span>
      <span class="xnd-pill" data-role="queue"><i></i><span class="xnd-pill-text">${t("队列空闲", "Queue idle")}</span></span>
      <button class="xnd-btn" type="button" data-action="comfy" title="${t("回到 ComfyUI 完整界面（当前工作流会保留）", "Open the full ComfyUI interface (the workflow is kept)")}">${t("打开 ComfyUI", "Open ComfyUI")}</button>
    </header>
    <main class="xnd-main" data-role="main">
      <div class="xnd-wait"><div class="xnd-spin"></div><span data-role="wait">${t("正在载入导演台…", "Loading the director…")}</span></div>
    </main>
  `;
  document.body.appendChild(shell);
  shell.querySelector('[data-action="comfy"]').addEventListener("click", () => {
    try { sessionStorage.removeItem("xnd.standalone"); } catch (_) {}
    location.href = "/";
  });
  bindStatus(shell);
  return shell;
}

function bindStatus(shell) {
  const conn = shell.querySelector('[data-role="conn"]');
  const queue = shell.querySelector('[data-role="queue"]');
  let remaining = 0;
  const paintQueue = () => {
    const busy = remaining > 0;
    queue.classList.toggle("busy", busy);
    queue.querySelector("span").textContent = busy
      ? t(`生成中 · 队列 ${remaining}`, `Running · queue ${remaining}`)
      : t("队列空闲", "Queue idle");
  };
  const setConn = (on, text) => {
    conn.classList.toggle("on", on);
    conn.querySelector("span").textContent = text;
  };
  api.addEventListener("status", (event) => {
    const detail = event?.detail;
    if (!detail) return;
    remaining = Math.max(0, Number(detail?.exec_info?.queue_remaining) || 0);
    paintQueue();
    setConn(true, t("引擎已连接", "Engine connected"));
  });
  api.addEventListener("disconnected", () => {
    remaining = 0;
    paintQueue();
    setConn(false, t("引擎连接已断开", "Engine disconnected"));
  });
  paintQueue();
}

/** 图里的导演台节点（优先 Planner）。 */
function findDirectorNode() {
  const nodes = Array.from(app.graph?.nodes || []);
  const ready = (node) => !!node?.__m3td?.root?.isConnected || !!node?.__m3td?.root;
  const planner = nodes.find((node) => node.type === PLANNER_TYPE && ready(node));
  if (planner) return planner;
  return nodes.find((node) => node?.__m3td?.isPlanner && ready(node)) || nodes.find((node) => ready(node)) || null;
}

function ensureDirectorNode() {
  const existing = findDirectorNode();
  if (existing) return existing;
  // 空白工作流：直接放一个导演台节点，用户无需在 ComfyUI 里手动添加。
  const lg = window.LiteGraph;
  if (!lg?.createNode || !app.graph) return null;
  try {
    const node = lg.createNode(PLANNER_TYPE);
    if (!node) return null;
    node.pos = [60, 60];
    app.graph.add(node);
    app.canvas?.setDirty?.(true, true);
    return node;
  } catch (error) {
    console.warn("[XiaonengDirector] cannot create the planner node", error);
    return null;
  }
}

let mountedUI = null;

/** 把面板根节点里的区块搬进三列工作台容器（幂等：重复调用会复用已有列容器）。 */
function restructure(root) {
  if (root.querySelector(":scope > .m3td-col")) return; // 已重排
  const col = (side) => {
    const el = document.createElement("div");
    el.className = `m3td-col ${side}`;
    el.dataset.col = side;
    return el;
  };
  const left = col("left");
  const center = col("center");
  const right = col("right");
  const pick = (sel) => root.querySelector(sel);
  // 左列：素材库 + 分段与提示词
  const assets = pick(".m3td-assets");
  const segments = pick(".m3td-segments");
  if (assets) left.appendChild(assets);
  if (segments) left.appendChild(segments);
  // 中列：头部工具条 + 设置 + 时间线 + 检查器 + 生成预览（不含成片）
  const head = pick(".m3td-head");
  const settings = pick(".m3td-settings");
  const timeline = pick(".m3td-timeline-shell");
  const inspector = pick(".m3td-inspector");
  const preview = pick(".m3td-preview");
  // 成片先从 .m3td-preview 里摘出来，再单独放到右列（避免中列卡内留个空网格列）
  const finalVideo = pick(".m3td-preview-final");
  if (finalVideo) finalVideo.remove();
  if (head) center.appendChild(head);
  if (settings) center.appendChild(settings);
  if (timeline) center.appendChild(timeline);
  if (inspector) center.appendChild(inspector);
  if (preview) center.appendChild(preview);
  // 右列：成片 + 提示词标签
  const foot = pick(".m3td-foot");
  if (finalVideo) right.appendChild(finalVideo);
  if (foot) right.appendChild(foot);
  // 隐藏输入等剩余节点留在 root 里（保持 root 为绝对定位祖先）
  root.appendChild(left);
  root.appendChild(center);
  root.appendChild(right);
}

// 若 .m3td-segments 被重渲染（renderSegments 会改 hidden / 内容），列容器仍稳定。
// 但工作流重载时 root 会被重建，restructure 需再次执行。

/**
 * 面板被搬进工作台后，它的 DOM 宿主会变成 .xnd-main（或 body）。面板的节点布局逻辑
 * （scheduleNodeHeightSync / requestAnimationFrame 里的 closest(".dom-widget")）仍可能给这个
 * 宿主写入 width/min-width/height !important 的内联样式，把整个工作台钉成节点宽度（如 840px）。
 * 内联 !important 优先级高于样式表，所以必须在 JS 里反复清掉。
 */
function releaseHostSizing(main) {
  const targets = [];
  if (main) targets.push(main);
  const shellEl = document.getElementById(SHELL_ID);
  if (shellEl) targets.push(shellEl);
  if (document.body) targets.push(document.body);
  for (const el of targets) {
    try {
      if (!el.classList.contains("m3td-widget-host") && !el.classList.contains("dom-widget") && el !== main) continue;
      let touched = false;
      for (const prop of ["width", "min-width", "height", "min-height", "max-height", "max-width"]) {
        if (el.style.getPropertyValue(prop)) { el.style.removeProperty(prop); touched = true; }
      }
      // 宿主的 overflow:visible !important / pointer-events:none 会让工作台主体失去滚动与点击
      if (el !== document.body) {
        for (const prop of ["overflow", "pointer-events"]) {
          if (el.style.getPropertyValue(prop)) { el.style.removeProperty(prop); touched = true; }
        }
      }
      if (touched) el.classList.add("xnd-main-host");
    } catch (_) {}
  }
}

function mount(ui) {
  const shell = buildShell();
  const main = shell.querySelector('[data-role="main"]');
  if (!main) return;
  if (ui.root.parentElement !== main) {
    main.querySelectorAll(":scope > .xnd-wait").forEach((el) => el.remove());
    main.appendChild(ui.root);
    ui.root.classList.add("m3td-standalone");
  }
  releaseHostSizing(main);
  try {
    restructure(ui.root);
    window.__xndBuild = { ok: true, cols: ui.root.querySelectorAll(":scope > .m3td-col").length };
  } catch (err) {
    window.__xndBuild = { ok: false, error: String(err && err.stack || err) };
    console.warn("[XiaonengDirector] restructure failed", err);
  }
  mountedUI = ui;
  // 告诉外层启动页：界面已就绪，可以收起启动画面。
  try { window.parent?.postMessage?.({ type: "xiaoneng_director_ready" }, "*"); } catch (_) {}
  try { sessionStorage.setItem("xnd.standalone", "1"); } catch (_) {}
}

// 工作流重新载入时节点会被销毁重建，轮询负责把新面板重新搬进来。
function watchLoop() {
  const node = ensureDirectorNode();
  const ui = node?.__m3td;
  if (ui?.root && ui !== mountedUI) mount(ui);
  // 节点布局逻辑会在面板每次重绘后重新给宿主写内联尺寸，这里持续清理。
  else if (mountedUI) releaseHostSizing(mountedUI.root.parentElement);
  setTimeout(watchLoop, 500);
}

const standaloneRequested = isRequested();

app.registerExtension({
  name: "Xiaoneng.Director.Standalone",
  async setup() {
    if (!standaloneRequested) return;
    buildShell();
    const boot = () => {
      if (!app.graph) { setTimeout(boot, 200); return; }
      // 刚打开时前端可能还在恢复上次的工作流，稍等几拍再找节点。
      for (const delay of [0, 300, 1000, 2500]) setTimeout(watchTick, delay);
      setTimeout(watchLoop, 3000);
    };
    boot();
  },
});

// 单次探测（启动阶段），与常驻轮询共用同一套逻辑。
function watchTick() {
  const node = ensureDirectorNode();
  const ui = node?.__m3td;
  if (ui?.root) mount(ui);
}

// 供启动页 / 调试使用
window.__xiaonengDirector = {
  enter: () => { try { sessionStorage.setItem("xnd.standalone", "1"); } catch (_) {} location.reload(); },
  exit: () => { try { sessionStorage.removeItem("xnd.standalone"); } catch (_) {} location.href = "/"; },
};
