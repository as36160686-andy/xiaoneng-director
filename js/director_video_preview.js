// ============================================================
// 导演台（MiniMaxH3TimelinePlanner）内建视频预览
//   吸收自 XB_ToolBox 的 xb_video_preview.js / xb_preview_restore.js /
//   xb_save_video.js，使导演台不再依赖 XB_ToolBox 即可显示视频预览。
//
//   · 自动播放 / 悬停出声 / 节点尺寸钉住   （原 xb_video_preview.js）
//   · 输出记忆与还原：刷新、载入、复制粘贴后继续显示上一次生成的视频
//     （原 xb_preview_restore.js）
//   · 文件名前缀标记展开 %date:yyyy-MM-dd% / %节点名.控件名%
//     （原 xb_save_video.js；核心保存节点不在前端展开白名单里，
//      不展开就会生成 output/…/%date:yyyy-MM-dd%/ 这种非法目录名）
//
//   前端执行结果按「节点 id」存在内存里，子图展开的 OUTPUT_NODE
//   （MiniMaxH3DirectorSaveVideo）的 executed 事件带 display_node 指回
//   导演台节点，前端已把输出归并进导演台节点；本模块再把它记进
//   properties（随工作流/剪贴板走），之后在载入/粘贴时塞回。
//   文件被删的情况用一次 HEAD 请求挡掉，避免出现「视频加载失败」错误框。
// ============================================================

const LAST_OUTPUT_PROP = "directorLastOutput";
const PIN_KEY = "directorPinnedSize";
const MIN_PREVIEW = 80;          // Nodes 2.0：.video-preview 的 CSS 最小高度
const CLASSIC_PREVIEW_MIN = -8;  // 经典模式：预览部件的 computeLayoutSize 最小宽高

// ── 尺寸钉住辅助 ────────────────────────────────────────────
function sizePair(size) {
    const w = Math.round(Number(size?.[0]));
    const h = Math.round(Number(size?.[1]));
    return w > 0 && h > 0 ? [w, h] : null;
}

function readPin(node) {
    return sizePair(node?.properties?.[PIN_KEY]);
}

function writePin(node, size) {
    const pair = sizePair(size);
    if (!pair) return;
    node.properties = node.properties || {};
    const cur = node.properties[PIN_KEY];
    if (Number(cur?.[0]) === pair[0] && Number(cur?.[1]) === pair[1]) return;
    node.properties[PIN_KEY] = pair;
}

// 全局记录「鼠标是否按下 / 按在哪个元素上 / 按下那一刻各节点的尺寸」：
// 只有「这次按下到松手之间尺寸变了」才算用户手动调整，其余变化一律是自动的。
let pointerHeld = false;
let pointerDownTarget = null;
let pointerDownSizes = null;
const pinWatchers = new Set();

function inActiveWorkflow(node) {
    try {
        const gid = node?.graph?.rootGraph?.id;
        const cur = app?.graph?.rootGraph?.id;
        if (!gid || !cur) return false;
        return String(gid) === String(cur);
    } catch (_) {
        return false;
    }
}

function nodeRootEl(node) {
    try {
        const own = node.domElement?.closest?.(".lg-node") || node.domElement;
        if (own) return own;
    } catch (_) { /* ignore */ }
    if (!inActiveWorkflow(node)) return null;
    return document.querySelector(`.lg-node[data-node-id="${node.id}"]`);
}

function ownsPointer(node, target) {
    if (target?.closest?.(".lg-node")) {
        return !!nodeRootEl(node)?.contains?.(target);
    }
    return !!node.is_selected;
}

function userIsResizing(node) {
    return (pointerHeld && ownsPointer(node, pointerDownTarget)) || !!node.__dirUserResizing;
}

