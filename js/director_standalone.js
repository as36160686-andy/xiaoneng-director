// 小能导演台 · 独立软件模式（Standalone Workbench）v0.30.5
// ------------------------------------------------------------------
// ComfyUI 仍作为引擎在后台运行（出图/出片都走它），用户看到的只是一个
// 铺满全屏、按「工作室三栏」重新编排的导演台窗口：
//   外壳顶栏：品牌 + 功能切换（视频生成/图像生成/音频生成/插帧放大）
//             + 引擎连接/队列状态 + 深浅主题 + 设置
//   主工具条：项目/包/分段操作 + 引擎与画幅 + 引擎运行指示灯 + ▶ 运行
//   左栏：独立参考图片 / 独立参考音频（超出出现滚动条）
//   中栏：时间线（高度可调）+ 分段提示词（占位符缩略图 / @ 引用）+ 提示词编号
//   右栏：低清监看 / 生成阶段进度 / 成片播放（含全屏）
//
// 触发方式：URL 带参数  /?xiaoneng_director=1   （由 /xiaoneng-director
// 独立启动页内嵌，或启动器 EXE 直接打开）。
//
// 红线：面板代码与功能保持原样，所有原版 DOM 区块都留在 ui.root 内；
// 原版 build() 用 this.root.querySelector(...).onclick 直接绑定按钮、
// 用 this.root.addEventListener("input"/"change"/"pointerdown") 委托，
// 因此这里只做 DOM 搬运（不克隆）、CSS 重排、隐藏指定按钮与少量增强。
import { app } from "/scripts/app.js";
import { api } from "/scripts/api.js";
import {
  installGenerationModes,
  IMAGE_MODEL_FIELDS,
  IMAGE_EXTRA_SETTINGS,
  COMFYUI_MODEL_ROOT,
  getImageModelModule,
  setImageModelModule,
  clearImageModelSettings,
  getImageModelRoots,
  getImageModelDefaults,
  getImageModelSchema,
  pushSourceVideo,
} from "./director_generation.js";
import { hookVideoOverlayEvents, setVideoOverlay } from "./director_video_preview.js";
import { installProjectManager, isProjectActive } from "./director_project.js";
import { installEditPanel } from "./director_edit.js";
import { XND_GLOBAL, setGlobalBusy, isGlobalBusy, onGlobalChange, releaseIfQueueIdle } from "./xnd_global.mjs";

