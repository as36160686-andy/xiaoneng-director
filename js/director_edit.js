// 小能导演台 · 视频剪辑模块（v0.45.0）
// ------------------------------------------------------------------
// UI 与项目原版完全同构：外壳浮层几何、头部条（.xnd-gen-head / .xnd-gen-subtabs /
// .xnd-gen-spacer / .xnd-gen-status）、按钮（.xnd-btn）、输入控件样式全部复用
// director_generation.js 的原始类与变量，不再自带任何独立配色。
// 交互体系对照剪映（CapCut）：
//   · 时间线缩放（Ctrl+滚轮）+ 横向滚动，轨道标签吸附固定
//   · 播放头分割片段（✂ / S 键），撤销重做（Ctrl+Z / Ctrl+Y）
//   · 拖拽磁吸：裁剪/字幕调时长吸附相邻边界与播放头
//   · 快捷键：空格播放停、S 分割、Del 删除、←→ 移播放头、+/- 缩放
//   · 每片段音量滑杆（预览实时生效，导出 amix/acrossfade 混音）
//   · 视频轨胶片条 + 悬停刮擦；音频轨波形；字幕块内联输入（双击编辑）
//   · 24 种转场（预览双视频层实时合成 + 导出 xfade/acrossfade）
//   · 时间线按项目持久化（localStorage）
// 后端接口见 director_edit_api.py。
const EDIT_STYLE_ID = "xnd-edit-style";
const EDIT_PANEL_ID = "xnd-edit-panel";
const TL_STORAGE_KEY = "xnd.edit.timeline.v1";
const PROJECT_ACTIVE_KEY = "xnd.project.active.v1";

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function fmtSize(bytes) {
  const n = Number(bytes) || 0;
  if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + " MB";
  if (n >= 1024) return (n / 1024).toFixed(0) + " KB";
  return n + " B";
}

function fmtSec(s) {
  const n = Math.max(0, Number(s) || 0);
  return `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}.${String(Math.round((n % 1) * 10))}`;
}

/** 解析 SRT 文本为 [{start,end,text}] */
function parseSrt(text) {
  const cues = [];
  const blocks = String(text || "").replace(/\r/g, "").split(/\n\s*\n/);
  for (const block of blocks) {
    const lines = block.split("\n").filter((l) => l.trim() !== "");
    if (lines.length < 2) continue;
    const timeLine = lines.find((l) => l.includes("-->"));
    if (!timeLine) continue;
    const m = timeLine.match(/([\d:,]+)\s*-->\s*([\d:,]+)/);
    if (!m) continue;
    const toSec = (t) => t.split(":").reduce((a, b) => a * 60 + parseFloat(b.replace(",", ".")), 0);
    const start = toSec(m[1]);
    const end = toSec(m[2]);
    const idx = lines.indexOf(timeLine);
    const body = lines.slice(idx + 1).join("\n");
    if (body.trim()) cues.push({ start, end, text: body });
  }
  return cues.sort((a, b) => a.start - b.start);
}

const FILTERS = {
  none: { zh: "无", css: "", vignette: false },
  bw: { zh: "黑白", css: "grayscale(1)", vignette: false },
  sepia: { zh: "旧照", css: "sepia(.8) contrast(1.05)", vignette: false },
  vivid: { zh: "浓艳", css: "saturate(1.4) contrast(1.1)", vignette: false },
  night: { zh: "夜戏", css: "brightness(.92) saturate(.8)", vignette: false },
  hk_film: { zh: "港式电影", css: "contrast(1.14) saturate(1.24) sepia(.12) hue-rotate(-6deg)", vignette: true },
  shaw: { zh: "邵氏电影", css: "contrast(1.22) saturate(1.38) sepia(.28) brightness(1.02)", vignette: true },
  wong: { zh: "王家卫电影", css: "contrast(1.18) saturate(1.32) brightness(.88) sepia(.18) hue-rotate(18deg)", vignette: true },
  zhang: { zh: "张艺谋电影", css: "contrast(1.2) saturate(1.55) sepia(.1) brightness(1.03)", vignette: false },
  film_retro: { zh: "胶片复古", css: "sepia(.35) contrast(.92) saturate(.85) brightness(1.04)", vignette: true },
  teal_orange: { zh: "青橙电影", css: "contrast(1.12) saturate(1.22) sepia(.16) hue-rotate(-12deg)", vignette: true },
  noir: { zh: "黑色电影", css: "grayscale(1) contrast(1.45) brightness(.88)", vignette: true },
  cyber: { zh: "赛博朋克", css: "contrast(1.22) saturate(1.55) hue-rotate(28deg) brightness(.94)", vignette: true },
  jp_fresh: { zh: "日系清新", css: "brightness(1.1) contrast(.9) saturate(.92) sepia(.08)", vignette: false },
  western: { zh: "美式西部", css: "sepia(.48) contrast(1.12) saturate(1.1) brightness(1.02)", vignette: true },
  suspense: { zh: "冷调悬疑", css: "brightness(.86) contrast(1.2) saturate(.78) hue-rotate(-18deg)", vignette: true },
  dream: { zh: "柔光梦境", css: "contrast(.88) saturate(1.08) brightness(1.08) sepia(.1)", vignette: false },
};

// 转场默认时长（秒）：旧版 0.5~0.6s 太快，视觉上几乎看不到转场
const TRANS_DEFAULT_D = 1.5;
const TRANS_DEFAULT_DELAY = 0;

// 转场预设：value 与 ffmpeg xfade transition 同名；预览用 CSS 近似合成
const TRANSITIONS = [
  ["none", "无（硬切）"], ["fade", "交叉溶解"], ["dissolve", "噪点溶解"],
  ["wipeleft", "左擦除"], ["wiperight", "右擦除"], ["wipeup", "上擦除"], ["wipedown", "下擦除"],
  ["slideleft", "左滑入"], ["slideright", "右滑入"], ["slideup", "上滑入"], ["slidedown", "下滑入"],
  ["circleopen", "圆形展开"], ["circleclose", "圆形收合"], ["pixelize", "像素化"], ["radial", "径向模糊"],
  ["smoothleft", "平滑左"], ["smoothright", "平滑右"], ["fadewhite", "白闪"], ["fadeblack", "黑闪"],
  ["hblur", "水平模糊"], ["wipetl", "左上擦"], ["wipetr", "右上擦"], ["wipebl", "左下擦"], ["wipebr", "右下擦"],
];