function hookGlobalPointer() {
    if (window.__dirPinPointerHooked) return;
    window.__dirPinPointerHooked = true;
    window.addEventListener("pointerdown", (e) => {
        pointerHeld = true;
        pointerDownTarget = e.target;
        pointerDownSizes = new Map();
        for (const node of pinWatchers) {
            const size = sizePair(node.size);
            if (size) pointerDownSizes.set(node, size);
        }
    }, true);
    const release = () => {
        const target = pointerDownTarget;
        const sizes = pointerDownSizes;
        pointerHeld = false;
        pointerDownTarget = null;
        pointerDownSizes = null;
        for (const node of pinWatchers) {
            if (!node.graph) { pinWatchers.delete(node); continue; }
            if (!ownsPointer(node, target)) continue;
            const before = sizes?.get(node);
            const now = sizePair(node.size);
            if (!before || !now) continue;
            if (before[0] === now[0] && before[1] === now[1]) continue;
            writePin(node, now);
        }
    };
    window.addEventListener("pointerup", release, true);
    window.addEventListener("pointercancel", release, true);
}

/** 把节点尺寸钉回基准值；用户正在拖拽 → 当前尺寸成为新基准 */
function enforcePinnedSize(node) {
    const pin = readPin(node);
    if (!pin || node.flags?.collapsed) return false;
    const w = Math.round(Number(node.size?.[0]));
    const h = Math.round(Number(node.size?.[1]));
    if (!(w > 0 && h > 0)) return false;
    if (w === pin[0] && h === pin[1]) return false;
    if (userIsResizing(node)) {
        writePin(node, node.size);
        return false;
    }
    node.setSize([pin[0], pin[1]]);
    node.graph?.setDirtyCanvas?.(true, true);
    return true;
}

// ── 视频元素收集与预览部件 ──────────────────────────────────
function readToggle(node, name, fallback = true) {
    const w = (node.widgets || []).find((x) => x && (x.name === name || x.label === name));
    if (!w) return fallback;
    const v = w.value;
    if (v === false || v === 0 || v === "false" || v === "0") return false;
    return !!v;
}

function collectVideos(node) {
    const found = new Set();
    try {
        const own = node.domElement?.closest?.("[data-node-id]");
        const root = own || (inActiveWorkflow(node)
            ? document.querySelector(`[data-node-id="${node.id}"]`)
            : null);
        if (root) for (const v of root.querySelectorAll("video")) found.add(v);
    } catch (_) { /* ignore */ }
    try {
        const box = node.videoContainer;
        if (box) {
            if (box.tagName === "VIDEO") found.add(box);
            for (const v of box.querySelectorAll?.("video") || []) found.add(v);
        }
    } catch (_) { /* ignore */ }
    return found;
}

// ── 预览加载态 / 失败重试遮罩 ────────────────────────────────
function injectPreviewOverlayStyle() {
    if (document.getElementById("xnd-vp-style")) return;
    const style = document.createElement("style");
    style.id = "xnd-vp-style";
    style.textContent = `
        .xnd-vp-overlay { position:absolute; inset:0; display:flex; align-items:center; justify-content:center;
            background:rgba(8,12,18,.55); color:#dce5f5; font-size:12px; pointer-events:none; z-index:5; }
        .xnd-vp-overlay[hidden] { display:none; }
        .xnd-vp-overlay-box { display:flex; align-items:center; gap:8px; padding:6px 12px; border-radius:8px;
            background:rgba(20,26,36,.88); border:1px solid #3b4558; }
        .xnd-vp-overlay-spin { width:14px; height:14px; border-radius:50%; border:2px solid #2b3241;
            border-top-color:#4fe0d8; animation:xnd-vp-rot 1s linear infinite; flex:none; }
        @keyframes xnd-vp-rot { to { transform:rotate(360deg); } }
        .xnd-vp-overlay button { pointer-events:auto; height:22px; padding:0 10px; border-radius:6px;
            border:1px solid #3f5a8a; background:#1d2c47; color:#dce5f5; font:inherit; font-size:11px; cursor:pointer; }
        .xnd-vp-overlay button:hover { background:#27395c; border-color:#5579b3; }
    `;
    document.head.appendChild(style);
}