const PARAM = "xiaoneng_director";
const SHELL_ID = "xnd-shell";
const STYLE_ID = "xnd-standalone-style";
const PLANNER_TYPE = "MiniMaxH3TimelinePlanner";
const SETTINGS_STORAGE_KEY = "xnd.standalone.settings.v1";
const DIRECTOR_MODEL_ROOT_KEY = "xnd.standalone.directorModelRoot.v1";
const THEME_STORAGE_KEY = "xnd.standalone.theme.v1";
const LOG_STORAGE_KEY = "xnd.standalone.runlog.v1";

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
    #xnd-shell {
      position:fixed; inset:0; z-index:10; display:flex; flex-direction:column;
      max-width:100vw; overflow:hidden;
      background:radial-gradient(1200px 620px at 50% -18%,#1c2537 0%,#0f131b 55%,#0a0d13 100%);
      color:#e9eef8; font:12px/1.45 Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif;
      --xb:#131924; --xb2:#1b2230; --xb3:#0d1219; --xt:#e9eef8; --xm:#8e9bb3;
      --xl:#242c3d; --xl2:#3b4558; --xbtn:#232b3a; --xbtn-h:#2f394c;
      --xaccent:#4fe0d8; --xshadow:0 10px 26px rgba(0,0,0,.28);
      --xnd-line:#242c3d; --xnd-cyan:#4fe0d8; --xnd-blue:#5b8cff; --xnd-muted:#8e9bb3;
    }
    #xnd-shell[data-theme="light"] {
      background:#eef2f8 !important; color:#1b2433;
      --xb:#ffffff; --xb2:#f3f6fb; --xb3:#e7edf6; --xt:#1b2433; --xm:#5c6b82;
      --xl:#d7dfe9; --xl2:#b9c6d8; --xbtn:#e8eef7; --xbtn-h:#d9e3f1;
      --xnd-line:#d7dfe9; --xnd-cyan:#0f9c93; --xnd-blue:#3a6fe0; --xnd-muted:#5c6b82;
      --xshadow:0 8px 22px rgba(30,45,70,.10);
    }
    #xnd-shell * { box-sizing:border-box; }
    #xnd-shell button, #xnd-shell input, #xnd-shell select { font:inherit; }
    /* 独立模式下，面板宿主（.dom-widget）里残留的节点尺寸内联样式一律失效。
       注意：面板原始宿主（.m3td-widget-host）会被搬进工作台当主容器用——它正是 .xnd-main，
       所以这里绝不能给它加 m3td-widget-host 类；其余情况（外壳本身不是宿主）才按宿主处理。 */
    #xnd-shell .m3td-standalone-host, .m3td-widget-host:not(#xnd-shell):has(> .m3td-standalone) {
      width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }
    #xnd-shell.xnd-main-host, body.xnd-main-host, html body.xnd-main-host { width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }
    html.xnd-standalone body.xnd-main-host { max-width:none !important; overflow:hidden !important; }
    #xnd-shell.xnd-main-host { max-width:100vw !important; overflow:hidden !important; pointer-events:auto !important; }
    #xnd-shell.m3td-widget-host { width:100vw !important; min-width:0 !important; max-width:100vw !important;
      height:100vh !important; min-height:0 !important; max-height:none !important; overflow:hidden !important; pointer-events:auto !important; }
    /* .xnd-main 既是外壳的主区、又是搬进来的面板宿主（.m3td-widget-host），
       上面那条 "宿主宽度:auto" 的规则会命中它 —— 结果主区只按内容宽排版，
       右侧大片留白、中列被压到 200 多px。这里显式撑满。 */
    #xnd-shell .xnd-main.m3td-widget-host {
      width:100% !important; max-width:100% !important; min-width:0 !important;
      pointer-events:auto !important; overflow:auto !important; }
    body.m3td-widget-host:has(#xnd-shell) { width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }

    /* ── 外壳顶栏（仅品牌 / 状态 / 主题 / 设置） ── */
    .xnd-top { display:flex; align-items:center; gap:10px; height:46px; padding:0 14px; flex:none;
      background:var(--xb2); border-bottom:1px solid var(--xl); min-width:0; overflow-x:auto; overflow-y:hidden; }
    .xnd-logo { width:28px; height:28px; border-radius:8px; flex:none; display:flex; align-items:center; justify-content:center;
      font-weight:800; font-size:15px; color:#0b0e14;
      background:linear-gradient(135deg,#5fe3da 0%,#5b8cff 100%); box-shadow:0 0 14px rgba(91,140,255,.32); }
    .xnd-brand { display:flex; align-items:center; min-width:0; flex:none; }
    .xnd-brand b { font-size:14px; letter-spacing:.5px; color:var(--xt); white-space:nowrap; }
    .xnd-spacer { flex:1 1 0; min-width:0; }
    .xnd-pill { display:inline-flex; align-items:center; gap:6px; height:26px; padding:0 11px; border-radius:13px;
      font-size:11px; color:var(--xm); background:var(--xb3); border:1px solid var(--xl); white-space:nowrap; flex:none; }
    .xnd-pill > span { overflow:hidden; text-overflow:ellipsis; min-width:0; }
    #xnd-shell .xnd-top .xnd-pill > span { overflow:visible; text-overflow:clip; flex:none; }
    .xnd-pill i { width:8px; height:8px; border-radius:50%; background:#5a6478; transition:all .25s; flex:none; }
    .xnd-pill.on i { background:var(--xnd-cyan); box-shadow:0 0 8px var(--xnd-cyan); }
    .xnd-pill.busy { color:#f3af4e; border-color:#6b4a1c; }
    .xnd-pill.busy i { background:#f3af4e; box-shadow:0 0 8px #f3af4e; }
    .xnd-btn { height:28px; padding:0 12px; border-radius:7px; border:1px solid var(--xl2); background:var(--xbtn);
      color:var(--xt); font:inherit; cursor:pointer; transition:background .12s,border-color .12s; flex:none; white-space:nowrap; }
    .xnd-btn:hover { background:var(--xbtn-h); border-color:var(--xnd-cyan); }
    .xnd-btn.icon { width:28px; padding:0; justify-content:center; font-size:14px; }
    .xnd-btn:disabled { opacity:.42; cursor:not-allowed; }
    .xnd-btn:disabled:hover { background:var(--xbtn); border-color:var(--xl2); }
    .xnd-stop-btn { border-color:#a64250; background:#3a1f25; color:#ffd7dc; }
    .xnd-stop-btn:hover:not(:disabled) { background:#4d2b36; border-color:#e07388; }
    #xnd-shell[data-theme="light"] .xnd-stop-btn { background:#fde8ec; color:#8f2638; border-color:#eab3be; }
    .xnd-stop-btn:hover:not(:disabled) { background:#fbdce2; }
    .xnd-run-btn-top { border-color:#2d8d80; background:linear-gradient(180deg,#2fb5a6 0%,#1d8f85 100%);
      color:#061312; font-weight:700; }
    .xnd-run-btn-top:hover:not(:disabled) { filter:brightness(1.12); }
    #xnd-shell[data-theme="light"] .xnd-run-btn-top { color:#ffffff; }
    /* 引擎控制条（顶栏）：启动/重启/停止/更新 → launcher sidecar 127.0.0.1:47657 */
    .xnd-engine-bar { display:flex; align-items:center; gap:5px; flex:none; }
    .xnd-eng-btn { height:26px; padding:0 9px; border-radius:7px; border:1px solid var(--xl2); background:var(--xbtn);
      color:var(--xt); font:inherit; font-size:11px; cursor:pointer; transition:background .12s,border-color .12s; flex:none; white-space:nowrap; }
    .xnd-eng-btn:hover:not(:disabled) { background:var(--xbtn-h); border-color:var(--xnd-cyan); }
    .xnd-eng-btn:disabled { opacity:.45; cursor:not-allowed; }
    .xnd-eng-btn.eng-start { border-color:#2d8d80; color:#7fe7db; }
    .xnd-eng-btn.eng-stop { border-color:#a64250; color:#ffd7dc; }

    #xnd-shell[data-theme="light"] .xnd-eng-btn.eng-start { color:#0e6f63; }
    #xnd-shell[data-theme="light"] .xnd-eng-btn.eng-stop { background:#fde8ec; color:#8f2638; }
    /* v0.44.18：更新按钮平时置灰；探测到导演台/ComfyUI 有新提交时点亮（呼吸光）+ 右侧提示 */
    .xnd-eng-btn.eng-update { border-color:#3f5a8a; color:#cfe0ff; }
    .xnd-eng-btn.eng-update.available { border-color:#5b83e8; color:#eaf1ff; background:linear-gradient(180deg,#3d5fbd 0%,#2c4794 100%); animation:xndUpdPulse 1.8s ease-in-out infinite; }
    @keyframes xndUpdPulse { 0%,100% { box-shadow:0 0 0 1px #5b83e866, 0 0 6px #5b83e844; } 50% { box-shadow:0 0 0 1px #7ea1ffaa, 0 0 14px #7ea1ff77; } }
    /* v0.45.2：启动/重启/停止/更新操作进行中时对应按钮闪烁表示工作状态，结束后停止 */
    @keyframes xndOpBlink { 0%,100% { opacity:1; } 50% { opacity:.3; } }
    .xnd-eng-btn.xnd-op-busy { animation:xndOpBlink .9s ease-in-out infinite; border-color:var(--xnd-cyan); }
    #xnd-shell[data-theme="light"] .xnd-eng-btn.xnd-op-busy { border-color:#2f7fe0; }
    .xnd-upd-hint { font-size:10px; color:#9db9ff; white-space:nowrap; flex:none; max-width:170px; overflow:hidden; text-overflow:ellipsis; }
    #xnd-shell[data-theme="light"] .xnd-eng-btn.eng-update { color:#20488c; border-color:#a9c0e8; background:#eaf1fd; }
    #xnd-shell[data-theme="light"] .xnd-eng-btn.eng-update.available { background:linear-gradient(180deg,#dbe8ff 0%,#c3d7ff 100%); color:#1c3f8f; }
    #xnd-shell[data-theme="light"] .xnd-upd-hint { color:#3b62c4; }

    /* 顶栏全局状态条：2026-12-28 按用户要求删除「运行」左侧的状态文字+进度条。
       元素仍被 setStatus 绑定（避免空引用），仅整体隐藏。 */
    .xnd-global-status { display:none; }
    #xnd-shell .xnd-global-status .m3td-status { color:var(--xm); max-width:200px; overflow:hidden;
      text-overflow:ellipsis; white-space:nowrap; font-size:11px; }
    #xnd-shell .xnd-global-status .m3td-progress { width:80px; height:4px; overflow:hidden; border-radius:2px; background:#303746; flex:none; }
    #xnd-shell .xnd-global-status .m3td-progress > i { display:block; height:100%; width:0; background:var(--xnd-cyan); transition:width .25s ease; }
    .xnd-settings-btn { border-color:#3f5a8a; background:#1d2c47; color:#dce5f5; }
    .xnd-settings-btn:hover { background:#27395c; border-color:#5579b3; }
    #xnd-shell[data-theme="light"] .xnd-settings-btn { background:#dbe8ff; color:#20488c; border-color:#9abcf0; }
    .xnd-close-btn { border-color:#5a3540; background:#3a222b; color:#ffd9df; }
    .xnd-close-btn:hover { background:#4d2b36; border-color:#e07388; }
    #xnd-shell[data-theme="light"] .xnd-close-btn { background:#fde8ec; color:#8f2638; border-color:#eab3be; }
    .xnd-close-panel { width:min(540px,92vw); }
    .xnd-close-body { font-size:12px; line-height:1.7; color:var(--xt); }
    .xnd-close-body p { margin:6px 0 10px; }
    .xnd-close-body ul { margin:0 0 6px; padding-left:18px; color:var(--xm); }
    .xnd-close-body b { color:var(--xnd-cyan); }
    .xnd-close-warn { color:#f3af4e !important; font-weight:600; }
    .xnd-close-actions { display:flex; gap:8px; flex-wrap:wrap; justify-content:flex-end; }
    .xnd-close-actions .xnd-btn.stay { border-color:var(--xnd-cyan); color:var(--xnd-cyan); }
    .xnd-close-actions .xnd-btn.stop { border-color:#a64250; background:#3a1f25; color:#ffd7dc; }
    #xnd-shell[data-theme="light"] .xnd-close-actions .xnd-btn.stop { background:#fde8ec; color:#8f2638; }
    .xnd-close-panel .xnd-settings-hint { white-space:normal; overflow:visible; }
    @media (max-width:720px) { .xnd-top [data-role="queue"] { display:none; } }
    @media (max-width:520px) { .xnd-top [data-role="conn"] .xnd-pill-text { display:none; } .xnd-top [data-role="conn"] { padding:0 8px; } }

    /* ── 错误横幅（execution_error 醒目提示，顶栏下方） ── */
    .xnd-err-banner { display:flex; align-items:center; gap:10px; margin:8px 10px 0; padding:9px 12px; flex:none;
      border-radius:9px; border:1px solid #7a3040; background:#3a1f25; color:#ffd7dc; font-size:12px; }
    #xnd-shell[data-theme="light"] .xnd-err-banner { background:#fde8ec; border-color:#eab3be; color:#8f2638; }
    .xnd-err-banner[hidden] { display:none; }
    .xnd-err-icon { flex:none; font-size:14px; }
    .xnd-err-text { flex:1 1 0; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .xnd-err-banner .xnd-btn { height:24px; padding:0 10px; font-size:11px; }
    .xnd-err-banner .xnd-btn.err-copy { border-color:#a64250; background:#4d2b36; color:#ffd7dc; }
    #xnd-shell[data-theme="light"] .xnd-err-banner .xnd-btn.err-copy { background:#fbdce2; color:#8f2638; }

    /* ── 素材库搜索框（左栏素材区上方） ── */
    .xnd-asset-search { display:flex; align-items:center; gap:8px; padding:6px 8px 0; flex:none; }
    .xnd-asset-search input { flex:1 1 0; min-width:0; height:28px; padding:0 10px; border-radius:7px; outline:none;
      border:1px solid var(--xl2); background:var(--xbtn); color:var(--xt); font:inherit; font-size:12px; }
    .xnd-asset-search input:focus { border-color:var(--xnd-cyan); }
    .xnd-asset-search-count { flex:none; font-size:11px; color:var(--xm); white-space:nowrap; }

    /* ── 主体 ── */
    .xnd-main { flex:1 1 0; min-height:0; overflow:hidden; width:100%; max-width:100%; min-width:0;
      align-self:stretch; display:flex; flex-direction:column; align-items:stretch;
      scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    /* 保险：主区永远只显示第一个导演台面板，非主节点一律隐藏，杜绝双面板堆叠 */
    #xnd-shell .xnd-main > .m3td:not(:first-child) { display:none !important; }
    .m3td[data-xnd-inactive="1"] { display:none !important; }
    .xnd-wait { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; color:var(--xm); padding:60px 0; }
    .xnd-wait .xnd-spin { width:34px; height:34px; border-radius:50%; border:3px solid #2b3241; border-top-color:#4fe0d8; animation:xnd-rot 1s linear infinite; }
    @keyframes xnd-rot { to { transform:rotate(360deg); } }

    /* 面板根节点 → 工具条 + 工作区（flex 列，避免 grid 最小内容宽度撑爆） */
    #xnd-shell .m3td.m3td-standalone {
      display:flex; flex-direction:column; align-items:stretch; gap:8px;
      padding:8px 10px 10px; border:0; border-radius:0; background:transparent;
      overflow:hidden; min-height:0; height:100%; width:100%; min-width:0; max-width:100%;
    }
    /* 工具条卡片：.m3td-head（操作 + 引擎/画幅/灯）与 .m3td-settings（时间线控制） */
    #xnd-shell .m3td.m3td-standalone > .m3td-head,
    #xnd-shell .m3td.m3td-standalone > .m3td-settings {
      flex:none; border:1px solid var(--xl); border-radius:10px; box-shadow:var(--xshadow);
      background:var(--xb); padding:7px 11px; gap:6px 8px; flex-wrap:wrap !important; margin:0;
    }
    #xnd-shell .m3td.m3td-standalone > .m3td-head { background:var(--xb2); }
    /* 工具条内按「项目/分段操作 → 画幅 → 引擎 → 引擎灯 → 状态」分组排序（不改 DOM，事件绑定不动） */
    #xnd-shell .m3td-head > * { order:1; }
    #xnd-shell .m3td-head > .m3td-spacer,
    #xnd-shell .m3td-head > .m3td-status,
    #xnd-shell .m3td-head > .m3td-engine-lights,
    #xnd-shell .m3td-head > .m3td-progress { order:9; }
    #xnd-shell .m3td-head > label:has(.m3td-resolution-select),
    #xnd-shell .m3td-head > label.m3td-mp-field,
    #xnd-shell .m3td-head > .m3td-custom-wh,
    #xnd-shell .m3td-head > .m3td-resolution-readout { order:5; }
    #xnd-shell .m3td-head > label:has(.m3td-engine-select) { order:6; margin-left:8px; }
    #xnd-shell .m3td-head > .m3td-engine-lights { order:7; white-space:nowrap; }
    #xnd-shell .m3td-head > .xnd-run-btn { order:8; height:24px; padding:0 13px; border-radius:6px;
      border:1px solid #2d8d80; background:linear-gradient(180deg,#2fb5a6 0%,#1d8f85 100%); color:#061312;
      font-weight:700; letter-spacing:.3px; box-shadow:0 0 10px rgba(79,224,216,.24); }
    #xnd-shell .m3td-head > .xnd-run-btn:hover { filter:brightness(1.12); }
    #xnd-shell .m3td-head > .xnd-run-btn:disabled { opacity:.5; cursor:not-allowed; filter:none; }
    #xnd-shell[data-theme="light"] .m3td-head > .xnd-run-btn { color:#fff; }
    #xnd-shell .m3td-head > .m3td-spacer { order:9; }
    #xnd-shell .m3td-head > .m3td-status { order:10; }
    #xnd-shell .m3td-head > .m3td-progress { order:11; }
    /* 用户要求隐藏的控件（元素仍在 DOM，build() 里的 .onclick 绑定不受影响） */
    #xnd-shell .m3td-brand,
    #xnd-shell [data-action="split"],
    #xnd-shell [data-action="fitGap"],
    #xnd-shell .m3td-accel-status,
    #xnd-shell .m3td-guide-field,
    #xnd-shell .m3td-preview-note,
    #xnd-shell .m3td-bin-title > span:not(:first-child) { display:none !important; }
    #xnd-shell .m3td-head .m3td-resolution-readout { font-size:11px; }
    #xnd-shell .m3td-head .m3td-mp-field select { width:64px; height:25px; cursor:pointer; user-select:none; }
    #xnd-shell .m3td-col .m3td-field { min-width:0; max-width:100%; flex-wrap:wrap; }
    #xnd-shell .m3td-col .m3td-field .m3td-upscaler-select { width:auto; min-width:0; max-width:100%; flex:1 1 120px; }
    #xnd-shell .m3td-col textarea, #xnd-shell .m3td-col input, #xnd-shell .m3td-col select { max-width:100%; min-width:0; }
    #xnd-shell .m3td-col .m3td-segment-prompt { width:100%; max-width:100%; }

    /* ── 三栏工作区 ── */
    .xnd-workspace { flex:1 1 0; min-height:0; display:grid;
      grid-template-columns:250px minmax(0,1fr) 330px; gap:10px; }
    #xnd-shell .m3td-col { display:flex; flex-direction:column; gap:10px; min-width:0 !important; min-height:0; }
    #xnd-shell .m3td-col.center { overflow:hidden; }
    #xnd-shell .m3td-col > * { min-width:0; max-width:100%; }
    #xnd-shell .m3td-col > .m3td-timeline-shell,
    #xnd-shell .m3td-col > .m3td-inspector,
    #xnd-shell .m3td-col > .m3td-preview,
    #xnd-shell .m3td-col > .m3td-assets,
    #xnd-shell .m3td-col > .m3td-segments,
    #xnd-shell .m3td-col > .m3td-foot {
      background:var(--xb); border:1px solid var(--xl); border-radius:10px;
      box-shadow:var(--xshadow); margin:0; min-width:0;
    }
    /* 左：素材库（图片 + 音频纵向堆叠，列表超出即滚动） */
    #xnd-shell .m3td-col.left > .m3td-assets {
      flex:1 1 0; min-height:0; display:flex; flex-direction:column; gap:10px;
      padding:10px; background:transparent; border:0; box-shadow:none; overflow:hidden;
    }
    #xnd-shell .m3td-col.left .m3td-bin { display:flex; flex-direction:column; flex:1 1 0; min-height:0;
      background:var(--xb3); border:1px solid var(--xl); border-radius:9px; overflow:hidden; }
    #xnd-shell .m3td-col.left .m3td-bin:first-child { flex:1.3 1 0; }
    #xnd-shell .m3td-col.left .m3td-bin-title { flex:none; height:30px; padding:0 10px;
      background:var(--xb2); border-bottom:1px solid var(--xl); color:var(--xt); font-size:11px; font-weight:600; }
    #xnd-shell .m3td-col.left .m3td-bin-list { flex:1 1 0; height:auto; min-height:0; overflow-y:auto;
      padding:8px; align-content:flex-start; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .m3td-col.left .m3td-asset { width:96px; height:60px; }
    #xnd-shell .m3td-col.left .m3td-asset.audio { width:100%; height:52px; }
    #xnd-shell .m3td-col.left .m3td-global-prompt { flex:none; }
    /* 中：时间线（可调高度）+ 拖动条 + 分段提示词（占满剩余） */
    #xnd-shell .m3td-col.center { display:flex; flex-direction:column; gap:0; }
    #xnd-shell .m3td-col.center > .m3td-timeline-shell { flex:0 0 auto; height:var(--xnd-tl-h,176px);
      min-height:170px; overflow:hidden; border-radius:10px 10px 0 0; border-bottom:0; }
    #xnd-shell .m3td-col.center > .m3td-inspector { flex:0 0 auto; border-radius:0 0 10px 10px;
      border-top:1px solid var(--xl); font-size:11px; padding:6px 11px; background:var(--xb2); }
    #xnd-shell .xnd-v-resizer { flex:none; height:7px; cursor:row-resize; display:none;
      background:linear-gradient(180deg,transparent 42%,var(--xl2) 42%,var(--xl2) 58%,transparent 58%); }
    #xnd-shell .m3td-standalone:has(.m3td-segments:not([hidden])) .xnd-v-resizer { display:block; }
    #xnd-shell .m3td-col.center > .m3td-segments { flex:1 1 0; min-height:180px; overflow:auto;
      border-radius:10px 10px 0 0; padding:8px 12px 10px; border-bottom:0;
      scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .m3td-col.center > .m3td-segments[hidden] { display:none; }
    #xnd-shell .m3td-col.center > .m3td-segments .m3td-segment-list { align-content:start; }
    /* 时间线模式（分段带提示词框）：滚动条移进提示词框，区块本身不再滚动 ——
       这样分段标题、分段标签、头部控件始终可见，不会被整块滚走。
       没有提示词框的普通模式仍由 .m3td-segments 自己滚动（多张分段卡片）。 */
    #xnd-shell .m3td-col.center > .m3td-segments:has(.m3td-prompt-label) {
      overflow:hidden; display:flex; flex-direction:column; }
    #xnd-shell .m3td-col.center > .m3td-segments:has(.m3td-prompt-label) .m3td-segment-list {
      display:flex; flex-direction:column; gap:7px; align-content:start;
      flex:1 1 0; min-height:0; overflow:hidden; }
    #xnd-shell .m3td-col.center > .m3td-segments:has(.m3td-prompt-label) .m3td-segment {
      display:flex; flex-direction:column; min-height:0; flex:1 1 auto; overflow:hidden; }
    #xnd-shell .m3td-col.center > .m3td-segments:has(.m3td-prompt-label) .m3td-segment-title { flex:none; }
    #xnd-shell .m3td-col.center > .m3td-segments:has(.m3td-prompt-label) .m3td-segment-tabs { flex:none; }
    /* 段内参考图片/音频加载区已去掉，提示词区占满段卡片 */
    #xnd-shell .m3td-segment-bins { display:none !important; }
    #xnd-shell .m3td-col.center > .m3td-segments .m3td-prompt-label { display:flex; flex-direction:column;
      flex:1 1 auto; min-height:0; padding:6px 8px 8px; }
    #xnd-shell .m3td-col.center > .m3td-segments .m3td-segment-prompt { display:none !important; }
    #xnd-shell .m3td-col.center > .m3td-foot { flex:none; border-radius:0 0 10px 10px; border-top:1px solid var(--xl);
      padding:6px 12px; font-size:10px; margin-top:0; }
    #xnd-shell .m3td-col.center > .m3td-foot[hidden],
    #xnd-shell .m3td-col.center > .m3td-segments[hidden] + .m3td-foot { border-radius:10px; border-top:0; }
    /* 提示词富文本编辑区：占位符渲染为图片/音频缩略图 chip，支持 @ 手动插入 */
    /* 提示词框自己滚动：高度不会超出可见区域，超出的部分在框内滚动查看；
       外层 .m3td-segments 不再滚动，分段标题/标签因此始终可见。 */
    .xnd-prompt-wrap { position:relative; flex:1 1 0; min-height:0; display:flex; flex-direction:column; }
    .xnd-prompt-rich { flex:1 1 auto; min-height:56px; max-height:100%; overflow-y:auto; overflow-x:hidden;
      padding:8px 10px; border:1px solid var(--xl2); border-radius:7px; background:var(--xb3); color:var(--xt);
      font:12px/1.65 "Segoe UI","Microsoft YaHei",Arial,sans-serif; white-space:pre-wrap; word-break:break-word;
      outline:none; resize:none; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-prompt-rich:focus { border-color:var(--xnd-cyan); box-shadow:0 0 0 1px rgba(79,224,216,.18); }
    .xnd-prompt-rich.is-empty::before { content:attr(data-placeholder); color:var(--xm); pointer-events:none; }
    .xnd-token { display:inline-flex; align-items:center; gap:4px; vertical-align:middle; margin:0 2px; padding:2px 6px 2px 2px;
      border-radius:5px; border:1px solid #36a99e; background:rgba(79,224,216,.14); color:var(--xt);
      font-size:11px; line-height:1.2; cursor:default; user-select:none; white-space:nowrap; }
    .xnd-token.audio { border-color:#c98b34; background:rgba(243,175,78,.14); }
    .xnd-token.missing { border-color:var(--xl2); background:var(--xb2); color:var(--xm); }
    .xnd-token img { width:24px; height:24px; border-radius:3px; object-fit:cover; display:block; }
    .xnd-token .xnd-token-icon { width:24px; height:24px; border-radius:3px; display:flex; align-items:center; justify-content:center;
      background:rgba(243,175,78,.22); color:#f3af4e; font-size:13px; }
    .xnd-token .xnd-token-text { font-family:ui-monospace,Consolas,monospace; font-size:10px; }
    .xnd-mention-menu { position:absolute; right:8px; top:8px; z-index:30; width:min(260px,88%);
      max-height:240px; overflow:auto; padding:5px; border:1px solid var(--xl2); border-radius:8px;
      background:var(--xb2); box-shadow:0 12px 30px rgba(0,0,0,.45); }
    .xnd-mention-menu[hidden] { display:none; }
    .xnd-mention-menu-head { padding:3px 6px 5px; font-size:10px; color:var(--xm); border-bottom:1px solid var(--xl); }
    .xnd-mention-item { display:flex; align-items:center; gap:7px; width:100%; padding:5px 6px; border:0; border-radius:5px;
      background:transparent; color:var(--xt); text-align:left; cursor:pointer; font-size:11px; }
    .xnd-mention-item:hover { background:var(--xbtn-h); }
    .xnd-mention-item img, .xnd-mention-item .xnd-mention-icon { width:26px; height:26px; border-radius:4px; object-fit:cover; flex:none; }
    .xnd-mention-item .xnd-mention-icon { display:flex; align-items:center; justify-content:center;
      background:rgba(243,175,78,.20); color:#f3af4e; font-size:14px; }
    .xnd-mention-item b { font-family:ui-monospace,Consolas,monospace; font-size:10px; color:var(--xnd-cyan); white-space:nowrap; }
    .xnd-mention-item.audio b { color:#f3af4e; }
    .xnd-mention-item span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    /* 轨道标签不换行（「视频原声」+ 开关），标签列与标尺下方 26px 严格对齐 */
    #xnd-shell .m3td-timeline-shell { grid-template-columns:118px minmax(0,1fr); }
    #xnd-shell .m3td-labels { padding-top:26px !important; }
    #xnd-shell .m3td-ruler { height:26px !important; }
    #xnd-shell .m3td-track-label { white-space:nowrap; flex:none; }
    #xnd-shell .m3td-track-label.audio { white-space:nowrap; gap:6px; overflow:hidden; padding-right:6px; }
    #xnd-shell .m3td-track-label.audio > span { white-space:nowrap; flex:none; }
    #xnd-shell .m3td-audio-toggle { flex:none; white-space:nowrap; }
    /* 生成选区/分段窗口只覆盖参考视频轨（26px 标尺 + 94px 参考视频轨），
       不侵入下方 50px 的「视频原声」轨；两轨与左侧标签严格按同一水平线分界 */
    #xnd-shell .m3td-selection { top:26px !important; height:94px !important; }
    /* 右：成片播放 / 低清监看 / 生成阶段进度（三张独立卡）
       整列统一纵向滚动：内容总高（成片 276 + 监看 190 + 阶段 134）必然超过右列高度，
       由右列滚动承载，而不是把成片区压成 0 高度。成片区置顶（order:0），生成后第一眼可见。 */
    #xnd-shell .m3td-col.right { overflow-y:auto; overflow-x:hidden; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .m3td-col.right > .m3td-preview {
      flex:0 0 auto; min-height:0; display:flex; flex-direction:column; align-items:stretch;
      gap:10px; padding:0; overflow:visible;
      background:transparent; border:0; box-shadow:none;
    }
    #xnd-shell .m3td-col.right > .m3td-preview > .m3td-preview-screen {
      height:190px; flex:none; border:1px solid var(--xl); border-radius:10px;
      background:var(--xb3); box-shadow:var(--xshadow); overflow:hidden; order:1;
    }
    #xnd-shell .m3td-col.right > .m3td-preview > .m3td-preview-side {
      display:flex; flex-direction:column; gap:6px; padding:9px 11px; flex:none;
      border:1px solid var(--xl); border-radius:10px; background:var(--xb); box-shadow:var(--xshadow);
      order:2;
    }
    #xnd-shell .m3td-col.right .m3td-preview-title { font-size:11px; font-weight:600; color:var(--xm); }
    #xnd-shell .m3td-col.right .m3td-preview-time { font-size:16px; }
    #xnd-shell .m3td-col.right .m3td-gen-stage { width:100%; background:var(--xb3); border-color:var(--xl); }
    #xnd-shell .m3td-col.right > .m3td-preview > .m3td-preview-final {
      flex:0 0 auto; min-height:0; padding:10px; border:1px solid var(--xl); border-radius:10px;
      background:var(--xb); box-shadow:var(--xshadow); order:0;
    }
    /* 成片播放窗口与低清监看同高（190px）；flex:none 防止被父容器压扁 */
    #xnd-shell .m3td-col.right .m3td-final-screen {
      height:190px; flex:none; background:var(--xb3); border-color:var(--xl);
    }
    #xnd-shell .m3td-col.right .m3td-final-bar { flex-wrap:wrap; margin-top:6px; }
    #xnd-shell .m3td-col.right .m3td-preview-hud {
      position:absolute; left:8px; right:8px; bottom:7px; display:flex; align-items:baseline; gap:8px;
      pointer-events:none; text-shadow:0 1px 3px #000; z-index:3;
    }
    #xnd-shell .m3td-col.right .m3td-preview-hud .m3td-preview-title { color:#dce8f8; }
    #xnd-shell .m3td-col.right .m3td-preview-hud .m3td-preview-time { font-size:14px; color:#69e4dc; }
    #xnd-shell .m3td-col.right .m3td-preview-hud .m3td-preview-name { color:#cbd6e7; font-size:10px; }
    /* 成片全屏：原生 Fullscreen API，按 videoWidth/videoHeight 等比自适应窗口 */
    #xnd-shell .m3td-final-screen:fullscreen { width:100vw; height:100vh; border:0; border-radius:0; background:#000; }
    #xnd-shell .m3td-final-screen:fullscreen .m3td-final-video {
      display:block; width:auto; height:auto; max-width:100vw; max-height:100vh; object-fit:contain;
    }
    #xnd-shell .m3td-final-screen:fullscreen .m3td-final-empty,
    #xnd-shell .m3td-final-screen.xnd-fs-fallback .m3td-final-empty { color:#9fb0c6; }
    #xnd-shell .m3td-final-screen.xnd-fs-fallback { position:fixed; inset:0; z-index:2000;
      width:100vw; height:100vh; border:0; border-radius:0; background:#000; }
    #xnd-shell .m3td-final-screen.xnd-fs-fallback .m3td-final-video {
      display:block; width:auto; height:auto; max-width:100vw; max-height:100vh; object-fit:contain;
    }
    #xnd-shell .m3td-col > .m3td-foot { flex:none; padding:6px 11px; font-size:10px; }

    /* 浅色主题下覆盖原版面板硬编码的深色容器 */
    #xnd-shell[data-theme="light"] .m3td-settings,
    #xnd-shell[data-theme="light"] .m3td-timeline-shell,
    #xnd-shell[data-theme="light"] .m3td-labels,
    #xnd-shell[data-theme="light"] .m3td-viewport,
    #xnd-shell[data-theme="light"] .m3td-inspector,
    #xnd-shell[data-theme="light"] .m3td-preview-screen,
    #xnd-shell[data-theme="light"] .m3td-final-screen,
    #xnd-shell[data-theme="light"] .m3td-bin,
    #xnd-shell[data-theme="light"] .m3td-bin-title,
    #xnd-shell[data-theme="light"] .m3td-bin-list,
    #xnd-shell[data-theme="light"] .m3td-segments,
    #xnd-shell[data-theme="light"] .m3td-segment,
    #xnd-shell[data-theme="light"] .m3td-segment-title,
    #xnd-shell[data-theme="light"] .m3td-segment-bin,
    #xnd-shell[data-theme="light"] .m3td-foot,
    #xnd-shell[data-theme="light"] .m3td-gen-stage,
    #xnd-shell[data-theme="light"] .m3td-ruler,
    #xnd-shell[data-theme="light"] .m3td-field input,
    #xnd-shell[data-theme="light"] .m3td-field select,
    #xnd-shell[data-theme="light"] .m3td-segment-prompt,
    #xnd-shell[data-theme="light"] .m3td-resolution-readout,
    #xnd-shell[data-theme="light"] .m3td-final-btn {
      background:var(--xb2); color:var(--xt); border-color:var(--xl);
    }
    #xnd-shell[data-theme="light"] .m3td-btn,
    #xnd-shell[data-theme="light"] .m3td-segment-op,
    #xnd-shell[data-theme="light"] .m3td-segment-tab,
    #xnd-shell[data-theme="light"] .m3td-segment-insert {
      background:var(--xbtn); color:var(--xt); border-color:var(--xl2);
    }
    #xnd-shell[data-theme="light"] .m3td-track-label,
    #xnd-shell[data-theme="light"] .m3td-field,
    #xnd-shell[data-theme="light"] .m3td-preview-note,
    #xnd-shell[data-theme="light"] .m3td-bin-title,
    #xnd-shell[data-theme="light"] .m3td-inspector { color:var(--xm); }
    #xnd-shell[data-theme="light"] .m3td-preview-time { color:var(--xnd-cyan); }
    /* v0.44.16：生成阶段进度面板原版硬编码深色（近白标题压在浅色底上＝看不见）。
       补齐浅色覆盖：视频模块与图像/音频/插帧模块共用同一组类名，一处修复两处生效。 */
    #xnd-shell[data-theme="light"] .m3td-gen-stage-head { color:var(--xt); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row { color:var(--xm); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-state { color:var(--xm); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-dot { background:var(--xl2); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-running .m3td-gen-stage-dot {
      background:#0ca678; box-shadow:0 0 6px rgba(12,166,120,.55); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-running .m3td-gen-stage-name { color:#087f5b; }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-running .m3td-gen-stage-state { color:#087f5b; }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-done .m3td-gen-stage-dot { background:#0ca678; }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-done .m3td-gen-stage-name { color:var(--xt); }
    #xnd-shell[data-theme="light"] .m3td-gen-stage-row.is-done .m3td-gen-stage-state { color:#087f5b; }

    @media (max-width:1250px) {
      .xnd-workspace { grid-template-columns:220px minmax(0,1fr) 280px; }
    }
    @media (max-width:950px) {
      .xnd-main { overflow:auto; }
      #xnd-shell .m3td.m3td-standalone { height:auto; min-height:100%; }
      .xnd-workspace { grid-template-columns:minmax(0,1fr) 280px; grid-template-rows:auto auto; }
      .xnd-workspace > .m3td-col.center { grid-column:1 / -1; grid-row:1; min-height:420px; }
      .xnd-workspace > .m3td-col.left { grid-column:1; grid-row:2; min-height:280px; }
      .xnd-workspace > .m3td-col.right { grid-column:2; grid-row:2; min-height:280px; }
    }
    @media (max-width:620px) {
      .xnd-workspace { grid-template-columns:minmax(0,1fr); }
      .xnd-workspace > .m3td-col.center,
      .xnd-workspace > .m3td-col.left,
      .xnd-workspace > .m3td-col.right { grid-column:1; grid-row:auto; min-height:300px; }
    }

    /* ── 设置模态框（实色不透明背景，变量在弹窗自身兜底，避免透明看不清） ── */
    #xnd-shell:has(.xnd-settings:not([hidden])) { z-index:1200; }
    .xnd-settings {
      --xb:#131924; --xb2:#1b2230; --xb3:#0d1219; --xt:#e9eef8; --xm:#9eacc2;
      --xl:#2b3548; --xl2:#46536a; --xbtn:#232b3a; --xbtn-h:#2f394c; --xnd-cyan:#4fe0d8;
      position:fixed; inset:0; z-index:3000; display:flex; align-items:center; justify-content:center;
      color:var(--xt); font:12px/1.45 Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif;
    }
    #xnd-shell[data-theme="light"] .xnd-settings {
      --xb:#ffffff; --xb2:#f3f6fb; --xb3:#e8eef7; --xt:#1b2433; --xm:#4f5e76;
      --xl:#d7dfe9; --xl2:#b9c6d8; --xbtn:#e8eef7; --xbtn-h:#d9e3f1; --xnd-cyan:#0f9c93;
    }
    .xnd-settings[hidden] { display:none; }
    /* 遮罩与面板全部使用实色，完全不透明，避免背景透出导致看不清 */
    .xnd-settings-backdrop { position:absolute; inset:0; background:#070a10 !important; backdrop-filter:none !important; }
    #xnd-shell[data-theme="light"] .xnd-settings-backdrop { background:#e6ecf5 !important; }
    .xnd-settings-panel { position:relative; display:flex; flex-direction:column; width:min(680px,92vw); max-height:min(86vh,780px);
      background:#131924 !important; border:1px solid #46536a; border-radius:14px; box-shadow:0 24px 70px rgba(0,0,0,.7);
      color:#e9eef8; font:12px/1.45 Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif; }
    #xnd-shell[data-theme="light"] .xnd-settings-panel { background:#ffffff !important; border-color:#b9c6d8; color:#1b2433; }
    .xnd-settings-head { display:flex; align-items:center; justify-content:space-between; padding:12px 16px;
      border-bottom:1px solid var(--xl); background:#1b2230 !important; border-radius:14px 14px 0 0; }
    #xnd-shell[data-theme="light"] .xnd-settings-head,
    #xnd-shell[data-theme="light"] .xnd-settings-foot { background:#f3f6fb !important; }
    .xnd-settings-head b { font-size:14px; letter-spacing:.5px; }
    .xnd-settings-close { width:28px; height:28px; border-radius:7px; border:1px solid var(--xl2); background:var(--xbtn);
      color:var(--xt); font-size:16px; line-height:1; cursor:pointer; }
    .xnd-settings-close:hover { background:var(--xbtn-h); }
    .xnd-settings-body { overflow:auto; padding:6px 16px 12px; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-set-group { padding:10px 0 12px; border-bottom:1px solid var(--xl); }
    .xnd-set-group:last-child { border-bottom:0; }
    .xnd-set-group h4 { margin:0 0 8px; font-size:12px; font-weight:700; color:var(--xnd-cyan); letter-spacing:.6px; }
    .xnd-set-field { display:flex; align-items:center; gap:8px; margin:6px 0; color:var(--xm); }
    .xnd-set-field > span { flex:0 0 96px; text-align:right; font-size:12px; }
    .xnd-set-field input[type="text"], .xnd-set-field input[type="password"], .xnd-set-field input[type="number"],
    .xnd-set-field select { flex:1 1 auto; min-width:0; height:28px; padding:0 8px; color:var(--xt); background:var(--xb3);
      border:1px solid var(--xl2); border-radius:6px; outline:none; font:inherit; }
    .xnd-set-field input:focus, .xnd-set-field select:focus { border-color:var(--xnd-cyan); }
    .xnd-set-check { justify-content:flex-end; }
    .xnd-set-check input { width:16px; height:16px; accent-color:var(--xnd-cyan); }
    .xnd-set-check > span { flex:0 1 auto; text-align:left; }
    .xnd-settings-foot { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 16px;
      border-top:1px solid var(--xl); background:#1b2230 !important; border-radius:0 0 14px 14px; }
    .xnd-settings-hint { font-size:11px; color:var(--xm); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .xnd-settings-actions { display:flex; align-items:center; gap:8px; flex:none; }
    /* ── LoRA 加载区（模型加载页最下方） ── */
    .xnd-lora-zone { margin-top:10px; padding:10px 12px; border:1px solid var(--xl2); border-radius:8px; background:var(--xb3); }
    .xnd-lora-head { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px; }
    .xnd-lora-head b { font-size:12px; color:var(--xnd-cyan); }
    .xnd-lora-list { display:flex; flex-direction:column; gap:6px; max-height:220px; overflow:auto;
      scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-lora-row { display:grid; grid-template-columns:20px minmax(0,1fr) 66px 78px 26px; align-items:center; gap:6px; }
    .xnd-lora-row input[type=checkbox] { width:15px; height:15px; accent-color:var(--xnd-cyan); }
    .xnd-lora-row select, .xnd-lora-row input[type=number] { width:100%; height:26px; padding:0 6px; color:var(--xt);
      background:var(--xb2); border:1px solid var(--xl2); border-radius:5px; outline:none; font:inherit; }
    .xnd-lora-row input:focus, .xnd-lora-row select:focus { border-color:var(--xnd-cyan); }
    .xnd-lora-row .xnd-lora-del { width:26px; height:26px; padding:0; border:1px solid var(--xl2); border-radius:5px;
      background:var(--xbtn); color:var(--xm); cursor:pointer; }
    .xnd-lora-row .xnd-lora-del:hover { background:var(--xbtn-h); color:var(--xt); }
    .xnd-lora-hint { margin-top:7px; font-size:10px; color:var(--xm); }
    /* ── 图像生成三模块模型加载（按模块分开，模型地址可手动选择） ── */
    .xnd-img-model-section { margin-top:12px; padding:10px 12px; border:1px solid var(--xl2); border-radius:9px; background:var(--xb3); }
    .xnd-img-model-section > h4 { margin:0 0 8px; color:var(--xnd-cyan); }
    .xnd-img-root-row { display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:8px; }
    .xnd-img-root-row .xnd-set-field { flex:1 1 260px; margin:0; }
    .xnd-img-root-row .xnd-set-field > span { flex:0 0 auto; min-width:126px; text-align:left; }
    .xnd-img-btn { height:28px; padding:0 9px; border:1px solid var(--xl2); border-radius:6px;
      background:var(--xbtn); color:var(--xt); cursor:pointer; font:inherit; white-space:nowrap; flex:none; }
    .xnd-img-btn:hover { background:var(--xbtn-h); border-color:var(--xnd-cyan); }
    .xnd-img-field { display:flex; align-items:center; gap:8px; margin:5px 0; color:var(--xm); }
    .xnd-img-field > span:first-child { flex:0 0 156px; text-align:right; font-size:11px; }
    .xnd-img-field-row { display:flex; align-items:center; gap:6px; flex:1 1 auto; min-width:0; }
    .xnd-img-field-row input[type="text"], .xnd-img-field-row select { flex:1 1 auto; min-width:0; height:28px;
      padding:0 8px; color:var(--xt); background:var(--xb2); border:1px solid var(--xl2); border-radius:6px; outline:none; font:inherit; }
    .xnd-img-field-row input:focus, .xnd-img-field-row select:focus { border-color:var(--xnd-cyan); }
    .xnd-dir-subgroup { padding:6px 0 8px; border-top:1px dashed var(--xl2); }
    .xnd-dir-subgroup:first-of-type { border-top:0; }
    .xnd-dir-subhead { margin:0 0 6px; font-size:11px; font-weight:700; color:var(--xt); opacity:.85; }
    /* 模型文件浏览器（设置弹窗内嵌） */
    .xnd-model-browser { position:absolute; inset:0; z-index:10; display:flex; align-items:center; justify-content:center;
      background:rgba(4,7,12,.72) !important; padding:16px; }
    .xnd-model-browser[hidden] { display:none; }
    .xnd-model-browser-box { display:flex; flex-direction:column; width:min(620px,94%); max-height:82%;
      background:#131924 !important; border:1px solid #46536a; border-radius:11px; color:#e9eef8; overflow:hidden;
      box-shadow:0 20px 60px rgba(0,0,0,.65); }
    #xnd-shell[data-theme="light"] .xnd-model-browser-box { background:#ffffff !important; border-color:#b9c6d8; color:#1b2433; }
    .xnd-model-browser-head { display:flex; align-items:center; gap:8px; padding:10px 12px; border-bottom:1px solid var(--xl); background:#1b2230 !important; }
    #xnd-shell[data-theme="light"] .xnd-model-browser-head { background:#f3f6fb !important; }
    .xnd-model-browser-head b { font-size:12px; color:var(--xnd-cyan); white-space:nowrap; }
    .xnd-model-browser-path { flex:1 1 auto; min-width:0; height:27px; padding:0 7px; color:var(--xt); background:var(--xb3);
      border:1px solid var(--xl2); border-radius:6px; font:inherit; }
    .xnd-model-browser-roots { display:flex; align-items:center; gap:6px; flex-wrap:wrap; padding:7px 12px; border-bottom:1px solid var(--xl); }
    .xnd-model-browser-roots span { font-size:10px; color:var(--xm); }
    .xnd-model-browser-roots button { height:22px; padding:0 8px; border:1px solid var(--xl2); border-radius:5px;
      background:var(--xbtn); color:var(--xt); font:10px/1 inherit; cursor:pointer; }
    .xnd-model-browser-roots button:hover { border-color:var(--xnd-cyan); }
    .xnd-model-browser-list { flex:1 1 0; min-height:180px; overflow:auto; padding:6px 10px; background:var(--xb3); }
    .xnd-model-browser-item { display:flex; align-items:center; gap:8px; padding:5px 8px; border-radius:6px; cursor:pointer; font-size:11px; color:var(--xt); }
    .xnd-model-browser-item:hover { background:var(--xbtn-h); }
    .xnd-model-browser-item .ico { width:16px; flex:none; text-align:center; color:var(--xnd-cyan); }
    .xnd-model-browser-item .nm { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .xnd-model-browser-item .sz { flex:none; font-size:10px; color:var(--xm); }
    .xnd-model-browser-foot { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 12px;
      border-top:1px solid var(--xl); background:#1b2230 !important; }
    #xnd-shell[data-theme="light"] .xnd-model-browser-foot { background:#f3f6fb !important; }
    .xnd-model-browser-foot span { font-size:10px; color:var(--xm); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    /* ── 生成日志区（成品播放下方） ── */
    #xnd-shell .xnd-run-log { flex:none; height:168px; min-height:110px; display:flex; flex-direction:column;
      background:var(--xb); border:1px solid var(--xl); border-radius:10px; box-shadow:var(--xshadow); overflow:hidden; }
    #xnd-shell .xnd-run-log.xnd-log-resizable { height:var(--xnd-log-h,168px); }
    .xnd-run-log-head { flex:none; display:flex; align-items:center; gap:8px; padding:6px 10px;
      border-bottom:1px solid var(--xl); background:var(--xb2); font-size:11px; font-weight:600; color:var(--xt); }
    .xnd-run-log-head .xnd-log-summary { flex:1 1 auto; min-width:0; font-weight:400; font-size:10px; color:var(--xm);
      overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:right; }
    .xnd-run-log-head button { flex:none; height:20px; padding:0 7px; border:1px solid var(--xl2); border-radius:5px;
      background:var(--xbtn); color:var(--xm); cursor:pointer; font-size:10px; }
    .xnd-run-log-head button:hover { background:var(--xbtn-h); color:var(--xt); }
    .xnd-run-log-body { flex:1 1 0; min-height:0; overflow:auto; padding:5px 9px; font:10px/1.7 ui-monospace,Consolas,monospace;
      background:var(--xb3); scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-log-line { display:flex; align-items:baseline; gap:6px; white-space:nowrap; color:var(--xt); }
    .xnd-log-line .t { color:var(--xm); flex:none; }
    .xnd-log-line .tag { flex:none; padding:0 4px; border-radius:3px; background:var(--accent-soft,#1c3b46); color:var(--xnd-cyan); }
    .xnd-log-line.done .tag { color:#4fff8f; }
    .xnd-log-line.err .tag { color:#ff6b6b; }
    .xnd-log-line .msg { overflow:hidden; text-overflow:ellipsis; }
    .xnd-log-line .dur { margin-left:auto; flex:none; color:var(--xnd-blue); }
    .xnd-run-log-foot { flex:none; display:flex; align-items:center; gap:10px; padding:4px 10px;
      border-top:1px solid var(--xl); background:var(--xb2); font-size:10px; color:var(--xm); }
    .xnd-run-log-foot b { color:var(--xnd-cyan); font-weight:600; }
    .xnd-run-log-resizer { flex:none; height:5px; cursor:ns-resize; background:linear-gradient(180deg,transparent 40%,var(--xl2) 40%,var(--xl2) 60%,transparent 60%); }
  `;
}

function installShellStyle() {
  let style = document.getElementById(STYLE_ID);
  if (!style) {
    style = document.createElement("style");
    style.id = STYLE_ID;
    document.head.appendChild(style);
  }
  // 每次启动都刷新样式内容，避免旧版 style 元素残留导致设置弹窗透明等问题
  style.textContent = workbenchCss();
}

// ── 外壳骨架 ────────────────────────────────────────────────────────────
function applyTheme(shell) {
  let theme = "dark";
  try { theme = localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark"; } catch (_) {}
  shell.dataset.theme = theme;
  const btn = shell.querySelector('[data-action="theme"]');
  if (btn) btn.title = theme === "light" ? t("切换深色主题", "Switch to dark theme") : t("切换浅色主题", "Switch to light theme");
  // v0.33.0：广播主题变化，故事看板 iframe 同步换色（用户指令）
  try { window.dispatchEvent(new CustomEvent("xnd-theme", { detail: { theme } })); } catch (_) {}
}

/**
 * 独立模式接管滚轮：原版 root 的 forwardWheel 会把滚轮转发给 ComfyUI 画布缩放，
 * 导致工作台内部滚动条不响应滚轮。这里在 #xnd-shell 捕获阶段提前拦截并直接滚动容器。
 */
function installIndependentWheel(shell) {
  if (shell.dataset.xndWheel === "1") return;
  shell.dataset.xndWheel = "1";
  shell.addEventListener("wheel", (event) => {
    // 从事件目标向上找第一个"真正可滚动"的祖先，手动滚它。
    // 旧版用固定选择器列表匹配 .m3td-segments —— v0.27 把滚动条移进提示词框后
    // segments 变成 overflow:hidden，手动滚它无效，且 stopPropagation 挡住了
    // 滚轮到达内层提示词框。改为按实际可滚动性查找，提示词框/右列/日志等都能滚。
    const unit = event.deltaMode === 1 ? 18 : event.deltaMode === 2 ? null : 1;
    let el = event.target instanceof Element ? event.target : null;
    while (el && el !== shell.parentElement) {
      if (el.matches?.(".m3td-viewport")) {
        event.stopPropagation();
        event.preventDefault();
        el.scrollLeft += (event.deltaY || event.deltaX) * (unit ?? el.clientHeight);
        return;
      }
      try {
        const cs = getComputedStyle(el);
        const canY = (cs.overflowY === "auto" || cs.overflowY === "scroll") && el.scrollHeight > el.clientHeight + 1;
        const canX = (cs.overflowX === "auto" || cs.overflowX === "scroll") && el.scrollWidth > el.clientWidth + 1;
        if (canY || canX) {
          event.stopPropagation();
          event.preventDefault();
          const u = unit ?? el.clientHeight;
          el.scrollTop += event.deltaY * u;
          el.scrollLeft += event.deltaX * u;
          return;
        }
      } catch (_) { /* ignore */ }
      el = el.parentElement;
    }
  }, { passive: false, capture: true });
}

function buildShell() {
  let shell = document.getElementById(SHELL_ID);
  if (shell) return shell;
  installShellStyle();
  document.documentElement.classList.add("xnd-standalone");
  shell = document.createElement("div");
  shell.id = SHELL_ID;
  shell.innerHTML = `
    <header class="xnd-top">
      <div class="xnd-project-bar" data-role="project-bar">
        <button class="xnd-project-btn primary" type="button" data-action="project-new" title="${t("新建全局项目：选择项目保存目录并清空当前所有模块", "New global project: choose a folder and clear all modules")}">${t("新建项目", "New")}</button>
        <button class="xnd-project-btn" type="button" data-action="project-save" title="${t("保存当前项目（所有模块状态与素材）", "Save the current project (all modules and media)")}">${t("保存项目", "Save")}</button>
        <button class="xnd-project-btn" type="button" data-action="project-open" title="${t("项目管理：查看/打开/删除全部项目（一个项目一个故事），支持勾选批量管理；未绑定项目的看板也可在这里导入或删除", "Projects manager: view / open / delete all projects (one project, one story), with batch selection; unbound boards can be imported or deleted here")}">${t("项目管理", "Projects")}</button>
      </div>
      <span class="xnd-pill on" data-role="conn"><i></i><span class="xnd-pill-text">${t("引擎已连接", "Engine connected")}</span></span>
      <div class="xnd-engine-bar" data-role="engine-bar">
        <button class="xnd-eng-btn eng-start" type="button" data-action="eng-start" title="${t("启动引擎（ComfyUI 服务）；手动停止后由此再次拉起", "Start the engine (ComfyUI service); use this to start it again after a manual stop")}">${t("启动", "Start")}</button>
        <button class="xnd-eng-btn" type="button" data-action="eng-restart" title="${t("重启引擎（杀掉进程树后重新拉起）", "Restart the engine (kill the process tree and start again)")}">${t("重启", "Restart")}</button>
        <button class="xnd-eng-btn eng-stop" type="button" data-action="eng-stop" title="${t("停止引擎（停止后看门狗不会自动复活，需点「启动」恢复）", "Stop the engine (the watchdog won't auto-revive it until you press Start)")}">${t("停止", "Stop")}</button>
        <button class="xnd-eng-btn eng-update" type="button" data-action="eng-update" title="${t("更新导演台插件与 ComfyUI：探测到 GitHub 有新提交时按钮点亮，点击拉取更新并重启引擎生效", "Update director plugin & ComfyUI: lights up when GitHub has new commits; click to pull and restart the engine")}">${t("更新", "Update")}</button>
        <span class="xnd-upd-hint" data-role="upd-hint"></span>
      </div>
      <span class="xnd-pill" data-role="queue"><i></i><span class="xnd-pill-text">${t("队列空闲", "Queue idle")}</span></span>
      <div class="xnd-spacer"></div>
      <span class="xnd-global-status" data-role="global-status"></span>
      <button class="xnd-btn xnd-run-btn-top" type="button" data-action="run" disabled title="${t("运行当前模块的任务（视频生成 / 图像生成 / 音频生成 / 插帧放大）", "Run the current module's task (video / image / audio / upscale)")}">${t("▶ 运行", "▶ Run")}</button>
      <button class="xnd-btn xnd-stop-btn" type="button" data-action="stop" disabled title="${t("停止所有模块的生成任务（中断当前执行并清空队列），不影响导演台窗口", "Stop all generation tasks across every module (interrupt the running one and clear the queue)")}">${t("■ 停止", "■ Stop")}</button>
      <button class="xnd-btn icon xnd-refresh-btn" type="button" data-action="refresh" title="${t("刷新页面（相当于 Ctrl+F5）：重新载入导演台界面与脚本。修改插件文件后，点一下即可生效", "Reload the page (like Ctrl+F5): reloads the director UI and scripts. Click after editing plugin files to apply")}">⟳</button>
      <button class="xnd-btn icon" type="button" data-action="theme" title="${t("切换深色 / 浅色主题", "Toggle dark / light theme")}">◐</button>
      <button class="xnd-btn xnd-settings-btn" type="button" data-action="settings" title="${t("模型、种子、生成控制、预览与保存路径等全部设置", "Models, seed, generation control, preview and output settings")}">${t("设置", "Settings")}</button>
    </header>
    <div class="xnd-err-banner" data-role="err-banner" hidden>
      <span class="xnd-err-icon">⚠</span>
      <span class="xnd-err-text" data-role="err-text"></span>
      <button class="xnd-btn err-copy" type="button" data-action="err-copy" title="${t("复制错误信息", "Copy error message")}">${t("复制", "Copy")}</button>
      <button class="xnd-btn icon" type="button" data-action="err-close" title="${t("关闭提示", "Dismiss")}">×</button>
    </div>
    <main class="xnd-main" data-role="main">
      <div class="xnd-wait"><div class="xnd-spin"></div><span data-role="wait">${t("正在载入导演台…", "Loading the director…")}</span></div>
    </main>
  `;
  document.body.appendChild(shell);
  applyTheme(shell);
  shell.querySelector('[data-action="err-copy"]').addEventListener("click", () => {
    const btn = shell.querySelector('[data-action="err-copy"]');
    const done = () => { const old = btn.textContent; btn.textContent = t("已复制", "Copied"); setTimeout(() => { btn.textContent = old; }, 1200); };
    const text = xndLastErrorText || "";
    if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done).catch(() => { xndFallbackCopy(text); done(); });
    else { xndFallbackCopy(text); done(); }
  });
  shell.querySelector('[data-action="err-close"]').addEventListener("click", () => {
    const banner = shell.querySelector('[data-role="err-banner"]');
    if (banner) banner.hidden = true;
  });
  shell.querySelector('[data-action="settings"]').addEventListener("click", () => openSettings());
  shell.querySelector('[data-action="theme"]').addEventListener("click", () => {
    const next = shell.dataset.theme === "light" ? "dark" : "light";
    shell.dataset.theme = next;
    try { localStorage.setItem(THEME_STORAGE_KEY, next); } catch (_) {}
    applyTheme(shell);
  });
  shell.querySelector('[data-action="stop"]').addEventListener("click", () => xndStopAllTasks());
  shell.querySelector('[data-action="run"]').addEventListener("click", () => xndGlobalRun());
  shell.querySelector('[data-action="refresh"]').addEventListener("click", () => xndRefreshPage(shell));
  // F5 / Ctrl+R 兜底：app 模式窗口或画布抢焦点等环境下浏览器原生刷新可能到不了页面，
  // 这里在捕获阶段直接拦截，走与顶栏「⟳」按钮相同的硬刷新链路。
  if (!window.__xndKeyBound) {
    window.__xndKeyBound = true;
    window.addEventListener("keydown", (e) => {
      const k = String(e.key || "").toLowerCase();
      if (e.key !== "F5" && !(e.ctrlKey && k === "r")) return;
      e.preventDefault();
      const sh = document.getElementById(SHELL_ID);
      if (sh) xndRefreshPage(sh);
    }, true);
  }
  bindStatus(shell);
  installIndependentWheel(shell);
  xndInstallImageZoom(shell);
  generationCtl = installGenerationModes({ shell, getDirectorUI: () => mountedUI }) || generationCtl;
  projectCtl = installProjectManager({ shell, getDirectorUI: () => mountedUI, generationCtl }) || projectCtl;
  // v0.46.0：故事看板模块的空状态/工具条按钮通过该事件唤起项目管理弹窗
  if (!window.__xndProjEventBound) {
    window.__xndProjEventBound = true;
    window.addEventListener("xnd:open-projects", () => {
      try { projectCtl?.openProjectsDialog?.(); } catch (_) {}
    });
  }
  // 引擎控制条（顶栏）：启动/重启/停止/ComfyUI 更新 → launcher sidecar
  engineCtl = installEngineControls(shell) || engineCtl;
  // v0.33.0：视频剪辑板块（插帧放大之后）
  editCtl = installEditPanel({ shell }) || editCtl;
  return shell;
}

// ── 引擎控制条（顶栏）：启动 / 重启 / 停止 / ComfyUI 更新 ─────────────────────
// 走 launcher 的 sidecar 服务（127.0.0.1:47657，见 launcher/xiaoneng_director.py EngineSidecar）。
// sidecar 不可达时（例如直接从 ComfyUI web 打开页面）按钮整体置灰并提示。
const XND_SIDECAR_URL = "http://127.0.0.1:47657";
function installEngineControls(shell) {
  const bar = shell.querySelector('[data-role="engine-bar"]');
  if (!bar) return null;
  const btns = {};
  for (const name of ["start", "restart", "stop", "update"]) {
    btns[name] = bar.querySelector(`[data-action="eng-${name}"]`);
  }
  let pending = false;
  let pendingOp = null; // v0.45.2：{op:"start"|"restart"|"stop"|"update", since} 操作进行中状态
  let runSeen = 0;       // v0.45.2：首次观察到「进程在跑但 api 未连上」的时刻（区分页面加载竞态与真实启动过程）
  // v0.44.17 防呆：按引擎真实状态置灰按钮 —— 运行中只有「重启/停止/更新」可点，
  // 已停止只有「启动/更新」可点，更新中或指令执行期间全部置灰。
  let sidecarOk = true;   // sidecar 是否可达
  let lastStatus = null;  // 最近一次 /status：{running, manualStop, updating, …}
  // v0.44.18：sidecar 上报的 updates:{director, comfy}（落后远端提交数）。
  // 任一 >0 → 「更新」按钮点亮并在右侧提示可更新项目；否则保持置灰。
  let lastUpdates = null;
  const updHint = bar.querySelector('[data-role="upd-hint"]');
  const updateAvailable = () => {
    const u = lastUpdates || {};
    return u.director > 0 || u.comfy > 0;
  };
  const paintUpdateState = () => {
    const u = lastUpdates || {};
    const items = [];
    if (u.director > 0) items.push(t("导演台", "Director"));
    if (u.comfy > 0) items.push("ComfyUI");
    const has = items.length > 0;
    if (btns.update) btns.update.classList.toggle("available", has);
    if (updHint) {
      updHint.textContent = has ? t("可更新：", "Update: ") + items.join(" · ") : "";
      const parts = [];
      if (u.director > 0) parts.push(t("导演台插件", "Director") + " " + u.director);
      if (u.comfy > 0) parts.push("ComfyUI " + u.comfy);
      updHint.title = parts.length ? t("落后远端提交数：", "commits behind: ") + parts.join(" / ") : "";
    }
  };
  // v0.45.0：底部断开横幅已移除，顶栏指示灯成为唯一连接信号。
  // v0.45.2：统一状态机 —— 指示灯与启停按钮共用同一套判据（sidecar 真实状态 +
  // api 连接状态），消除「灯说已连接、按钮说已停止」之类的不同步。
  const connEl = shell.querySelector('[data-role="conn"]');
  const connOn = () => !!(connEl && connEl.classList.contains("on"));
  const paintConnState = () => {
    if (!connEl) return;
    const span = connEl.querySelector("span");
    const setText = (s) => { if (span) span.textContent = s; };
    if (!lastStatus) return; // sidecar 不可达：纯 api 驱动（bindStatus 维护 on/off）
    if (lastStatus.manualStop && lastStatus.running === false) {
      connEl.classList.remove("on", "busy");
      setText(t("引擎已手动停止 · 点「启动」恢复", "Engine stopped manually · press Start"));
    } else if (lastStatus.updating) {
      connEl.classList.add("busy");
      connEl.classList.remove("on");
      setText(t("引擎更新中…", "Updating engine…"));
    } else if (pendingOp && pendingOp.op === "stop") {
      connEl.classList.add("busy");
      connEl.classList.remove("on");
      setText(t("正在停止引擎…", "Stopping engine…"));
    } else if (lastStatus.running || connOn()) {
      if (connOn()) {
        connEl.classList.add("on");
        connEl.classList.remove("busy");
        setText(t("引擎已连接", "Engine connected"));
        runSeen = 0;
      } else {
        // 进程已拉起但尚未就绪服务：显示「启动中」而非误导性的「已断开」
        if (!runSeen) runSeen = Date.now();
        const opActive = pendingOp && (pendingOp.op === "start" || pendingOp.op === "restart");
        if (!opActive && Date.now() - runSeen < 3000) return; // 页面刚加载的竞态窗口：先不抢文字，交给 bindStatus
        connEl.classList.add("busy");
        connEl.classList.remove("on");
        setText(t("引擎启动中，请稍候…", "Engine starting…"));
      }
    } else {
      connEl.classList.remove("on", "busy");
      setText(t("引擎未运行 · 点「启动」开始", "Engine not running · press Start"));
      runSeen = 0;
    }
  };
  const clearPendingOp = () => {
    if (!pendingOp) return;
    pendingOp = null;
    applyButtonStates();
  };
  const applyButtonStates = () => {
    const effRunning = lastStatus ? (lastStatus.running || connOn()) : connOn();
    for (const [name, b] of Object.entries(btns)) {
      if (!b) continue;
      const isOp = !!pendingOp && pendingOp.op === name;
      let dis;
      if (isOp) dis = false;                        // 操作进行中的按钮保持可点并闪烁
      else if (pending || !sidecarOk) dis = true;   // 指令在途 / sidecar 不可达：全部置灰
      else if (!lastStatus) dis = true;
      else if (lastStatus.updating) dis = true;
      else if (name === "update") dis = !updateAvailable();
      else if (effRunning) dis = name === "start";
      else dis = name === "restart" || name === "stop";
      b.disabled = dis;
      b.classList.toggle("xnd-op-busy", isOp);
    }
  };
  const refreshStatus = async () => {
    try {
      const res = await fetch(`${XND_SIDECAR_URL}/status`, { cache: "no-store" });
      const data = await res.json();
      lastStatus = data;
      lastUpdates = data.updates || null;
      sidecarOk = true;
      paintUpdateState();
      paintConnState();
      // v0.45.2：操作完成 / 超时兜底检测 —— 停止以 sidecar 确认为准；
      // 启动/重启/更新另有 api status 事件即时结束闪烁，这里只兜底。
      if (pendingOp) {
        const limit = pendingOp.op === "stop" ? 60000 : 300000;
        if (pendingOp.op === "stop" && data.running === false && data.manualStop === true) clearPendingOp();
        else if (Date.now() - pendingOp.since > limit) clearPendingOp();
      }
    } catch (_) {
      sidecarOk = false;
      lastStatus = null;
      lastUpdates = null;
      paintUpdateState();
      for (const b of Object.values(btns)) {
        if (b) b.title = t("引擎控制服务未启动：请通过桌面图标「小能导演台」启动本页面", "Engine control service not running: open this page via the desktop icon");
      }
    }
    applyButtonStates();
  };
  const setPending = (v) => {
    pending = v;
    applyButtonStates();
  };
  const flash = (btn, text) => {
    if (!btn) return;
    const old = btn.textContent;
    btn.textContent = text;
    setTimeout(() => { btn.textContent = old; }, 1400);
  };
  const post = async (path) => {
    const res = await fetch(`${XND_SIDECAR_URL}/${path}`, { method: "POST" });
    const data = await res.json().catch(() => null);
    if (!res.ok || !data || data.ok === false) throw new Error((data && data.message) || `HTTP ${res.status}`);
    return data;
  };
  const act = async (name) => {
    if (pending) return;
    if (pendingOp && pendingOp.op === name) return; // 同一操作已在进行中
    pendingOp = { op: name, since: Date.now() };    // v0.45.2：进入工作状态，按钮开始闪烁
    applyButtonStates();
    setPending(true);
    try {
      await post(name);
      void refreshStatus(); // v0.44.17：指令落地后立即刷新按钮状态（不等 4s 轮询）
      if (name === "update") await pollUpdate(); // v0.44.18：更新是长任务，轮询到结束再展示结果
      else flash(btns[name], name === "stop" ? t("已停止", "Stopped") : t("✓", "✓"));
    } catch (err) {
      clearPendingOp();
      xndShowError(t("引擎控制失败：", "Engine control failed: ") + err.message);
    } finally {
      setTimeout(() => setPending(false), name === "update" ? 0 : 900);
    }
  };
  // v0.44.18：更新期间（git pull + 引擎重启）每 5 秒查一次 /status，结束后弹出结果并立即重探更新数。
  const pollUpdate = async () => {
    for (let i = 0; i < 240; i += 1) {
      await new Promise((r) => setTimeout(r, 5000));
      let st = null;
      try {
        const res = await fetch(`${XND_SIDECAR_URL}/status`, { cache: "no-store" });
        st = await res.json();
      } catch { /* sidecar 短暂不可达，继续等 */ }
      if (!st) continue;
      lastStatus = st;
      lastUpdates = st.updates || lastUpdates;
      paintUpdateState();
      applyButtonStates();
      if (!st.updating) {
        clearPendingOp();
        if (st.updateMessage) xndShowError(st.updateMessage);
        break;
      }
    }
  };
  // v0.46.1：点「更新」先弹窗展示两个仓库的更新内容（提交清单），
  // 「确认更新」才真正执行 git pull + 重启；「关闭」只关弹窗、不更新。
  let updDialog = null;
  const closeUpdateDialog = () => {
    if (updDialog && updDialog.parentNode) updDialog.parentNode.removeChild(updDialog);
    updDialog = null;
  };
  const openUpdateDialog = async () => {
    if (updDialog) return;
    if (pending || !sidecarOk || (lastStatus && lastStatus.updating)) return;
    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed;inset:0;z-index:4200;display:flex;align-items:center;justify-content:center;background:rgba(8,12,20,.55);";
    const dlg = document.createElement("div");
    dlg.style.cssText = "width:min(760px,92vw);max-height:76vh;display:flex;flex-direction:column;border:1px solid var(--xl2,#2a3550);border-radius:12px;background:var(--xb2,#141a2a);color:var(--xt,#e8ecf5);box-shadow:0 18px 50px rgba(0,0,0,.5);overflow:hidden;font-size:12px;";
    const head = document.createElement("div");
    head.style.cssText = "flex:none;display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid var(--xl,#222b42);";
    const title = document.createElement("b");
    title.textContent = t("更新内容", "What's new");
    title.style.cssText = "font-size:13px;color:var(--xnd-cyan,#59d0c8);";
    const spacer = document.createElement("span");
    spacer.style.cssText = "flex:1 1 0;";
    head.append(title, spacer);
    const body = document.createElement("div");
    body.style.cssText = "flex:1 1 0;min-height:0;overflow:auto;padding:10px 14px;display:flex;flex-direction:column;gap:10px;";
    const loading = document.createElement("div");
    loading.style.cssText = "color:var(--xm,#8b96ad);";
    loading.textContent = t("正在读取更新内容…", "Loading changelog…");
    body.appendChild(loading);
    const foot = document.createElement("div");
    foot.style.cssText = "flex:none;display:flex;justify-content:flex-end;gap:8px;padding:10px 14px;border-top:1px solid var(--xl,#222b42);";
    const btnClose = document.createElement("button");
    btnClose.type = "button";
    btnClose.textContent = t("关闭", "Close");
    btnClose.style.cssText = "height:28px;padding:0 14px;border-radius:7px;border:1px solid var(--xl2,#2a3550);background:transparent;color:var(--xt,#e8ecf5);cursor:pointer;font:inherit;";
    const btnGo = document.createElement("button");
    btnGo.type = "button";
    btnGo.disabled = true;
    btnGo.textContent = t("确认更新", "Update now");
    btnGo.style.cssText = "height:28px;padding:0 14px;border-radius:7px;border:1px solid #2f6f6a;background:#173f3c;color:#7fe7dd;cursor:pointer;font:inherit;";
    foot.append(btnClose, btnGo);
    dlg.append(head, body, foot);
    overlay.appendChild(dlg);
    shell.appendChild(overlay);
    updDialog = overlay;
    btnClose.addEventListener("click", closeUpdateDialog);
    overlay.addEventListener("click", (ev) => { if (ev.target === overlay) closeUpdateDialog(); });
    let data = null;
    try {
      const res = await fetch(`${XND_SIDECAR_URL}/changelog`, { cache: "no-store" });
      data = await res.json();
    } catch (_) { /* 读取失败时仍允许直接确认更新 */ }
    if (!updDialog) return; // 加载期间已被关闭
    const sec = (label, list) => {
      const wrap = document.createElement("div");
      const h = document.createElement("div");
      h.style.cssText = "font-weight:600;color:var(--xm,#8b96ad);margin-bottom:4px;";
      h.textContent = label + (list.length ? ` (${list.length})` : "");
      wrap.appendChild(h);
      if (!list.length) {
        const e = document.createElement("div");
        e.style.cssText = "color:var(--xm,#8b96ad);padding:2px 0 6px;";
        e.textContent = t("无新提交", "No new commits");
        wrap.appendChild(e);
      } else {
        for (const line of list) {
          const row = document.createElement("div");
          row.style.cssText = "padding:3px 0;border-bottom:1px dashed var(--xl,#222b42);word-break:break-all;";
          row.textContent = line;
          wrap.appendChild(row);
        }
      }
      return wrap;
    };
    if (!data || data.ok === false) {
      body.innerHTML = "";
      const err = document.createElement("div");
      err.style.cssText = "color:#ff9aa5;";
      err.textContent = t("读取更新内容失败，仍可直接确认更新。", "Failed to load the changelog; you can still confirm the update.");
      body.appendChild(err);
    } else {
      body.innerHTML = "";
      body.appendChild(sec(t("导演台插件", "Director plugin"), data.director || []));
      body.appendChild(sec("ComfyUI", data.comfy || []));
    }
    btnGo.disabled = false;
    btnGo.addEventListener("click", () => {
      closeUpdateDialog();
      void act("update");
    });
  };
  for (const [name, btn] of Object.entries(btns)) {
    if (!btn) continue;
    btn.addEventListener("click", () => {
      if (name === "update") void openUpdateDialog();
      else void act(name);
    });
  }
  // v0.45.2：引擎就绪（api status 事件且指示灯已点亮）即结束启动/重启/更新的闪烁；
  // 断开瞬间按 sidecar 真实状态立即重绘指示灯，避免「启动中」窗口被误标为「断开」。
  api.addEventListener("status", () => { if (pendingOp && connOn()) clearPendingOp(); });
  api.addEventListener("disconnected", () => setTimeout(paintConnState, 60));
  // v0.44.17：初始探测 + 每 4 秒轮询 /status，按引擎状态实时置灰/恢复按钮。
  void refreshStatus();
  setInterval(refreshStatus, 4000);
  return { bar };
}

/** 图像 / 声音 / 插帧模块的控制接口（由 installGenerationModes 提供） */
let generationCtl = null;
/** 全局项目管理接口（由 installProjectManager 提供） */
let projectCtl = null;
/** 视频剪辑模块控制接口（由 installEditPanel 提供，v0.33.0） */
let editCtl = null;
/** 引擎控制条接口（由 installEngineControls 提供） */
let engineCtl = null;

const XND_QUEUE = { running: 0, pending: 0, busy: false, closing: false };

/**
 * 全局运行状态中枢见 ./xnd_global.mjs（与 director_generation.js 共用同一份状态）。
 * 四个模块共用一套 ComfyUI 队列，所以运行态必须跨模块共享：
 * 任一模块点运行后，切换到其它模块时按钮依然锁定。
 */
const xndGlobalSetBusy = (busy, source = "", label = "") => {
  setGlobalBusy(busy, source, label);
  xndPaintGlobalButtons();
  return XND_GLOBAL;
};

/** 全局是否处于"有任务在跑"状态（本地标志 + 服务端队列 + Remotion 后台渲染三保险） */
function xndGlobalIsBusy() {
  return isGlobalBusy(XND_QUEUE.busy, XND_QUEUE.running + XND_QUEUE.pending)
    || !!window.__xndRemotionBusy;
}

/** 刷新顶栏运行/停止按钮的可用状态 */
function xndPaintGlobalButtons() {
  const shell = document.getElementById(SHELL_ID);
  if (!shell) return;
  const runBtn = shell.querySelector('[data-action="run"]');
  const stopBtn = shell.querySelector('[data-action="stop"]');
  const busy = xndGlobalIsBusy();
  if (runBtn) {
    runBtn.disabled = busy;
    const who = XND_GLOBAL.label || XND_GLOBAL.source;
    runBtn.textContent = busy && who
      ? t(`▶ 运行中（${who}）`, `▶ Running (${who})`)
      : t("▶ 运行", "▶ Run");
  }
  if (stopBtn) stopBtn.disabled = !busy;
}
// 剪辑模块的 Remotion 后台渲染忙/停时调用，刷新顶栏按钮状态
window.__xndPaintGlobalButtons = xndPaintGlobalButtons;

/**
 * v0.44.0：图片查看器——双击任意生成图放大查看，滚轮以光标为中心缩放，拖拽平移，
 * 双击/Esc/点背景关闭。故事看板 iframe 内的图片同样接管（同源文档直接挂监听）。
 */
function xndInstallImageZoom(shell) {
  if (!shell || shell.querySelector('[data-role="img-zoom"]')) return;
  const st = document.createElement("style");
  st.textContent = [
    '[data-role="img-zoom"]{position:fixed;inset:0;z-index:9000;background:rgba(8,10,14,.92);display:flex;align-items:center;justify-content:center;}',
    '[data-role="img-zoom"][hidden]{display:none;}',
    '[data-role="img-zoom"] img{max-width:96vw;max-height:96vh;object-fit:contain;transform-origin:0 0;user-select:none;cursor:grab;}',
    '[data-role="img-zoom"] .xnd-zoom-tip{position:absolute;top:14px;left:50%;transform:translateX(-50%);color:#cfd8e3;font-size:12px;background:rgba(0,0,0,.55);padding:4px 10px;border-radius:6px;pointer-events:none;}',
  ].join("\n");
  document.head.appendChild(st);
  const ov = document.createElement("div");
  ov.setAttribute("data-role", "img-zoom");
  ov.hidden = true;
  ov.innerHTML = '<span class="xnd-zoom-tip">滚轮缩放 · 拖拽平移 · 双击或 Esc 关闭</span><img alt="" draggable="false">';
  shell.appendChild(ov);
  const img = ov.querySelector("img");
  let scale = 1, tx = 0, ty = 0, dragging = false, lx = 0, ly = 0;
  const apply = () => { img.style.transform = `translate(${tx}px, ${ty}px) scale(${scale})`; };
  const open = (src) => {
    if (!src) return;
    img.src = src; scale = 1; tx = 0; ty = 0; apply(); ov.hidden = false;
  };
  window.__xndOpenImageZoom = open;
  const close = () => { ov.hidden = true; img.removeAttribute("src"); };
  ov.addEventListener("dblclick", (e) => { e.stopPropagation(); close(); });
  ov.addEventListener("wheel", (e) => {
    e.preventDefault();
    const ns = Math.min(8, Math.max(0.2, scale * Math.exp(-e.deltaY * 0.0015)));
    const rect = ov.getBoundingClientRect();
    const cx = e.clientX - rect.left - rect.width / 2;
    const cy = e.clientY - rect.top - rect.height / 2;
    const r = ns / scale;
    tx = cx - (cx - tx) * r;
    ty = cy - (cy - ty) * r;
    scale = ns;
    apply();
  }, { passive: false });
  ov.addEventListener("pointerdown", (e) => {
    dragging = true; lx = e.clientX; ly = e.clientY; img.style.cursor = "grabbing";
  });
  window.addEventListener("pointermove", (e) => {
    if (!dragging || ov.hidden) return;
    tx += e.clientX - lx; ty += e.clientY - ly; lx = e.clientX; ly = e.clientY; apply();
  });
  window.addEventListener("pointerup", () => { dragging = false; img.style.cursor = "grab"; });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && !ov.hidden) close(); });
  // 壳内委托：双击任何 <img>（生成模块缩略图等）放大；捕获阶段拦截，避免与卡片自带 dblclick 冲突
  shell.addEventListener("dblclick", (e) => {
    const im = e.target instanceof Element ? e.target.closest("img") : null;
    if (!im || ov.contains(im)) return;
    const src = im.currentSrc || im.src;
    if (!src) return;
    e.stopPropagation();
    open(src);
  }, true);
  // 故事看板 iframe：同源文档内双击图片同样放大
  const frame = shell.querySelector('[data-role="story-frame"]');
  if (frame) {
    const hookFrame = () => {
      try {
        const doc = frame.contentDocument;
        if (!doc || doc.__xndZoomHooked) return;
        doc.__xndZoomHooked = true;
        doc.addEventListener("dblclick", (e) => {
          const im = e.target instanceof Element ? e.target.closest("img") : null;
          if (!im) return;
          e.preventDefault();
          e.stopPropagation();
          open(new URL(im.currentSrc || im.src, frame.contentWindow.location.href).href);
        }, true);
      } catch (_) { /* iframe 未就绪时忽略 */ }
    };
    frame.addEventListener("load", hookFrame);
    hookFrame();
  }
}

// ── 错误横幅：execution_error 时顶栏下方弹出醒目提示（可复制、可关闭） ──
let xndLastErrorText = "";
function xndFallbackCopy(text) {
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  } catch (_) { /* ignore */ }
}
function xndShowError(message) {
  const shell = document.getElementById(SHELL_ID);
  const banner = shell?.querySelector('[data-role="err-banner"]');
  if (!banner) return;
  xndLastErrorText = String(message || "执行出错");
  banner.querySelector('[data-role="err-text"]').textContent = xndLastErrorText;
  banner.hidden = false;
}

/**
 * 顶栏「停止」：中断服务端当前正在执行的 prompt 并清空整个等待队列。
 * 四个模块（视频 / 图像 / 声音 / 插帧）的任务都提交到同一个 ComfyUI 队列，
 * 因此这是全局急停——不区分是哪个模块提交的，但不会关闭导演台窗口。
 */
async function xndStopAllTasks() {
  const btn = document.getElementById(SHELL_ID)?.querySelector('[data-action="stop"]');
  if (btn) btn.disabled = true;
  // 先让生成模块自己收尾（排队中的任务可被精确删除，不必等全局 clear）
  try { await generationCtl?.stop?.(); } catch (_) { /* ignore */ }
  // Remotion 后台渲染不在 ComfyUI 队列里，单独急停（taskkill 进程树）
  try { await window.__xndRemotionStop?.(); } catch (_) { /* ignore */ }
  try {
    await fetch("/interrupt", { method: "POST" });
    await fetch("/queue", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear: true }),
    });
    // v0.33.0（用户指令）：停止后最大限度清理内存与显存——卸载全部模型 + 清空缓存
    try {
      await fetch("/free", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ unload_all: true, unload_all_models: true, free_memory: true }),
      });
    } catch (_) { /* 引擎未就绪时忽略 */ }
    xndLogAppend("停止", t("已中断当前任务、清空队列并卸载模型释放显存/内存（全部模块）", "Interrupted the task, cleared the queue and unloaded models to free VRAM/RAM (all modules)"), "err");
  } catch (err) {
    xndLogAppend("停止", t("停止请求失败：", "Stop request failed: ") + (err?.message || err), "err");
  }
  XND_QUEUE.running = 0;
  XND_QUEUE.pending = 0;
  XND_QUEUE.busy = false;
  xndGlobalSetBusy(false);
  await xndPollQueue();
  xndPaintGlobalButtons();
}

/**
 * 顶栏「⟳ 刷新」：等同 Ctrl+F5 —— 整页重新载入导演台。
 * 内嵌在独立启动页（/xiaoneng-director）的 iframe 里时，请父页面带着时间戳
 * 重载本 iframe（父页面会重新显示启动画面作为反馈）；未被内嵌时直接自刷新。
 * ComfyUI 对 .js/.css 一律返回 Cache-Control:no-store，重载即拿到最新代码；
 * URL 追加 _xnd_r 时间戳是为了连 HTML 文档本身也绕开任何缓存。
 */
function xndRefreshPage(shell) {
  const btn = shell?.querySelector('[data-action="refresh"]');
  if (btn) { btn.disabled = true; btn.title = t("正在刷新…", "Reloading…"); }
  let url;
  try {
    url = new URL(window.location.href);
    url.searchParams.set("_xnd_r", String(Date.now()));
  } catch (_) { url = null; }
  const target = url ? url.toString() : window.location.href;
  try {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "xiaoneng_director_refresh", url: target }, "*");
      // 父页面若是未处理该消息的旧版本，600ms 后自行兜底刷新
      setTimeout(() => { window.location.href = target; }, 600);
      return;
    }
  } catch (_) { /* postMessage 失败则走下面的直接刷新 */ }
  window.location.href = target;
}

async function xndPollQueue() {
  try {
    const resp = await fetch("/queue", { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    XND_QUEUE.running = Array.isArray(data.queue_running) ? data.queue_running.length : 0;
    XND_QUEUE.pending = Array.isArray(data.queue_pending) ? data.queue_pending.length : 0;
    XND_QUEUE.busy = XND_QUEUE.running + XND_QUEUE.pending > 0;
  } catch (_) {}
  // 服务端队列：先见过忙、之后变空 → 任务确实结束了，兜底解锁
  // （必须"先忙后空"，否则提交瞬间队列还没反映就会误解锁）
  releaseIfQueueIdle(XND_QUEUE.busy);
  xndPaintGlobalButtons();
}

function bindStatus(shell) {
  const conn = shell.querySelector('[data-role="conn"]');
  const queue = shell.querySelector('[data-role="queue"]');
  let remaining = 0;
  let busySince = 0; // 本轮生成开始时刻（用于顶栏实时计时）
  const fmtElapsed = (ms) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };
  const paintQueue = () => {
    const busy = remaining > 0 || XND_QUEUE.busy;
    if (busy && !busySince) busySince = Date.now();
    if (!busy) busySince = 0;
    // v0.33.0（用户指令）：队列状态后面显示当前在跑的板块
    const who = XND_GLOBAL.label || XND_GLOBAL.source || "";
    // v0.44.16（用户指令）：队列里显示总任务数与完成进度 —— 一键生成 5 张时，
    // 生成第一张显示 1/5、第二张 2/5……全部完成回到「队列空闲」。
    const b = XND_GLOBAL.batch || { active: false, done: 0, total: 0 };
    const showCount = !!b.active && b.total > 0;
    queue.classList.toggle("busy", busy || showCount);
    let text;
    if (showCount) {
      const cur = Math.min(Math.max(b.done + 1, 1), b.total);
      text = busy
        ? t(`生成中 ${fmtElapsed(Date.now() - (busySince || Date.now()))}${who ? " · " + who : ""} · ${cur}/${b.total}`, `Running ${fmtElapsed(Date.now() - (busySince || Date.now()))}${who ? " · " + who : ""} · ${cur}/${b.total}`)
        : t(`${who ? who + " · " : ""}${cur}/${b.total}`, `${who ? who + " · " : ""}${cur}/${b.total}`);
    } else if (busy) {
      text = t(`生成中 ${fmtElapsed(Date.now() - busySince)}${who ? " · " + who : ""} · 队列 ${Math.max(remaining, XND_QUEUE.running + XND_QUEUE.pending)}`, `Running ${fmtElapsed(Date.now() - busySince)}${who ? " · " + who : ""} · queue ${Math.max(remaining, XND_QUEUE.running + XND_QUEUE.pending)}`);
    } else {
      text = t("队列空闲", "Queue idle");
    }
    queue.querySelector("span").textContent = text;
    // 运行/停止按钮的可用状态统一由 xndPaintGlobalButtons 维护
    xndPaintGlobalButtons();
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
  xndPollQueue().then(paintQueue);
  setInterval(() => { xndPollQueue().then(paintQueue); }, 2000);
  // 计时器每秒重绘一次（不增加 /queue 轮询频率）
  setInterval(() => { if (busySince) paintQueue(); }, 1000);
  // 直接点窗口原生 × / Alt+F4 时，浏览器只支持 beforeunload 拦截（文案由浏览器给定）
  window.addEventListener("beforeunload", (event) => {
    if (XND_QUEUE.closing || !XND_QUEUE.busy) return;
    event.preventDefault();
    event.returnValue = "";
  });
}

// ── 设置面板 ────────────────────────────────────────────────────────────
// 顶栏「设置」打开模态框，集中管理导演台节点的全部生成参数。修改后点「完成」
// 会写回节点控件（随工作流保存）并记入浏览器本地，下次打开自动回填。

const SETTINGS_MODAL_ID = "xnd-settings-modal";

const SETTINGS_SECTIONS = [
  {
    title: "模型加载路径",
    fields: [
      { name: "unet_name", kind: "modelPath", label: "扩散模型", category: "diffusion_models" },
      { name: "clip_name", kind: "modelPath", label: "文本编码器", category: "text_encoders" },
      { name: "video_vae_name", kind: "modelPath", label: "视频 VAE", category: "vae" },
      { name: "audio_vae_name", kind: "modelPath", label: "音频 VAE", category: "vae" },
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
    title: "视频输出",
    fields: [
      // H3 原生时间轴为 24fps；其它帧率由保存节点做最近邻重采样保持总时长。
      { name: "fps", kind: "number", label: "帧率 fps（H3 原生 24）", min: 1, max: 120, step: 1 },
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

// 图像生成三个模块的模型加载，按模块分开放置在「设置」里；
// 每项模型地址可手动输入或在浏览器中点选，默认 ComfyUI 模型目录。
const IMAGE_MODEL_SECTIONS = [
  { type: "xiaoneng_Qwen2.1", title: "Qwen2.1 设置" },
  { type: "xiaoneng_Moss", title: "moss 设置" },
  { type: "xiaoneng_ReferenceImageGen", title: "参考生图设置" },
  { type: "xiaoneng_VoiceClone", title: "音色克隆设置", noModel: true },
  { type: "xiaoneng_VoiceGen", title: "自定义音色设置", noModel: true },
  { type: "xiaoneng_FrameInterpUpscale", title: "插帧放大设置", noModel: true },
];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function settingsWidget(node, name) {
  return (node?.widgets || []).find((widget) => widget && widget.name === name) || null;
}

function comboChoices(widget) {
  const values = widget?.options?.values;
  if (!Array.isArray(values)) return [];
  return values.map((value) => {
    if (value == null) return null;
    if (typeof value === "object") {
      const val = value.value != null ? String(value.value) : value.text != null ? String(value.text) : "";
      return { value: val, label: value.text != null ? String(value.text) : val };
    }
    return { value: String(value), label: String(value) };
  }).filter(Boolean);
}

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
  if (selected && !choices.some((choice) => choice.value === selected)) {
    const option = document.createElement("option");
    option.value = selected;
    option.textContent = selected;
    option.selected = true;
    select.appendChild(option);
  }
}

function renderSettingsField(field) {
  const { name, kind, label } = field;
  if (kind === "modelPath") {
    return `<label class="xnd-img-field"><span>${esc(label)}</span>
      <div class="xnd-img-field-row">
        <input type="text" data-set="${esc(name)}" data-kind="text" list="xnd-img-model-files"
          title="${esc(t("可直接输入模型地址，或点「选择…」从本机挑选；默认 ComfyUI 模型目录", "Type a model path or click Browse to pick one; defaults to ComfyUI's model folder"))}">
        <button class="xnd-img-btn" type="button" data-action="dir-model-browse"
          data-target-field="${esc(name)}" data-category="${esc(field.category || "")}">${esc(t("选择…", "Browse…"))}</button>
      </div></label>`;
  }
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

function renderImageModelSection(section) {
  const fields = IMAGE_MODEL_FIELDS[section.type] || [];
  let rows = "";
  for (const field of (section.noModel ? [] : fields)) {
    if (field.kind === "combo") {
      rows += `<label class="xnd-img-field"><span>${esc(field.label)}</span>
        <div class="xnd-img-field-row"><select data-img-field="${esc(field.name)}"
          data-img-section="${esc(section.type)}" data-kind="combo"></select></div></label>`;
    } else {
      rows += `<label class="xnd-img-field"><span>${esc(field.label)}</span>
        <div class="xnd-img-field-row">
          <input type="text" data-img-field="${esc(field.name)}" data-img-section="${esc(section.type)}"
            data-kind="path" data-category="${esc(field.category || "")}"
            list="xnd-img-model-files"
            title="${esc(t("可直接输入模型地址，或点「选择…」从本机挑选；默认 ComfyUI 模型目录", "Type a model path or click Browse to pick one; defaults to ComfyUI's model folder"))}">
          <button class="xnd-img-btn" type="button" data-action="img-field-browse"
            data-img-section="${esc(section.type)}" data-img-field="${esc(field.name)}"
            data-category="${esc(field.category || "")}">${esc(t("选择…", "Browse…"))}</button>
        </div></label>`;
    }
  }
  const extraGroups = IMAGE_EXTRA_SETTINGS[section.type] || [];
  for (const group of extraGroups) {
    rows += `<div class="xnd-dir-subgroup"><div class="xnd-dir-subhead">${esc(group.title)}</div>`;
    for (const name of group.fields) {
      rows += `<label class="xnd-img-field"><span>${esc(name)}</span>
        <div class="xnd-img-field-row" data-img-extra="${esc(name)}"></div></label>`;
    }
    rows += `</div>`;
  }
  return `<section class="xnd-set-group xnd-img-model-section" data-img-section="${esc(section.type)}">
    <h4>${esc(section.title)}</h4>
    ${(!section.noModel && fields.length) ? `<div class="xnd-dir-subhead">${esc(t("模型加载", "Model loading"))}</div>` : ""}
    ${section.noModel ? "" : `<div class="xnd-img-root-row">
      <label class="xnd-set-field"><span>${esc(t("模型目录（默认 ComfyUI）", "Model folder (ComfyUI default)"))}</span>
        <input type="text" data-img-root="${esc(section.type)}"
          title="${esc(t("该模块模型地址的默认根目录；「__COMFYUI__」代表 ComfyUI 模型目录", "Default root folder for this module; __COMFYUI__ means ComfyUI's model directory"))}">
      </label>
      <button class="xnd-img-btn" type="button" data-action="img-root-browse" data-img-section="${esc(section.type)}">${esc(t("浏览目录…", "Folder…"))}</button>
      <button class="xnd-img-btn" type="button" data-action="img-root-default" data-img-section="${esc(section.type)}">${esc(t("ComfyUI 默认", "ComfyUI default"))}</button>
    </div>`}
    ${rows}
  </section>`;
}

// 外部 Agent 接入说明（只读）：DSH 或其他 Agent 调用 xiaoneng-duanju 技能生成短剧后，
// 看板投递到共享目录自动进入故事看板；导演台不再内置 Agent 对话模块。
function renderMcpSection() {
  return `<section class="xnd-set-group" data-mcp-section>
    <h4>${esc(t("外部 Agent 接入（MCP / 技能回写）", "External Agent (MCP / skill publish)"))}</h4>
    <div class="xnd-dir-subhead">${esc(t("在 DSH 或其他 Agent 软件里调用 xiaoneng-duanju 技能生成短剧后，看板会自动发布到故事看板；导演台无需内置 Agent。", "Run the xiaoneng-duanju skill in DSH or any other agent; the board is published to the storyboard automatically. No built-in agent is required."))}</div>
    <label class="xnd-set-field"><span>${esc(t("技能名", "Skill"))}</span>
      <input type="text" readonly value="xiaoneng-duanju" data-mcp-info="skill">
    </label>
    <label class="xnd-set-field"><span>${esc(t("看板共享目录", "Board shared folder"))}</span>
      <input type="text" readonly value="~/.xiaoneng-director/storyboards（环境变量 XIAONENG_DIRECTOR_HOME 可覆盖）" data-mcp-info="dir">
    </label>
    <label class="xnd-set-field"><span>${esc(t("看板清单接口", "Board list API"))}</span>
      <input type="text" readonly value="/xiaoneng-director/storyboards" data-mcp-info="list">
    </label>
    <label class="xnd-set-field"><span>${esc(t("单看板接口", "Single board API"))}</span>
      <input type="text" readonly value="/xiaoneng-director/storyboards/{id}/board · /data" data-mcp-info="board">
    </label>
    <div class="xnd-dir-subhead">${esc(t("投递物：storyboard.json（看板元数据与梗概）+ board.html（看板页面）；导演台载入或刷新时自动读取该目录，新看板即出现在故事看板列表。", "Publish storyboard.json + board.html; the director picks them up on load/refresh and lists them in the storyboard."))}</div>
  </section>`;
}

// 导演台（视频生成）的模型加载与全部参数，汇总到一个框里，与图像生成一致。
function renderDirectorBox() {
  let inner = `<div class="xnd-img-root-row">
      <label class="xnd-set-field"><span>${esc(t("模型目录（默认 ComfyUI）", "Model folder (ComfyUI default)"))}</span>
        <input type="text" data-dir-root="1"
          title="${esc(t("导演台模型地址的默认根目录；__COMFYUI__ 代表 ComfyUI 模型目录", "Default root folder for director models; __COMFYUI__ means ComfyUI's model directory"))}">
      </label>
      <button class="xnd-img-btn" type="button" data-action="dir-root-browse">${esc(t("浏览目录…", "Folder…"))}</button>
      <button class="xnd-img-btn" type="button" data-action="dir-root-default">${esc(t("ComfyUI 默认", "ComfyUI default"))}</button>
    </div>`;
  for (let si = 0; si < SETTINGS_SECTIONS.length; si++) {
    const section = SETTINGS_SECTIONS[si];
    let fieldsHtml = "";
    for (const field of section.fields) fieldsHtml += renderSettingsField(field);
    inner += `<div class="xnd-dir-subgroup"><div class="xnd-dir-subhead">${esc(section.title)}</div>${fieldsHtml}`;
    if (si === 0) {
      inner += `<div class="xnd-lora-zone">
        <div class="xnd-lora-head"><b>${t("LoRA 加载区", "LoRA stack")}</b>
          <button class="xnd-btn" type="button" data-action="lora-add">${t("＋ 添加 LoRA", "+ Add LoRA")}</button></div>
        <div class="xnd-lora-list" data-role="lora-list"></div>
        <div class="xnd-lora-hint">${t("按行顺序叠加在 UNET 之后（可选数量，留空不加载）· 强度 0 或取消勾选即跳过 · 模式 auto/branch/fold/ref", "Stacked after UNET in row order; empty = no LoRA")}</div>
        <input type="hidden" data-set="lora_stack" data-kind="text">
      </div>`;
    }
    inner += `</div>`;
  }
  return `<section class="xnd-set-group xnd-img-model-section xnd-director-box" data-dir-box="1">
    <h4>${esc(t("导演台 · 模型加载与参数", "Director · Model loading & parameters"))}</h4>
    ${inner}
  </section>`;
}

// ── LoRA 加载区（UNET 之后可选数量串接） ───────────────────────────────
const LORA_MODES = ["auto", "branch", "fold", "ref"];
let LORA_CHOICES = [];
let LORA_CHOICES_PROMISE = null;

function parseLoraStack(raw) {
  try {
    const items = JSON.parse(String(raw || "[]"));
    return Array.isArray(items) ? items : [];
  } catch (_) { return []; }
}

function getLoraChoices() {
  if (LORA_CHOICES.length) return Promise.resolve(LORA_CHOICES);
  if (LORA_CHOICES_PROMISE) return LORA_CHOICES_PROMISE;
  LORA_CHOICES_PROMISE = (async () => {
    const names = new Set();
    for (const type of ["MiniMaxH3TelaLoraLoader", "LoraLoaderModelOnly", "LoraLoader"]) {
      try {
        const resp = await fetch(`/object_info/${type}`);
        if (!resp.ok) continue;
        const info = await resp.json();
        const opts = info?.[type]?.input?.required?.lora_name?.[0] || [];
        for (const n of opts) if (typeof n === "string" && n !== "none") names.add(n);
      } catch (_) { /* ignore */ }
    }
    LORA_CHOICES = Array.from(names).sort();
    return LORA_CHOICES;
  })();
  return LORA_CHOICES_PROMISE;
}

function syncLoraStack(modal) {
  if (!modal) return;
  const rows = Array.from(modal.querySelectorAll("[data-lora-row]"));
  const items = rows.map((row) => ({
    name: row.querySelector("[data-lora-name]")?.value || "",
    strength: Number(row.querySelector("[data-lora-strength]")?.value ?? 1),
    mode: row.querySelector("[data-lora-mode]")?.value || "auto",
    enabled: row.querySelector("[data-lora-enabled]")?.checked !== false,
  })).filter((it) => it.name && it.name !== "none");
  const hidden = modal.querySelector('[data-set="lora_stack"]');
  if (hidden) {
    hidden.value = items.length ? JSON.stringify(items) : "";
    applySettingsField(hidden);
    try {
      const cache = readSettingsCache();
      cache.lora_stack = hidden.value;
      localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(cache));
    } catch (_) {}
  }
}

function renderLoraRows(modal, items) {
  const list = modal?.querySelector('[data-role="lora-list"]');
  if (!list) return;
  list.innerHTML = "";
  const opts = LORA_CHOICES;
  for (const item of items) {
    const row = document.createElement("div");
    row.className = "xnd-lora-row";
    row.dataset.loraRow = "1";
    const selectOpts = opts.length
      ? opts.map((n) => `<option value="${esc(n)}"${n === item.name ? " selected" : ""}>${esc(n)}</option>`).join("")
      : `<option value="${esc(item.name || "")}">${esc(item.name || "（models/loras 暂无 LoRA 文件）")}</option>`;
    row.innerHTML = `
      <input type="checkbox" data-lora-enabled${item.enabled === false ? "" : " checked"} title="启用此 LoRA">
      <select data-lora-name title="LoRA 文件">${selectOpts}</select>
      <input type="number" data-lora-strength value="${esc(item.strength ?? 1)}" min="-10" max="10" step="0.05" title="强度">
      <select data-lora-mode title="Tela 应用模式">${LORA_MODES.map((m) => `<option value="${m}"${m === (item.mode || "auto") ? " selected" : ""}>${m}</option>`).join("")}</select>
      <button type="button" class="xnd-lora-del" data-action="lora-remove" title="移除">✕</button>`;
    row.querySelectorAll("input,select").forEach((el) => {
      el.addEventListener("change", () => syncLoraStack(modal));
      if (el.dataset.loraStrength) el.addEventListener("input", () => syncLoraStack(modal));
    });
    list.appendChild(row);
  }
  syncLoraStack(modal);
}

function refreshLoraZone(modal, node, cache) {
  if (!modal) return;
  const widget = settingsWidget(node, "lora_stack");
  const saved = cache.lora_stack !== undefined ? cache.lora_stack : (widget?.value ?? "");
  const items = parseLoraStack(saved);
  renderLoraRows(modal, items);
  getLoraChoices().then((choices) => {
    if (choices.length && document.getElementById(SETTINGS_MODAL_ID) === modal) {
      renderLoraRows(modal, items);
    }
  });
}

function buildSettingsModal() {
  const existing = document.getElementById(SETTINGS_MODAL_ID);
  if (existing) return existing;
  const modal = document.createElement("div");
  modal.id = SETTINGS_MODAL_ID;
  modal.className = "xnd-settings";
  modal.hidden = true;
  let sectionsHtml = "";
  sectionsHtml += renderDirectorBox();
  // 图像生成三个模块的模型加载（按模块分开，默认 ComfyUI 模型地址）
  for (const section of IMAGE_MODEL_SECTIONS) sectionsHtml += renderImageModelSection(section);
  sectionsHtml += renderMcpSection();
  modal.innerHTML = `
    <div class="xnd-settings-backdrop" data-action="settings-close"></div>
    <div class="xnd-settings-panel" role="dialog" aria-modal="true" aria-label="${t("设置", "Settings")}">
      <div class="xnd-settings-head">
        <b>${t("设置", "Settings")}</b>
        <button class="xnd-settings-close" type="button" data-action="settings-close" title="${t("关闭", "Close")}">×</button>
      </div>
      <div class="xnd-settings-body">${sectionsHtml}</div>
      <datalist id="xnd-img-model-files" data-role="model-files"></datalist>
      <div class="xnd-settings-foot">
        <span class="xnd-settings-hint" data-role="settings-hint">${t("修改后点「完成」保存到节点与本地，下次打开自动恢复。", "Click Done to save to the node and locally.")}</span>
        <div class="xnd-settings-actions">
          <button class="xnd-btn" type="button" data-action="settings-reset" title="${t("把所有设置项重置为节点 schema 默认值，并清除本地缓存", "Reset every setting to its schema default and clear the local cache")}">${t("恢复默认", "Reset")}</button>
          <button class="xnd-btn" type="button" data-action="settings-close">${t("完成", "Done")}</button>
        </div>
      </div>
      <div class="xnd-model-browser" data-role="model-browser" hidden>
        <div class="xnd-model-browser-box">
          <div class="xnd-model-browser-head">
            <b>${esc(t("选择模型地址", "Choose model path"))}</b>
            <input class="xnd-model-browser-path" type="text" data-role="model-browser-path" readonly>
            <button class="xnd-img-btn" type="button" data-action="model-browser-up">↑ ${esc(t("上级", "Up"))}</button>
            <button class="xnd-img-btn" type="button" data-action="model-browser-close">×</button>
          </div>
          <div class="xnd-model-browser-roots" data-role="model-browser-roots"></div>
          <div class="xnd-model-browser-list" data-role="model-browser-list"></div>
          <div class="xnd-model-browser-foot">
            <span data-role="model-browser-status">${esc(t("点文件夹进入，点模型文件即填入上方地址", "Open folders; click a model file to fill its address"))}</span>
            <button class="xnd-img-btn" type="button" data-action="model-browser-pick-dir">${esc(t("选当前目录", "Use this folder"))}</button>
            <button class="xnd-img-btn" type="button" data-action="model-browser-close">${esc(t("取消", "Cancel"))}</button>
          </div>
        </div>
      </div>
    </div>`;
  // 挂到 #xnd-shell 内，直接继承主题与配色变量；同时 .xnd-settings 自身也带变量兜底
  (document.getElementById(SHELL_ID) || document.body).appendChild(modal);
  modal.addEventListener("click", (event) => {
    const add = event.target.closest("[data-action='lora-add']");
    if (add) {
      const items = Array.from(modal.querySelectorAll("[data-lora-row]")).map((row) => ({
        name: row.querySelector("[data-lora-name]")?.value || "",
        strength: Number(row.querySelector("[data-lora-strength]")?.value ?? 1),
        mode: row.querySelector("[data-lora-mode]")?.value || "auto",
        enabled: row.querySelector("[data-lora-enabled]")?.checked !== false,
      }));
      items.push({ name: LORA_CHOICES[0] || "", strength: 1.0, mode: "auto", enabled: true });
      renderLoraRows(modal, items);
      const list = modal.querySelector('[data-role="lora-list"]');
      if (list) list.scrollTop = list.scrollHeight;
      return;
    }
    const remove = event.target.closest("[data-action='lora-remove']");
    if (remove) {
      remove.closest("[data-lora-row]")?.remove();
      syncLoraStack(modal);
      return;
    }
    if (event.target.closest("[data-action='settings-reset']")) {
      resetSettingsToDefaults(modal);
      return;
    }
    const imgAction = event.target.closest("[data-action='img-root-browse'],[data-action='img-root-default'],[data-action='img-field-browse']")?.dataset.action;
    if (imgAction) {
      const btn = event.target.closest("[data-action]");
      const type = btn.dataset.imgSection;
      if (imgAction === "img-root-default") {
        const rootInput = modal.querySelector(`[data-img-root="${type}"]`);
        if (rootInput) {
          rootInput.value = COMFYUI_MODEL_ROOT;
          persistImageModelFields(modal, type);
        }
        return;
      }
      const rootInput = modal.querySelector(`[data-img-root="${type}"]`);
      const rootDir = rootInput?.value || COMFYUI_MODEL_ROOT;
      let target = rootDir;
      let purpose = "root";
      let fieldName = "";
      if (imgAction === "img-field-browse") {
        purpose = "field";
        fieldName = btn.dataset.imgField;
        const category = btn.dataset.category || "";
        // 优先进入该字段对应的 ComfyUI 模型子目录（若已配置默认目录则以其为基准）
        const categoryDir = category
          ? (rootDir === COMFYUI_MODEL_ROOT ? category : `${rootDir.replace(/[\\/]+$/, "")}\\${category}`)
          : rootDir;
        target = categoryDir;
      }
      openModelBrowser(modal, target, purpose, { type, fieldName, category: btn.dataset.category || "" });
      return;
    }
    const dirAction = event.target.closest("[data-action='dir-root-browse'],[data-action='dir-root-default'],[data-action='dir-model-browse']")?.dataset.action;
    if (dirAction) {
      const btn = event.target.closest("[data-action]");
      const rootInput = modal.querySelector('[data-dir-root]');
      const rootDir = rootInput?.value || COMFYUI_MODEL_ROOT;
      if (dirAction === "dir-root-default") {
        if (rootInput) {
          rootInput.value = COMFYUI_MODEL_ROOT;
          persistDirectorModelRoot(rootInput.value);
        }
        return;
      }
      let target = rootDir;
      let fieldName = "";
      if (dirAction === "dir-model-browse") {
        fieldName = btn.dataset.targetField;
        const category = btn.dataset.category || "";
        target = category
          ? (rootDir === COMFYUI_MODEL_ROOT ? category : `${rootDir.replace(/[\\/]+$/, "")}\\${category}`)
          : rootDir;
      }
      openModelBrowser(modal, target, dirAction === "dir-model-browse" ? "director" : "directorRoot", { fieldName });
      return;
    }
    if (event.target.closest("[data-action='model-browser-close']")) {
      const el = modal.querySelector('[data-role="model-browser"]');
      if (el) el.hidden = true;
      return;
    }
    if (event.target.closest("[data-action='model-browser-pick-dir']")) {
      const browser = modal.querySelector('[data-role="model-browser"]');
      const ctx = JSON.parse(browser?.dataset.context || "{}");
      const rootInput = ctx.purpose === "directorRoot"
        ? modal.querySelector('[data-dir-root]')
        : modal.querySelector(`[data-img-root="${ctx.type}"]`);
      if (rootInput && browser?.dataset.currentDir) {
        rootInput.value = browser.dataset.currentDir;
        if (ctx.purpose === "directorRoot") persistDirectorModelRoot(rootInput.value);
        else persistImageModelFields(modal, ctx.type);
      }
      if (browser) browser.hidden = true;
      return;
    }
    if (event.target.closest("[data-action='model-browser-up']")) {
      const el = modal.querySelector('[data-role="model-browser"]');
      if (el?.dataset.currentParent) browseModelDir(modal, el.dataset.currentParent);
      return;
    }
    const rootJump = event.target.closest("[data-model-root-jump]");
    if (rootJump) { browseModelDir(modal, rootJump.dataset.modelRootJump); return; }
    const item = event.target.closest("[data-model-dir],[data-model-file]");
    if (item) {
      const browser = modal.querySelector('[data-role="model-browser"]');
      if (item.dataset.modelDir) {
        browseModelDir(modal, item.dataset.modelDir);
      } else if (item.dataset.modelFile && browser) {
        const ctx = JSON.parse(browser.dataset.context || "{}");
        const fileName = item.dataset.modelComfyRelative || item.dataset.modelFile;
        if (ctx.purpose === "directorRoot") {
          const rootInput = modal.querySelector('[data-dir-root]');
          if (rootInput) { rootInput.value = item.dataset.modelFile; persistDirectorModelRoot(rootInput.value); }
        } else if (ctx.purpose === "director") {
          const input = modal.querySelector(`[data-set="${ctx.fieldName}"]`);
          if (input) {
            input.value = fileName;
            applySettingsField(input);
            writeSettingsCache(modal);
          }
        } else if (ctx.purpose === "root") {
          const rootInput = modal.querySelector(`[data-img-root="${ctx.type}"]`);
          if (rootInput) { rootInput.value = item.dataset.modelFile; persistImageModelFields(modal, ctx.type); }
        } else {
          const input = modal.querySelector(`[data-img-field="${ctx.fieldName}"][data-img-section="${ctx.type}"]`);
          if (input) { input.value = fileName; persistImageModelFields(modal, ctx.type); }
        }
        browser.hidden = true;
        const hint = modal.querySelector('[data-role="settings-hint"]');
        if (hint) hint.textContent = t("模型地址已更新。", "Model path updated.");
      }
      return;
    }
    if (event.target.closest("[data-action='settings-close']")) {
      if (event.target.closest(".xnd-settings-foot")) closeSettings(true);
      else closeSettings(false);
    }
  });
  modal.querySelectorAll("[data-set]").forEach((input) => {
    input.addEventListener("change", () => applySettingsField(input));
  });
  modal.querySelectorAll("[data-img-root],[data-img-field]").forEach((input) => {
    input.addEventListener("change", () => persistImageModelFields(modal, input.dataset.imgRoot || input.dataset.imgSection));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modal && !modal.hidden) closeSettings(false);
  });
  return modal;
}

// ── 关闭提醒（任务运行中给出明确说明与处置选项） ───────────────────────────
// 启动器把 ComfyUI 作为独立后台进程拉起后即退出，关闭导演台窗口只关浏览器
// app 窗口，不会停服务、也不会中断正在跑的任务；这里在关闭前明确告知用户。
const CLOSE_MODAL_ID = "xnd-close-modal";

function xndBuildCloseModal() {
  const existing = document.getElementById(CLOSE_MODAL_ID);
  if (existing) return existing;
  const modal = document.createElement("div");
  modal.id = CLOSE_MODAL_ID;
  modal.className = "xnd-settings";
  modal.hidden = true;
  modal.innerHTML = `
    <div class="xnd-settings-backdrop" data-action="close-modal-hide"></div>
    <div class="xnd-settings-panel xnd-close-panel" role="dialog" aria-modal="true" aria-label="${t("关闭导演台", "Close director")}">
      <div class="xnd-settings-head">
        <b>${t("关闭导演台", "Close director")}</b>
        <button class="xnd-settings-close" type="button" data-action="close-modal-hide" title="${t("关闭", "Close")}">×</button>
      </div>
      <div class="xnd-settings-body xnd-close-body" data-role="close-body"></div>
      <div class="xnd-settings-foot">
        <span class="xnd-settings-hint" data-role="close-hint"></span>
        <div class="xnd-close-actions" data-role="close-actions"></div>
      </div>
    </div>`;
  (document.getElementById(SHELL_ID) || document.body).appendChild(modal);
  modal.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (action === "close-modal-hide" || action === "close-stay") { modal.hidden = true; return; }
    if (action === "close-now") { modal.hidden = true; xndDoClose(modal); return; }
    if (action === "close-stop") { xndStopAndClose(modal); return; }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modal && !modal.hidden) modal.hidden = true;
  });
  return modal;
}

function xndDoClose(modal) {
  XND_QUEUE.closing = true;
  try { window.close(); } catch (_) {}
  setTimeout(() => {
    if (!document.hidden && modal?.isConnected) {
      XND_QUEUE.closing = false;
      const hint = modal.querySelector('[data-role="close-hint"]');
      if (hint) hint.textContent = t("浏览器阻止了自动关闭，请点窗口右上角 × 或按 Alt+F4 关闭。", "Browser blocked auto-close; use the window × or Alt+F4.");
    }
  }, 350);
}

async function xndStopAndClose(modal) {
  try {
    await fetch("/interrupt", { method: "POST" });
    await fetch("/queue", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear: true }),
    });
  } catch (_) {}
  XND_QUEUE.running = 0; XND_QUEUE.pending = 0; XND_QUEUE.busy = false;
  xndPollQueue();
  modal.hidden = true;
  xndDoClose(modal);
}

async function xndConfirmClose() {
  const modal = xndBuildCloseModal();
  await xndPollQueue();
  const body = modal.querySelector('[data-role="close-body"]');
  const actions = modal.querySelector('[data-role="close-actions"]');
  const hint = modal.querySelector('[data-role="close-hint"]');
  if (hint) hint.textContent = "";
  const busy = XND_QUEUE.busy;
  const count = XND_QUEUE.running + XND_QUEUE.pending;
  if (busy) {
    body.innerHTML = `
      <p class="xnd-close-warn">${t(`当前有 ${count} 个生成任务正在后台运行（运行中 ${XND_QUEUE.running}，等待中 ${XND_QUEUE.pending}）。`, `There are ${count} generation tasks running in the background (${XND_QUEUE.running} active, ${XND_QUEUE.pending} queued).`)}</p>
      <p>${t("关闭导演台窗口<b>不会停止 ComfyUI 服务</b>，任务会继续跑完并保存到输出目录。", "Closing the director window <b>does not stop the ComfyUI service</b>; tasks keep running and save to the output folder.")}</p>
      <ul>
        <li>${t("重新打开导演台后会自动显示引擎队列状态，并载入最新成片。", "Reopening the director restores the queue status and loads the latest finished video.")}</li>
        <li>${t("本轮生成日志已保存在本机，重开后自动恢复；但关闭期间新产生的阶段明细无法实时显示。", "The current run log is saved locally and restored on reopen; stage details produced while closed are not shown live.")}</li>
      </ul>`;
    actions.innerHTML = `
      <button class="xnd-btn stay" type="button" data-action="close-stay">${t("继续等待", "Keep waiting")}</button>
      <button class="xnd-btn" type="button" data-action="close-now">${t("仍要关闭（后台继续跑）", "Close anyway (keep running)")}</button>
      <button class="xnd-btn stop" type="button" data-action="close-stop">${t("停止任务并关闭", "Stop tasks & close")}</button>`;
  } else {
    body.innerHTML = `
      <p>${t("当前没有运行中的生成任务。关闭导演台窗口只关闭界面，<b>不会停止后台 ComfyUI 服务</b>。", "No generation tasks are running. Closing the director window only closes the UI; it <b>does not stop the background ComfyUI service</b>.")}</p>
      <p>${t("如需彻底停止引擎服务，请在任务管理器结束对应的 Python / ComfyUI 进程。", "To fully stop the engine service, end the corresponding Python / ComfyUI process in Task Manager.")}</p>`;
    actions.innerHTML = `
      <button class="xnd-btn stay" type="button" data-action="close-stay">${t("取消", "Cancel")}</button>
      <button class="xnd-btn stop" type="button" data-action="close-now">${t("关闭窗口", "Close window")}</button>`;
  }
  modal.hidden = false;
}

// ── 图像生成三模块模型加载（设置面板内，模型地址可手动选择） ──────────────
function persistImageModelFields(modal, type) {
  const rootInput = modal.querySelector(`[data-img-root="${type}"]`);
  const values = {};
  modal.querySelectorAll(`[data-img-field][data-img-section="${type}"]`).forEach((input) => {
    if (input.tagName === "INPUT" || input.tagName === "SELECT") {
      if (input.type === "checkbox") values[input.dataset.imgField] = input.checked === true;
      else if (input.value !== "") values[input.dataset.imgField] = input.value;
    }
  });
  setImageModelModule(type, {
    modelRoot: rootInput ? rootInput.value : COMFYUI_MODEL_ROOT,
    values,
  });
}

async function openModelBrowser(modal, target, purpose, ctx) {
  const browser = modal.querySelector('[data-role="model-browser"]');
  if (!browser) return;
  browser.dataset.context = JSON.stringify({ ...ctx, purpose });
  const pickDir = browser.querySelector('[data-action="model-browser-pick-dir"]');
  if (pickDir) pickDir.hidden = !(purpose === "root" || purpose === "directorRoot");
  browser.hidden = false;
  await browseModelDir(modal, target);
}

async function browseModelDir(modal, dir) {
  const browser = modal.querySelector('[data-role="model-browser"]');
  if (!browser) return;
  const statusEl = browser.querySelector('[data-role="model-browser-status"]');
  const listEl = browser.querySelector('[data-role="model-browser-list"]');
  const pathEl = browser.querySelector('[data-role="model-browser-path"]');
  const rootsEl = browser.querySelector('[data-role="model-browser-roots"]');
  const ctx = JSON.parse(browser.dataset.context || "{}");
  const rootsInfo = await getImageModelRoots();
  let query = dir === COMFYUI_MODEL_ROOT ? (rootsInfo.defaultRoot || "") : dir;
  if (!query) query = (rootsInfo.roots || [])[0] || "";
  try {
    const resp = await fetch("/xiaoneng-director/model-browser?dir=" + encodeURIComponent(query), { cache: "no-store" });
    const data = await resp.json();
    if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
    browser.dataset.currentDir = data.dir;
    browser.dataset.currentParent = data.parent || "";
    pathEl.value = data.dir;
    rootsEl.innerHTML = `<span>${esc(t("快捷根目录：", "Roots:"))}</span>` + (data.roots || []).map((r) =>
      `<button type="button" data-model-root-jump="${esc(r)}" title="${esc(r)}">${esc(r)}</button>`
    ).join("");
    let html = "";
    if (data.parent) html += `<div class="xnd-model-browser-item" data-model-dir="${esc(data.parent)}"><span class="ico">↑</span><span class="nm">.. ${esc(t("上级目录", "Parent"))}</span></div>`;
    for (const d of (data.dirs || [])) {
      html += `<div class="xnd-model-browser-item" data-model-dir="${esc(d.path)}"><span class="ico">📁</span><span class="nm">${esc(d.name)}</span></div>`;
    }
    for (const f of (data.files || [])) {
      const val = ctx.purpose === "field" ? (f.comfyRelative || f.path) : f.path;
      const size = f.size >= 1073741824 ? (f.size / 1073741824).toFixed(2) + " GB" : (f.size / 1048576).toFixed(1) + " MB";
      html += `<div class="xnd-model-browser-item" data-model-file="${esc(f.path)}" data-model-comfy-relative="${esc(f.comfyRelative || "")}" title="${esc(val)}">
        <span class="ico">🧩</span><span class="nm">${esc(f.name)}</span><span class="sz">${esc(size)}</span></div>`;
    }
    if (!html) html = `<div class="xnd-model-browser-item"><span class="nm">${esc(t("该目录没有可选模型文件", "No model files in this folder"))}</span></div>`;
    listEl.innerHTML = html;
    if (statusEl) statusEl.textContent = `${data.dir} · ${(data.dirs || []).length} ${t("个目录", "folders")} / ${(data.files || []).length} ${t("个模型", "models")}`;
  } catch (err) {
    if (statusEl) statusEl.textContent = t("读取目录失败：", "Cannot read folder: ") + err.message;
  }
}

async function refreshImageModelSettings(modal) {
  const rootsInfo = await getImageModelRoots();
  const defaultRoot = rootsInfo.defaultRoot || "";
  const dataList = modal.querySelector('[data-role="model-files"]');
  if (dataList) {
    const allFiles = new Set();
    for (const list of Object.values(rootsInfo.files || {})) {
      for (const name of (list || [])) allFiles.add(String(name));
    }
    dataList.innerHTML = Array.from(allFiles).sort().map((name) => `<option value="${esc(name)}"></option>`).join("");
  }
  for (const section of IMAGE_MODEL_SECTIONS) {
    const moduleCfg = getImageModelModule(section.type);
    const sectionEl = modal.querySelector(`.xnd-img-model-section[data-img-section="${section.type}"]`);
    const rootInput = modal.querySelector(`[data-img-root="${section.type}"]`);
    if (rootInput) {
      rootInput.value = moduleCfg.modelRoot || COMFYUI_MODEL_ROOT;
      rootInput.title = t("默认 ComfyUI 模型目录：", "Default ComfyUI model folder: ") +
        (defaultRoot || (rootsInfo.roots || []).join(" / "));
    }
    const required = await getImageModelSchema(section.type);
    for (const field of (IMAGE_MODEL_FIELDS[section.type] || [])) {
      const input = modal.querySelector(`[data-img-field="${field.name}"][data-img-section="${section.type}"]`);
      if (!input) continue;
      const spec = required[field.name];
      const opts = Array.isArray(spec) ? spec[1] : (spec || {});
      const def = opts.default !== undefined ? opts.default : "";
      const savedVal = moduleCfg.values && moduleCfg.values[field.name];
      const val = (savedVal !== undefined && savedVal !== null && savedVal !== "") ? savedVal : def;
      if (field.kind === "combo") {
        const choices = Array.isArray(spec?.[0]) ? spec[0].map(String) : (Array.isArray(opts.options) ? opts.options.map(String) : []);
        fillSelect(input, choices.map((c) => ({ value: c, label: c })), String(val));
      } else {
        input.value = String(val ?? "");
      }
    }
    // Qwen2.1 等模块的「生成控制 / 清理与提示音」按 /object_info 类型动态生成控件
    const extraNames = (IMAGE_EXTRA_SETTINGS[section.type] || []).flatMap((g) => g.fields);
    for (const name of extraNames) {
      const host = sectionEl?.querySelector(`[data-img-extra="${name}"]`);
      if (!host) continue;
      const spec = required[name];
      const opts = Array.isArray(spec) ? spec[1] : (spec || {});
      const valueType = Array.isArray(spec) ? String(spec[0]) : String(opts.type || "STRING");
      const choices = Array.isArray(spec?.[0]) ? spec[0].map(String) : (Array.isArray(opts.options) ? opts.options.map(String) : []);
      const def = opts.default !== undefined ? opts.default : (choices[0] ?? (valueType === "BOOLEAN" ? false : ""));
      const savedVal = moduleCfg.values && moduleCfg.values[name];
      const val = (savedVal !== undefined && savedVal !== null && savedVal !== "") ? savedVal : def;
      host.innerHTML = "";
      let control;
      if (valueType === "BOOLEAN") {
        control = document.createElement("input");
        control.type = "checkbox";
        control.checked = val === true || val === "true";
        control.style.cssText = "flex:0 0 auto;width:16px;height:16px;accent-color:var(--xnd-cyan);";
        host.appendChild(control);
        host.appendChild(document.createTextNode(name));
      } else if (valueType === "COMBO") {
        control = document.createElement("select");
        fillSelect(control, choices.map((c) => ({ value: c, label: c })), String(val));
        host.appendChild(control);
      } else {
        control = document.createElement("input");
        control.type = (valueType === "INT" || valueType === "FLOAT") ? "number" : "text";
        control.value = String(val ?? "");
        if (opts.min !== undefined) control.min = String(opts.min);
        if (opts.max !== undefined) control.max = String(opts.max);
        if (opts.step !== undefined) control.step = String(opts.step);
        host.appendChild(control);
      }
      control.dataset.imgField = name;
      control.dataset.imgSection = section.type;
      control.addEventListener("change", () => persistImageModelFields(modal, section.type));
    }
  }
}

function readSettingsCache() {
  try { return JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) || "null") || {}; } catch (_) { return {}; }
}
function readDirectorModelRoot() {
  try { return localStorage.getItem(DIRECTOR_MODEL_ROOT_KEY) || COMFYUI_MODEL_ROOT; } catch (_) { return COMFYUI_MODEL_ROOT; }
}
function persistDirectorModelRoot(value) {
  try { localStorage.setItem(DIRECTOR_MODEL_ROOT_KEY, value || COMFYUI_MODEL_ROOT); } catch (_) {}
}
function writeSettingsCache(modal) {
  const data = {};
  modal.querySelectorAll("[data-set]").forEach((input) => {
    data[input.dataset.set] = input.dataset.kind === "bool" ? input.checked === true : input.value;
  });
  try { localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(data)); } catch (_) {}
}

function refreshSettings() {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (!modal) return;
  // 图像模块模型加载不依赖导演台节点，先独立回填
  refreshImageModelSettings(modal);
  const dirRootInput = modal.querySelector('[data-dir-root]');
  if (dirRootInput) dirRootInput.value = readDirectorModelRoot();
  const node = findDirectorNode() || ensureDirectorNode();
  const hint = modal.querySelector('[data-role="settings-hint"]');
  if (!node) {
    if (hint) hint.textContent = t("导演台节点尚未载入，请稍候再打开设置。", "The director node is not loaded yet.");
    return;
  }
  if (hint) hint.textContent = t("修改后点「完成」保存到节点与本地，下次打开自动恢复。", "Click Done to save to the node and locally.");
  const cache = readSettingsCache();
  for (const section of SETTINGS_SECTIONS) {
    for (const field of section.fields) {
      const input = modal.querySelector(`[data-set="${field.name}"]`);
      if (!input) continue;
      const widget = settingsWidget(node, field.name);
      const wrap = input.closest(".xnd-set-field");
      if (!widget) { if (wrap) wrap.style.opacity = "0.4"; continue; }
      if (wrap) wrap.style.opacity = "";
      // 本地保存值优先回填，保证「点完成保存 → 下次打开保留」
      const saved = cache[field.name];
      const hasSaved = saved !== undefined && saved !== null && saved !== "";
      if (field.kind === "combo") fillSelect(input, comboChoices(widget), String(hasSaved ? saved : (widget.value ?? "")));
      else if (field.kind === "controlmode") fillSelect(input, controlModeChoices(widget), String(hasSaved ? saved : (widget.value ?? "randomize")));
      else if (field.kind === "bool") input.checked = hasSaved ? saved === true : widget.value === true;
      else if (field.kind === "number") input.value = String(hasSaved ? saved : (widget.value ?? 0));
      else input.value = String(hasSaved ? saved : (widget.value ?? ""));
    }
  }
  refreshLoraZone(modal, node, cache);
}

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
  try { widget.callback?.(value); } catch (_) {}
  node.setDirtyCanvas?.(true, true);
  if (name === "control_after_generate") {
    node.properties ||= {};
    node.properties.xndControlAfterGenerate = value;
  }
}

function applyPersistedControlMode(node) {
  try {
    const mode = node?.properties?.xndControlAfterGenerate;
    if (!mode) return;
    const widget = settingsWidget(node, "control_after_generate");
    if (widget && widget.value !== mode) {
      widget.value = mode;
      widget.callback?.(mode);
    }
  } catch (_) {}
}

function openSettings() {
  const modal = buildSettingsModal();
  refreshSettings();
  modal.hidden = false;
}
function closeSettings(save) {
  const modal = document.getElementById(SETTINGS_MODAL_ID);
  if (!modal) return;
  if (save) {
    // 把当前表单全部写回节点 + 本地缓存
    modal.querySelectorAll("[data-set]").forEach((input) => applySettingsField(input));
    writeSettingsCache(modal);
    modal.querySelector('[data-role="settings-hint"]').textContent = t("设置已保存，下次打开自动恢复。", "Settings saved.");
  }
  modal.hidden = true;
}

/** 「恢复默认」：按 /object_info 的 schema 默认值重置所有设置控件，并清除本地缓存 */
async function resetSettingsToDefaults(modal) {
  const node = findDirectorNode() || ensureDirectorNode();
  const hint = modal.querySelector('[data-role="settings-hint"]');
  if (!node) {
    if (hint) hint.textContent = t("导演台节点尚未载入，请稍候再试。", "The director node is not loaded yet.");
    return;
  }
  let defaults = {};
  try {
    const resp = await fetch(`/object_info/${PLANNER_TYPE}`, { cache: "no-store" });
    const info = await resp.json();
    const required = info?.[PLANNER_TYPE]?.input?.required || {};
    for (const [name, spec] of Object.entries(required)) {
      const opts = Array.isArray(spec) ? spec[1] : null;
      if (opts && Object.prototype.hasOwnProperty.call(opts, "default")) defaults[name] = opts.default;
    }
  } catch (_) { /* schema 拉取失败时仍清缓存并按控件现值保留 */ }
  // 清除本地缓存，refreshSettings 将回填控件当前值（即刚写入的默认值）
  try { localStorage.removeItem(SETTINGS_STORAGE_KEY); } catch (_) {}
  let resetCount = 0;
  for (const section of SETTINGS_SECTIONS) {
    for (const field of section.fields) {
      const widget = settingsWidget(node, field.name);
      if (!widget) continue;
      // control_after_generate 是 ComfyUI 内建控件，不在 object_info 里，单独给默认
      const def = defaults[field.name] !== undefined
        ? defaults[field.name]
        : (field.name === "control_after_generate" ? "randomize" : undefined);
      if (def === undefined) continue;
      widget.value = def;
      try { widget.callback?.(def); } catch (_) {}
      resetCount++;
    }
  }
  // LoRA 栈一并清空
  const hidden = modal.querySelector('[data-set="lora_stack"]');
  if (hidden) {
    hidden.value = "";
    for (const row of Array.from(modal.querySelectorAll("[data-lora-row]"))) row.remove();
    syncLoraStack(modal);
  }
  node.setDirtyCanvas?.(true, true);
  clearImageModelSettings();
  persistDirectorModelRoot(COMFYUI_MODEL_ROOT);
  refreshSettings();
  if (hint) hint.textContent = t(`已恢复 ${resetCount} 项默认设置。`, `Restored ${resetCount} settings to defaults.`);
}

let mountedUI = null;

/** 图中所有导演台节点（按 id 升序），用于「全局只加载一个」硬约束。 */
function directorNodes() {
  return Array.from(app.graph?.nodes || [])
    .filter((node) => node?.__m3td?.root || node?.type === PLANNER_TYPE || /TimelineDirector|TimelinePlanner/.test(String(node?.type || "")))
    .sort((a, b) => (Number(a.id) || 0) - (Number(b.id) || 0));
}

function findDirectorNode() {
  const nodes = directorNodes();
  const ready = (node) => !!node?.__m3td?.root;
  // 已经挂载的节点只要仍在图中就保持不变，避免工作流加载/重排后切换目标产生双面板
  if (mountedUI) {
    const pinned = nodes.find((node) => node.__m3td === mountedUI && ready(node));
    if (pinned) return pinned;
  }
  // 锁定首次选定的主导演台 id，直到它从图中消失才允许改选
  const lockedId = window.__xndPrimaryNodeId;
  if (lockedId != null) {
    const locked = nodes.find((node) => Number(node.id) === Number(lockedId) && ready(node));
    if (locked) return locked;
  }
  // 多个导演台节点时优先选「有真实时间线数据」的那个（避免选中历史残留的空白节点），
  // 数据长度相同时按 node.id 升序稳定选取。
  const dataScore = (node) => {
    const widget = (node?.widgets || []).find((w) => w?.name === "timeline_data" || w?.name === "director_data");
    const value = widget?.value;
    return typeof value === "string" ? value.length : 0;
  };
  const ranked = nodes.filter(ready).sort((a, b) => dataScore(b) - dataScore(a) || (Number(a.id) || 0) - (Number(b.id) || 0));
  const chosen = ranked.find((node) => node.type === PLANNER_TYPE || node?.__m3td?.isPlanner) || ranked[0] || null;
  if (chosen) window.__xndPrimaryNodeId = Number(chosen.id);
  return chosen;
}

/**
 * 独立模式绝不自动新建导演台节点：工作流尚未载入时只等待，
 * 避免凭空多出空白 planner 与真实工作流节点叠加/误跑。
 */
function ensureDirectorNode() {
  return findDirectorNode();
}

/** 强制全局只有一个导演台面板：其余节点面板隐藏且绝不放进外壳。 */
function enforceSingleDirector(primary = null) {
  const nodes = directorNodes();
  const main = document.getElementById(SHELL_ID)?.querySelector('[data-role="main"]');
  const chosen = primary || findDirectorNode();
  const chosenId = chosen ? Number(chosen.id) : null;
  for (const node of nodes) {
    const ui = node?.__m3td;
    const root = ui?.root;
    if (!root) continue;
    const isPrimary = chosen != null && node === chosen;
    if (isPrimary) {
      if (root.dataset.xndInactive === "1") {
        delete root.dataset.xndInactive;
        root.removeAttribute("hidden");
        root.style.removeProperty("display");
      }
      if (main && root.parentElement !== main) main.appendChild(root);
    } else {
      root.dataset.xndInactive = "1";
      root.setAttribute("hidden", "");
      root.style.setProperty("display", "none", "important");
      if (main?.contains(root)) root.remove();
    }
  }
  window.__xndDirectorInstances = { total: nodes.length, active: chosen ? 1 : 0, primaryId: chosenId };
}

/**
 * 把面板根节点里的区块搬进三列工作台（幂等）。
 * 所有区块都留在 ui.root 内：build() 的 .onclick 直接绑定与 root 事件委托全部保持有效。
 */
function restructure(root) {
  if (root.querySelector(":scope > .xnd-workspace")) return;
  const col = (side) => {
    const el = document.createElement("div");
    el.className = `m3td-col ${side}`;
    el.dataset.col = side;
    return el;
  };
  const workspace = document.createElement("div");
  workspace.className = "xnd-workspace";
  const left = col("left");
  const center = col("center");
  const right = col("right");
  const pick = (sel) => root.querySelector(sel);
  const assets = pick(".m3td-assets");
  const segments = pick(".m3td-segments");
  const timeline = pick(".m3td-timeline-shell");
  const inspector = pick(".m3td-inspector");
  const preview = pick(".m3td-preview");
  const foot = pick(".m3td-foot");
  if (assets) left.appendChild(assets);
  // 中列：时间线 + 检查器 → 可调分隔条 → 分段提示词
  if (timeline) center.appendChild(timeline);
  if (inspector) center.appendChild(inspector);
  const resizer = document.createElement("div");
  resizer.className = "xnd-v-resizer";
  resizer.title = t("上下拖动调整时间线高度", "Drag to resize the timeline");
  center.appendChild(resizer);
  bindVerticalResizer(resizer, center);
  if (segments) center.appendChild(segments);
  // 提示词编号标签放在提示词输入框下方（仍在 ui.root 内，renderTags 查询不受影响）
  if (foot) center.appendChild(foot);
  // 右列：监看 HUD 组装（title/time/name 移入 screen 底部，阶段进度独立成卡）
  if (preview) {
    const screen = preview.querySelector(".m3td-preview-screen");
    const side = preview.querySelector(".m3td-preview-side");
    if (screen && side) {
      const hud = document.createElement("div");
      hud.className = "m3td-preview-hud";
      for (const cls of [".m3td-preview-title", ".m3td-preview-time", ".m3td-preview-name"]) {
        const el = side.querySelector(cls);
        if (el) hud.appendChild(el);
      }
      screen.appendChild(hud);
    }
    right.appendChild(preview);
  }
  workspace.appendChild(left);
  workspace.appendChild(center);
  workspace.appendChild(right);
  root.appendChild(workspace);
}

/**
 * 把导演台工具条里的「状态文字（初始为「就绪」）」+「进度条」搬到顶栏队列药丸后面。
 * 只搬运 DOM（不克隆），面板内的 setStatus(message, progress) 绑定照旧生效；
 * 这样切换到图像/音频/插帧模块时，顶栏依然能看到全局状态与进度。
 */
function moveGlobalStatus(root, shell) {
  const host = shell?.querySelector('[data-role="global-status"]');
  if (!host) return;
  const uid = root.dataset.xndStatusUid || (root.dataset.xndStatusUid = 'u' + Math.random().toString(36).slice(2, 8));
  // 只清旧实例残留在顶栏的状态/进度：旧 root 被移除后，早先搬进 host 的
  // m3td-status / m3td-progress 不会随 root 一起删除。按 owner 归属判断，
  // 避免把当前实例自己刚搬入的状态条也当成残留删掉（元素已离开 root，删后补不回）。
  for (const old of Array.from(host.querySelectorAll('.m3td-status, .m3td-progress'))) {
    if (old.dataset.owner !== uid) old.remove();
  }
  const status = root.querySelector(".m3td-status");
  const progress = root.querySelector(".m3td-progress");
  if (status && status.parentElement !== host) { status.dataset.owner = uid; host.appendChild(status); }
  if (progress && progress.parentElement !== host) { progress.dataset.owner = uid; host.appendChild(progress); }
}

/**
 * 素材库搜索框：左栏素材区上方插入输入框，按名称过滤图片/音频卡片。
 * 幂等；renderAssets 重绘（innerHTML 替换）后由 MutationObserver 自动重新应用过滤。
 */
function installAssetSearch(root) {
  const left = root.querySelector(".m3td-col.left");
  const assets = left?.querySelector(".m3td-assets");
  if (!left || !assets || left.querySelector('[data-role="asset-search"]')) return;
  const bar = document.createElement("div");
  bar.className = "xnd-asset-search";
  bar.dataset.role = "asset-search";
  bar.innerHTML = `<input type="search" placeholder="${t("搜索素材名称…", "Search assets by name…")}" data-role="asset-search-input"><span class="xnd-asset-search-count" data-role="asset-search-count"></span>`;
  left.insertBefore(bar, assets);
  const input = bar.querySelector('[data-role="asset-search-input"]');
  const countEl = bar.querySelector('[data-role="asset-search-count"]');
  const applyFilter = () => {
    const q = (input.value || "").trim().toLowerCase();
    let shown = 0, total = 0;
    for (const card of assets.querySelectorAll(".m3td-asset")) {
      total++;
      const name = (card.querySelector(".m3td-asset-name")?.textContent || "").toLowerCase();
      const match = !q || name.includes(q);
      card.style.display = match ? "" : "none";
      if (match) shown++;
    }
    countEl.textContent = q ? `${shown}/${total}` : "";
  };
  input.addEventListener("input", applyFilter);
  const obs = new MutationObserver(() => applyFilter());
  obs.observe(assets, { childList: true, subtree: true });
  applyFilter();
}

function bindVerticalResizer(resizer, center) {
  resizer.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startH = center.getBoundingClientRect().height;
    const timeline = center.querySelector(".m3td-timeline-shell");
    const base = timeline?.getBoundingClientRect().height || 176;
    const onMove = (ev) => {
      const next = Math.max(170, Math.min(startH - 150, base + ev.clientY - startY));
      center.style.setProperty("--xnd-tl-h", Math.round(next) + "px");
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  });
}

/** 独立模式增强：全局引导开关以各段自身帧数为准，不用统一 39 覆盖（导演包导入值同样保留）。 */
function patchGuideBehavior(ui) {
  if (ui.__xndGuidePatched) return;
  const orig = typeof ui.applyGuideToAll === "function" ? ui.applyGuideToAll.bind(ui) : null;
  if (!orig) return;
  ui.applyGuideToAll = (disable = false) => {
    if (disable) { orig(true); return; }
    if (!ui.hasSegmentWindows?.()) return;
    const segments = ui.state?.segmentConfig?.segments || [];
    const next = segments.map((s, i) => (i > 0 ? { ...s, continuityFromPrev: true, guideFrames: s.guideFrames || 39 } : { ...s }));
    ui._reflowSegments?.(next, ui.activeSegment || 0);
    ui.setStatus?.(t("已按各段自身帧数开启段间引导", "Segment guidance restored with per-segment frames"));
  };
  ui.__xndGuidePatched = true;
}

/** 成片区增加全屏播放按钮：用原生 Fullscreen API，按视频分辨率自适应窗口。 */
function addFullscreenButton(ui) {
  const bar = ui.root.querySelector(".m3td-final-bar");
  if (!bar || bar.querySelector('[data-action="finalVideoFullscreen"]')) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "m3td-final-btn";
  btn.dataset.action = "finalVideoFullscreen";
  btn.textContent = "⛶ " + t("全屏", "Fullscreen");
  btn.title = t("按视频分辨率自适应窗口全屏播放", "Fullscreen playback fitted to video resolution");
  bar.appendChild(btn);
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    const screen = ui.root.querySelector(".m3td-final-screen");
    if (!screen) return;
    if (document.fullscreenElement) { document.exitFullscreen?.(); return; }
    if (screen.classList.contains("xnd-fs-fallback")) { screen.classList.remove("xnd-fs-fallback"); return; }
    if (screen.requestFullscreen) screen.requestFullscreen().catch((err) => console.warn("[XiaonengDirector] fullscreen failed", err));
    else screen.classList.add("xnd-fs-fallback");
  });
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) screen.classList.remove("xnd-fs-fallback");
  });
}

/** 在 ComfyUI 引擎指示灯后增加「▶ 运行」按钮：直接提交当前导演台工作流到 ComfyUI 队列。 */
/**
 * 顶栏「▶ 运行」：唯一的全局运行入口，按当前所在模块委派。
 *   · 视频生成 → 运行导演台工作流（ComfyUI 队列）
 *   · 图像 / 音频 / 插帧放大 → 运行该模块的生成任务
 */
// 调试钩子：CDP/控制台核对导演台实例、图节点与全局 app
window.__xndDbg = () => ({
  mode: document.getElementById(SHELL_ID)?.dataset.mode || "",
  ui: mountedUI,
  node: (() => { try { return findDirectorNode(); } catch (_) { return null; } })(),
});

function xndGlobalRun() {
  if (xndGlobalIsBusy()) return;
  // 剪辑模块：顶栏「运行」委派为按当前出片管线导出（ffmpeg / Remotion）
  const shellEl = document.getElementById(SHELL_ID);
  if (shellEl?.dataset.mode === "edit") {
    if (typeof window.__xndEditRun === "function") window.__xndEditRun();
    return;
  }
  const mode = generationCtl?.getMode?.() || "video";
  if (mode === "video") {
    const runner = mountedUI?.__xndRunner;
    if (typeof runner === "function") runner();
    else mountedUI?.setStatus?.(t("导演台尚未就绪，请稍候。", "The director is not ready yet."));
    return;
  }
  const run = generationCtl?.run;
  if (typeof run === "function") run();
}

/**
 * 视频模块的运行器：不再往工具条插「▶ 运行」按钮（全局控制统一在顶栏），
 * 只注册执行函数供顶栏委派。
 */
function addRunButton(ui) {
  const lights = ui.root.querySelector(".m3td-engine-lights");
  if (!lights || ui.__xndRunner) return;
  ui.__xndRunner = async () => {
    // 「启用lora」未选中时，提交前临时清空导演台节点的 lora_stack，
    // 让设置里保存的 LoRA 加载链不进入本次生成；提交后再恢复原值，不破坏设置。
    const useLora = ui.state?.enableLora === true;
    const node = findDirectorNode();
    const loraWidget = useLora ? null : settingsWidget(node, "lora_stack");
    const savedLora = loraWidget ? loraWidget.value : null;
    if (loraWidget) loraWidget.value = "";
    // 打开项目后，成片按段自动命名：单段 S01 / S02…，多段 S01-S05（落盘到项目 video/ 子目录）
    const prefixWidget = isProjectActive() ? settingsWidget(node, "filename_prefix") : null;
    const savedPrefix = prefixWidget ? prefixWidget.value : null;
    if (prefixWidget) {
      const computedPrefix = xndProjectVideoPrefix(ui.state);
      if (computedPrefix) prefixWidget.value = computedPrefix;
    }
    try {
      await app.queuePrompt(0, 1);
      ui.setStatus?.(t("已提交运行", "Prompt queued"));
      xndGlobalSetBusy(true, "video", t("视频生成", "Video"));
    } catch (err) {
      console.warn("[XiaonengDirector] queuePrompt failed", err);
      ui.setStatus?.(t("运行提交失败，请查看日志", "Failed to queue prompt, see log"));
    } finally {
      if (loraWidget) loraWidget.value = savedLora;
      if (prefixWidget) prefixWidget.value = savedPrefix;
    }
  };
}

/** 项目模式下视频成片命名：参与生成的单段 → video/S01；多段 → video/S01-S05。 */
function xndProjectVideoPrefix(state) {
  const segments = Array.isArray(state?.segmentConfig?.segments) ? state.segmentConfig.segments : [];
  if (!segments.length) return "";
  const pad = (n) => String(n).padStart(2, "0");
  const checked = [];
  segments.forEach((seg, index) => { if (seg?.run !== false) checked.push(index); });
  const active = checked.length ? checked : segments.map((_, index) => index);
  if (active.length === 1) return `video/S${pad(active[0] + 1)}`;
  return `video/S${pad(active[0] + 1)}-S${pad(active[active.length - 1] + 1)}`;
}

// ── 提示词富文本编辑：占位符 ↔ 缩略图、@ 手动插入 ────────────────────────────
const XND_TOKEN_RE = /<Picture\s+(\d+)>|<Audio\s+(\d+)>/gi;

function xndViewURL(relative) {
  const parts = String(relative || "").replace(/\\/g, "/").split("/");
  const filename = parts.pop();
  if (!filename) return "";
  const params = new URLSearchParams({ filename, type: "input" });
  if (parts.length) params.set("subfolder", parts.join("/"));
  return api.apiURL(`/view?${params.toString()}`);
}

function xndMentionAssets(ui) {
  const state = ui?.state || {};
  // v0.44.21：导入导演包/看板导出的素材带 globalIndex（投喂原文的全局资产号），
  // @ 菜单与占位符令牌沿用它，提示词与投喂原文同号；手传素材没有 globalIndex 时按旧位置序。
  const globalNo = (a) => { const n = Number(a?.globalIndex); return Number.isInteger(n) && n > 0 ? n : 0; };
  let audioOrdinal = 0;
  const audioOrdinals = (state.audios || []).map((a) => (a.audioMode === "locked" ? null : ++audioOrdinal));
  const pics = (state.images || []).map((a, i) => {
    const n = globalNo(a) || i + 1;
    return { token: `<Picture ${n}>`, kind: "image", name: a.name || `Picture ${n}`, thumb: xndViewURL(a.file) };
  });
  const auds = (state.audios || []).map((a, i) => {
    if (audioOrdinals[i] == null) return null;
    const n = globalNo(a) || audioOrdinals[i];
    return { token: `<Audio ${n}>`, kind: "audio", name: a.name || `Audio ${n}`, thumb: "" };
  }).filter(Boolean);
  return { pics, auds, byToken: new Map([...pics, ...auds].map((item) => [item.token.toLowerCase(), item])) };
}

function xndMakeToken(token, asset) {
  const span = document.createElement("span");
  span.className = "xnd-token";
  span.dataset.token = token;
  span.contentEditable = "false";
  span.title = token + (asset ? ` · ${asset.name}` : t("（素材未加载）", " (asset not loaded)"));
  if (asset?.kind === "image") {
    const img = document.createElement("img");
    img.src = asset.thumb;
    img.alt = asset.name;
    img.draggable = false;
    span.appendChild(img);
  } else if (asset?.kind === "audio") {
    const icon = document.createElement("span");
    icon.className = "xnd-token-icon";
    icon.textContent = "♪";
    span.appendChild(icon);
  } else {
    span.classList.add("missing");
    const icon = document.createElement("span");
    icon.className = "xnd-token-icon";
    icon.textContent = "?";
    span.appendChild(icon);
  }
  const label = document.createElement("span");
  label.className = "xnd-token-text";
  label.textContent = token;
  span.appendChild(label);
  return span;
}

function xndSerializeRich(node) {
  let out = "";
  for (const child of node.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) out += child.textContent;
    else if (child.nodeType === Node.ELEMENT_NODE) {
      if (child.dataset?.token) out += child.dataset.token;
      else if (child.tagName === "BR") out += "\n";
      else if (child.tagName === "DIV" || child.tagName === "P") {
        if (out && !out.endsWith("\n")) out += "\n";
        out += xndSerializeRich(child);
      } else out += xndSerializeRich(child);
    }
  }
  return out;
}

function xndRenderRich(editor, text, ui) {
  const { byToken } = xndMentionAssets(ui);
  editor.textContent = "";
  const frag = document.createDocumentFragment();
  let last = 0, match;
  XND_TOKEN_RE.lastIndex = 0;
  while ((match = XND_TOKEN_RE.exec(text || ""))) {
    if (match.index > last) frag.appendChild(document.createTextNode(text.slice(last, match.index)));
    frag.appendChild(xndMakeToken(match[0], byToken.get(match[0].toLowerCase())));
    last = match.index + match[0].length;
  }
  if (last < (text || "").length) frag.appendChild(document.createTextNode(text.slice(last)));
  editor.appendChild(frag);
}

function xndCaretBefore(editor) {
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount || !editor.contains(sel.anchorNode)) return "";
  const range = sel.getRangeAt(0).cloneRange();
  range.selectNodeContents(editor);
  try { range.setEnd(sel.getRangeAt(0).endContainer, sel.getRangeAt(0).endOffset); } catch (_) { return ""; }
  return range.toString();
}

/** 给单段提示词挂上富文本层、@ 菜单与 textarea 同步（原版 textarea 与 oninput 全部保留）。 */
function xndBindPromptEditor(textarea, ui) {
  const label = textarea.closest(".m3td-prompt-label") || textarea.parentElement;
  const wrap = document.createElement("div");
  wrap.className = "xnd-prompt-wrap";
  label.insertBefore(wrap, textarea);
  wrap.appendChild(textarea);
  textarea.hidden = true;

  const editor = document.createElement("div");
  editor.className = "xnd-prompt-rich";
  editor.contentEditable = "true";
  editor.spellcheck = false;
  editor.dataset.placeholder = textarea.placeholder || t("分段提示词", "Segment prompt");
  wrap.insertBefore(editor, textarea);

  const menu = document.createElement("div");
  menu.className = "xnd-mention-menu";
  menu.hidden = true;
  wrap.appendChild(menu);

  const atBtn = document.createElement("button");
  atBtn.type = "button";
  atBtn.className = "m3td-btn xnd-at-btn";
  atBtn.textContent = "@ " + t("引用素材", "Insert asset");
  atBtn.title = t("在光标处插入图片 / 音频占位符（也可直接输入 @）", "Insert an image/audio reference at the cursor (or type @)");
  atBtn.style.cssText = "padding:2px 9px;font-size:10px;height:22px;";
  // 「@ 引用素材」搬到分段头部、紧跟「导出方式」之后（原先挤在提示词框下方）。
  // 时间线模式下同一时刻只显示一个分段，所以这里始终只有一个按钮；
  // 换分段会重新绑定编辑器，旧按钮先退役再挂新的。
  const segHead = ui.root?.querySelector(".m3td-segment-head");
  if (segHead) {
    segHead.querySelector(".xnd-at-btn")?.remove();
    segHead.appendChild(atBtn);
  } else {
    wrap.appendChild(atBtn);
  }

  const sync = () => {
    const value = xndSerializeRich(editor);
    if (textarea.value !== value) {
      textarea.value = value;
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    }
    editor.classList.toggle("is-empty", editor.childNodes.length === 0 || (editor.textContent.trim() === "" && !editor.querySelector(".xnd-token")));
  };
  xndRenderRich(editor, textarea.value, ui);
  editor.classList.toggle("is-empty", !textarea.value);

  const closeMenu = () => { menu.hidden = true; };
  const openMenu = (query = "") => {
    const { pics, auds } = xndMentionAssets(ui);
    const q = query.trim().toLowerCase();
    const match = (item) => !q || item.token.toLowerCase().includes(q) || item.name.toLowerCase().includes(q);
    const items = [...pics, ...auds].filter(match);
    menu.innerHTML = `<div class="xnd-mention-menu-head">${t("引用素材 · 输入 @ 或点选", "Insert reference · type @ or pick")}</div>`;
    if (!items.length) {
      menu.insertAdjacentHTML("beforeend", `<div class="xnd-mention-menu-head">${t("暂无匹配素材", "No matching assets")}</div>`);
    }
    for (const item of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "xnd-mention-item" + (item.kind === "audio" ? " audio" : "");
      if (item.kind === "image") {
        const img = document.createElement("img");
        img.src = item.thumb;
        img.alt = item.name;
        btn.appendChild(img);
      } else {
        const icon = document.createElement("span");
        icon.className = "xnd-mention-icon";
        icon.textContent = "♪";
        btn.appendChild(icon);
      }
      const b = document.createElement("b");
      b.textContent = item.token;
      const name = document.createElement("span");
      name.textContent = item.name;
      btn.append(b, name);
      btn.addEventListener("mousedown", (e) => e.preventDefault());
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        insertToken(item);
        closeMenu();
      });
      menu.appendChild(btn);
    }
    menu.hidden = false;
  };

  const insertToken = (item) => {
    const sel = window.getSelection();
    let range = sel?.rangeCount ? sel.getRangeAt(0) : null;
    if (!range || !editor.contains(range.endContainer)) {
      range = document.createRange();
      range.selectNodeContents(editor);
      range.collapse(false);
    }
    // 删除触发菜单的 @query
    const before = xndCaretBefore(editor);
    const m = /(?:^|[\s，。；>])@([^\s@]*)$/.exec(before);
    if (m && range.endContainer.nodeType === Node.TEXT_NODE) {
      const len = m[0].length;
      if (range.endOffset >= len) {
        range.setStart(range.endContainer, range.endOffset - len);
        range.deleteContents();
      }
    }
    const { byToken } = xndMentionAssets(ui);
    const token = xndMakeToken(item.token, byToken.get(item.token.toLowerCase()));
    range.deleteContents();
    range.insertNode(token);
    const after = document.createTextNode("\u200B");
    token.after(after);
    const next = document.createRange();
    next.setStart(after, 1);
    next.collapse(true);
    sel.removeAllRanges();
    sel.addRange(next);
    editor.focus();
    sync();
  };

  editor.addEventListener("input", () => {
    const before = xndCaretBefore(editor);
    const m = /(?:^|[\s，。；>])@([^\s@]*)$/.exec(before);
    if (m) openMenu(m[1]);
    else closeMenu();
    sync();
  });
  editor.addEventListener("blur", () => setTimeout(closeMenu, 160));
  editor.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !menu.hidden) { closeMenu(); e.preventDefault(); }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.execCommand("insertText", false, "\n");
      sync();
    }
  });
  atBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    editor.focus();
    if (menu.hidden) openMenu("");
    else closeMenu();
  });
  // 按钮已移到分段头部，别让事件冒泡到画布
  for (const event of ["pointerdown", "keydown", "keyup", "wheel"]) {
    atBtn.addEventListener(event, (e) => e.stopPropagation());
  }
  for (const event of ["pointerdown", "keydown", "keyup", "wheel"]) {
    editor.addEventListener(event, (e) => e.stopPropagation());
  }
  // 双击引用 chip 可移除
  editor.addEventListener("dblclick", (e) => {
    const token = e.target.closest(".xnd-token");
    if (!token) return;
    token.remove();
    sync();
  });
}

function enhancePromptEditors(ui) {
  const list = ui.root.querySelector(".m3td-segment-list");
  if (!list) return;
  for (const textarea of list.querySelectorAll(".m3td-segment-prompt")) {
    if (textarea.parentElement?.classList.contains("xnd-prompt-wrap")) continue;
    xndBindPromptEditor(textarea, ui);
  }
  if (list.__xndPromptObserver) return;
  const observer = new MutationObserver(() => {
    requestAnimationFrame(() => enhancePromptEditors(ui));
  });
  observer.observe(list, { childList: true });
  list.__xndPromptObserver = observer;
}

// ── 成品自动载入 + 生成日志 ─────────────────────────────────────────────
// 独立模式下导演台作为子图 OUTPUT_NODE 运行，save_video 的输出不会按 display_node
// 归并回导演台节点，导致原版 onExecuted 不触发 showFinalVideo。这里直接轮询
// /history 取出最新成片推入成片区，并同步记录各阶段耗时与整片完成时间。
const XND_LOG = {
  start: null,
  lastStageKey: "",
  lastStageAt: 0,
  lastStageLabel: "",
  stageTotals: Object.create(null),
  // v0.46.2：日志改由 /stage-events 轮询单通道驱动，stageSeq 用于按单调序号
  // 去重；stageFinishTs 记录重放时最近一次 finish 的事件时间（秒）。
  stageSeq: -1,
  stageFinishTs: null,
  lastVideoKey: "",
  lines: [],
  finishTime: null,
  totalText: null,
  summary: "",
  eventsInstalled: false,
};

const xndPad = (n) => String(n).padStart(2, "0");
const xndClock = (d = new Date()) => `${xndPad(d.getHours())}:${xndPad(d.getMinutes())}:${xndPad(d.getSeconds())}`;
const xndDur = (ms) => {
  const s = Math.max(0, ms / 1000);
  return s >= 60 ? `${Math.floor(s / 60)}分${xndPad(Math.round(s % 60))}秒` : `${s.toFixed(1)}秒`;
};

function xndLogSave() {
  try {
    localStorage.setItem(LOG_STORAGE_KEY, JSON.stringify({
      lines: XND_LOG.lines.slice(-400),
      finish: XND_LOG.finishTime,
      total: XND_LOG.totalText,
      stageTotals: XND_LOG.stageTotals,
      lastVideoKey: XND_LOG.lastVideoKey,
      summary: XND_LOG.summary,
    }));
  } catch (_) {}
}

function xndLogRenderLine(item) {
  const body = document.querySelector('[data-role="log-body"]');
  if (!body) return;
  const line = document.createElement("div");
  line.className = "xnd-log-line" + (item.cls ? " " + item.cls : "");
  line.innerHTML = `<span class="t">${esc(item.t)}</span><span class="tag">${esc(item.tag)}</span><span class="msg">${esc(item.msg)}</span>${item.dur ? `<span class="dur">${esc(item.dur)}</span>` : ""}`;
  body.appendChild(line);
  body.scrollTop = body.scrollHeight;
  while (body.children.length > 400) body.firstElementChild.remove();
  const summary = document.querySelector('[data-role="log-summary"]');
  if (summary && item.summary !== false) summary.textContent = item.msg;
}

function xndLogAppend(tag, msg, cls = "", duration = "") {
  const item = { t: xndClock(), tag, msg, cls, dur: duration };
  XND_LOG.lines.push(item);
  if (XND_LOG.lines.length > 400) XND_LOG.lines.shift();
  XND_LOG.summary = msg;
  xndLogRenderLine(item);
  xndLogSave();
}

function xndLogRestore() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(LOG_STORAGE_KEY) || "null"); } catch (_) {}
  if (!saved || !Array.isArray(saved.lines)) return;
  XND_LOG.lines = saved.lines.slice(-400);
  XND_LOG.stageTotals = saved.stageTotals && typeof saved.stageTotals === "object" ? saved.stageTotals : Object.create(null);
  XND_LOG.finishTime = saved.finish || null;
  XND_LOG.totalText = saved.total || null;
  XND_LOG.lastVideoKey = saved.lastVideoKey || "";
  XND_LOG.summary = saved.summary || "";
  for (const item of XND_LOG.lines) xndLogRenderLine(item);
  xndLogRenderTotals(XND_LOG.finishTime, XND_LOG.totalText);
}

function xndLogFinishStage(nowMs) {
  if (XND_LOG.lastStageKey && XND_LOG.lastStageAt) {
    const now = Number.isFinite(nowMs) ? nowMs : Date.now();
    const elapsed = Math.max(0, now - XND_LOG.lastStageAt);
    const label = XND_LOG.lastStageLabel || XND_LOG.lastStageKey;
    XND_LOG.stageTotals[label] = (XND_LOG.stageTotals[label] || 0) + elapsed;
    xndLogAppend("阶段耗时", label, "done", xndDur(elapsed));
    XND_LOG.lastStageKey = "";
    XND_LOG.lastStageAt = 0;
  }
}

function xndLogRenderTotals(finishTime, totalMs) {
  const finishEl = document.querySelector('[data-role="log-finish"]');
  const totalEl = document.querySelector('[data-role="log-total"]');
  const stagesEl = document.querySelector('[data-role="log-stages"]');
  if (finishEl) finishEl.textContent = finishTime || "—";
  if (totalEl) totalEl.textContent = totalMs == null ? "—" : (typeof totalMs === "string" ? totalMs : xndDur(totalMs));
  if (stagesEl) {
    stagesEl.textContent = Object.entries(XND_LOG.stageTotals)
      .map(([k, v]) => `${k} ${xndDur(v)}`).join(" · ");
  }
  XND_LOG.finishTime = finishTime || null;
  XND_LOG.totalText = totalEl && totalEl.textContent !== "—" ? totalEl.textContent : null;
  xndLogSave();
}

function installRunLog() {
  const right = document.querySelector("#xnd-shell .m3td-col.right");
  if (!right || right.querySelector('[data-role="run-log"]')) return;
  const log = document.createElement("section");
  log.className = "xnd-run-log xnd-log-resizable";
  log.dataset.role = "run-log";
  log.innerHTML = `
    <div class="xnd-run-log-head">
      <span>${t("生成日志", "Generation log")}</span>
      <span class="xnd-log-summary" data-role="log-summary">${t("等待任务…", "Waiting…")}</span>
      <button type="button" data-action="log-clear" title="${t("清空日志", "Clear log")}">${t("清空", "Clear")}</button>
    </div>
    <div class="xnd-run-log-body" data-role="log-body"></div>
    <div class="xnd-run-log-foot">
      <span>${t("总耗时", "Total")}：<b data-role="log-total">—</b></span>
    </div>`;
  const resizer = document.createElement("div");
  resizer.className = "xnd-run-log-resizer";
  resizer.title = t("上下拖动调整日志高度", "Drag to resize log height");
  right.appendChild(log);
  right.appendChild(resizer);
  log.querySelector('[data-action="log-clear"]')?.addEventListener("click", () => {
    const body = log.querySelector('[data-role="log-body"]');
    if (body) body.innerHTML = "";
    XND_LOG.lines = [];
    XND_LOG.summary = "";
    XND_LOG.stageTotals = Object.create(null);
    XND_LOG.lastVideoKey = "";
    const summary = log.querySelector('[data-role="log-summary"]');
    if (summary) summary.textContent = t("等待任务…", "Waiting…");
    xndLogRenderTotals(null, null);
  });
  // 重开导演台窗口时恢复本轮日志与汇总，避免服务状态/耗时明细被清空
  xndLogRestore();
  resizer.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startH = log.getBoundingClientRect().height;
    const onMove = (ev) => {
      const next = Math.max(110, Math.min(520, startH + startY - ev.clientY));
      right.style.setProperty("--xnd-log-h", Math.round(next) + "px");
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  });
  if (!XND_LOG.eventsInstalled) {
    XND_LOG.eventsInstalled = true;
    api.addEventListener("execution_start", () => {
      XND_LOG.start = Date.now();
      XND_LOG.lastStageKey = "";
      XND_LOG.lastStageAt = 0;
      XND_LOG.stageTotals = Object.create(null);
      XND_LOG.lines = [];
      XND_LOG.summary = "";
      XND_LOG.finishTime = null;
      XND_LOG.totalText = null;
      const body = document.querySelector('[data-role="log-body"]');
      if (body) body.innerHTML = "";
      xndLogRenderTotals(null, null);
      xndLogAppend("开始", t("任务开始执行", "Generation started"), "done");
    });
    // v0.46.2：生成日志改由 /stage-events 轮询单一通道驱动（不再订阅
    // minimax_h3_timeline_progress WS，避免与轮询双通道重复渲染）。
    // 此前只靠 WS：页面没开着或 WS 断链时日志永远停在旧状态，localStorage
    // 还会把「半截残片」当永久记录（用户看到只生成 1/3 段、没有生成时间）。
    // 日志相关的每类载荷（push_stage / SegmentProgress / info）本就同时写入
    // stage_state 事件环并带单调 seq + ts，按 seq 去重即可：开屏重放环内
    // 历史（按 ts 精确还原阶段耗时），此后每 2 秒拉差量补漏。
    const xndStageApply = (d) => {
      if (!d || typeof d !== "object") return;
      const seq = Number(d.seq);
      if (!Number.isFinite(seq) || seq <= XND_LOG.stageSeq) return;
      XND_LOG.stageSeq = seq;
      const ts = Number(d.ts);
      const atMs = Number.isFinite(ts) && ts > 0 ? ts * 1000 : Date.now();
      const label = String(d.stage_label || d.stage || d.phase || "阶段");
      const seg = d.segment ? `第 ${d.segment}/${d.segment_total || "?"} 段 · ` : "";
      const key = `${d.segment || 0}/${d.segment_total || 0}/${d.stage || d.phase || ""}`;
      // 注意：finish 载荷同时带 stage="done"（后端补齐的字段），必须先判完成，
      // 否则会被 stage 分支抢先吃掉，完成时间/总耗时永远写不上。
      if (d.phase === "done" || d.phase === "finish" || d.stage === "done") {
        xndLogFinishStage(atMs);
        XND_LOG.stageFinishTs = Number.isFinite(ts) && ts > 0 ? ts : null;
        xndLogAppend("完成", seg + label, "done");
      } else if (d.phase === "stage" || d.stage) {
        if (key !== XND_LOG.lastStageKey) {
          xndLogFinishStage(atMs);
          XND_LOG.lastStageKey = key;
          XND_LOG.lastStageAt = atMs;
          XND_LOG.lastStageLabel = seg + label;
          xndLogAppend("阶段", XND_LOG.lastStageLabel + (d.engine ? `（${d.engine}）` : ""));
        }
      }
    };
    let xndPollStarted = false;
    const xndStartPoll = () => {
      if (xndPollStarted) return;
      xndPollStarted = true;
      setInterval(async () => {
        try {
          const r = await fetch("/xiaoneng-director/stage-events?after=" + XND_LOG.stageSeq, { cache: "no-store" });
          if (!r.ok) return;
          const j = await r.json();
          const evs = Array.isArray(j && j.events) ? j.events : [];
          for (const ev of evs) xndStageApply(ev);
        } catch (_) { /* 端点缺失或网络抖动：下一轮继续 */ }
      }, 2000);
    };
    (async () => {
      // 开屏重放：把环内最近事件按顺序重演一遍（端点单次最多 120 条，分页拉完）。
      let after = -1;
      const collected = [];
      for (let i = 0; i < 10; i += 1) {
        let evs = [];
        try {
          const r = await fetch("/xiaoneng-director/stage-events?after=" + after, { cache: "no-store" });
          if (!r.ok) return xndStartPoll();
          evs = (await r.json()).events || [];
        } catch (_) { return xndStartPoll(); }
        if (!evs.length) break;
        collected.push(...evs);
        after = Number(evs[evs.length - 1] && evs[evs.length - 1].seq) || after;
        if (evs.length < 120) break;
      }
      const hasStage = collected.some((e) => e && (e.phase === "stage" || e.stage || e.phase === "finish" || e.phase === "done"));
      if (hasStage) {
        // 环里有真实阶段事件 → 以环为准重建日志（取代 localStorage 残片）。
        const body = document.querySelector('[data-role="log-body"]');
        if (body) body.innerHTML = "";
        XND_LOG.lines = [];
        XND_LOG.stageTotals = Object.create(null);
        XND_LOG.summary = "";
        XND_LOG.finishTime = null;
        XND_LOG.totalText = null;
        XND_LOG.lastStageKey = "";
        XND_LOG.lastStageAt = 0;
        XND_LOG.stageSeq = -1;
        XND_LOG.stageFinishTs = null;
        let firstTs = null;
        let prevTs = null;
        for (const ev of collected) {
          const ts = Number(ev && ev.ts);
          if (Number.isFinite(ts) && ts > 0) {
            if (prevTs != null && ts - prevTs > 90) {
              // 断档超过 90 秒视为新一轮任务：结掉上一阶段并加分隔线。
              xndLogFinishStage(ts * 1000);
              XND_LOG.lastStageKey = "";
              xndLogAppend("分隔", "──────── 新一轮任务 ────────");
            }
            if (firstTs == null) firstTs = ts;
            prevTs = ts;
          }
          xndStageApply(ev);
        }
        if (XND_LOG.stageFinishTs != null && firstTs != null) {
          xndLogRenderTotals(xndClock(new Date(XND_LOG.stageFinishTs * 1000)), Math.max(0, (XND_LOG.stageFinishTs - firstTs) * 1000));
        } else {
          xndLogRenderTotals(null, null);
        }
      }
      xndStartPoll();
    })();
    api.addEventListener("execution_error", (event) => {
      xndLogFinishStage();
      const message = event?.detail?.exception_message || event?.detail?.message || "执行出错";
      xndLogAppend("错误", String(message), "err");
      xndShowError(String(message));
    });
    // 任务被 /interrupt 中断（顶栏「停止」或关闭弹窗里的「停止任务并关闭」）：
    // ComfyUI 会广播 execution_interrupted，必须收尾，否则前端会一直等到超时。
    api.addEventListener("execution_interrupted", (event) => {
      xndLogFinishStage();
      const detail = event?.detail || {};
      const where = detail.node_type ? `${detail.node_type}${detail.node_id ? ` #${detail.node_id}` : ""}` : "";
      xndLogAppend("中断", t("任务已被停止", "Task was stopped") + (where ? `（${where}）` : ""), "err");
      XND_QUEUE.running = 0;
      XND_QUEUE.pending = 0;
      XND_QUEUE.busy = false;
      xndGlobalSetBusy(false);
      xndPollQueue();
    });
    // 任务正常结束 → 释放全局运行锁（顶栏运行键恢复可用）
    api.addEventListener("execution_success", () => {
      xndGlobalSetBusy(false);
      xndPollQueue();
    });
    api.addEventListener("executed", () => {
      // 等待成片轮询确认后统一写完成汇总
    });
  }
}

// v0.44.27：只有导演台成片节点的视频输出才当作「成片」自动送入素材视频栏；
// 插帧放大自己的输出不得被当成成片回灌（否则会和生成结果栏串栏）。
const XND_FINAL_VIDEO_NODE_TYPES = ["MiniMaxH3TimelinePlanner", "MiniMaxH3TimelineDirector", "MiniMaxH3DirectorSaveVideo"];

function xndHistoryPromptTypes(item) {
  const promptRaw = item?.prompt;
  const prompt = Array.isArray(promptRaw) ? (promptRaw[2] || {}) : (promptRaw || {});
  return Object.values(prompt || {}).map((n) => n?.class_type).filter(Boolean);
}

async function xndLatestHistoryVideo() {
  try {
    // 取足够多的历史：成片可能在几十条之前（ComfyUI 默认只保留最近若干条）
    const resp = await fetch("/history?max_items=64");
    if (!resp.ok) return null;
    const history = await resp.json();
    const items = Object.entries(history || {}).sort((a, b) => {
      const ta = a[1]?.status?.execution_start || a[1]?.status?.execution_end || 0;
      const tb = b[1]?.status?.execution_start || b[1]?.status?.execution_end || 0;
      return tb - ta;
    });
    for (const [promptId, item] of items) {
      if (!xndHistoryPromptTypes(item).some((type) => XND_FINAL_VIDEO_NODE_TYPES.includes(type))) continue;
      for (const outputs of Object.values(item?.outputs || {})) {
        for (const field of ["gifs", "images", "video", "videos"]) {
          const list = outputs?.[field];
          if (!Array.isArray(list)) continue;
          for (const entry of list) {
            const fn = String(entry?.filename || "");
            if (/\.(mp4|webm|mov|mkv)$/i.test(fn)) {
              return { entry, promptId, executionStart: item?.status?.execution_start || 0 };
            }
          }
        }
      }
    }
  } catch (_) { /* ignore */ }
  return null;
}

/* ── 成片加载的三级兜底 ──────────────────────────────────────────────
   ① /history：本次会话刚生成的成片（权威）
   ② localStorage：本机记住的最后一个成片（浏览器级记忆）
   ③ 后端扫输出目录：/history 只存在内存，服务端重启即清空，
      成片文件却还在输出目录里 —— 这一级保证重启后照样能载入。
   ────────────────────────────────────────────────────────────────── */
const FINAL_VIDEO_MEMORY_KEY = "xnd.finalVideo.v1";

function xndRememberFinalVideo(entry) {
  try {
    localStorage.setItem(FINAL_VIDEO_MEMORY_KEY, JSON.stringify({
      filename: entry?.filename || "",
      subfolder: entry?.subfolder || "",
      type: entry?.type || "output",
      ts: Date.now(),
    }));
  } catch (_) { /* ignore */ }
}

function xndRecalledFinalVideo() {
  try {
    const raw = JSON.parse(localStorage.getItem(FINAL_VIDEO_MEMORY_KEY) || "null");
    if (raw && raw.filename) return raw;
  } catch (_) { /* ignore */ }
  return null;
}

/** 后端扫盘：输出目录里最新的视频（跨重启可用） */
async function xndLatestOutputVideo() {
  try {
    // 排除已登记的插帧放大产物，优先取已登记的导演台成片，避免重启后扫盘串栏
    const readKeys = (key) => {
      try { return (JSON.parse(localStorage.getItem(key) || "[]") || []).filter((s) => typeof s === "string"); }
      catch (_) { return []; }
    };
    const params = new URLSearchParams();
    const exclude = readKeys("xnd.gen.enhanceOutputs.v1");
    const prefer = readKeys("xnd.gen.finalVideos.v1");
    if (exclude.length) params.set("exclude", exclude.join(","));
    if (prefer.length) params.set("prefer", prefer.join(","));
    const qs = params.toString();
    const resp = await fetch("/minimax_h3_timeline/latest_video" + (qs ? "?" + qs : ""), { cache: "no-store" });
    if (!resp.ok) return null;
    const data = await resp.json();
    if (!data || !data.filename) return null;
    return { entry: data, promptId: "", executionStart: 0 };
  } catch (_) {
    return null;
  }
}

/** 依次尝试三个来源，返回第一个可用成片 */
async function xndResolveFinalVideo() {
  const fromHistory = await xndLatestHistoryVideo();
  if (fromHistory) return fromHistory;
  const recalled = xndRecalledFinalVideo();
  if (recalled) return { entry: recalled, promptId: "", executionStart: 0 };
  return await xndLatestOutputVideo();
}

/**
 * 成片预览的加载态 / 失败重试：给 .m3td-final-video 挂遮罩。
 * 加载中显示转圈提示；加载失败显示「预览加载失败 + 重试」按钮（重试 = v.load()）。
 */
function installFinalVideoOverlay(ui) {
  const video = ui?.root?.querySelector(".m3td-final-video");
  if (!video) return;
  hookVideoOverlayEvents(video);
  // showFinalVideo 被包一层：每次推片后同步遮罩状态（video 元素可能被面板重绘替换）
  if (!ui.__xndShowFinalWrapped) {
    const origShow = ui.showFinalVideo?.bind(ui);
    if (!origShow) return;
    ui.__xndShowFinalWrapped = true;
    ui.showFinalVideo = (entry, options) => {
      // 独立工作台打开时只载入成片画面，绝不自动播放（用户点播放器 ▶ 再播）
      const r = origShow(entry, Object.assign({}, options, { autoplay: false }));
      try {
        const v = ui.root?.querySelector(".m3td-final-video");
        if (v) {
          hookVideoOverlayEvents(v);
          if (v.src && v.readyState < 3) setVideoOverlay(v, "loading");
        }
      } catch (_) { /* ignore */ }
      return r;
    };
  }
}

function installFinalVideoAutoLoad(ui) {
  let checking = false;
  const check = async (force = false) => {
    if (checking) return;
    checking = true;
    try {
      const found = await xndResolveFinalVideo();
      if (!found) return;
      const key = `${found.promptId}|${found.entry.filename}|${found.entry.subfolder || ""}`;
      const videoEl = ui.root?.querySelector(".m3td-final-video");
      const alreadyLogged = !force && key === XND_LOG.lastVideoKey;
      if (alreadyLogged && videoEl?.getAttribute("src")) return;
      XND_LOG.lastVideoKey = key;
      const entry = found.entry;
      xndRememberFinalVideo(entry);
      pushSourceVideo({
        filename: entry.filename,
        subfolder: entry.subfolder || "",
        type: entry.type || "output",
      });
      if (typeof ui.showFinalVideo === "function") {
        ui.showFinalVideo(entry);
      } else {
        const video = ui.root?.querySelector(".m3td-final-video");
        const empty = ui.root?.querySelector(".m3td-final-empty");
        const url = `/view?filename=${encodeURIComponent(entry.filename)}&subfolder=${encodeURIComponent(entry.subfolder || "")}&type=${encodeURIComponent(entry.type || "output")}`;
        if (video) {
          hookVideoOverlayEvents(video);
          video.src = url;
          video.style.display = "block";
          if (video.readyState < 3) setVideoOverlay(video, "loading");
        }
        if (empty) empty.style.display = "none";
      }
      if (!alreadyLogged) {
        const meta = entry.metadata || {};
        const info = [entry.filename, meta.width && meta.height ? `${meta.width}×${meta.height}` : "", meta.duration ? `${Number(meta.duration).toFixed(1)}s` : ""].filter(Boolean).join(" · ");
        const finish = new Date();
        const start = XND_LOG.start || (found.executionStart ? found.executionStart * 1000 : null);
        const totalMs = start ? finish.getTime() - start : null;
        xndLogFinishStage();
        xndLogAppend("成片", info, "done", totalMs != null ? xndDur(totalMs) : "");
        xndLogRenderTotals(xndClock(finish), totalMs);
      } else {
        xndLogSave();
      }
    } finally {
      checking = false;
    }
  };
  if (!ui.__xndFinalPoller) {
    ui.__xndFinalPoller = setInterval(() => check(false), 2500);
    check(false);
  }
}

/**
 * 百万像素控件：禁止手动输入，改为下拉选择 H3 官方 14 档（与故事看板 #mpSel 同源）。
 * 保留 data-field="megapixels"，原版 root 的 input 事件委托与状态联动照常生效。
 */
const XND_MP_CHOICES = ["0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "0.98", "1", "1.2", "1.5", "1.8", "2"];

function replaceMegapixelsWithSelect(ui) {
  const root = ui?.root;
  if (!root) return;
  const input = root.querySelector('[data-field="megapixels"]');
  if (!input) return;
  const nearest = (v) => XND_MP_CHOICES.reduce(
    (best, c) => Math.abs(Number(c) - v) < Math.abs(Number(best) - v) ? c : best, "0.4");
  const isCustom = (v) => typeof v === "string" && (v.startsWith("自定义") || v === "Custom");

  let select = input;
  if (input.tagName !== "SELECT") {
    select = document.createElement("select");
    select.dataset.field = "megapixels";
    select.className = input.className || "";
    select.title = t("像素总量预算（H3 官方 0.2–2.0 MP 共 14 档，仅可选择）", "Pixel budget (H3 official 0.2–2.0 MP, 14 presets)");
    for (const v of XND_MP_CHOICES) {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v === "1" ? "1.0" : (v === "2" ? "2.0" : v);
      select.appendChild(opt);
    }
    const cur = Number(input.value);
    const snapped = input.value !== "" && Number.isFinite(cur) ? nearest(cur) : "0.4";
    select.value = snapped;
    input.replaceWith(select);

    // 旧工作流数值超出 H3 官方 14 档时，规整内部状态并重算 W/H
    if (Math.abs(cur - Number(snapped)) > 1e-6 && ui.state?.resolution) {
      ui.state.resolution.megapixels = Number(snapped);
      if (isCustom(ui.state.resolution.aspectRatio)) ui.syncResolutionInputs?.();
      else ui.applyResolutionSelector?.(null, Number(snapped));
    }
    // 导演包导入/状态恢复出现范围外值时，下拉仍显示最近合法档位
    const origSync = ui.syncResolutionInputs?.bind(ui);
    if (origSync) {
      ui.syncResolutionInputs = function (...args) {
        origSync(...args);
        const mp = Number(this.state?.resolution?.megapixels ?? 0.4);
        const label = nearest(Number.isFinite(mp) ? mp : 0.4);
        if (select.value !== label) select.value = label;
      };
    }
  }
  // select 变更会触发原版 root 的 input 委托；此处仅做范围兜底
  select.addEventListener("change", () => {
    const val = Number(select.value);
    if (!XND_MP_CHOICES.includes(select.value) || !Number.isFinite(val)) {
      select.value = "0.4";
      return;
    }
    if (ui.state?.resolution && Number(ui.state.resolution.megapixels) !== val) {
      if (isCustom(ui.state.resolution.aspectRatio)) {
        ui.state.resolution.megapixels = val;
        ui.syncResolutionInputs?.();
      } else ui.applyResolutionSelector?.(null, val);
      ui.sync?.(false);
    }
  });
}

/**
 * 面板被搬进工作台后，它的 DOM 宿主会变成 .xnd-main（或 body）。面板的节点布局逻辑
 * 仍可能给这个宿主写入 width/min-width/height !important 的内联样式，把整个工作台钉成节点宽度。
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
      if (el !== document.body) {
        for (const prop of ["overflow", "pointer-events"]) {
          if (el.style.getPropertyValue(prop)) { el.style.removeProperty(prop); touched = true; }
        }
      }
      if (touched) el.classList.add("xnd-main-host");
    } catch (_) {}
  }
}

/**
 * ComfyUI 的节点布局会在面板挂载**之后**异步给宿主写上 width/min-width（节点尺寸，
 * 实测 840px，带 !important），把整个工作台钉成节点宽度、右侧留一大片空白。
 * 样式表里的 !important 压不过带 !important 的内联值，只能靠这里定期把内联尺寸摘掉。
 */
function xndPinMainWidth(main) {
  if (!main) return;
  try {
    for (const prop of ["width", "min-width"]) {
      const v = main.style.getPropertyValue(prop);
      if (v && v !== "auto" && v !== "100%") main.style.removeProperty(prop);
    }
    if (getComputedStyle(main).width !== "100%") main.style.removeProperty("width");
  } catch (_) { /* ignore */ }
}

function mount(ui) {
  const shell = buildShell();
  const main = shell.querySelector('[data-role="main"]');
  if (!main) return;
  // 单实例铁律：主区只允许存在当前选中的这一套导演台面板；
  // 任何历史残留（启动竞态生成的空白节点面板等）立即移除，避免两套界面上下堆叠。
  mountedUI = ui;
  for (const old of Array.from(main.querySelectorAll(":scope > .m3td, :scope > .xnd-wait"))) {
    if (old !== ui.root) old.remove();
  }
  if (ui.root.parentElement !== main) {
    main.appendChild(ui.root);
    ui.root.classList.add("m3td-standalone");
  }
  enforceSingleDirector(findDirectorNode());
  releaseHostSizing(main);
  try {
    restructure(ui.root);
    installAssetSearch(ui.root);
    moveGlobalStatus(ui.root, shell);
    replaceMegapixelsWithSelect(ui);
    patchGuideBehavior(ui);
    addFullscreenButton(ui);
    addRunButton(ui);
    enhancePromptEditors(ui);
    installRunLog();
    installFinalVideoOverlay(ui);
    installFinalVideoAutoLoad(ui);
    applyPersistedControlMode(findDirectorNode() || null);
    window.__xndBuild = {
      ok: true,
      workspaces: ui.root.querySelectorAll(":scope > .xnd-workspace").length,
      panels: main.querySelectorAll(":scope > .m3td.m3td-standalone").length,
    };
  } catch (err) {
    window.__xndBuild = { ok: false, error: String(err && err.stack || err) };
    console.warn("[XiaonengDirector] restructure failed", err);
  }
  mountedUI = ui;
  installRepairObserver(main, ui.root);
  try { window.parent?.postMessage?.({ type: "xiaoneng_director_ready" }, "*"); } catch (_) {}
  try { sessionStorage.setItem("xnd.standalone", "1"); } catch (_) {}
}

/**
 * 运行期自愈：生成过程中 ComfyUI 的节点重绘 / 布局同步可能把面板根节点移出
 * .xnd-main，或写入 display:none !important / height:0px !important 等内联样式，
 * 导致顶栏仍在、工作台内容突然全部消失。这里检测并即时恢复挂载与三栏结构。
 */
function repairMount() {
  const shell = document.getElementById(SHELL_ID);
  const main = shell?.querySelector('[data-role="main"]');
  const ui = mountedUI;
  if (!main || !ui?.root) return;
  let changed = false;
  for (const old of Array.from(main.querySelectorAll(":scope > .m3td, :scope > .xnd-wait"))) {
    if (old !== ui.root) { old.remove(); changed = true; }
  }
  if (ui.root.parentElement !== main) { main.appendChild(ui.root); changed = true; }
  enforceSingleDirector(findDirectorNode());
  // 每轮自愈都把 ComfyUI 写回的内联尺寸摘掉，保证主区始终撑满窗口
  xndPinMainWidth(main);
  if (main.hidden) { main.hidden = false; changed = true; }
  for (const el of [main, ui.root]) {
    const st = el.style;
    if (["none", "0px", "hidden"].includes(st.getPropertyValue("display")) ||
        st.getPropertyValue("height") === "0px" ||
        st.getPropertyValue("opacity") === "0" ||
        st.getPropertyValue("visibility") === "hidden") {
      for (const prop of ["display", "height", "min-height", "max-height", "pointer-events", "opacity", "visibility"]) st.removeProperty(prop);
      changed = true;
    }
  }
  if (!ui.root.querySelector(":scope > .xnd-workspace")) {
    try {
      restructure(ui.root);
      installAssetSearch(ui.root);
      moveGlobalStatus(ui.root, shell);
      replaceMegapixelsWithSelect(ui);
      patchGuideBehavior(ui);
      addFullscreenButton(ui);
      addRunButton(ui);
      enhancePromptEditors(ui);
      installRunLog();
      installFinalVideoOverlay(ui);
      installFinalVideoAutoLoad(ui);
      changed = true;
    } catch (err) { console.warn("[XiaonengDirector] repairMount failed", err); }
  } else {
    // 结构还在，但状态条可能被面板重绘冲回工具条 → 每次自愈都搬回顶栏
    moveGlobalStatus(ui.root, shell);
  }
  if (changed) releaseHostSizing(main);
}

function installRepairObserver(main, root) {
  if (main.__xndRepairObserver) main.__xndRepairObserver.disconnect();
  let repairing = false, pending = false;
  const obs = new MutationObserver(() => {
    if (repairing || pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      if (root.parentElement !== main || root.hidden || root.style.display === "none" ||
          root.style.opacity === "0" || root.style.visibility === "hidden" ||
          !root.querySelector(":scope > .xnd-workspace")) {
        repairing = true;
        try { repairMount(); } finally { repairing = false; }
      }
    });
  });
  obs.observe(main, { childList: true });
  obs.observe(root, { attributes: true, attributeFilter: ["style", "hidden", "class"] });
  main.__xndRepairObserver = obs;
}

function watchLoop() {
  enforceSingleDirector();
  const node = findDirectorNode();
  const ui = node?.__m3td;
  if (ui?.root && ui !== mountedUI) mount(ui);
  else repairMount();
  setTimeout(watchLoop, 500);
}

const standaloneRequested = isRequested();

app.registerExtension({
  name: "Xiaoneng.Director.Standalone",
  async setup() {
    if (!standaloneRequested) return;
    window.__xndBootAt = Date.now();
    buildShell();
    const boot = () => {
      if (!app.graph) { setTimeout(boot, 200); return; }
      fillBlankPlannerModels();
      for (const delay of [0, 300, 1000, 2500]) setTimeout(watchTick, delay);
      setTimeout(watchLoop, 3000);
      // v0.44.16：独立模式不再干等用户手动打开工作流 —— 浏览器新配置里
      // localStorage 没有已存工作流时图上没有导演台节点，启动画面会一直转。
      // 6 秒后仍无导演台节点就载入随包工作流（/xiaoneng-director-workflow），
      // watchLoop 随即挂载面板并发出 ready 消息收起启动画面。
      setTimeout(() => {
        try {
          const hasPlanner = (app.graph?.nodes || []).some((n) =>
            /TimelinePlanner|TimelineDirector/.test(String(n && n.type || "")));
          if (hasPlanner) return;
          fetch("/xiaoneng-director-workflow", { cache: "no-store" })
            .then((r) => (r.ok ? r.json() : null))
            .then((wf) => {
              if (!wf || !app.graph) return;
              const still = (app.graph.nodes || []).some((n) =>
                /TimelinePlanner|TimelineDirector/.test(String(n && n.type || "")));
              if (!still) {
                app.loadGraphData(wf);
                setTimeout(fillBlankPlannerModels, 300);
              }
            })
            .catch(() => {});
        } catch (_) { /* 自动载入失败不影响手动打开工作流 */ }
      }, 6000);
    };
    boot();
  },
});

let __xndModelDefaultsPromise = null;
/** 修复已保存工作流里空模型下拉：ComfyUI 会在提交时校验失败，表现为「点运行没反应」。 */
async function fillBlankPlannerModels() {
  try {
    const graph = app.graph;
    const node = (graph?.nodes || []).find((n) => n?.type === "MiniMaxH3TimelinePlanner");
    if (!node || !(node.widgets || []).length) return;
    const keys = ["unet_name", "clip_name", "video_vae_name", "audio_vae_name"];
    const blanks = (node.widgets || []).filter((w) => keys.includes(w?.name) && (w.value === "" || w.value == null));
    if (!blanks.length) return;
    if (!__xndModelDefaultsPromise) {
      __xndModelDefaultsPromise = fetch("/object_info/MiniMaxH3TimelinePlanner", { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : null))
        .then((o) => o?.MiniMaxH3TimelinePlanner?.input?.required || {});
    }
    const req = await __xndModelDefaultsPromise;
    let changed = false;
    for (const w of blanks) {
      const def = req[w.name]?.[1]?.default;
      if (def) { w.value = def; w.callback?.(def); changed = true; }
    }
    if (!changed) return;
    node.setDirtyCanvas?.(true, true);
  } catch (_) { /* 自动补齐失败不阻断加载 */ }
}

function watchTick() {
  fillBlankPlannerModels();
  const node = ensureDirectorNode();
  const ui = node?.__m3td;
  if (ui?.root) mount(ui);
}

window.__xiaonengDirector = {
  enter: () => { try { sessionStorage.setItem("xnd.standalone", "1"); } catch (_) {} location.href = "/?xiaoneng_director=1"; },
  // embed=1（父页 iframe 覆盖层）时退出改为通知父页隐藏覆盖层：不导航 → 不触发 beforeunload。
  exit: () => {
    try { sessionStorage.removeItem("xnd.standalone"); } catch (_) {}
    if (new URLSearchParams(location.search).get("embed") === "1") {
      try { parent.postMessage({ type: "xnd-exit" }, "*"); } catch (_) {}
      return;
    }
    location.href = "/";
  },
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
