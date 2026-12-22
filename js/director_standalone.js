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

    /* 设置按钮与设置面板（模态框） */
    .xnd-settings-btn { border-color:#3f5a8a; background:#1d2c47; }
    .xnd-settings-btn:hover { background:#27395c; border-color:#5579b3; }
    .xnd-settings { position:fixed; inset:0; z-index:1200; display:flex; align-items:center; justify-content:center; }
    .xnd-settings[hidden] { display:none; }
    .xnd-settings-backdrop { position:absolute; inset:0; background:rgba(4,7,12,.66); backdrop-filter:blur(2px); }
    .xnd-settings-panel { position:relative; display:flex; flex-direction:column; width:min(640px,92vw); max-height:min(84vh,760px);
      background:#12161f; border:1px solid #2b3345; border-radius:14px; box-shadow:0 24px 70px rgba(0,0,0,.55);
      color:#e9eef8; font:12px/1.45 Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif; }
    .xnd-settings-head { display:flex; align-items:center; justify-content:space-between; padding:12px 16px;
      border-bottom:1px solid #242c3d; background:linear-gradient(180deg,#1c2333,#161c29); border-radius:14px 14px 0 0; }
    .xnd-settings-head b { font-size:14px; letter-spacing:.5px; }
    .xnd-settings-close { width:28px; height:28px; border-radius:7px; border:1px solid #3b4558; background:#232b3a;
      color:#c9d3e6; font-size:16px; line-height:1; cursor:pointer; }
    .xnd-settings-close:hover { background:#32405a; }
    .xnd-settings-body { overflow:auto; padding:6px 16px 12px; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-set-group { padding:10px 0 12px; border-bottom:1px solid #222a3a; }
    .xnd-set-group:last-child { border-bottom:0; }
    .xnd-set-group h4 { margin:0 0 8px; font-size:12px; font-weight:700; color:#8fd8d0; letter-spacing:.6px; }
    .xnd-set-field { display:flex; align-items:center; gap:8px; margin:6px 0; color:#aab4c8; }
    .xnd-set-field > span { flex:0 0 96px; text-align:right; font-size:12px; }
    .xnd-set-field input[type="text"], .xnd-set-field input[type="password"], .xnd-set-field input[type="number"],
    .xnd-set-field select { flex:1 1 auto; min-width:0; height:28px; padding:0 8px; color:#e9eef8; background:#0d1118;
      border:1px solid #333d50; border-radius:6px; outline:none; font:inherit; }
    .xnd-set-field input:focus, .xnd-set-field select:focus { border-color:#4fe0d8; }
    .xnd-set-check { justify-content:flex-end; }
    .xnd-set-check input { width:16px; height:16px; accent-color:#4fe0d8; }
    .xnd-set-check > span { flex:0 1 auto; text-align:left; }
    .xnd-set-actions { display:flex; align-items:center; gap:10px; margin-top:8px; }
    .xnd-agent-result { font-size:11px; color:#8e9bb3; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:360px; }
    .xnd-agent-result.ok { color:#5fd6a4; }
    .xnd-agent-result.err { color:#f08a94; }
    .xnd-settings-foot { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 16px;
      border-top:1px solid #242c3d; background:#141926; border-radius:0 0 14px 14px; }
    .xnd-settings-hint { font-size:11px; color:#7f8aa0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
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
      <button class="xnd-btn xnd-settings-btn" type="button" data-action="settings" title="${t("模型、种子、生成控制、预览与保存路径等全部设置", "Models, seed, generation control, preview and output settings")}">${t("设置", "Settings")}</button>
    </header>
    <main class="xnd-main" data-role="main">
      <div class="xnd-wait"><div class="xnd-spin"></div><span data-role="wait">${t("正在载入导演台…", "Loading the director…")}</span></div>
    </main>
  `;
  document.body.appendChild(shell);
  shell.querySelector('[data-action="settings"]').addEventListener("click", () => {
    openSettings();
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

// ── 设置面板（替代「打开 ComfyUI」）─────────────────────────────────────
// 顶栏「设置」按钮打开一个模态框，集中管理导演台节点的全部生成参数：
// 模型加载路径、种子、生成控制、低清预览、预览间隔、段间清理显存、视频保存
// 路径，外加 Agent API 接口。所有修改直接写回节点控件（widget.value +
// widget.callback），因此会随工作流一起序列化保存。

const SETTINGS_MODAL_ID = "xnd-settings-modal";
const AGENT_STORE_KEY = "xnd.agentApi";

// 每个字段对应导演台节点上的一个控件（widget.name）。kind 决定读取/写回方式：
//   combo/controlmode → 下拉；number → 数字输入；bool → 开关；text → 文本。
const SETTINGS_SECTIONS = [
  {
    title: "模型加载路径",
    fields: [
      { name: "unet_name", kind: "combo", label: "扩散模型" },
      { name: "clip_name", kind: "combo", label: "文本编码器" },
      { name: "video_vae_name", kind: "combo", label: "视频 VAE" },
      { name: "audio_vae_name", kind: "combo", label: "音频 VAE" },
    ],
  },
  {
    title: "种子",
    fields: [
      { name: "seed", kind: "number", label: "种子", min: 0, max: 4294967295 },
      { name: "control_after_generate", kind: "controlmode", label: "生成后" },
    ],
  },
  {
    title: "生成控制",
    fields: [
      { name: "sampler_name", kind: "combo", label: "采样器" },
      { name: "scheduler", kind: "combo", label: "调度器" },
      { name: "steps", kind: "number", label: "采样步数", min: 1, max: 10000 },
      { name: "denoise", kind: "number", label: "去噪强度", min: 0, max: 1, step: 0.01 },
    ],
  },
  {
    title: "低清预览",
    fields: [
      { name: "live_preview", kind: "bool", label: "低清实时预览" },
      { name: "live_preview_every", kind: "number", label: "预览间隔(步)", min: 1, max: 1000 },
    ],
  },
  {
    title: "段间清理显存",
    fields: [
      { name: "segment_cleanup", kind: "combo", label: "段间显存清理" },
    ],
  },
  {
    title: "视频保存路径",
    fields: [
      { name: "filename_prefix", kind: "text", label: "保存前缀" },
    ],
  },
];

const CONTROL_MODE_LABELS = {
  fixed: "固定", randomize: "随机", increment: "递增", decrement: "递减", "increment-wrap": "递增(循环)",
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

/** 按控件名在节点上查找 widget（找不到返回 null）。 */
function settingsWidget(node, name) {
  return (node?.widgets || []).find((widget) => widget && widget.name === name) || null;
}

/** 把 combo 控件的 options.values 转成 {value,label} 选项列表。 */
function comboChoices(widget) {
  const values = widget?.options?.values;
  if (!Array.isArray(values)) return [];
  return values
    .map((value) => {
      if (value == null) return null;
      if (typeof value === "object") {
        const val = value.value != null ? String(value.value) : value.text != null ? String(value.text) : "";
        return { value: val, label: value.text != null ? String(value.text) : val };
      }
      return { value: String(value), label: String(value) };
    })
    .filter(Boolean);
}

/** control_after_generate 的可选模式（固定中文标签）。 */
function controlModeChoices(widget) {
  const values = Array.isArray(widget?.options?.values) ? widget.options.values : ["fixed", "randomize", "increment", "decrement"];
  return values.map((value) => ({ value: String(value), label: CONTROL_MODE_LABELS[String(value)] || String(value) }));
}

function fillSelect(select, choices, selected) {
  select.innerHTML = "";
  for (const choice of choices) {
    const option = document.createElement("option");
    option.value = choice.value;
    option.textContent = choice.label;
    if (choice.value === selected) option.selected = true;
    select.appendChild(option);
  }
  // 当前值不在选项里（例如工作流带了已删除的模型文件名）时，补一个选中项。
  if (selected && !choices.some((choice) => choice.value === selected)) {
    const option = document.createElement("option");
    option.value = selected;
    option.textContent = selected;
    option.selected = true;
    select.appendChild(option);
  }
}

function agentApiHtml() {
  return `
    <section class="xnd-set-group">
      <h4>Agent API</h4>
      <label class="xnd-set-field"><span>接口地址</span><input type="text" data-agent="baseUrl" placeholder="https://api.example.com/v1/chat"></label>
      <label class="xnd-set-field"><span>API 密钥</span><input type="password" data-agent="apiKey" placeholder="选填"></label>
      <div class="xnd-set-actions">
        <button class="xnd-btn" type="button" data-action="agent-test">${t("测试调用", "Test")}</button>
        <span class="xnd-agent-result" data-role="agent-result"></span>
      </div>
    </section>`;
}

function renderSettingsField(field) {
  const { name, kind, label } = field;
  if (kind === "combo" || kind === "controlmode") {
    return `<label class="xnd-set-field"><span>${esc(label)}</span><select data-set="${esc(name)}" data-kind="${esc(kind)}"></select></label>`;
  }
  if (kind === "bool") {
    return `<label class="xnd-set-field xnd-set-check"><input type="checkbox" data-set="${esc(name)}" data-kind="bool"><span>${esc(label)}</span></label>`;
  }
  if (kind === "number") {
    const min = field.min != null ? ` min="${field.min}"` : "";
    const max = field.max != null ? ` max="${field.max}"` : "";
    const step = field.step != null ? ` step="${field.step}"` : "";
    return `<label class="xnd-set-field"><span>${esc(label)}</span><input type="number" data-set="${esc(name)}" data-kind="number"${min}${max}${step}></label>`;
  }
  return `<label class="xnd-set-field"><span>${esc(label)}</span><input type="text" data-set="${esc(name)}" data-kind="text"></label>`;
}

/** 构建（或复用）设置模态框。首次打开时惰性创建。 */
function buildSettingsModal() {
  const existing = document.getElementById(SETTINGS_MODAL_ID);
  if (existing) return existing;
  const modal = document.createElement("div");
  modal.id = SETTINGS_MODAL_ID;
  modal.className = "xnd-settings";
  modal.hidden = true;
  let sectionsHtml = "";
  for (const section of SETTINGS_SECTIONS) {
    let fieldsHtml = "";
    for (const field of section.fields) fieldsHtml += renderSettingsField(field);
    sectionsHtml += `<section class="xnd-set-group"><h4>${esc(section.title)}</h4>${fieldsHtml}</section>`;
  }
  modal.innerHTML = `
    <div class="xnd-settings-backdrop" data-action="settings-close"></div>
    <div class="xnd-settings-panel" role="dialog" aria-modal="true" aria-label="${t("设置", "Settings")}">
      <div class="xnd-settings-head">
        <b>${t("设置", "Settings")}</b>
        <button class="xnd-settings-close" type="button" data-action="settings-close" title="${t("关闭", "Close")}">×</button>
      </div>
      <div class="xnd-settings-body">${sectionsHtml}${agentApiHtml()}</div>
      <div class="xnd-settings-foot">
        <span class="xnd-settings-hint" data-role="settings-hint">${t("修改即时写入导演台节点，并随工作流保存。", "Changes apply to the director node and are saved with the workflow.")}</span>
        <button class="xnd-btn" type="button" data-action="settings-close">${t("完成", "Done")}</button>
      </div>
    </div>`;
  document.body.appendChild(modal);
  modal.addEventListener("click", (event) => {
    if (event.target.closest("[data-action='settings-close']")) { closeSettings(); return; }
    if (event.target.closest("[data-action='agent-test']")) { testAgentApi(); }
  });
  modal.querySelectorAll("[data-set]").forEach((input) => {
    input.addEventListener("change", () => applySettingsField(input));
  });
  modal.querySelectorAll("[data-agent]").forEach((input) => {
    input.addEventListener("change", () => {
      saveAgentApi({
        baseUrl: modal.querySelector('[data-agent="baseUrl"]').value.trim(),
        apiKey: modal.querySelector('[data-agent="apiKey"]').value.trim(),
      });
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modal && !modal.hidden) closeSettings();
  });
  return modal;
}

/** 打开设置时，把节点当前值回填到各个控件。 */
function refreshSettings() {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (!modal) return;
  const node = findDirectorNode() || ensureDirectorNode();
  const hint = modal.querySelector('[data-role="settings-hint"]');
  if (!node) {
    if (hint) hint.textContent = t("导演台节点尚未载入，请稍候再打开设置。", "The director node is not loaded yet.");
    return;
  }
  if (hint) hint.textContent = t("修改即时写入导演台节点，并随工作流保存。", "Changes apply to the director node and are saved with the workflow.");
  for (const section of SETTINGS_SECTIONS) {
    for (const field of section.fields) {
      const input = modal.querySelector(`[data-set="${field.name}"]`);
      if (!input) continue;
      const widget = settingsWidget(node, field.name);
      const wrap = input.closest(".xnd-set-field");
      if (!widget) { if (wrap) wrap.style.opacity = "0.4"; continue; }
      if (wrap) wrap.style.opacity = "";
      if (field.kind === "combo") fillSelect(input, comboChoices(widget), String(widget.value ?? ""));
      else if (field.kind === "controlmode") fillSelect(input, controlModeChoices(widget), String(widget.value ?? "randomize"));
      else if (field.kind === "bool") input.checked = widget.value === true;
      else if (field.kind === "number") input.value = String(widget.value ?? 0);
      else input.value = String(widget.value ?? "");
    }
  }
  refreshAgentApi();
}

/** 把单个控件的值写回节点（与面板 _setWidgetValue 相同的写入路径）。 */
function applySettingsField(input) {
  const node = findDirectorNode() || ensureDirectorNode();
  if (!node) return;
  const name = input.dataset.set;
  const kind = input.dataset.kind;
  const widget = settingsWidget(node, name);
  if (!widget) return;
  let value;
  if (kind === "bool") {
    value = input.checked === true;
  } else if (kind === "number") {
    const parsed = Number(input.value);
    value = Number.isFinite(parsed) ? parsed : Number(widget.value);
    const min = widget.options?.min, max = widget.options?.max;
    if (Number.isFinite(min)) value = Math.max(min, value);
    if (Number.isFinite(max)) value = Math.min(max, value);
    input.value = String(value);
  } else {
    value = input.value;
  }
  widget.value = value;
  try { widget.callback?.(value); } catch (_) { /* ignore */ }
  node.setDirtyCanvas?.(true, true);
  // control_after_generate 控件 serialize:false，不会随工作流保存；
  // 这里把它记到 node.properties 里，重新载入后自动恢复。
  if (name === "control_after_generate") {
    node.properties ||= {};
    node.properties.xndControlAfterGenerate = value;
  }
}

/** 节点载入后，恢复上次保存的 control_after_generate 模式。 */
function applyPersistedControlMode(node) {
  try {
    const mode = node?.properties?.xndControlAfterGenerate;
    if (!mode) return;
    const widget = settingsWidget(node, "control_after_generate");
    if (widget && widget.value !== mode) {
      widget.value = mode;
      widget.callback?.(mode);
    }
  } catch (_) { /* ignore */ }
}

// ── Agent API（接口地址 + 密钥，保存在浏览器本地）──────────────────────
function loadAgentApi() {
  try { return JSON.parse(localStorage.getItem(AGENT_STORE_KEY) || "{}") || {}; } catch (_) { return {}; }
}
function saveAgentApi(data) {
  try { localStorage.setItem(AGENT_STORE_KEY, JSON.stringify(data || {})); } catch (_) { /* ignore */ }
}
function refreshAgentApi() {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (!modal) return;
  const saved = loadAgentApi();
  const base = modal.querySelector('[data-agent="baseUrl"]');
  const key = modal.querySelector('[data-agent="apiKey"]');
  if (base) base.value = saved.baseUrl || "";
  if (key) key.value = saved.apiKey || "";
}
async function testAgentApi() {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (!modal) return;
  const base = modal.querySelector('[data-agent="baseUrl"]');
  const key = modal.querySelector('[data-agent="apiKey"]');
  const result = modal.querySelector('[data-role="agent-result"]');
  const baseUrl = (base?.value || "").trim();
  const apiKey = (key?.value || "").trim();
  saveAgentApi({ baseUrl, apiKey });
  if (!result) return;
  if (!baseUrl) {
    result.textContent = t("请填写接口地址", "Enter an endpoint URL");
    result.className = "xnd-agent-result err";
    return;
  }
  result.textContent = t("测试中…", "Testing…");
  result.className = "xnd-agent-result";
  try {
    const headers = {};
    if (apiKey) headers["Authorization"] = `Bearer ${apiKey}`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    const response = await fetch(baseUrl, { headers, signal: controller.signal });
    clearTimeout(timer);
    const text = (await response.text()).slice(0, 100);
    if (response.ok) {
      result.textContent = t(`连接成功 · HTTP ${response.status}`, `Connected · HTTP ${response.status}`);
      result.className = "xnd-agent-result ok";
    } else {
      result.textContent = `HTTP ${response.status}${text ? " · " + text : ""}`;
      result.className = "xnd-agent-result err";
    }
  } catch (error) {
    result.textContent = t("连接失败 · ", "Failed · ") + (error?.message || String(error));
    result.className = "xnd-agent-result err";
  }
}

function openSettings() {
  const modal = buildSettingsModal();
  refreshSettings();
  modal.hidden = false;
}
function closeSettings() {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (modal) modal.hidden = true;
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
    applyPersistedControlMode(findDirectorNode() || null);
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
  // 调试：读取导演台节点上设置面板管理的全部控件当前值。
  getNodeSettings: () => {
    const node = findDirectorNode();
    if (!node) return null;
    const out = {};
    for (const section of SETTINGS_SECTIONS) {
      for (const field of section.fields) {
        const widget = settingsWidget(node, field.name);
        if (widget) out[field.name] = widget.value;
      }
    }
    return out;
  },
};