/** state: "hidden" | "loading" | "error"；遮罩盖在视频父容器上，不拦截鼠标（重试按钮除外） */
export function setVideoOverlay(v, state) {
    // 独立工作台的成片 <video> 不经过 setupDirectorPreview，这里自行补状态
    const st = v.__dirVideoPreview || (v.__dirVideoPreview = { src: "", autoplay: null });
    if (!st) return;
    if (state !== "hidden" && !st.overlay) {
        const parent = v.parentElement;
        if (!parent) return;
        try {
            const pos = getComputedStyle(parent).position;
            if (!pos || pos === "static") parent.style.position = "relative";
        } catch (_) { /* ignore */ }
        const ov = document.createElement("div");
        ov.className = "xnd-vp-overlay";
        ov.hidden = true;
        ov.innerHTML = '<div class="xnd-vp-overlay-box"><span class="xnd-vp-overlay-spin"></span><span data-role="msg"></span><button type="button" data-role="retry" hidden>重试</button></div>';
        ov.querySelector('[data-role="retry"]').addEventListener("click", (e) => {
            e.stopPropagation();
            e.preventDefault();
            st.failed = false;
            setVideoOverlay(v, "loading");
            try { v.load(); } catch (_) { /* ignore */ }
        });
        parent.appendChild(ov);
        st.overlay = ov;
    }
    const ov = st.overlay;
    if (!ov) return;
    if (state === "loading" && v.readyState >= 3) { ov.hidden = true; return; }
    if (state === "hidden") { ov.hidden = true; return; }
    ov.hidden = false;
    ov.querySelector('[data-role="msg"]').textContent = state === "error" ? "预览加载失败" : "预览加载中…";
    ov.querySelector('[data-role="retry"]').hidden = state !== "error";
    ov.querySelector(".xnd-vp-overlay-spin").style.display = state === "error" ? "none" : "";
}

/** 给视频元素挂加载/错误事件（只挂一次） */
export function hookVideoOverlayEvents(v) {
    const st = v.__dirVideoPreview || (v.__dirVideoPreview = { src: "", autoplay: null });
    if (st.overlayHooked) return;
    st.overlayHooked = true;
    injectPreviewOverlayStyle();
    v.addEventListener("loadstart", () => {
        st.failed = false;
        if (v.currentSrc || v.src) setVideoOverlay(v, "loading");
    });
    v.addEventListener("waiting", () => {
        if (!st.failed && v.readyState < 3) setVideoOverlay(v, "loading");
    });
    v.addEventListener("canplay", () => setVideoOverlay(v, "hidden"));
    v.addEventListener("playing", () => setVideoOverlay(v, "hidden"));
    v.addEventListener("error", () => {
        // 只有确实有源地址才报「加载失败」；空 src 不算
        if (v.currentSrc || v.src) {
            st.failed = true;
            setVideoOverlay(v, "error");
        }
    });
}

function previewWidget(node) {
    return (node.widgets || []).find(
        (x) => x && (x.name === "video-preview" || x.name === "videopreview"),
    );
}

function relaxPreviewMinSize(node) {
    const w = previewWidget(node);
    if (!w || w.__dirMinRelaxed) return;
    const cur = w.computeLayoutSize;
    if (typeof cur === "function") w.computeLayoutSize = cur;
    w.__dirMinRelaxed = true;
}

/** 把前端给的 computeLayoutSize 包一层：最小宽高归零，预览只吃节点里现有的空余高度 */
function clampLayoutFn(fn) {
    return function (...args) {
        let r;
        try { r = fn.apply(this, args); } catch (_) { r = undefined; }
        return { ...(r || {}), minHeight: CLASSIC_PREVIEW_MIN, minWidth: CLASSIC_PREVIEW_MIN };
    };
}