function installStyle() {
  if (document.getElementById(EDIT_STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = EDIT_STYLE_ID;
  // 只补原版没有的部分；头部/按钮/状态/输入全部复用原版类
  style.textContent = `
    #xnd-shell[data-mode="edit"] .xnd-gen { display:none !important; }
    #xnd-shell:not([data-mode="edit"]) .xnd-edit { display:none !important; }
    /* 外壳浮层几何与 .xnd-gen 完全一致 */
    #xnd-shell .xnd-edit { position:absolute; left:0; right:0; top:46px; bottom:0; z-index:12;
      min-height:0; width:100%; display:flex; flex-direction:column; gap:10px; padding:10px 12px; color:var(--xt); }
    /* 输入控件样式复制原版 .xnd-gen-form 的 input/select 规则 */
    #xnd-shell .xnd-edit select,
    #xnd-shell .xnd-edit input[type="text"],
    #xnd-shell .xnd-edit input[type="number"] { padding:4px 8px; border:1px solid var(--xl2);
      border-radius:6px; background:var(--xb3); color:var(--xt); font:inherit; outline:none; }
    #xnd-shell .xnd-edit select:focus,
    #xnd-shell .xnd-edit input:focus { border-color:var(--xnd-cyan); }
    #xnd-shell .xnd-edit label { display:flex; align-items:center; gap:5px; font-size:11px; color:var(--xm); }
    .xnd-edit-body { flex:1 1 0; min-height:0; display:flex; gap:10px; }
    .xnd-edit-lib { flex:none; width:212px; min-height:0; overflow-y:auto; display:flex; flex-direction:column; gap:5px;
      border:1px solid var(--xl); border-radius:10px; padding:7px; background:var(--xb2); box-shadow:var(--xshadow); }
    .xnd-edit-item { display:flex; align-items:center; gap:6px; padding:6px 7px; border:1px solid var(--xl);
      border-radius:8px; background:var(--xbtn); }
    .xnd-edit-item .nm { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
      font-size:11px; color:var(--xt); cursor:pointer; }
    .xnd-edit-item .nm:hover { color:var(--xnd-cyan); }
    .xnd-edit-item .add, .xnd-edit-item .del { flex:none; border:0; background:transparent; color:var(--xm);
      cursor:pointer; font-size:11px; padding:0 2px; }
    .xnd-edit-item .add:hover { color:var(--xnd-cyan); }
    .xnd-edit-item .del:hover { color:#ff7c8a; }
    #xnd-shell[data-theme="light"] .xnd-edit-item .del:hover { color:#c22f45; }
    .xnd-edit-empty { margin:auto; text-align:center; font-size:11px; color:var(--xm); padding:14px; line-height:1.8; }
    /* v0.44.14：素材库顶部工具条（全选 + 删除选中）与行内勾选框 */
    .xnd-edit-libbar { flex:none; display:flex; align-items:center; gap:7px; padding:2px 2px 7px;
      border-bottom:1px solid var(--xl); margin-bottom:2px; }
    .xnd-edit-libbar input[type="checkbox"], .xnd-edit-item input[type="checkbox"] { flex:none;
      accent-color:var(--xnd-cyan); cursor:pointer; }
    .xnd-edit-delsel { flex:1 1 auto; font-size:11px; padding:3px 8px; }
    .xnd-edit-main { flex:1 1 0; min-width:0; min-height:0; display:flex; flex-direction:column; gap:10px; }
    .xnd-edit-stage { flex:1 1 0; min-height:0; position:relative; border:1px solid var(--xl); border-radius:10px;
      background:var(--xb3); box-shadow:var(--xshadow); display:flex; align-items:center; justify-content:center; overflow:hidden; }
    .xnd-edit-stage video { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; display:block; }
    .xnd-edit-stage .ph { font-size:12px; color:var(--xm); }
    .xnd-edit-flash { position:absolute; inset:0; pointer-events:none; opacity:0; z-index:3; }
    .xnd-edit-sub { position:absolute; left:8%; right:8%; bottom:6%; text-align:center; font-size:14px; line-height:1.5;
      color:#fff; text-shadow:0 1px 3px #000, 0 0 8px #000; pointer-events:none; white-space:pre-wrap; z-index:4; }
    /* 风格滤镜暗角层（与后端 vignette 对应），盖在视频上、字幕下 */
    #xnd-shell .xnd-edit-stage[data-vignette="1"]::after { content:""; position:absolute; inset:0; pointer-events:none;
      z-index:3; background:radial-gradient(ellipse at center, transparent 42%, rgba(0,0,0,.55) 100%); }
    /* 时间线盒：与原版面板同边框/圆角/背景/阴影 */
    .xnd-edit-tl { flex:none; border:1px solid var(--xl); border-radius:10px; background:var(--xb2);
      box-shadow:var(--xshadow); padding:8px 10px; display:flex; flex-direction:column; gap:6px; }
    /* 剪映式横向滚动 + 缩放容器 */
    .xnd-edit-scrollwrap { overflow-x:auto; overflow-y:hidden; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    .xnd-edit-ruler { position:relative; height:16px; font-size:9px; color:var(--xm); cursor:pointer; }
    .xnd-edit-ruler span { position:absolute; top:0; transform:translateX(-50%); }
    .xnd-edit-lane { display:flex; align-items:center; gap:6px; }
    .xnd-edit-lane .tag { flex:none; width:44px; font-size:10px; color:var(--xm); text-align:right;
      position:sticky; left:0; z-index:4; background:var(--xb2); padding-right:4px; }
    .xnd-edit-track { flex:none; position:relative; border:1px solid var(--xl2); border-radius:6px;
      overflow:hidden; background:var(--xb3); }
    .xnd-edit-track[data-role="track-video"] { height:64px; }
    .xnd-edit-track[data-role="track-audio"], .xnd-edit-track[data-role="track-sub"] { height:44px; }
    .xnd-edit-clip { position:absolute; top:2px; bottom:2px; border-radius:5px; border:1px solid var(--xnd-cyan);
      background:color-mix(in srgb, var(--xnd-cyan) 16%, transparent); font-size:10px; color:var(--xt);
      padding:2px 8px; overflow:hidden; white-space:nowrap; cursor:grab; box-sizing:border-box; user-select:none;
      background-size:cover; background-position:center; }
    .xnd-edit-clip:active { cursor:grabbing; }
    .xnd-edit-clip .lbl { position:absolute; left:0; right:0; bottom:0; padding:1px 6px; font-size:9px;
      background:linear-gradient(transparent, rgba(0,0,0,.72)); color:#e9eef8; text-shadow:0 1px 2px #000;
      overflow:hidden; text-overflow:ellipsis; }
    /* 字幕块文字要一眼可读：居中、加底、加大字号 */
    .xnd-edit-clip.sub .lbl { top:50%; bottom:auto; transform:translateY(-50%); font-size:11px;
      background:rgba(0,0,0,.55); padding:2px 6px; border-radius:4px; }
    .xnd-edit-clip canvas.wave { position:absolute; inset:0; width:100%; height:100%; display:block; }
    .xnd-edit-clip.audio { border-color:#d99a1f; background:color-mix(in srgb, #d99a1f 16%, transparent); }
    .xnd-edit-clip.sub { border-color:#8b6ff0; background:color-mix(in srgb, #8b6ff0 16%, transparent); cursor:pointer; }
    .xnd-edit-clip.on { outline:2px solid var(--xnd-cyan); }
    .xnd-edit-clip .hd { position:absolute; top:0; bottom:0; width:7px; cursor:ew-resize; z-index:2; }
    .xnd-edit-clip .hd.l { left:0; } .xnd-edit-clip .hd.r { right:0; }
    .xnd-edit-x { position:absolute; top:2px; bottom:2px; width:12px; display:flex; align-items:center; justify-content:center;
      font-size:9px; color:var(--xnd-cyan); cursor:pointer; z-index:2; }
    .xnd-edit-play { position:absolute; top:0; bottom:0; width:2px; background:#ff7c8a; pointer-events:none; z-index:3; }
    #xnd-shell[data-theme="light"] .xnd-edit-play { background:#c22f45; }
    .xnd-edit-volwrap { display:inline-flex; align-items:center; gap:5px; }
    .xnd-edit-volwrap[hidden] { display:none; }
    .xnd-edit-volwrap input[type="range"] { width:90px; accent-color:var(--xnd-cyan); }
    .xnd-edit-modes { display:inline-flex; gap:4px; }
    .xnd-edit-modes .xnd-gen-subtab { height:24px; padding:0 8px; font-size:10px; }
  `;
  document.head.appendChild(style);
}

/**
 * 安装视频剪辑面板。
 * @param {{shell: HTMLElement}} opts
 */
export function installEditPanel({ shell } = {}) {
  if (!shell) return null;
  installStyle();
  const panel = document.createElement("section");
  panel.id = EDIT_PANEL_ID;
  panel.className = "xnd-edit";
  // 头部条完全复用原版 .xnd-gen-head 结构
  panel.innerHTML = `
    <div class="xnd-gen-head">
      <div class="xnd-gen-subtabs"><button class="xnd-gen-subtab active" type="button">视频剪辑</button></div>
      <div class="xnd-gen-spacer"></div>
      <label>滤镜 <select data-role="edit-filter">${Object.entries(FILTERS).map(([k, v]) => `<option value="${k}">${v.zh}</option>`).join("")}</select></label>
      <button class="xnd-btn" type="button" data-action="edit-add-sub">＋字幕</button>
      <button class="xnd-btn" type="button" data-action="edit-import-sub">导入字幕</button>
      <label>字幕语言 <select data-role="edit-sublang"><option value="zh">中文</option><option value="en">English</option><option value="ja">日本語</option><option value="ko">한국어</option></select></label>
      <button class="xnd-btn" type="button" data-action="edit-autosub" title="识别时间线音频自动生成字幕；识别语言与所选不符时经 Agent API 翻译">自动生字幕</button>
      <button class="xnd-btn" type="button" data-action="edit-import">导入视频</button>
      <button class="xnd-btn" type="button" data-action="edit-refresh">刷新列表</button>
      <button class="xnd-btn" type="button" data-action="edit-export" style="border-color:var(--xnd-cyan);color:var(--xnd-cyan)">导出成片</button>
      <span class="xnd-gen-status" data-role="edit-status"></span>
      <input type="file" accept="video/*,audio/*" hidden data-role="edit-file" />
      <input type="file" accept=".srt,text/plain" hidden data-role="edit-srt" />
    </div>
    <div class="xnd-edit-body">
      <div class="xnd-edit-lib" data-role="edit-lib"></div>
      <div class="xnd-edit-main">
        <div class="xnd-edit-stage" data-role="edit-stage"><span class="ph">把素材加到轨道后点播放；片段可拖拽移动、拖边缘裁剪</span></div>
        <div class="xnd-edit-tl">
          <div class="xnd-edit-scrollwrap" data-role="edit-scroll">
            <div class="xnd-edit-ruler" data-role="edit-ruler"></div>
            <div class="xnd-edit-lane"><span class="tag">视频轨</span><div class="xnd-edit-track" data-role="track-video"></div></div>
            <div class="xnd-edit-lane"><span class="tag">音频轨</span><div class="xnd-edit-track" data-role="track-audio"></div></div>
            <div class="xnd-edit-lane"><span class="tag">字幕轨</span><div class="xnd-edit-track" data-role="track-sub"></div></div>
          </div>
          <div class="xnd-edit-trim xnd-gen-row" style="gap:7px;flex-wrap:wrap;font-size:11px;color:var(--xm)">
            <span>放置</span><span class="xnd-edit-modes" data-role="edit-modes"><button class="xnd-gen-subtab" type="button" data-xnd-mode="pack" title="片段永远从开头顺序排满">吸头</button><button class="xnd-gen-subtab" type="button" data-xnd-mode="snap" title="段与段自动吸附：齐平相接、不重叠不留缝">段间吸附</button><button class="xnd-gen-subtab" type="button" data-xnd-mode="free" title="完全自由摆放，可留任意空隙">随意放置</button></span>
      <span>出片</span><span class="xnd-edit-modes" data-role="edit-pipe"><button class="xnd-gen-subtab" type="button" data-xnd-pipe="ffmpeg" title="本地 ffmpeg 重编码导出（快）">普通剪辑</button><button class="xnd-gen-subtab" type="button" data-xnd-pipe="remotion" title="生成 Remotion 工程本机渲染口播视频；Agent 编排片头与字幕主题">Remotion 编排</button></span>
            <button class="xnd-btn" type="button" data-action="edit-play">▶ 播放</button>
            <button class="xnd-btn" type="button" data-action="edit-pause">⏸ 暂停</button>
            <button class="xnd-btn" type="button" data-action="edit-stop">■ 停止</button>
            <button class="xnd-btn" type="button" data-action="edit-split" title="在播放头处分割选中片段（S）">✂ 分割</button>
            <button class="xnd-btn" type="button" data-action="edit-undo" title="撤销（Ctrl+Z）">↶</button>
            <button class="xnd-btn" type="button" data-action="edit-redo" title="重做（Ctrl+Y）">↷</button>
            <span data-role="edit-selinfo">未选中片段</span>
            <span>入/起</span><input type="number" step="0.1" min="0" value="0" data-role="edit-in" style="width:62px" />
            <span>出/止</span><input type="number" step="0.1" min="0" value="0" data-role="edit-out" style="width:62px" />
            <input type="text" placeholder="字幕文字（选中字幕块时编辑）" data-role="edit-subtext" style="width:180px" />
            <span class="xnd-edit-volwrap" data-role="edit-volwrap" hidden>音量<input type="range" min="0" max="2" step="0.05" value="1" data-role="edit-vol" /></span>
            <button class="xnd-btn" type="button" data-action="edit-apply">应用</button>
            <button class="xnd-btn" type="button" data-action="edit-left">◀</button>
            <button class="xnd-btn" type="button" data-action="edit-right">▶</button>
            <button class="xnd-btn" type="button" data-action="edit-delclip">删除片段</button>
            <span>转场</span><select data-role="edit-trans">${TRANSITIONS.map(([v, zh]) => `<option value="${v}">${zh}</option>`).join("")}</select>
            <span>时长</span><input type="number" step="0.1" min="0.2" max="10" value="${TRANS_DEFAULT_D}" data-role="edit-trans-d" style="width:52px" title="转场持续时间（秒）" />
            <span>延迟</span><input type="number" step="0.1" min="0" max="10" value="${TRANS_DEFAULT_DELAY}" data-role="edit-trans-delay" style="width:52px" title="转场开始前的停顿（秒）：前段定格后再开始转场" />
          </div>
        </div>
      </div>
    </div>`;
  shell.appendChild(panel);

  const libEl = panel.querySelector('[data-role="edit-lib"]');
  const stageEl = panel.querySelector('[data-role="edit-stage"]');
  const scrollEl = panel.querySelector('[data-role="edit-scroll"]');
  const rulerEl = panel.querySelector('[data-role="edit-ruler"]');
  const trackVideo = panel.querySelector('[data-role="track-video"]');
  const trackAudio = panel.querySelector('[data-role="track-audio"]');
  const trackSub = panel.querySelector('[data-role="track-sub"]');
  const statusEl = panel.querySelector('[data-role="edit-status"]');
  const selInfo = panel.querySelector('[data-role="edit-selinfo"]');
  const inEl = panel.querySelector('[data-role="edit-in"]');
  const outEl = panel.querySelector('[data-role="edit-out"]');
  const subTextEl = panel.querySelector('[data-role="edit-subtext"]');
  const volWrap = panel.querySelector('[data-role="edit-volwrap"]');
  const volEl = panel.querySelector('[data-role="edit-vol"]');
  const transEl = panel.querySelector('[data-role="edit-trans"]');
  const transDEl = panel.querySelector('[data-role="edit-trans-d"]');
  const transDelayEl = panel.querySelector('[data-role="edit-trans-delay"]');
  const filterEl = panel.querySelector('[data-role="edit-filter"]');
  const subLangEl = panel.querySelector('[data-role="edit-sublang"]');
  const fileEl = panel.querySelector('[data-role="edit-file"]');
  const srtEl = panel.querySelector('[data-role="edit-srt"]');

  let items = [];
  // v0.44.14：素材库多选集合（rel 路径），配合「全选 / 删除选中」。
  const selRels = new Set();
  // 已物理删除的 rel：撤销/重做不得恢复指向已删文件的引用。
  const deletedRels = new Set();
  const tl = { video: [], audio: [], subs: [], trans: [] };
  window.__xndEditDbg = () => ({ mode: tl.mode || "pack", at: tl.video.map((c) => Number(c.at) || 0) });
  let selected = null; // {track:"video"|"audio"|"sub", index}
  let playing = false;
  let paused = false;
  let playTimer = 0;
  let playStart = 0;
  let playOffset = 0;
  let zoom = 0; // 0=自适应铺满；>0=用户缩放后的像素/秒
  let va = null, vb = null, flashEl = null, subEl = null, audioEl = null;

  // ── 撤销 / 重做（剪映式）──────────────────────────────
  const undoStack = [];
  const redoStack = [];
  function snapshot() {
    return JSON.stringify({ v: tl.video, a: tl.audio, s: tl.subs, t: tl.trans });
  }
  function pushUndo() {
    undoStack.push(snapshot());
    if (undoStack.length > 60) undoStack.shift();
    redoStack.length = 0;
  }
  function applySnapshot(str) {
    const p = JSON.parse(str);
    // 物理删除后的文件无法由撤销恢复，撤销/重做不得把已删 rel 重新挂回时间线。
    tl.video = (p.v || []).filter((c) => !deletedRels.has(c.rel));
    tl.audio = (p.a || []).filter((c) => !deletedRels.has(c.rel));
    tl.subs = p.s || []; tl.trans = p.t || [];
    selected = null;
    selInfo.textContent = "未选中片段";
    volWrap.hidden = true;
    saveTimeline(); renderTimeline();
  }
  function undo() {
    if (!undoStack.length) { setStatus("没有可撤销的操作。"); return; }
    redoStack.push(snapshot());
    applySnapshot(undoStack.pop());
    setStatus("已撤销。");
  }
  function redo() {
    if (!redoStack.length) { setStatus("没有可重做的操作。"); return; }
    undoStack.push(snapshot());
    applySnapshot(redoStack.pop());
    setStatus("已重做。");
  }

  function setStatus(text, cls = "") {
    statusEl.textContent = text || "";
    statusEl.className = "xnd-gen-status" + (cls ? " " + cls : "");
  }

  function projectDir() {
    try { return JSON.parse(localStorage.getItem(PROJECT_ACTIVE_KEY) || "{}").dir || "_default"; } catch (_) { return "_default"; }
  }
  function saveTimeline() {
    try {
      const all = JSON.parse(localStorage.getItem(TL_STORAGE_KEY) || "{}");
      all[projectDir()] = tl;
      localStorage.setItem(TL_STORAGE_KEY, JSON.stringify(all));
    } catch (_) {}
  }
  function loadTimeline() {
    try {
      const all = JSON.parse(localStorage.getItem(TL_STORAGE_KEY) || "{}");
      const saved = all[projectDir()];
      tl.video = Array.isArray(saved?.video) ? saved.video : [];
      tl.audio = Array.isArray(saved?.audio) ? saved.audio : [];
      tl.subs = Array.isArray(saved?.subs) ? saved.subs : [];
      tl.trans = Array.isArray(saved?.trans) ? saved.trans : [];
      tl.mode = saved?.mode === "snap" || saved?.mode === "free" ? saved.mode : "pack";
    } catch (_) { tl.video = []; tl.audio = []; tl.subs = []; tl.trans = []; tl.mode = "pack"; }
  }

  function clipDur(c) { return Math.max(0.1, (Number(c.out) || 0) - (Number(c.in) || 0)); }
  function trackDur(list) { return list.reduce((a, c) => a + clipDur(c), 0); }
  function transAt(i) {
    const t = tl.trans[i];
    if (!t || t === "none") return { name: "none", d: 0 };
    return typeof t === "object"
      ? { name: t.name || "fade", d: Number(t.d) || 0, delay: Math.max(0, Number(t.delay) || 0) }
      : { name: "fade", d: Number(t) || 0, delay: 0 };
  }
  function setTransAt(i, name, d, delay) {
    if (name === "none" || !(d > 0)) tl.trans[i] = "none";
    else tl.trans[i] = { name, d: Math.max(0.2, Math.min(10, Number(d) || TRANS_DEFAULT_D)),
      delay: Math.max(0, Math.min(10, Number(delay) || 0)) };
  }
  function syncTransControls(i) {
    if (i == null || i < 0) {
      transEl.value = "none";
      transDEl.value = String(TRANS_DEFAULT_D);
      transDelayEl.value = String(TRANS_DEFAULT_DELAY);
      return;
    }
    const tr = transAt(i);
    transEl.value = tr.name;
    transDEl.value = String(tr.d || TRANS_DEFAULT_D);
    transDelayEl.value = String(tr.delay || 0);
  }
  /** 含转场重叠的时间线布局；snap/free 模式按片段 at 绝对定位 */
  function layout() {
    const pos = [];
    const free = tl.mode !== "pack";
    let cum = 0, shift = 0;
    for (let i = 0; i < tl.video.length; i++) {
      pos.push(free ? Math.max(0, Number(tl.video[i].at) || 0) + shift : cum);
      cum += clipDur(tl.video[i]);
      if (i < tl.video.length - 1) {
        const tr = transAt(i);
        const ov = Math.min(tr.d || 0, clipDur(tl.video[i]) / 2, clipDur(tl.video[i + 1]) / 2);
        // 延迟 = 前段定格时长：后段整体后移 delay 秒，转场窗口为 [pos[i+1], pos[i+1]+d]
        cum += tr.delay - ov;
        shift += tr.delay;
      }
    }
    let end = 0;
    for (let i = 0; i < tl.video.length; i++) end = Math.max(end, pos[i] + clipDur(tl.video[i]));
    for (let i = 0; i < tl.audio.length; i++) end = Math.max(end, audioPos(i) + clipDur(tl.audio[i]));
    const total = Math.max(end, tl.subs.length ? tl.subs[tl.subs.length - 1].end : 0, 1);
    return { pos, total };
  }
  /** 音频轨片段的时间线起点：pack=顺序拼接，snap/free=at 绝对定位 */
  function audioPos(i) {
    if (tl.mode !== "pack") return Math.max(0, Number(tl.audio[i].at) || 0);
    let acc = 0;
    for (let k = 0; k < i; k++) acc += clipDur(tl.audio[k]);
    return acc;
  }
  /** 当前像素/秒与内容宽度 */
  function pps() {
    const { total } = layout();
    const avail = Math.max(200, scrollEl.clientWidth - 52);
    return zoom > 0 ? zoom : Math.max(2, avail / total);
  }
  function contentWidth() {
    const { total } = layout();
    return Math.max(Math.max(200, scrollEl.clientWidth - 52), total * pps());
  }

  const stripCache = new Map();
  const waveCache = new Map();
  /** 视频轨胶片条：多帧缩略图平铺（lossless-cut 同款 filmstrip） */
  function applyFilmstrip(block, rel, dur) {
    const finish = (urls) => {
      if (!urls || !urls.length) return;
      const k = urls.length;
      block.style.backgroundImage = urls.map((u) => `url("${u}")`).join(",");
      block.style.backgroundSize = `${100 / k}% 100%`;
      block.style.backgroundPosition = urls.map((_, i) => `${k === 1 ? 0 : (i * 100) / (k - 1)}%`).join(",");
      block.style.backgroundRepeat = "no-repeat";
    };
    if (stripCache.has(rel)) { finish(stripCache.get(rel)); return; }
    const n = Math.max(2, Math.min(16, Math.ceil(dur / 1.5)));
    fetch(`/xiaoneng-director/edit/strip?rel=${encodeURIComponent(rel)}&n=${n}`)
      .then((r) => r.json())
      .then((p) => { const urls = Array.isArray(p?.urls) ? p.urls : []; stripCache.set(rel, urls); finish(urls); })
      .catch(() => {});
  }
  /** 音频轨波形：canvas 绘制峰值条 */
  function drawWave(canvas, rel) {
    const paint = (peaks) => {
      const w = canvas.width = Math.max(40, canvas.clientWidth || 200);
      const h = canvas.height = Math.max(12, canvas.clientHeight || 30);
      const ctx = canvas.getContext("2d");
      ctx.clearRect(0, 0, w, h);
      if (!peaks.length) {
        ctx.strokeStyle = "rgba(217,154,31,.55)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(0, h / 2);
        ctx.lineTo(w, h / 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = "rgba(120,120,120,.8)";
        ctx.font = "9px sans-serif";
        ctx.fillText("无音轨", 6, h / 2 - 4);
        return;
      }
      ctx.fillStyle = "rgba(217,154,31,.9)";
      const bw = w / peaks.length;
      peaks.forEach((p, i) => {
        const bh = Math.max(1, p * (h - 4));
        ctx.fillRect(i * bw, (h - bh) / 2, Math.max(1, bw - 0.5), bh);
      });
    };
    if (waveCache.has(rel)) { paint(waveCache.get(rel)); return; }
    fetch(`/xiaoneng-director/edit/wave?rel=${encodeURIComponent(rel)}`)
      .then((r) => r.json())
      .then((p) => { const peaks = Array.isArray(p?.peaks) ? p.peaks : []; waveCache.set(rel, peaks); paint(peaks); })
      .catch(() => {});
  }
  /** 视频轨悬停刮擦预览：鼠标在片段上移动时播放器跳到对应时刻 */
  let scrubThrottle = 0;
  function bindScrub(block, clip) {
    block.addEventListener("pointermove", (e) => {
      if (playing || e.buttons !== 0) return;
      const now = Date.now();
      if (now - scrubThrottle < 120) return;
      scrubThrottle = now;
      const rect = block.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      ensurePlayers();
      stopPlaybackSilent();
      const t = Number(clip.in) + frac * clipDur(clip);
      const key = clip.url + "|" + clip.id;
      if (va.dataset.key !== key) { va.dataset.key = key; va.src = clip.url; }
      try { va.currentTime = Math.min(t, (va.duration || t) - 0.05); } catch (_) {}
      va.volume = Number(clip.vol ?? 1);
      vb.dataset.key = ""; vb.style.opacity = "0";
      const cue = tl.subs.find((c) => t >= c.start && t <= c.end);
      subEl.textContent = cue ? cue.text : "";
    });
  }
  function stopPlaybackSilent() {
    if (!playing) return;
    playing = false;
    cancelAnimationFrame(playTimer);
    try { va && va.pause(); } catch (_) {}
    try { vb && vb.pause(); } catch (_) {}
    try { audioEl && audioEl.pause(); } catch (_) {}
  }

  function renderLib() {
    libEl.innerHTML = "";
    if (!items.length) {
      const empty = document.createElement("div");
      empty.className = "xnd-edit-empty";
      empty.textContent = "输出目录里还没有视频。\n先跑一段视频生成，或点「导入视频」。";
      libEl.appendChild(empty);
      return;
    }
    for (const r of [...selRels]) if (!items.some((it) => it.rel === r)) selRels.delete(r);
    let chkAll = null;
    let delSel = null;
    const syncRows = () => {
      let all = items.length > 0;
      for (const row of libEl.querySelectorAll(".xnd-edit-item")) {
        const c = row.querySelector('input[type="checkbox"]');
        const on = selRels.has(row.dataset.rel || "");
        if (c) c.checked = on;
        if (!on) all = false;
      }
      if (chkAll) chkAll.checked = all;
      if (delSel) { delSel.textContent = `删除选中（${selRels.size}）`; delSel.disabled = !selRels.size; }
    };
    // 工具条：全选勾选框 + 删除选中按钮
    const bar = document.createElement("div");
    bar.className = "xnd-edit-libbar";
    chkAll = document.createElement("input");
    chkAll.type = "checkbox";
    chkAll.title = "全选 / 取消全选";
    chkAll.addEventListener("change", () => {
      if (chkAll.checked) for (const it of items) selRels.add(it.rel); else selRels.clear();
      syncRows();
    });
    delSel = document.createElement("button");
    delSel.type = "button";
    delSel.className = "xnd-btn xnd-edit-delsel";
    delSel.addEventListener("click", () => deleteSelected());
    bar.append(chkAll, delSel);
    libEl.appendChild(bar);
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "xnd-edit-item";
      row.title = item.rel;
      row.dataset.rel = item.rel;
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.title = "勾选以批量删除";
      chk.checked = selRels.has(item.rel);
      chk.addEventListener("change", () => {
        if (chk.checked) selRels.add(item.rel); else selRels.delete(item.rel);
        syncRows();
      });
      const nm = document.createElement("span");
      nm.className = "nm";
      nm.textContent = item.name;
      nm.addEventListener("click", () => previewItem(item));
      const addA = document.createElement("button");
      addA.className = "add"; addA.type = "button"; addA.title = "加到音频轨"; addA.textContent = "＋音";
      addA.addEventListener("click", () => addClip("audio", item));
      let addV = null;
      if (!item.audio) {
        addV = document.createElement("button");
        addV.className = "add"; addV.type = "button"; addV.title = "加到视频轨"; addV.textContent = "＋视";
        addV.addEventListener("click", () => addClip("video", item));
      }
      const del = document.createElement("button");
      del.className = "del"; del.type = "button"; del.title = "从磁盘删除"; del.textContent = "✕";
      del.addEventListener("click", async () => {
        if (!window.confirm("将从硬盘永久删除此文件？此操作不可撤销。\n" + item.name
          + "\nPermanently delete this file from disk? This cannot be undone.")) return;
        try {
          const res = await deleteRel(item.rel);
          if (!res.ok) throw new Error(res.error || "unknown");
          pushUndo();
          deletedRels.add(item.rel);
          tl.video = tl.video.filter((c) => c.rel !== item.rel);
          tl.audio = tl.audio.filter((c) => c.rel !== item.rel);
          rechainSnap("video");
          rechainSnap("audio");
          setStatus(res.alreadyGone ? "文件已不存在于硬盘：" + item.name : "已从硬盘永久删除：" + item.name, "ok");
          saveTimeline(); refresh();
        } catch (err) { setStatus("删除失败：" + (err?.message || err), "err"); }
      });
      row.append(nm, ...(addV ? [addV] : []), addA, del);
      libEl.appendChild(row);
    }
    syncRows();
  }

  // 物理删除单个 rel（含 WinError 32 退避重试）；404 表示文件已不在硬盘。
  async function deleteRel(rel) {
    let lastError = "";
    for (let attempt = 0; attempt < 4; attempt++) {
      if (attempt) await new Promise((resolve) => setTimeout(resolve, 300));
      try {
        const resp = await fetch("/xiaoneng-director/edit/delete", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ rel }),
        });
        const payload = await resp.json().catch(() => ({}));
        if (resp.ok && payload?.ok !== false) return { ok: true };
        if (resp.status === 404) return { ok: true, alreadyGone: true };
        lastError = payload?.error || `HTTP ${resp.status}`;
      } catch (err) { lastError = err?.message || String(err); }
    }
    return { ok: false, error: lastError };
  }

  // 批量删除素材库选中项：只清理真正物理删除成功的文件，失败的保留勾选与报错。
  async function deleteSelected() {
    const rels = [...selRels];
    if (!rels.length) return;
    if (!window.confirm(`将从硬盘永久删除 ${rels.length} 个文件？此操作不可撤销。\n`
      + `Permanently delete ${rels.length} file(s) from disk? This cannot be undone.`)) return;
    const succeeded = new Set();
    const failed = [];
    let lastError = "";
    for (const rel of rels) {
      const res = await deleteRel(rel);
      if (res.ok) { succeeded.add(rel); deletedRels.add(rel); }
      else { failed.push(rel); lastError = res.error || lastError; }
    }
    if (succeeded.size) {
      pushUndo();
      tl.video = tl.video.filter((c) => !succeeded.has(c.rel));
      tl.audio = tl.audio.filter((c) => !succeeded.has(c.rel));
      rechainSnap("video");
      rechainSnap("audio");
      saveTimeline();
      for (const rel of succeeded) selRels.delete(rel);
    }
    setStatus(failed.length
      ? `删除失败（文件仍留在硬盘）：${failed.length}` + (lastError ? ` · ${lastError}` : "")
      : `已从硬盘永久删除：${succeeded.size}`, failed.length ? "err" : "ok");
    refresh();
  }

  function addClip(track, item) {
    const clip = { id: Math.random().toString(36).slice(2, 8), rel: item.rel, name: item.name, url: item.url, in: 0, out: 5, srcDur: 0, vol: 1 };
    const probe = document.createElement("video");
    probe.preload = "metadata";
    probe.src = item.url;
    probe.addEventListener("loadedmetadata", () => {
      clip.srcDur = probe.duration || 0;
      if (clip.out > clip.srcDur) clip.out = clip.srcDur;
      renderTimeline();
    }, { once: true });
    pushUndo();
    tl[track].push(clip);
    if (tl.mode === "snap") {
      const cur = tl[track].slice(0, -1);
      const firstAt = cur.length
        ? Math.min(...cur.map((c, i) => track === "video" ? layout().pos[i] : audioPos(i)))
        : 0;
      let t = firstAt;
      for (const c of cur) t += clipDur(c);
      clip.at = t;
      rechainSnap(track);
    }
    selected = { track, index: tl[track].length - 1 };
    renderTimeline(); saveTimeline();
    setStatus(`已加入${track === "video" ? "视频轨" : "音频轨"}：${item.name}`, "ok");
  }

  /** 磁吸候选时刻（秒）：相邻片段边界 + 播放头 */
  function snapTargets(kind, exceptIndex) {
    const { pos } = layout();
    const out = [playOffset, 0];
    if (kind === "video") {
      let cum = 0;
      for (let i = 0; i < tl.video.length; i++) {
        if (i !== exceptIndex) { out.push(pos[i]); out.push(pos[i] + clipDur(tl.video[i])); }
        cum += clipDur(tl.video[i]);
        if (i < tl.video.length - 1) cum -= Math.min(transAt(i).d, clipDur(tl.video[i]) / 2, clipDur(tl.video[i + 1]) / 2);
      }
    } else if (kind === "audio") {
      let acc = 0;
      for (let i = 0; i < tl.audio.length; i++) {
        if (i !== exceptIndex) { out.push(acc); out.push(acc + clipDur(tl.audio[i])); }
        acc += clipDur(tl.audio[i]);
      }
    } else {
      for (let i = 0; i < tl.subs.length; i++) {
        if (i !== exceptIndex) { out.push(tl.subs[i].start); out.push(tl.subs[i].end); }
      }
    }
    return out;
  }
  /** snap 模式：按视觉顺序把片段重排成磁吸链（齐平相接、不重叠不留缝） */
  function rechainSnap(kind) {
    const list = tl[kind];
    if (!list.length) return;
    const posOf = layout().pos;
    const order = list
      .map((c, i) => ({ i, s: kind === "video" ? posOf[i] : audioPos(i) }))
      .sort((a, b) => a.s - b.s);
    // 首段不在开头时保持其原位，后续段依次吸附到前一段末尾（不吸头）
    let t = Math.max(0, order[0].s);
    let shift = 0;
    for (const o of order) {
      list[o.i].at = kind === "video" ? Math.max(0, t - shift) : t;
      t += clipDur(list[o.i]);
      if (kind === "video" && o.i < tl.video.length - 1) shift += transAt(o.i).delay;
    }
  }

  function snapValue(v, kind, exceptIndex, ppsNow, dSelf = 0) {
    const thr = 8 / ppsNow; // 8px 吸附阈值
    let best = v, bestD = thr;
    for (const t of snapTargets(kind, exceptIndex)) {
      // 同时考虑「自身边缘对齐目标边缘」的派生位置（剪映式边缘磁吸）
      for (const c of [t, t - dSelf, t + dSelf]) {
        const d = Math.abs(c - v);
        if (d < bestD) { bestD = d; best = c; }
      }
    }
    return best;
  }

  function renderTimeline() {
    const { pos, total } = layout();
    const P = pps();
    const W = contentWidth();
    rulerEl.style.width = W + "px";
    trackVideo.style.width = W + "px";
    trackAudio.style.width = W + "px";
    trackSub.style.width = W + "px";
    rulerEl.innerHTML = "";
    // 刻度间隔随缩放自适应：保证相邻刻度 ≥70px
    const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
    const step = steps.find((s) => s * P >= 70) || 900;
    for (let s = 0; s <= total; s += step) {
      const tick = document.createElement("span");
      tick.style.left = s * P + "px";
      tick.textContent = fmtSec(s);
      rulerEl.appendChild(tick);
    }
    const paintTrack = (el, list, kind) => {
      el.innerHTML = "";
      let cum = 0;
      list.forEach((clip, i) => {
        const d = clipDur(clip);
        const block = document.createElement("div");
        block.className = "xnd-edit-clip" + (kind === "audio" ? " audio" : "") +
          (selected && selected.track === kind && selected.index === i ? " on" : "");
        block.style.left = (kind === "video" ? pos[i] : audioPos(i)) * P + "px";
        block.style.width = Math.max(4, d * P) + "px";
        if (kind === "video") applyFilmstrip(block, clip.rel, d);
        if (kind === "audio") {
          const cv = document.createElement("canvas");
          cv.className = "wave";
          block.appendChild(cv);
          requestAnimationFrame(() => drawWave(cv, clip.rel));
        }
        if (kind === "video") bindScrub(block, clip);
        const lbl = document.createElement("span");
        lbl.className = "lbl";
        lbl.textContent = kind === "sub"
          ? (clip.text || "（空字幕）")
          : `${clip.name} [${fmtSec(clip.in)}→${fmtSec(clip.out)}]`;
        block.appendChild(lbl);
        block.title = clip.rel + "\n拖拽移动 / 拖边缘裁剪 / 点选 / S 分割";
        if (kind !== "sub") {
          const hl = document.createElement("div"); hl.className = "hd l";
          const hr = document.createElement("div"); hr.className = "hd r";
          block.append(hl, hr);
          bindDrag(block, hl, hr, kind, i, el);
        } else {
          block.addEventListener("click", () => selectSub(i));
        }
        el.appendChild(block);
        cum += d;
      });
      if (kind === "video") {
        for (let i = 0; i < list.length - 1; i++) {
          const x = document.createElement("div");
          x.className = "xnd-edit-x";
          x.style.left = pos[i + 1] * P - 6 + "px";
          const tr = transAt(i);
          x.textContent = tr.name === "none" ? "·" : "⇄";
          x.title = `与下一片段之间的转场：${tr.name === "none" ? "无" : tr.name + " " + tr.d + "s"}`;
          x.addEventListener("click", () => {
            selected = { track: "video", index: i };
            syncTransControls(i);
            selInfo.textContent = list[i].name;
            subTextEl.value = "";
            volWrap.hidden = false;
            volEl.value = String(list[i].vol ?? 1);
            renderTimeline();
            setStatus(`选中 ${list[i].name}：用「转场」下拉设置与下一段的衔接`);
          });
          el.appendChild(x);
        }
      }
    };
    paintTrack(trackVideo, tl.video, "video");
    paintTrack(trackAudio, tl.audio, "audio");
    trackSub.innerHTML = "";
    tl.subs.forEach((cue, i) => {
      const block = document.createElement("div");
      block.className = "xnd-edit-clip sub" + (selected && selected.track === "sub" && selected.index === i ? " on" : "");
      block.dataset.cueIndex = String(i);
      block.style.left = cue.start * P + "px";
      block.style.width = Math.max(6, (cue.end - cue.start) * P) + "px";
      const lbl = document.createElement("span");
      lbl.className = "lbl";
      lbl.textContent = cue.text || "（空字幕）";
      block.appendChild(lbl);
      const hl = document.createElement("div"); hl.className = "hd l";
      const hr = document.createElement("div"); hr.className = "hd r";
      block.append(hl, hr);
      bindSubDrag(block, hl, hr, i);
      block.title = `${fmtSec(cue.start)} → ${fmtSec(cue.end)}\n${cue.text}\n双击改文字 / 拖边缘调时长`;
      // 双击直接编辑：selectSub 不再重建 DOM，click.detail>=2 也兜底触发内联输入
      block.addEventListener("click", (e) => {
        if (e.detail >= 2) { e.stopPropagation(); openSubEditor(i, block); return; }
        selectSub(i);
      });
      block.addEventListener("dblclick", (e) => { e.stopPropagation(); openSubEditor(i, block); });
      trackSub.appendChild(block);
    });
    // 剪映式：双击字幕轨空白处，在该时刻新建字幕并直接进入输入态
    if (!trackSub.dataset.dblBound) {
      trackSub.dataset.dblBound = "1";
      trackSub.addEventListener("dblclick", (e) => {
        if (e.target !== trackSub) return;
        const rect = trackSub.getBoundingClientRect();
        const t = Math.max(0, (e.clientX - rect.left) / pps());
        const start = Math.round(t * 10) / 10;
        pushUndo();
        tl.subs.push({ start, end: Math.round((t + 2) * 10) / 10, text: "" });
        tl.subs.sort((a, b) => a.start - b.start);
        saveTimeline();
        renderTimeline();
        const newCue = tl.subs.find((c, k) => c.start === start && !c.text);
        const idx = newCue ? tl.subs.indexOf(newCue) : -1;
        const blk = idx >= 0 ? trackSub.querySelector(`.xnd-edit-clip[data-cue-index="${idx}"]`) : null;
        if (blk) openSubEditor(idx, blk);
      });
    }
    const rp = document.createElement("div");
    rp.className = "xnd-edit-play";
    rp.style.display = (playing || paused || playOffset > 0) ? "" : "none";
    rp.style.left = (playing ? playPos() : playOffset) * P + "px";
    rulerEl.appendChild(rp);
    [trackVideo, trackAudio, trackSub].forEach((t) => {
      const p = document.createElement("div");
      p.className = "xnd-edit-play";
      p.style.display = (playing || paused || playOffset > 0) ? "" : "none";
      p.style.left = (playing ? playPos() : playOffset) * P + "px";
      t.appendChild(p);
    });
    if (playing) panel.querySelectorAll(".xnd-edit-play").forEach((p) => { p.style.left = playPos() * P + "px"; });
    syncTransControls(selected && selected.track === "video" ? selected.index : null);
  }

  function selectSub(i) {
    selected = { track: "sub", index: i };
    const cue = tl.subs[i];
    if (!cue) return;
    inEl.value = String(Math.round(cue.start * 10) / 10);
    outEl.value = String(Math.round(cue.end * 10) / 10);
    subTextEl.value = cue.text || "";
    selInfo.textContent = `字幕 #${i + 1}`;
    volWrap.hidden = true;
    // 只切换选中态，不重建 DOM（否则双击的第二次点击落到新元素上，dblclick 不触发）
    trackSub.querySelectorAll(".xnd-edit-clip").forEach((b, k) => b.classList.toggle("on", k === i));
    setStatus(`编辑字幕 #${i + 1}：改文字或起止时间后点「应用」`);
  }

  /** 字幕块边缘拖拽：左改起、右改止（剪映式调时长 + 磁吸） */
  function bindSubDrag(block, hl, hr, index) {
    let mode = null, startX = 0, s0 = 0, e0 = 0;
    const down = (e, m) => {
      e.preventDefault(); e.stopPropagation();
      mode = m; startX = e.clientX;
      const cue = tl.subs[index];
      if (!cue) return;
      pushUndo();
      s0 = cue.start; e0 = cue.end;
      const move = (ev) => {
        const dx = ev.clientX - startX;
        const secPerPx = 1 / pps();
        if (mode === "l") cue.start = snapValue(Math.max(0, Math.min(e0 - 0.2, s0 + dx * secPerPx)), "sub", index, pps(), e0 - s0);
        else cue.end = Math.max(cue.start + 0.2, snapValue(e0 + dx * secPerPx, "sub", index, pps(), e0 - s0));
        renderTimelineSoftSub();
      };
      const up = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        saveTimeline(); renderTimeline();
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    };
    hl.addEventListener("pointerdown", (e) => down(e, "l"));
    hr.addEventListener("pointerdown", (e) => down(e, "r"));
  }

  function renderTimelineSoftSub() {
    const P = pps();
    const blocks = trackSub.querySelectorAll(".xnd-edit-clip");
    tl.subs.forEach((cue, i) => {
      const b = blocks[i];
      if (!b) return;
      b.style.left = cue.start * P + "px";
      b.style.width = Math.max(6, (cue.end - cue.start) * P) + "px";
      const lbl = b.querySelector(".lbl");
      if (lbl) lbl.textContent = cue.text || "（空字幕）";
    });
  }

  /** 剪映式内联输入：字幕块上直接放输入框，回车/失焦提交，Esc 取消 */
  function openSubEditor(index, block) {
    selected = { track: "sub", index };
    const cue = tl.subs[index];
    if (!cue) return;
    const old = block.querySelector("input.subedit");
    if (old) old.remove();
    const inp = document.createElement("input");
    inp.type = "text";
    inp.className = "subedit";
    inp.value = cue.text || "";
    inp.placeholder = "输入字幕文字…";
    inp.style.cssText = "position:absolute;left:2px;right:2px;top:50%;transform:translateY(-50%);" +
      "height:24px;padding:0 6px;border:1px solid var(--xnd-cyan);border-radius:5px;" +
      "background:var(--xb3);color:var(--xt);font:inherit;font-size:11px;outline:none;z-index:5;";
    let done = false;
    const commit = () => {
      if (done) return;
      done = true;
      pushUndo();
      cue.text = inp.value;
      subTextEl.value = cue.text;
      inEl.value = String(Math.round(cue.start * 10) / 10);
      outEl.value = String(Math.round(cue.end * 10) / 10);
      selInfo.textContent = `字幕 #${index + 1}`;
      saveTimeline(); renderTimeline();
      setStatus(`字幕已更新：${fmtSec(cue.start)}~${fmtSec(cue.end)}「${cue.text}」`, "ok");
    };
    inp.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); commit(); }
      else if (e.key === "Escape") { done = true; renderTimeline(); }
    });
    inp.addEventListener("blur", commit);
    inp.addEventListener("pointerdown", (e) => e.stopPropagation());
    block.appendChild(inp);
    inp.focus();
    inp.select();
  }

  /** 点选 + 拖拽移动 + 边缘裁剪（磁吸） */
  function bindDrag(block, hl, hr, kind, index, trackEl) {
    let mode = null;
    let startX = 0;
    let startIn = 0, startOut = 0;
    let startAt = 0;
    let moved = false;
    const onDown = (e, m) => {
      e.preventDefault(); e.stopPropagation();
      mode = m; moved = false;
      startX = e.clientX;
      const clip = tl[kind][index];
      startIn = Number(clip.in) || 0; startOut = Number(clip.out) || 0;
      startAt = tl.mode !== "pack" ? (kind === "video" ? layout().pos[index] : audioPos(index)) : 0;
      selected = { track: kind, index };
      inEl.value = String(startIn); outEl.value = String(startOut);
      subTextEl.value = "";
      volWrap.hidden = false;
      volEl.value = String(clip.vol ?? 1);
      selInfo.textContent = clip.name;
      pushUndo();
      const move = (ev) => {
        const dx = ev.clientX - startX;
        if (Math.abs(dx) > 3) moved = true;
        const secPerPx = 1 / pps();
        if (mode === "l") {
          clip.in = Math.max(0, Math.min(startOut - 0.1, snapValue(startIn + dx * secPerPx, kind, index, pps(), clipDur(clip))));
        } else if (mode === "r") {
          const maxOut = clip.srcDur ? Math.min(clip.srcDur, startOut + 60) : startOut + 60;
          clip.out = Math.max(startIn + 0.1, Math.min(maxOut, snapValue(startOut + dx * secPerPx, kind, index, pps(), clipDur(clip))));
        } else {
          if (tl.mode !== "pack") {
            if (tl.mode === "snap") {
              // 段间吸附：磁吸链——被拖片段跟手，相邻片段实时让位；
              // 任意时刻段与段齐平相接：不重叠、不留缝。
              const dSelf = clipDur(clip);
              const at = Math.max(0, startAt + dx / pps());
              const curPos = layout().pos;
              const items = tl[kind].map((c, i) => ({
                i, d: clipDur(c), s: kind === "video" ? curPos[i] : audioPos(i),
              }));
              const self = items.find((o) => o.i === index);
              const others = items.filter((o) => o.i !== index).sort((a, b) => a.s - b.s);
              const tc = at + dSelf / 2;
              let slot = others.findIndex((o) => tc < o.s + o.d / 2);
              if (slot < 0) slot = others.length;
              const seq = [...others.slice(0, slot), self, ...others.slice(slot)];
              // 首段不在开头时保持链的锚点，不强行吸头
              let t = Math.max(0, seq[0].s);
              let shift = 0;
              for (const o of seq) {
                tl[kind][o.i].at = kind === "video" ? Math.max(0, t - shift) : t;
                t += o.d;
                if (kind === "video" && o.i < tl.video.length - 1) shift += transAt(o.i).delay;
              }
              renderTimelineSoft();
              return;
            }
            let at = Math.max(0, startAt + dx / pps());
            clip.at = at;
            block.style.left = at * pps() + "px";
            return;
          }
          block.style.transform = `translateX(${dx}px)`;
          return;
        }
        inEl.value = String(Math.round(clip.in * 10) / 10);
        outEl.value = String(Math.round(clip.out * 10) / 10);
        renderTimelineSoft();
      };
      const up = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        if (!moved && mode === "move") { renderTimeline(); return; }
        if (mode === "move" && moved && tl.mode !== "pack") {
          saveTimeline(); renderTimeline(); return;
        }
        if (mode === "move" && moved) {
          const rect = trackEl.getBoundingClientRect();
          const br = block.getBoundingClientRect();
          const centerPx = (br.left + br.right) / 2;
          const tCenter = (centerPx - rect.left) / pps();
          const cum = [];
          let acc = 0;
          for (const c of tl[kind]) { acc += clipDur(c); cum.push(acc); }
          let target = cum.findIndex((v) => v > tCenter);
          if (target < 0) target = tl[kind].length - 1;
          const [clip] = tl[kind].splice(index, 1);
          tl[kind].splice(target, 0, clip);
          selected = { track: kind, index: target };
        }
        saveTimeline();
        renderTimeline();
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    };
    hl.addEventListener("pointerdown", (e) => onDown(e, "l"));
    hr.addEventListener("pointerdown", (e) => onDown(e, "r"));
    block.addEventListener("pointerdown", (e) => {
      if (e.target === hl || e.target === hr) return;
      onDown(e, "move");
    });
  }

  function renderTimelineSoft() {
    const P = pps();
    const { pos } = layout();
    const paint = (trackEl, list, kind) => {
      const blocks = trackEl.querySelectorAll(".xnd-edit-clip");
      list.forEach((c, i) => {
        const b = blocks[i];
        if (b) {
          b.style.left = (kind === "video" ? pos[i] : audioPos(i)) * P + "px";
          b.style.width = Math.max(4, clipDur(c) * P) + "px";
          const lbl = b.querySelector(".lbl");
          if (lbl) lbl.textContent = `${c.name} [${fmtSec(c.in)}→${fmtSec(c.out)}]`;
        }
      });
    };
    paint(trackVideo, tl.video, "video");
    paint(trackAudio, tl.audio, "audio");
  }

  /** 播放头分割（剪映式 ✂）：优先分割播放头所在片段，其次选中片段 */
  function splitAtPlayhead() {
    const { pos } = layout();
    const containsVideo = (idx) => {
      const d = clipDur(tl.video[idx]);
      return playOffset > pos[idx] + 0.05 && playOffset < pos[idx] + d - 0.05;
    };
    const containsAudio = (idx) => {
      const s = audioPos(idx);
      const d = clipDur(tl.audio[idx]);
      return playOffset > s + 0.05 && playOffset < s + d - 0.05;
    };
    // 字幕：选中或播放头所在 cue
    const subIdx = (() => {
      if (selected && selected.track === "sub") {
        const c = tl.subs[selected.index];
        if (c && playOffset > c.start + 0.05 && playOffset < c.end - 0.05) return selected.index;
      }
      return tl.subs.findIndex((c) => playOffset > c.start + 0.05 && playOffset < c.end - 0.05);
    })();
    let kind = null, idx = -1;
    for (let k = 0; k < tl.video.length; k++) if (containsVideo(k)) { kind = "video"; idx = k; break; }
    if (!kind) for (let k = 0; k < tl.audio.length; k++) if (containsAudio(k)) { kind = "audio"; idx = k; break; }
    if (!kind && subIdx >= 0) {
      const cue = tl.subs[subIdx];
      pushUndo();
      const a = { ...cue, end: playOffset };
      const b = { ...cue, start: playOffset };
      tl.subs.splice(subIdx, 1, a, b);
      selected = { track: "sub", index: subIdx + 1 };
      saveTimeline(); renderTimeline();
      setStatus(`字幕已在 ${fmtSec(playOffset)} 分割`, "ok");
      return;
    }
    if (!kind) {
      // 回退：选中片段若包含播放头也分割
      if (selected && selected.track !== "sub") {
        if (selected.track === "video" && containsVideo(selected.index)) { kind = "video"; idx = selected.index; }
        else if (selected.track === "audio" && containsAudio(selected.index)) { kind = "audio"; idx = selected.index; }
      }
    }
    if (!kind) { setStatus("播放头处没有可分割的片段。", "err"); return; }
    selected = { track: kind, index: idx };
    pushUndo();
    if (kind === "video") {
      const clip = tl.video[idx];
      const local = playOffset - pos[idx];
      const cut = Number(clip.in) + local;
      const right = { ...clip, id: Math.random().toString(36).slice(2, 8), in: cut, out: clip.out };
      clip.out = cut;
      tl.video.splice(idx + 1, 0, right);
      tl.trans = tl.trans.slice(0, idx).concat(["none"], tl.trans.slice(idx));
      selected.index = idx + 1;
      rechainSnap("video");
      saveTimeline(); renderTimeline();
      setStatus(`视频已在 ${fmtSec(playOffset)} 分割为两段`, "ok");
      return;
    }
    const clip = tl.audio[idx];
    const local = playOffset - audioPos(idx);
    const cut = Number(clip.in) + local;
    const right = { ...clip, id: Math.random().toString(36).slice(2, 8), in: cut, out: clip.out };
    clip.out = cut;
    tl.audio.splice(idx + 1, 0, right);
    selected.index = idx + 1;
    rechainSnap("audio");
    saveTimeline(); renderTimeline();
    setStatus(`音频已在 ${fmtSec(playOffset)} 分割为两段`, "ok");
  }

  function ensurePlayers() {
    if (va) return;
    stageEl.innerHTML = "";
    va = document.createElement("video");
    vb = document.createElement("video");
    va.playsInline = true; vb.playsInline = true;
    flashEl = document.createElement("div");
    flashEl.className = "xnd-edit-flash";
    subEl = document.createElement("div");
    subEl.className = "xnd-edit-sub";
    audioEl = document.createElement("audio");
    stageEl.append(va, vb, flashEl, subEl, audioEl);
    applyFilterCss();
  }
  function applyFilterCss() {
    const f = FILTERS[filterEl.value] || FILTERS.none;
    const css = f.css || "";
    if (va) va.style.filter = css;
    if (vb) vb.style.filter = css;
    stageEl.dataset.vignette = f.vignette ? "1" : "0";
  }

  function playPos() { return playing ? playOffset + (Date.now() - playStart) / 1000 : playOffset; }

  /** 预览转场合成：按类型给上层视频加 CSS 效果 */
  function applyTransPreview(topEl, name, p) {
    topEl.style.opacity = "1";
    topEl.style.clipPath = "";
    topEl.style.transform = "";
    topEl.style.filter = FILTERS[filterEl.value].css || "";
    switch (name) {
      case "fade": case "dissolve": case "pixelize": case "radial": case "hblur":
      case "smoothleft": case "smoothright":
        topEl.style.opacity = String(p); break;
      case "fadewhite":
        flashEl.style.background = "#fff"; flashEl.style.opacity = String(Math.sin(p * Math.PI)); break;
      case "fadeblack":
        flashEl.style.background = "#000"; flashEl.style.opacity = String(Math.sin(p * Math.PI)); break;
      case "wipeleft": topEl.style.clipPath = `inset(0 0 0 ${(1 - p) * 100}%)`; break;
      case "wiperight": topEl.style.clipPath = `inset(0 ${p * 100}% 0 0)`; break;
      case "wipeup": topEl.style.clipPath = `inset(${(1 - p) * 100}% 0 0 0)`; break;
      case "wipedown": topEl.style.clipPath = `inset(0 0 ${p * 100}% 0)`; break;
      case "slideleft": topEl.style.transform = `translateX(${(1 - p) * 60}%)`; break;
      case "slideright": topEl.style.transform = `translateX(${-(1 - p) * 60}%)`; break;
      case "slideup": topEl.style.transform = `translateY(${(1 - p) * 60}%)`; break;
      case "slidedown": topEl.style.transform = `translateY(${-(1 - p) * 60}%)`; break;
      case "circleopen": topEl.style.clipPath = `circle(${p * 75}% at 50% 50%)`; break;
      case "circleclose": topEl.style.clipPath = `circle(${(1 - p) * 75}% at 50% 50%)`; break;
      default: topEl.style.opacity = String(p);
    }
    if (name !== "fadewhite" && name !== "fadeblack") flashEl.style.opacity = "0";
  }

  function setClipOn(el, clip, localT) {
    const key = clip.url + "|" + clip.id;
    if (el.dataset.key !== key) {
      el.dataset.key = key;
      el.src = clip.url;
      el.currentTime = Number(clip.in) + localT;
      el.play().catch(() => {});
    } else if (Math.abs(el.currentTime - (Number(clip.in) + localT)) > 0.5) {
      el.currentTime = Number(clip.in) + localT;
    }
    el.volume = Math.max(0, Math.min(2, Number(clip.vol ?? 1)));
  }

  function startPlayback(fromT = 0) {
    if (!tl.video.length && !tl.audio.length) { setStatus("时间线上还没有片段。", "err"); return; }
    ensurePlayers();
    playing = true;
    paused = false;
    playStart = Date.now();
    playOffset = fromT;
    const tick = () => {
      if (!playing) return;
      const t = playPos();
      const { pos, total } = layout();
      let vi = -1, vLocal = 0, transP = -1, transName = "", nextVi = -1, nextLocal = 0;
      for (let i = 0; i < tl.video.length; i++) {
        const d = clipDur(tl.video[i]);
        if (t >= pos[i] && t < pos[i] + d) { vi = i; vLocal = t - pos[i]; break; }
      }
      if (vi >= 0 && vi < tl.video.length - 1) {
        const tr = transAt(vi);
        const winStart = pos[vi + 1];
        if (tr.d > 0 && t >= winStart && t < winStart + tr.d) {
          transP = (t - winStart) / tr.d;
          transName = tr.name;
          nextVi = vi + 1;
          nextLocal = t - winStart;
        }
      }
      if (vi >= 0) {
        setClipOn(va, tl.video[vi], vLocal);
        va.style.zIndex = "1";
        va.style.opacity = "1";
        if (nextVi >= 0) {
          setClipOn(vb, tl.video[nextVi], nextLocal);
          vb.style.zIndex = "2";
          applyTransPreview(vb, transName, Math.max(0, Math.min(1, transP)));
        } else {
          vb.dataset.key = "";
          vb.style.opacity = "0";
          flashEl.style.opacity = "0";
        }
      } else { va.pause(); vb.dataset.key = ""; }
      let ai = -1, aLocal = 0;
      for (let i = 0; i < tl.audio.length; i++) {
        const s = audioPos(i);
        if (t >= s && t < s + clipDur(tl.audio[i])) { ai = i; aLocal = t - s; break; }
      }
      if (ai >= 0) {
        const c = tl.audio[ai];
        const key = c.url + "|" + c.id;
        if (audioEl.dataset.key !== key) { audioEl.dataset.key = key; audioEl.src = c.url; audioEl.currentTime = Number(c.in) + aLocal; audioEl.play().catch(() => {}); }
        else if (Math.abs(audioEl.currentTime - (Number(c.in) + aLocal)) > 0.5) audioEl.currentTime = Number(c.in) + aLocal;
        audioEl.volume = Math.max(0, Math.min(2, Number(c.vol ?? 1)));
      } else audioEl.pause();
      const cue = tl.subs.find((c) => t >= c.start && t <= c.end);
      subEl.textContent = cue ? cue.text : "";
      panel.querySelectorAll(".xnd-edit-play").forEach((p) => { p.style.left = t * pps() + "px"; });
      if (t >= total) { stopPlayback(); setStatus("播放结束。"); return; }
      playTimer = requestAnimationFrame(tick);
    };
    tick();
    renderTimeline();
    setStatus("时间线播放中…（转场实时合成）");
  }

  function stopPlayback() {
    playing = false;
    paused = false;
    playOffset = 0;
    playStart = 0;
    cancelAnimationFrame(playTimer);
    try { va && va.pause(); } catch (_) {}
    try { vb && vb.pause(); } catch (_) {}
    try { audioEl && audioEl.pause(); } catch (_) {}
    if (flashEl) flashEl.style.opacity = "0";
    if (subEl) subEl.textContent = "";
    renderTimeline();
  }

  /** 暂停在当前播放进度：冻结时间指针，再点播放从此位置续播 */
  function pausePlayback() {
    if (!playing) return;
    playOffset = Math.min(layout().total, playPos());
    playing = false;
    paused = true;
    cancelAnimationFrame(playTimer);
    try { va && va.pause(); } catch (_) {}
    try { vb && vb.pause(); } catch (_) {}
    try { audioEl && audioEl.pause(); } catch (_) {}
    renderTimeline();
    setStatus(`已暂停于 ${fmtSec(playOffset)}（再点播放从此续播）`);
  }

  function previewItem(item) {
    ensurePlayers();
    stopPlayback();
    selected = null;
    selInfo.textContent = "未选中片段";
    volWrap.hidden = true;
    va.dataset.key = item.url;
    va.src = item.url;
    va.currentTime = 0;
    va.style.opacity = "1";
    vb.dataset.key = ""; vb.style.opacity = "0";
    va.play().catch(() => {});
    setStatus("预览：" + item.name);
  }

  async function refresh() {
    try {
      const resp = await fetch("/xiaoneng-director/edit/list", { cache: "no-store" });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      items = Array.isArray(payload.items) ? payload.items : [];
      renderLib();
      setStatus(`共 ${items.length} 个视频`);
    } catch (err) {
      setStatus("读取列表失败：" + (err?.message || err), "err");
    }
  }

  // ── 事件绑定 ──────────────────────────────────────────────
  panel.querySelector('[data-action="edit-refresh"]').addEventListener("click", () => refresh());
  panel.querySelector('[data-action="edit-import"]').addEventListener("click", () => fileEl.click());
  fileEl.addEventListener("change", async () => {
    const file = fileEl.files && fileEl.files[0];
    fileEl.value = "";
    if (!file) return;
    setStatus("导入中：" + file.name);
    try {
      const form = new FormData();
      form.append("file", file, file.name);
      const resp = await fetch("/xiaoneng-director/edit/import", { method: "POST", body: form });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      setStatus("已导入：" + payload.item.name, "ok");
      await refresh();
    } catch (err) { setStatus("导入失败：" + (err?.message || err), "err"); }
  });
  panel.querySelector('[data-action="edit-import-sub"]').addEventListener("click", () => srtEl.click());
  srtEl.addEventListener("change", async () => {
    const file = srtEl.files && srtEl.files[0];
    srtEl.value = "";
    if (!file) return;
    try {
      pushUndo();
      tl.subs = parseSrt(await file.text());
      renderTimeline(); saveTimeline();
      setStatus(`字幕已导入：${tl.subs.length} 条`, "ok");
    } catch (err) { setStatus("字幕解析失败：" + (err?.message || err), "err"); }
  });
  // 自动字幕：识别时间线音频，按所选语言生成（不符则翻译）
  panel.querySelector('[data-action="edit-autosub"]').addEventListener("click", async () => {
    const lang = subLangEl.value;
    setStatus("自动字幕识别中…（首次需下载识别模型，约 1~2 分钟）");
    try {
      let api = {};
      const resp = await fetch("/xiaoneng-director/edit/subs-auto", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          lang,
          mode: tl.mode || "pack",
          video: tl.video.map((c) => ({ rel: c.rel, in: c.in, out: c.out, vol: c.vol ?? 1, at: Number(c.at) || 0 })),
          audio: tl.audio.map((c) => ({ rel: c.rel, in: c.in, out: c.out, vol: c.vol ?? 1, at: Number(c.at) || 0 })),
          api,
        }),
      });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      pushUndo();
      tl.subs = Array.isArray(payload.cues) ? payload.cues : [];
      selected = null;
      selInfo.textContent = "未选中片段";
      subTextEl.value = "";
      volWrap.hidden = true;
      saveTimeline(); renderTimeline();
      setStatus(`自动字幕已生成 ${tl.subs.length} 条（识别为 ${payload.detected || "?"}${payload.translated ? "，已翻译为所选语言" : ""}）`, "ok");
    } catch (err) { setStatus("自动字幕失败：" + (err?.message || err), "err"); }
  });
  // 手动加字幕：在播放头处建 cue 并进入编辑态
  panel.querySelector('[data-action="edit-add-sub"]').addEventListener("click", () => {
    const start = Math.round(playOffset * 10) / 10;
    pushUndo();
    tl.subs.push({ start, end: Math.round((start + 2) * 10) / 10, text: "" });
    tl.subs.sort((a, b) => a.start - b.start);
    saveTimeline();
    renderTimeline();
    const newCue = tl.subs.find((c) => c.start === start && !c.text);
    const idx = newCue ? tl.subs.indexOf(newCue) : -1;
    const blk = idx >= 0 ? trackSub.querySelector(`.xnd-edit-clip[data-cue-index="${idx}"]`) : null;
    if (blk) openSubEditor(idx, blk);
    setStatus(`已在 ${fmtSec(start)} 新建字幕：直接输入文字，回车确认`, "ok");
  });
  panel.querySelector('[data-action="edit-play"]').addEventListener("click", () => {
    startPlayback(playOffset);
  });
  panel.querySelector('[data-action="edit-pause"]').addEventListener("click", pausePlayback);
  panel.querySelector('[data-action="edit-stop"]').addEventListener("click", stopPlayback);
  panel.querySelector('[data-action="edit-split"]').addEventListener("click", splitAtPlayhead);
  panel.querySelector('[data-action="edit-undo"]').addEventListener("click", undo);
  panel.querySelector('[data-action="edit-redo"]').addEventListener("click", redo);
  volEl.addEventListener("input", () => {
    if (!selected || selected.track === "sub") return;
    const clip = tl[selected.track][selected.index];
    if (!clip) return;
    clip.vol = Number(volEl.value);
    if (va) va.volume = clip.vol;
    if (audioEl) audioEl.volume = clip.vol;
    saveTimeline();
  });
  // 放置模式开关：吸头 / 段间吸附 / 随意放置
  const modesEl = panel.querySelector('[data-role="edit-modes"]');
  function syncModeButtons() {
    modesEl.querySelectorAll("button").forEach((b) =>
      b.classList.toggle("active", b.dataset.xndMode === (tl.mode || "pack")));
  }
  modesEl.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-xnd-mode]");
    if (!b) return;
    const m = b.dataset.xndMode;
    // 重复点击「段间吸附」也生效：作为一键对齐（重排磁吸链）
    if (m === tl.mode && m !== "snap") return;
    pushUndo();
    const prev = tl.mode || "pack";
    tl.mode = m;
    if (m === "snap") {
      rechainSnap("video");
      rechainSnap("audio");
    } else if (m !== "pack" && prev === "pack") {
      let cv = 0, ca = 0;
      for (let i = 0; i < tl.video.length; i++) {
        tl.video[i].at = cv;
        cv += clipDur(tl.video[i]);
        if (i < tl.video.length - 1) cv -= Math.min(transAt(i).d, clipDur(tl.video[i]) / 2, clipDur(tl.video[i + 1]) / 2);
      }
      for (let i = 0; i < tl.audio.length; i++) { tl.audio[i].at = ca; ca += clipDur(tl.audio[i]); }
    }
    syncModeButtons();
    saveTimeline(); renderTimeline();
    setStatus(m === "pack" ? "放置：吸头（从开头顺序排满）"
      : m === "snap" ? "放置：段间吸附（段与段齐平相接，不重叠不留缝）"
        : "放置：随意放置（任意定位、任意空隙）", "ok");
  });
  panel.querySelector('[data-action="edit-apply"]').addEventListener("click", () => {
    if (!selected) { setStatus("先点选一个片段或字幕块。", "err"); return; }
    pushUndo();
    if (selected.track === "sub") {
      const cue = tl.subs[selected.index];
      cue.start = Math.max(0, Number(inEl.value) || 0);
      cue.end = Math.max(cue.start + 0.1, Number(outEl.value) || 0);
      cue.text = subTextEl.value;
      tl.subs.sort((a, b) => a.start - b.start);
      renderTimeline(); saveTimeline();
      setStatus(`字幕已更新：${fmtSec(cue.start)}~${fmtSec(cue.end)}「${cue.text}」`, "ok");
      return;
    }
    const clip = tl[selected.track][selected.index];
    const iN = Math.max(0, Number(inEl.value) || 0);
    const oN = Math.max(iN + 0.1, Number(outEl.value) || 0);
    clip.in = iN; clip.out = oN;
    renderTimeline(); saveTimeline();
    setStatus(`已裁剪 ${clip.name} → ${fmtSec(iN)}~${fmtSec(oN)}`, "ok");
  });
  panel.querySelector('[data-action="edit-left"]').addEventListener("click", () => moveClip(-1));
  panel.querySelector('[data-action="edit-right"]').addEventListener("click", () => moveClip(1));
  function moveClip(dir) {
    if (!selected || selected.track === "sub") return;
    const list = tl[selected.track];
    const j = selected.index + dir;
    if (j < 0 || j >= list.length) return;
    pushUndo();
    [list[selected.index], list[j]] = [list[j], list[selected.index]];
    selected.index = j;
    renderTimeline(); saveTimeline();
  }
  panel.querySelector('[data-action="edit-delclip"]').addEventListener("click", () => {
    if (!selected) return;
    pushUndo();
    if (selected.track === "sub") tl.subs.splice(selected.index, 1);
    else {
      tl[selected.track].splice(selected.index, 1);
      rechainSnap(selected.track);
    }
    selected = null;
    selInfo.textContent = "未选中片段";
    subTextEl.value = "";
    volWrap.hidden = true;
    renderTimeline(); saveTimeline();
  });
  transEl.addEventListener("change", () => {
    if (!selected || selected.track !== "video") { setStatus("转场作用于视频轨相邻片段：先选中前一段。", "err"); return; }
    pushUndo();
    const name = transEl.value;
    if (name === "none") tl.trans[selected.index] = "none";
    else setTransAt(selected.index, name, Number(transDEl.value) || TRANS_DEFAULT_D, Number(transDelayEl.value) || 0);
    renderTimeline(); saveTimeline();
    const tr = transAt(selected.index);
    setStatus(name === "none" ? "转场：无（硬切）"
      : `转场：${name} · 时长 ${tr.d}s · 延迟 ${tr.delay}s`, "ok");
  });
  function updateTransTiming() {
    if (!selected || selected.track !== "video" || transEl.value === "none") return;
    pushUndo();
    setTransAt(selected.index, transEl.value, Number(transDEl.value), Number(transDelayEl.value));
    renderTimeline(); saveTimeline();
    const tr = transAt(selected.index);
    setStatus(`转场：${transEl.value} · 时长 ${tr.d}s · 延迟 ${tr.delay}s`);
  }
  transDEl.addEventListener("change", updateTransTiming);
  transDelayEl.addEventListener("change", updateTransTiming);
  filterEl.addEventListener("change", applyFilterCss);
  rulerEl.addEventListener("pointerdown", (e) => {
    const rect = rulerEl.getBoundingClientRect();
    playOffset = Math.max(0, (e.clientX - rect.left) / pps());
    const { total } = layout();
    playOffset = Math.min(playOffset, total);
    panel.querySelectorAll(".xnd-edit-play").forEach((p) => { p.style.left = playOffset * pps() + "px"; p.style.display = ""; });
    setStatus(`播放头定位到 ${fmtSec(playOffset)}`);
  });
  // 剪映式缩放：Ctrl+滚轮
  scrollEl.addEventListener("wheel", (e) => {
    if (!(e.ctrlKey || e.metaKey)) return;
    e.preventDefault();
    const cur = zoom > 0 ? zoom : pps();
    zoom = Math.max(2, Math.min(800, cur * Math.exp(-e.deltaY * 0.0015)));
    renderTimeline();
  }, { passive: false });

  // 剪映式快捷键（仅剪辑模式、焦点不在输入框时生效）
  const doc = shell.ownerDocument || document;
  doc.addEventListener("keydown", (e) => {
    if (shell.dataset.mode !== "edit") return;
    const tag = (e.target && e.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea" || (e.target && e.target.isContentEditable)) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
    if (e.ctrlKey || e.metaKey) return;
    switch (e.code) {
      case "Space":
        e.preventDefault();
        if (playing) pausePlayback(); else startPlayback(playOffset);
        break;
      case "KeyS":
        e.preventDefault(); splitAtPlayhead();
        break;
      case "Delete":
      case "Backspace":
        e.preventDefault();
        panel.querySelector('[data-action="edit-delclip"]').click();
        break;
      case "ArrowLeft": {
        e.preventDefault();
        const step = e.shiftKey ? 1 : 0.1;
        playOffset = Math.max(0, playOffset - step);
        panel.querySelectorAll(".xnd-edit-play").forEach((p) => { p.style.left = playOffset * pps() + "px"; p.style.display = ""; });
        break;
      }
      case "ArrowRight": {
        e.preventDefault();
        const step = e.shiftKey ? 1 : 0.1;
        playOffset = Math.min(layout().total, playOffset + step);
        panel.querySelectorAll(".xnd-edit-play").forEach((p) => { p.style.left = playOffset * pps() + "px"; p.style.display = ""; });
        break;
      }
      case "Equal": case "NumpadAdd":
        e.preventDefault();
        zoom = Math.max(2, Math.min(800, (zoom > 0 ? zoom : pps()) * 1.25));
        renderTimeline();
        break;
      case "Minus": case "NumpadSubtract":
        e.preventDefault();
        zoom = Math.max(2, Math.min(800, (zoom > 0 ? zoom : pps()) / 1.25));
        renderTimeline();
        break;
      default: break;
    }
  });

  // 出片管线：普通剪辑（ffmpeg） / Remotion 编排（React 工程渲染）
  const pipeEl = panel.querySelector('[data-role="edit-pipe"]');
  let pipeMode = "ffmpeg";
  try { pipeMode = localStorage.getItem("xnd.edit.pipe.v1") === "remotion" ? "remotion" : "ffmpeg"; } catch (_) {}
  function syncPipeButtons() {
    pipeEl.querySelectorAll("button").forEach((b) =>
      b.classList.toggle("active", b.dataset.xndPipe === pipeMode));
  }
  pipeEl.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-xnd-pipe]");
    if (!b || b.dataset.xndPipe === pipeMode) return;
    pipeMode = b.dataset.xndPipe;
    try { localStorage.setItem("xnd.edit.pipe.v1", pipeMode); } catch (_) {}
    syncPipeButtons();
    setStatus(pipeMode === "remotion"
      ? "出片管线：Remotion 编排（时间线转 React 工程渲染，适合口播/字幕视频）"
      : "出片管线：普通剪辑（ffmpeg 重编码）", "ok");
  });

  // Remotion 后台任务：顶栏「运行/停止」统一控制（忙标志 + 急停钩子）
  window.__xndEditRun = () => panel.querySelector('[data-action="edit-export"]').click();
  let activeRemotionJob = null;
  function setRemotionBusy(v) {
    window.__xndRemotionBusy = v;
    try { window.__xndPaintGlobalButtons?.(); } catch (_) { /* ignore */ }
  }
  window.__xndRemotionStop = async () => {
    if (!activeRemotionJob) return false;
    const jid = activeRemotionJob;
    activeRemotionJob = null;
    setRemotionBusy(false);
    try {
      await fetch("/xiaoneng-director/edit/remotion-stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: jid }),
      });
    } catch (_) { /* ignore */ }
    return true;
  };

  panel.querySelector('[data-action="edit-export"]').addEventListener("click", async () => {
    if (!tl.video.length) { setStatus("视频轨为空，无法导出。", "err"); return; }
    const viaRemotion = pipeMode === "remotion";
    setStatus(viaRemotion ? "Remotion 编排启动中…（首次需安装依赖，约几分钟）" : "导出中…（ffmpeg 重编码）");
    try {
      let api = {};
      const resp = await fetch(viaRemotion ? "/xiaoneng-director/edit/remotion-export" : "/xiaoneng-director/edit/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: tl.mode || "pack",
          video: tl.video.map((c) => ({ rel: c.rel, in: c.in, out: c.out, vol: c.vol ?? 1, at: Number(c.at) || 0 })),
          audio: tl.audio.map((c) => ({ rel: c.rel, in: c.in, out: c.out, vol: c.vol ?? 1, at: Number(c.at) || 0 })),
          subs: tl.subs,
          trans: tl.trans.map((t) => (typeof t === "object" ? t : { name: t === "none" ? "none" : "fade", d: Number(t) || 0 })),
          filter: filterEl.value,
          api,
        }),
      });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      if (!viaRemotion) {
        setStatus("已导出：" + payload.item.name, "ok");
        await refresh();
        return;
      }
      // Remotion：轮询后台任务，顶栏停止可随时急停
      activeRemotionJob = payload.jobId;
      setRemotionBusy(true);
      for (;;) {
        await new Promise((r) => setTimeout(r, 2000));
        if (!activeRemotionJob) { setStatus("Remotion 渲染已停止。", "err"); return; }
        const stResp = await fetch("/xiaoneng-director/edit/remotion-status?id=" + encodeURIComponent(activeRemotionJob));
        const st = await stResp.json();
        if (st.status === "running") {
          setStatus(`Remotion 渲染中… ${st.elapsed}s` + (st.logTail ? " · " + st.logTail.slice(-60).replace(/\s+/g, " ") : ""), "");
          continue;
        }
        activeRemotionJob = null;
        setRemotionBusy(false);
        if (st.status === "done") {
          setStatus(`Remotion 成片已渲染：${st.item.name}（工程保留在 remotion/ 目录可继续改）`, "ok");
          await refresh();
          return;
        }
        if (st.status === "cancelled") { setStatus("Remotion 渲染已停止。", "err"); return; }
        throw new Error(st.error || "渲染失败");
      }
    } catch (err) {
      activeRemotionJob = null;
      setRemotionBusy(false);
      setStatus((viaRemotion ? "Remotion 编排失败：" : "导出失败：") + (err?.message || err), "err");
    }
  });

  const mo = new MutationObserver(() => {
    if (shell.dataset.mode === "edit") { loadTimeline(); syncModeButtons(); renderTimeline(); }
  });
  mo.observe(shell, { attributes: true, attributeFilter: ["data-mode"] });

  loadTimeline();
  syncModeButtons();
  syncPipeButtons();
  renderTimeline();
  refresh();
  return { refresh };
}
