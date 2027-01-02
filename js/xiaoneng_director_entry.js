/**
 * 小能·导演台 — ComfyUI 内置入口（方案 A+D）
 * ============================================================
 * 由 WEB_DIRECTORY="./js" 随 ComfyUI 自动加载；只提供入口按钮，不重复注入
 * director_standalone.js，也不重复注册 window.__xiaonengDirector / WS 监听。
 *
 * 入口位置：
 *   1. ComfyUI 顶栏：优先 app.ui.menu.addMenuItem，否则幂等注入 DOM 按钮；
 *      若顶栏容器迟迟未挂载，超时后退化为右上角浮动按钮。
 *   2. 「小能·导演台」节点（MiniMaxH3TimelineDirector / MiniMaxH3TimelinePlanner）：
 *      经典画布用 onDrawForeground + onMouseDown 前景按钮，Nodes 2.0（DOM 节点）
 *      用 .m3td-head 内的 DOM 按钮。
 *
 * 点击：在当前页挂一个全屏 iframe 覆盖层（src=/?xiaoneng_director=1&embed=1），
 *       显示/隐藏即进出，绝不导航 → ComfyUI 的 beforeunload「离开此网站？」
 *       弹窗永远不出现，两侧状态零丢失；iframe 创建后常驻（隐藏不销毁），
 *       再次进入瞬时切换。
 * 退出：iframe 内的「← 返回 ComfyUI」按钮走 window.__xiaonengDirector.exit()，
 *       embed=1 时改为向父页 postMessage({type:"xnd-exit"})，父页隐藏覆盖层；
 *       顶层独立页（直接打开 URL / 启动器）仍是导航回 "/"，按钮照常显示。
 */