/** 用属性拦截把「video-preview」部件的 computeLayoutSize 永久套上 clamp */
function hookPreviewWidgetCreation(node) {
    if (node.__dirPreviewHooked) return;
    node.__dirPreviewHooked = true;
    const orig = node.addDOMWidget;
    if (typeof orig !== "function") return;
    node.addDOMWidget = function (name, type, element, options) {
        const w = orig.apply(this, arguments);
        if (w && (name === "video-preview" || name === "videopreview")) {
            let inner = null;
            try {
                Object.defineProperty(w, "computeLayoutSize", {
                    configurable: true,
                    get() { return inner; },
                    set(fn) { inner = typeof fn === "function" ? clampLayoutFn(fn) : fn; },
                });
                w.__dirMinRelaxed = true;
            } catch (_) { /* ignore */ }
        }
        return w;
    };
}

/** Nodes 2.0：预览组件自带 220px 最小高度，这里收到 80px */
function relaxNodes2PreviewMinSize(node) {
    let root = null;
    try {
        root = node.domElement?.closest?.("[data-node-id]") ||
            (inActiveWorkflow(node) ? document.querySelector(`[data-node-id="${node.id}"]`) : null);
    } catch (_) { return; }
    if (!root) return;
    const minH = `${MIN_PREVIEW}px`;
    for (const el of root.querySelectorAll(".video-preview")) {
        if (el.style.minHeight !== minH) el.style.minHeight = minH;
        if (el.style.minWidth !== "0px") el.style.minWidth = "0px";
    }
}

// ── 输出记忆与还原（properties + /history 双通道）───────────
function toEntries(value) {
    const list = Array.isArray(value) ? value : (value ? [value] : []);
    return list
        .filter((i) => i && typeof i === "object" && i.filename)
        .map((i) => ({ filename: i.filename, subfolder: i.subfolder || "", type: i.type || "output" }));
}

function entriesFromOutput(output) {
    return toEntries(output?.images || output?.video);
}

/** 跑完后把结果记进 properties（随工作流保存、随复制粘贴一起走） */
export function rememberDirectorOutput(node, output) {
    const list = entriesFromOutput(output);
    if (!list.length) return;
    node.properties = node.properties || {};
    if (JSON.stringify(node.properties[LAST_OUTPUT_PROP]) === JSON.stringify(list)) return;
    node.properties[LAST_OUTPUT_PROP] = list;
}

function viewUrl(entry) {
    const q = new URLSearchParams({
        filename: entry.filename,
        subfolder: entry.subfolder || "",
        type: entry.type || "output",
    });
    return `/view?${q}`;
}

async function stillExists(entry) {
    try {
        const r = await fetch(viewUrl(entry), { method: "HEAD" });
        return r.ok;
    } catch (_) {
        return false;
    }
}

const CHECK_CONCURRENCY = 6;

async function existingEntries(list) {
    const flags = new Array(list.length).fill(false);
    let next = 0;
    const worker = async () => {
        while (next < list.length) {
            const i = next++;
            flags[i] = await stillExists(list[i]);
        }
    };
    await Promise.all(Array.from({ length: Math.min(CHECK_CONCURRENCY, list.length) }, worker));
    return list.filter((_, i) => flags[i]);
}

/** 把历史结果塞回前端的结果仓库，预览就会像刚跑完一样出现 */
function applyPreview(node, list) {
    if (!app?.nodeOutputs || !list.length) return;
    if (!inActiveWorkflow(node)) return;
    app.nodeOutputs[node.id] = {
        images: list.map((e) => ({ filename: e.filename, subfolder: e.subfolder || "", type: e.type || "output" })),
        animated: list.map(() => true),
    };
    const kick = () => {
        if (!node.graph) return;
        try { node.onDrawBackground?.({}); } catch (_) { /* ignore */ }
        node.graph.setDirtyCanvas?.(true, true);
    };
    kick();
    for (const ms of [120, 500, 1200, 2500]) setTimeout(kick, ms);
}

function currentWorkflowId() {
    try {
        return app?.graph?.rootGraph?.id ?? null;
    } catch (_) {
        return null;
    }
}

/** 老工作流里没有记录时，去 /history 找这个节点最后一次的输出 */
async function findInHistory(node) {
    try {
        const wantWf = currentWorkflowId();
        if (!wantWf) return null;
        const res = await fetch("/history?max_items=64");
        const data = await res.json();
        const startTime = (h) => {
            for (const [name, payload] of h?.status?.messages || []) {
                if (name === "execution_start") return Number(payload?.timestamp) || 0;
            }
            return 0;
        };
        const hits = [];
        for (const h of Object.values(data || {})) {
            const list = toEntries(h?.outputs?.[node.id]?.images);
            if (!list.length) continue;
            if (!Array.isArray(h.prompt)) continue;
            const wfId = h.prompt[3]?.extra_pnginfo?.workflow?.id;
            if (!wfId || String(wfId) !== String(wantWf)) continue;
            const meta = h.prompt[2]?.[node.id];
            if (!meta || (meta.class_type && meta.class_type !== node.type)) continue;
            hits.push({ list, ts: startTime(h) });
        }
        hits.sort((a, b) => b.ts - a.ts);
        for (const hit of hits) {
            const ok = await existingEntries(hit.list);
            if (ok.length) return ok;
        }
    } catch (_) { /* ignore */ }
    return null;
}

const restoring = new Set();

/** 把 properties 里记住的预览还原到 app.nodeOutputs */
export async function restoreDirectorPreview(node, { fromHistory = true } = {}) {
    if (!node?.graph || !app?.nodeOutputs) return;
    if (!inActiveWorkflow(node)) return;
    if (restoring.has(node)) return;
    const cur = app.nodeOutputs[node.id];
    if (cur && (cur.images?.length || cur.video?.length)) return;

    restoring.add(node);
    try {
        const saved = toEntries(node.properties?.[LAST_OUTPUT_PROP]);
        if (saved.length) {
            const ok = await existingEntries(saved);
            if (ok.length) {
                if (ok.length !== saved.length) node.properties[LAST_OUTPUT_PROP] = ok;
                applyPreview(node, ok);
                return;
            }
            delete node.properties[LAST_OUTPUT_PROP];
        }
        if (!fromHistory) return;
        const fromHist = await findInHistory(node);
        if (fromHist) {
            node.properties = node.properties || {};
            node.properties[LAST_OUTPUT_PROP] = fromHist;
            applyPreview(node, fromHist);
        }
    } finally {
        restoring.delete(node);
    }
}

// ── 文件名前缀标记展开（%date:yyyy-MM-dd% / %节点名.控件名%）──
const DATE_PARTS = {
    d: (t) => t.getDate(),
    M: (t) => t.getMonth() + 1,
    H: (t) => t.getHours(),
    h: (t) => t.getHours(),
    m: (t) => t.getMinutes(),
    s: (t) => t.getSeconds(),
};

function formatDate(fmt, when = new Date()) {
    return String(fmt).replace(/dd?|MM?|HH?|hh?|mm?|ss?|yyy?y?/g, (tok) => {
        if (tok === "yy") return String(when.getFullYear()).slice(-2);
        if (tok === "yyyy") return String(when.getFullYear());
        const f = DATE_PARTS[tok[0]];
        if (!f) return tok;
        return String(f(when)).padStart(tok.length, "0");
    });
}

/** 遍历根图 + 所有子图（含嵌套）返回全部节点 */
function allNodes() {
    const out = [];
    const seenGraphs = new Set();
    const seenNodes = new Set();
    const visit = (g) => {
        if (!g || seenGraphs.has(g)) return;
        seenGraphs.add(g);
        for (const n of g._nodes || []) {
            if (!seenNodes.has(n)) { seenNodes.add(n); out.push(n); }
            if (n.subgraph) visit(n.subgraph);
        }
    };
    visit(app?.graph?.rootGraph || app?.graph);
    return out;
}