(function () {
  "use strict";

  const STORAGE_KEY = "xnd.standalone";
  const ENTRY_ORIGIN_KEY = "xnd.entry.fromComfyUI";
  const DIRECTOR_URL = "/?xiaoneng_director=1";
  const EMBED_URL = "/?xiaoneng_director=1&embed=1";
  const OVERLAY_ID = "xnd-director-overlay";
  const TOPBAR_ID = "xnd-director-entry-topbar";
  const EXIT_ID = "xnd-director-entry-exit";
  const NODE_BTN_PREFIX = "xnd-director-entry-node";
  const NODE_TYPES = new Set(["MiniMaxH3TimelineDirector", "MiniMaxH3TimelinePlanner"]);
  const RETRY_LIMIT = 24;
  const RETRY_MS = 250;

  let topbarRetryPending = false;
  let topbarMenuInstalled = false;
  const nodeAttachPending = new Set();

  function getApp() {
    return globalThis.comfyAPI?.app?.app || globalThis.app || null;
  }

  function getDocument() {
    return globalThis.document || null;
  }

  function getLocation() {
    return globalThis.location || null;
  }

  function getStorage() {
    try { return globalThis.sessionStorage || null; } catch (_) { return null; }
  }

  /** 顶层窗口（非启动器 iframe）判定：顶层独立页始终提供返回 ComfyUI 的出口。 */
  function inTopWindow() {
    try {
      const w = globalThis.window;
      if (!w) return true;
      return w.top === w.self;
    } catch (_) { return true; }
  }

  function isStandaloneRequested() {
    const loc = getLocation();
    const store = getStorage();
    try {
      if (loc && new URLSearchParams(loc.search || "").get("xiaoneng_director") === "1") return true;
    } catch (_) { /* ignore */ }
    try { return store?.getItem(STORAGE_KEY) === "1"; } catch (_) { return false; }
  }

  function isNodes2() {
    try {
      return getApp()?.ui?.settings?.getSettingValue?.("Comfy.VueNodes.Enabled") === true;
    } catch (_) { return false; }
  }

  function buttonStyle(extra) {
    return [
      "height:28px", "padding:0 12px", "border-radius:7px",
      "border:1px solid #36a99e", "background:linear-gradient(180deg,#2fb5a6 0%,#1d8f85 100%)",
      "color:#061312", "font:600 12px/1.2 'Microsoft YaHei',Inter,'Segoe UI',sans-serif",
      "cursor:pointer", "white-space:nowrap", "flex:none", "user-select:none",
      extra || "",
    ].join(";");
  }

  /** 全屏 iframe 覆盖层：首次点击创建并常驻，之后仅切换显示（无导航、无弹窗）。 */
  function ensureDirectorOverlay() {
    const doc = getDocument();
    if (!doc || !doc.body) return null;
    let overlay = doc.getElementById(OVERLAY_ID);
    if (!overlay) {
      overlay = doc.createElement("div");
      overlay.id = OVERLAY_ID;
      overlay.style.cssText = "position:fixed;inset:0;z-index:2147483000;background:#0a0d13;display:none;";
      const frame = doc.createElement("iframe");
      frame.id = "xnd-director-overlay-frame";
      frame.src = EMBED_URL;
      frame.title = "小能·导演台";
      frame.setAttribute("allow", "fullscreen");
      frame.style.cssText = "width:100%;height:100%;border:0;display:block;";
      overlay.appendChild(frame);
      doc.body.appendChild(overlay);
    }
    return overlay;
  }

  function enterDirector() {
    const overlay = ensureDirectorOverlay();
    if (!overlay) return EMBED_URL;
    overlay.style.display = "block";
    try { getStorage()?.setItem(ENTRY_ORIGIN_KEY, "1"); } catch (_) { /* ignore */ }
    return EMBED_URL;
  }

  // iframe 内导演台点「返回」→ 隐藏覆盖层（不导航、不弹 beforeunload）。
  try {
    globalThis.addEventListener?.("message", (ev) => {
      if (!ev || !ev.data || ev.data.type !== "xnd-exit") return;
      const doc = getDocument();
      const overlay = doc?.getElementById(OVERLAY_ID);
      if (overlay) overlay.style.display = "none";
      try { getStorage()?.removeItem(ENTRY_ORIGIN_KEY); } catch (_) { /* ignore */ }
    });
  } catch (_) { /* ignore */ }

  /** 退出导演台：沿用已注册的 window.__xiaonengDirector.exit() 回 "/"。 */
  function exitDirector(attempt) {
    try { getStorage()?.removeItem(ENTRY_ORIGIN_KEY); } catch (_) { /* ignore */ }
    const api = globalThis.__xiaonengDirector;
    if (api && typeof api.exit === "function") {
      api.exit();
      return true;
    }
    if ((attempt || 0) < 10) {
      setTimeout(() => exitDirector((attempt || 0) + 1), 120);
    }
    return false;
  }

  function findTopbarHost(app) {
    const doc = getDocument();
    if (!doc) return null;
    const candidates = [
      app?.ui?.menu?.element,
      doc.querySelector('[data-testid="legacy-topbar-container"]'),
      doc.querySelector("#comfy-topbar"),
      doc.querySelector(".legacy-menu"),
      doc.querySelector(".comfyui-menu"),
    ];
    for (const el of candidates) {
      if (el && el.isConnected !== false && typeof el.appendChild === "function") return el;
    }
    return null;
  }

  function makeButton(doc, id, text, title, extraStyle) {
    const btn = doc.createElement("button");
    btn.id = id;
    btn.type = "button";
    btn.textContent = text;
    btn.title = title;
    btn.setAttribute("data-xnd-entry", extraStyle ? "exit" : "topbar");
    btn.style.cssText = buttonStyle(extraStyle);
    return btn;
  }

  function hasEntryButton(doc, id, attrValue) {
    return !!(doc.getElementById(id) || doc.querySelector(`[data-xnd-entry="${attrValue}"]`));
  }

  function installDomTopbarButton(app, attempt) {
    const doc = getDocument();
    if (!doc || isStandaloneRequested()) return true;
    if (hasEntryButton(doc, TOPBAR_ID, "topbar")) return true;

    const host = findTopbarHost(app);
    if (host) {
      const btn = makeButton(doc, TOPBAR_ID, "小能·导演台", "打开全屏小能·导演台", "");
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        enterDirector();
      });
      host.appendChild(btn);
      refineTopbarPlacement(doc);
      return true;
    }

    const n = attempt || 0;
    if (n < RETRY_LIMIT) {
      if (!topbarRetryPending) {
        topbarRetryPending = true;
        setTimeout(() => {
          topbarRetryPending = false;
          installDomTopbarButton(app, n + 1);
        }, RETRY_MS);
      }
      return false;
    }

    // 失败兜底：顶栏容器始终不可用时，挂一个不遮挡主按钮的浮动入口。
    if (doc.body && !hasEntryButton(doc, TOPBAR_ID, "topbar")) {
      const btn = makeButton(doc, TOPBAR_ID, "小能·导演台", "打开全屏小能·导演台",
        "position:fixed;top:8px;right:96px;z-index:9999");
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        enterDirector();
      });
      doc.body.appendChild(btn);
      return true;
    }
    return false;
  }

  /** 幂等注入 ComfyUI 顶栏入口按钮。 */
  /**
   * 首选注入点：顶栏 settingsGroup（帆船/书签/Show Image Feed 图标簇），
   * 按钮插到簇内第一个子元素之前 → 视觉上位于该图标簇左侧、同一行。
   * 与 comfyui-custom-scripts 的 Show Image Feed 注入方式同源（app.menu.settingsGroup）。
   */
  function installSettingsGroupButton(doc) {
    const menu = getApp()?.ui?.menu;
    const sg = menu?.settingsGroup;
    if (!sg) return false;
    const rawEl = sg.element ?? sg;
    const el = rawEl instanceof Element ? rawEl : null;
    if (!el || typeof el.insertBefore !== "function") return false;
    const btn = makeButton(doc, TOPBAR_ID, "小能·导演台", "打开全屏小能·导演台", "");
    btn.style.marginRight = "6px";
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      enterDirector();
    });
    const first = el.firstElementChild;
    const row = first && /flex/.test(first.getAttribute("class") || "") && first.querySelector("button, svg, a") ? first : null;
    if (row) row.insertBefore(btn, row.firstElementChild);
    else if (first) el.insertBefore(btn, first);
    else el.appendChild(btn);
    return true;
  }

  /** 把顶栏按钮归位到图标簇（帆船/书签行）左侧同一行；框架重渲染后可重复调用。 */
  function refineTopbarPlacement(doc) {
    try {
      const btn = doc && doc.getElementById(TOPBAR_ID);
      if (!btn || !btn.parentElement) return false;
      const parent = btn.parentElement;
      let row = null;
      for (const c of Array.from(parent.children)) {
        if (c === btn) continue;
        const cls = (c.getAttribute && c.getAttribute("class")) || "";
        if (/(^|\s)(flex|gap-2)/.test(cls) && c.querySelector("button, svg, a")) { row = c; break; }
      }
      if (row) {
        if (row.firstElementChild !== btn) row.insertBefore(btn, row.firstElementChild);
        btn.style.marginRight = "";
        return true;
      }
      const firstOther = Array.from(parent.children).find((c) => c !== btn);
      if (firstOther) { parent.insertBefore(btn, firstOther); return true; }
      return false;
    } catch (_) { return false; }
  }

  function installTopbarButton(app) {
    const target = app || getApp();
    const doc = getDocument();
    if (!doc || isStandaloneRequested()) return false;
    if (hasEntryButton(doc, TOPBAR_ID, "topbar") || topbarMenuInstalled) return true;

    // 1) settingsGroup 图标簇最左侧（用户指定的位置）
    if (installSettingsGroupButton(doc)) return true;

    // 2) 旧版菜单 API
    const menu = target?.ui?.menu;
    if (menu && typeof menu.addMenuItem === "function") {
      try {
        const item = menu.addMenuItem({ name: "小能·导演台", callback: enterDirector });
        if (item) {
          try {
            item.id = TOPBAR_ID;
            item.dataset = item.dataset || {};
            item.dataset.xndEntry = "topbar";
          } catch (_) { /* menu item may be a plain object */ }
          topbarMenuInstalled = true;
          return true;
        }
      } catch (_) { /* 旧版菜单 API 不兼容时回落 DOM 注入 */ }
    }
    return installDomTopbarButton(target, 0);
  }

  /** 仅从 ComfyUI 进入时，在全屏导演台上叠加「← 返回 ComfyUI」按钮。 */
  function installReturnButtonIfNeeded() {
    const doc = getDocument();
    if (!doc || !isStandaloneRequested()) return false;
    if (doc.getElementById(EXIT_ID)) return true;
    let show = false;
    try { if (getStorage()?.getItem(ENTRY_ORIGIN_KEY) === "1") show = true; } catch (_) { /* ignore */ }
    if (!show && inTopWindow()) show = true;
    if (!show) return false;
    const btn = makeButton(doc, EXIT_ID, "← 返回 ComfyUI", "退出导演台并返回 ComfyUI",
      "position:fixed;bottom:10px;right:10px;z-index:5000;height:32px;padding:0 16px;font-size:13px;" +
      "background:#8e2f3c;border-color:#ff8fa0;color:#ffe1e6;box-shadow:0 4px 14px rgba(0,0,0,.45)");
    btn.setAttribute("data-xnd-entry", "exit");
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      exitDirector(0);
    });
    (doc.body || doc.documentElement).appendChild(btn);
    return true;
  }

  // ── 经典画布前景按钮（onDrawForeground + onMouseDown） ────────────────────
  function classicButtonRect(node) {
    const th = globalThis.LiteGraph?.NODE_TITLE_HEIGHT || 30;
    const w = 124, h = 24;
    const x = Math.max(8, (node?.size?.[0] || 220) - w - 8);
    return { x, y: -th - h - 4, w, h };
  }

  function hitRect(pos, rect) {
    return pos[0] >= rect.x && pos[0] <= rect.x + rect.w &&
      pos[1] >= rect.y && pos[1] <= rect.y + rect.h;
  }

  function drawEntryBadge(ctx, rect) {
    ctx.save();
    try {
      ctx.fillStyle = "#173f3c";
      ctx.strokeStyle = "#36a99e";
      ctx.lineWidth = 1;
      if (typeof ctx.roundRect === "function") {
        ctx.beginPath();
        ctx.roundRect(rect.x, rect.y, rect.w, rect.h, 6);
        ctx.fill();
        ctx.stroke();
      } else {
        ctx.fillRect(rect.x, rect.y, rect.w, rect.h);
        ctx.strokeRect(rect.x, rect.y, rect.w, rect.h);
      }
      ctx.fillStyle = "#7fe7dd";
      ctx.font = '600 12px "Microsoft YaHei",Inter,sans-serif';
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("▶ 打开导演台", rect.x + rect.w / 2, rect.y + rect.h / 2);
    } finally {
      ctx.restore();
    }
  }

  function installClassicNodeButton(nodeType, nodeData) {
    if (!NODE_TYPES.has(nodeData?.name)) return;
    const proto = nodeType?.prototype;
    if (!proto) return;

    const origDraw = proto.onDrawForeground;
    proto.onDrawForeground = function () {
      const result = origDraw ? origDraw.apply(this, arguments) : undefined;
      if (isStandaloneRequested()) return result;
      try { drawEntryBadge(arguments[0], classicButtonRect(this)); } catch (_) { /* ignore */ }
      return result;
    };

    const origMouseDown = proto.onMouseDown;
    proto.onMouseDown = function (event, localPos) {
      if (!isStandaloneRequested() && Array.isArray(localPos) && hitRect(localPos, classicButtonRect(this))) {
        enterDirector();
        return true;
      }
      return origMouseDown ? origMouseDown.apply(this, arguments) : undefined;
    };
  }

  // ── Nodes 2.0（DOM 节点）前景按钮 ─────────────────────────────────────────
  function domRootForNode(node) {
    const el = node?.domElement;
    if (el) {
      const lg = el.closest?.(".lg-node");
      if (lg) return lg;
      if (el.classList?.contains?.("lg-node")) return el;
    }
    if (node?.id != null) {
      try {
        return getDocument()?.querySelector(`.lg-node[data-node-id="${String(node.id).replace(/["\\]/g, "\\$&")}"]`);
      } catch (_) { return null; }
    }
    return null;
  }

  function installDomNodeButton(node, attempt) {
    const doc = getDocument();
    if (!doc || isStandaloneRequested() || !node || !NODE_TYPES.has(node.type)) return false;
    const btnId = `${NODE_BTN_PREFIX}-${node.id}`;
    if (doc.getElementById(btnId) || doc.querySelector('[data-xnd-entry="node"]')) return true;

    const domRoot = domRootForNode(node);
    const head = node?.__m3td?.root?.querySelector?.(".m3td-head") ||
      domRoot?.querySelector?.(".m3td-head") || domRoot;
    if (head && typeof head.appendChild === "function") {
      const btn = doc.createElement("button");
      btn.id = btnId;
      btn.type = "button";
      btn.className = "xnd-entry-node-btn";
      btn.setAttribute("data-xnd-entry", "node");
      btn.setAttribute("data-node-id", String(node.id));
      btn.title = "打开全屏小能·导演台";
      btn.textContent = "▶ 打开导演台";
      btn.style.cssText = buttonStyle("");
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        enterDirector();
      });
      btn.addEventListener("pointerdown", (e) => e.stopPropagation());
      head.appendChild(btn);
      nodeAttachPending.delete(node.id);
      return true;
    }

    const n = attempt || 0;
    if (n < RETRY_LIMIT) {
      if (!nodeAttachPending.has(node.id)) {
        nodeAttachPending.add(node.id);
        setTimeout(() => {
          nodeAttachPending.delete(node.id);
          installDomNodeButton(node, n + 1);
        }, RETRY_MS);
      }
      return false;
    }
    return false;
  }

  function scanExistingNodes() {
    if (isStandaloneRequested()) return;
    const nodes = getApp()?.graph?.nodes || [];
    for (const node of nodes) {
      if (NODE_TYPES.has(node?.type)) installDomNodeButton(node, 0);
    }
  }

  const entryExtension = {
    name: "Xiaoneng.Director.Entry",
    async beforeRegisterNodeDef(nodeType, nodeData) {
      installClassicNodeButton(nodeType, nodeData);
    },
    nodeCreated(node) {
      if (!NODE_TYPES.has(node?.type)) return;
      if (isNodes2()) installDomNodeButton(node, 0);
    },
    setup() {
      if (isStandaloneRequested()) {
        installReturnButtonIfNeeded();
        return;
      }
      installTopbarButton();
      const doc0 = getDocument();
      setTimeout(() => refineTopbarPlacement(doc0), 1200);
      setTimeout(() => refineTopbarPlacement(getDocument()), 3000);
      setTimeout(scanExistingNodes, 500);
    },
  };

  const app = getApp();
  if (app && typeof app.registerExtension === "function") {
    app.registerExtension(entryExtension);
  } else if (typeof globalThis.registerExtension === "function") {
    globalThis.registerExtension(entryExtension);
  }
})();