/** %date:yyyy-MM-dd% → 日期；%节点名.控件名% → 该控件的值（与核心 applyTextReplacements 一致） */
function applyTextReplacements(text) {
    if (typeof text !== "string" || !text.includes("%")) return text;
    const nodes = allNodes();
    return text.replace(/%([^%]+)%/g, (full, token) => {
        const seg = token.split(".");
        if (seg.length !== 2) {
            return seg[0].startsWith("date:") ? formatDate(seg[0].slice(5)) : full;
        }
        const [nodeName, widgetName] = seg;
        let hits = nodes.filter((n) => n.properties?.["Node name for S&R"] === nodeName);
        if (!hits.length) hits = nodes.filter((n) => n.title === nodeName);
        if (!hits.length) return full;
        const w = (hits[0].widgets || []).find((x) => x.name === widgetName);
        if (!w) return full;
        return String(w.value ?? "").replace(/[/?<>\\:*|"\u0000-\u001F\u007F]/g, "_");
    });
}

/** 给 filename_prefix 挂上标记展开（核心保存节点用 serializeValue 达到同样效果） */
function installPrefixExpansion(node) {
    const w = (node.widgets || []).find((x) => x.name === "filename_prefix");
    if (!w || w.__dirPrefixHook) return;
    w.__dirPrefixHook = true;
    w.serializeValue = () => applyTextReplacements(w.value);
}

// ── 控件隐藏（值保留、照常序列化）────────────────────────────
// 需求：导演台上一批「高级参数」控件默认收起，值不变、仍随工作流保存。
// width / height 由「比例 + 百万像素」选择器驱动、generation_seconds 由设置栏
//   的参考时长驱动，三者均改为程序化读写，原生输入框收起。
// 保留的控件：timeline_data / unet_name / clip_name / video_vae_name /
//   audio_vae_name / seed / live_preview / live_preview_every /
//   segment_cleanup / filename_prefix / control_after_generate
const HIDDEN_WIDGET_NAMES = new Set([
    "width", "height", "generation_seconds",
    "sampler_name", "scheduler", "steps",
    "denoise", "continue_audio_latent", "ref_image_size",
    "fps", "bit_depth", "color_space", "format", "autoplay",
    "clean_ram", "clean_vram",
    "sound_mode", "sound_volume", "sound_file",
]);
// format 动态下拉的子控件序列化名为点号嵌套形式（format.codec、
// format.codec.encoding、format.codec.crf…），用前缀匹配一并收起。
const HIDDEN_WIDGET_NAME_PATTERN = /^format\./;

/** 把隐藏控件的 DOM 宿主收起来（幂等；Nodes 2.0 的 DOM 部件会被重建，需反复执行） */
function hideWidgetDom(widget) {
    const el = widget.element || widget.inputEl;
    if (!el) return false;
    const host = el.closest?.(".dom-widget") || el.parentElement;
    el.style.setProperty("display", "none", "important");
    el.style.setProperty("pointer-events", "none", "important");
    if (host) {
        host.style.setProperty("display", "none", "important");
        host.style.setProperty("pointer-events", "none", "important");
        host.style.setProperty("height", "0px", "important");
        host.style.setProperty("min-height", "0px", "important");
    }
    return true;
}

/** 控件是否在隐藏名单内（精确名或 format.* 前缀） */
function isHiddenWidgetName(name) {
    return HIDDEN_WIDGET_NAMES.has(name) || HIDDEN_WIDGET_NAME_PATTERN.test(name);
}

/** 隐藏导演台的高级参数控件（值保留、照常序列化；反复调用幂等） */
export function hideDirectorAdvancedWidgets(node) {
    let changed = false;
    for (const w of node.widgets || []) {
        if (!w || !w.name) continue;
        if (!isHiddenWidgetName(w.name)) continue;
        if (w.type !== "hidden") {
            w.type = "hidden";
            w.computeSize = () => [0, -4];
        }
        if (hideWidgetDom(w)) changed = true;
    }
    return changed;
}

// ── 预览控制主入口 ─────────────────────────────────────────
/**
 * 给导演台节点绑定：自动播放 / 悬停出声 / 节点尺寸钉住 / 前缀展开。
 * 输出记录与还原由 onExecuted / onConfigure 钩子负责（见主扩展）。
 */
export function setupDirectorPreview(node) {
    installPrefixExpansion(node);
    try { hideDirectorAdvancedWidgets(node); } catch (_) { /* ignore */ }
    const autoplayWidget = "autoplay";

    const tryPlay = (v) => {
        try {
            const p = v.play?.();
            if (p && typeof p.catch === "function") p.catch(() => { /* 自动播放被拦截时保持暂停 */ });
        } catch (_) { /* ignore */ }
    };

    // ── 尺寸固定：记录基准，之后只由用户拖拽改写 ──────────────────────
    const installSizePin = () => {
        const origConfigure = node.onConfigure;
        node.onConfigure = function (info) {
            const r = origConfigure?.apply(this, arguments);
            this.__dirSizeConfigured = true;
            const pair = sizePair(this.size);
            writePin(this, pair || info?.size);
            return r;
        };
        setTimeout(() => {
            if (!node.__dirSizeConfigured && !readPin(node)) writePin(node, node.size);
        }, 500);

        const origSerialize = node.onSerialize;
        node.onSerialize = function (o) {
            const r = origSerialize?.apply(this, arguments);
            try {
                if (o && !this.flags?.collapsed) {
                    const size = sizePair(this.renderingSize) || sizePair(this.size);
                    if (size) o.size = size;
                }
            } catch (_) { /* ignore */ }
            return r;
        };
        pinWatchers.add(node);
        hookGlobalPointer();

        const watchDomHandle = () => {
            const root = nodeRootEl(node);
            if (!root || root.__dirPinWatched) return;
            root.__dirPinWatched = true;
            root.addEventListener("pointerdown", (e) => {
                const el = e.target?.closest?.("[aria-label]");
                if (!el) return;
                const label = el.getAttribute("aria-label") || "";
                if (!/调整大小|resize/i.test(label)) return;
                node.__dirUserResizing = true;
                setTimeout(() => { node.__dirUserResizing = false; }, 1500);
            }, true);
        };
        watchDomHandle();
    };

    const apply = () => {
        try {
            if (!node.graph) return;
            // format 动态下拉的子项（format.codec / format.codec.encoding）
            // 会在切换选项时重建，这里用幂等隐藏器持续兜底。
            try { hideDirectorAdvancedWidgets(node); } catch (_) { /* ignore */ }
            relaxPreviewMinSize(node);
            relaxNodes2PreviewMinSize(node);
            enforcePinnedSize(node);
            const autoplay = readToggle(node, autoplayWidget);
            for (const v of collectVideos(node)) {
                let st = v.__dirVideoPreview;
                if (!st) {
                    st = v.__dirVideoPreview = { src: "", autoplay: null };
                    v.autoplay = false;
                    v.playsInline = true;
                    v.muted = true;
                    v.addEventListener("mouseenter", () => { v.muted = false; });
                    v.addEventListener("mouseleave", () => { v.muted = true; });
                }
                hookVideoOverlayEvents(v);
                const src = v.currentSrc || v.src || "";
                if (src && src !== st.src) {
                    st.src = src;
                    st.autoplay = autoplay;
                    st.failed = false;
                    v.muted = true;
                    setVideoOverlay(v, "loading");
                    if (autoplay) tryPlay(v);
                } else if (st.autoplay !== autoplay) {
                    st.autoplay = autoplay;
                    if (autoplay) tryPlay(v);
                    else v.pause?.();
                }
            }
        } catch (_) { /* ignore */ }
    };

    apply();
    hookPreviewWidgetCreation(node);
    installSizePin();
    relaxPreviewMinSize(node);
    const timer = setInterval(apply, 400);

    const w = (node.widgets || []).find((x) => x && x.name === autoplayWidget);
    if (w) {
        const origCb = w.callback;
        w.callback = function (...args) {
            const r = origCb?.apply?.(this, args);
            apply();
            return r;
        };
    }

    const origRemoved = node.onRemoved;
    node.onRemoved = function (...args) {
        clearInterval(timer);
        return origRemoved?.apply?.(this, args);
    };
}