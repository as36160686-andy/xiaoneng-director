// 小能导演台 · 故事看板模块（v0.46.0：一个项目一个故事）
// ------------------------------------------------------------------
// 看板由 xiaoneng-duanju 技能写入共享目录（~/.xiaoneng-director/storyboards），
// 但管理入口收敛到顶栏「项目管理」：一个项目绑定一个故事看板，打开项目即
// 自动加载其看板；本模块只负责展示当前看板（iframe 预览）与提示词导出。
// v0.46.0 起移除看板下拉选择器——批量管理（打开/删除/导入孤儿看板）在
// 项目管理弹窗里完成（见 director_project.js）。
// 看板区域在 iframe 内隐藏 Moss/H3Image 资产图标签、只保留 Qwen 2.1 来源的「资产图提示词」，
// H3 导出一律逐字读取 xiaoneng-duanju skill 直出的英文投喂（左英右中并排看板 t5
// 的 .card.h3-en，或七标签看板 t6），中文对照仅作展示不导出（英文原文、<d> 内保留中文对白）。
// 旧六标签纯中文看板不再回退导出中文，直接提示用新版 skill 重新生成故事看板。
// 导出按钮由父页面以同源 DOM 方式注入，不做后期编译、不回退任何本地骨架，占位符全局号不变。
const STYLE_ID = "xnd-story-style";
const PANEL_ID = "xnd-story-panel";
const SELECTED_KEY = "xnd.storyboard.selected.v1";

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function isZh() {
  try { return (navigator.language || "zh").toLowerCase().startsWith("zh"); } catch (_) { return true; }
}
const t = (zh, en) => (isZh() ? zh : en);

/** 英文投喂缺失时的统一报错文案：不回退中文卡片或任何本地骨架。 */
function missingEnglishFeed() {
  return t(
    "当前故事看板缺少由 xiaoneng-duanju skill 直接生成的英文投喂版，请用该技能重新生成故事看板",
    "This storyboard is missing the English H3 feed generated directly by the xiaoneng-duanju skill; regenerate the storyboard with that skill",
  );
}

function storyCss() {
  return `
    #xnd-shell .xnd-story { position:absolute; left:0; right:0; top:46px; bottom:0; z-index:12;
      min-height:0; width:100%; display:flex; flex-direction:column; gap:10px; padding:10px 12px; color:var(--xt); }
    #xnd-shell .xnd-story-head { flex:none; display:flex; align-items:center; gap:8px; flex-wrap:wrap;
      padding:7px 11px; border:1px solid var(--xl); border-radius:10px; background:var(--xb2); box-shadow:var(--xshadow); }
    #xnd-shell .xnd-story-head b { font-size:12px; color:var(--xnd-cyan); white-space:nowrap; }
    #xnd-shell .xnd-story-meta { font-size:11px; color:var(--xm); min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-story-spacer { flex:1 1 0; min-width:8px; }
    #xnd-shell .xnd-story-status { font-size:11px; color:var(--xm); max-width:40vw; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-story-status.ok { color:#54d69c; }
    #xnd-shell .xnd-story-status.err { color:#ff7c8a; }
    #xnd-shell .xnd-story-frame-wrap { flex:1 1 0; min-height:0; border:1px solid var(--xl); border-radius:10px;
      overflow:hidden; background:#f5f6f8; box-shadow:var(--xshadow); }
    #xnd-shell .xnd-story-frame { width:100%; height:100%; border:0; display:block; background:#f5f6f8; }
    #xnd-shell .xnd-story-empty { flex:1 1 0; display:flex; flex-direction:column; align-items:center; justify-content:center;
      gap:8px; border:1px dashed var(--xl2); border-radius:10px; background:var(--xb); color:var(--xm); font-size:12px; text-align:center; padding:24px; }
    #xnd-shell .xnd-story-empty b { color:var(--xt); font-size:14px; }
  `;
}

function installStyle() {
  let style = document.getElementById(STYLE_ID);
  if (!style) {
    style = document.createElement("style");
    style.id = STYLE_ID;
    document.head.appendChild(style);
  }
  style.textContent = storyCss();
}

function readSelected() {
  try {
    const raw = localStorage.getItem(SELECTED_KEY);
    return raw ? JSON.parse(raw) || {} : {};
  } catch (_) { return {}; }
}

function writeSelected(info) {
  try { localStorage.setItem(SELECTED_KEY, JSON.stringify(info || {})); } catch (_) {}
}

export function installStoryboardPanel({ shell, onExport }) {
  if (!shell) return null;
  installStyle();
  const panel = document.createElement("section");
  panel.id = PANEL_ID;
  panel.className = "xnd-story";
  panel.innerHTML = `
    <div class="xnd-story-head">
      <b>${esc(t("故事看板", "Storyboard"))}</b>
      <span class="xnd-story-meta" data-role="story-title" style="color:var(--xt);font-weight:600;"></span>
      <button class="xnd-btn xnd-story-refresh" type="button" data-action="story-refresh" title="${esc(t("重新读取当前项目的故事看板", "Reload the current project's storyboard"))}">${esc(t("刷新", "Refresh"))}</button>
      <span class="xnd-story-meta" data-role="story-meta"></span>
      <span class="xnd-story-spacer"></span>
      <span class="xnd-story-status" data-role="story-status"></span>
    </div>
    <div class="xnd-story-frame-wrap" data-role="story-frame-wrap">
      <iframe class="xnd-story-frame" data-role="story-frame" title="${esc(t("故事看板", "Storyboard"))}"></iframe>
    </div>
    <div class="xnd-story-empty" data-role="story-empty" hidden>
      <b>${esc(t("还没有故事看板", "No storyboard yet"))}</b>
      <span>${esc(t("一个项目一个故事：打开或新建项目后，其绑定的看板会显示在这里；也可以用 xiaoneng-duanju 生成新看板，再到顶栏「项目管理」里导入。", "One project, one story: open or create a project and its bound board appears here. You can also generate a board with xiaoneng-duanju, then import it via Projects in the top bar."))}</span>
    </div>`;
  shell.appendChild(panel);

  const titleEl = panel.querySelector('[data-role="story-title"]');
  const metaEl = panel.querySelector('[data-role="story-meta"]');
  const statusEl = panel.querySelector('[data-role="story-status"]');
  const frameWrap = panel.querySelector('[data-role="story-frame-wrap"]');
  const frameEl = panel.querySelector('[data-role="story-frame"]');
  const emptyEl = panel.querySelector('[data-role="story-empty"]');

  let storyboards = [];
  let currentId = "";
  let currentData = null;

  function setStatus(text, cls = "") {
    if (!statusEl) return;
    statusEl.textContent = text || "";
    statusEl.className = "xnd-story-status" + (cls ? " " + cls : "");
  }

  function renderTitle() {
    if (!titleEl) return;
    const item = storyboards.find((s) => s.id === currentId);
    titleEl.textContent = item ? (item.title || item.boardTitle || item.id) : "";
    titleEl.title = item ? t("当前项目的故事看板；批量管理请用「项目管理」", "Current project's storyboard; use Projects for batch management") : "";
  }

  function renderMeta() {
    if (!currentData) { metaEl.textContent = ""; return; }
    const stats = currentData.stats || {};
    const bits = [];
    if (stats.shots != null) bits.push(`${t("镜头", "shots")} ${stats.shots}`);
    if (stats.total != null) bits.push(`${t("总时长", "total")} ${stats.total}s`);
    if (stats.assets != null) bits.push(`${t("资产", "assets")} ${stats.assets}`);
    if (stats.voices != null) bits.push(`${t("音色", "voices")} ${stats.voices}`);
    if (currentData.updatedAt) bits.push(`${t("更新", "updated")} ${String(currentData.updatedAt).replace("T", " ")}`);
    metaEl.textContent = bits.join(" · ");
    metaEl.title = currentData.sourceDir || "";
  }

  function showEmpty(empty) {
    frameWrap.hidden = empty;
    emptyEl.hidden = !empty;
  }

  function makeExportBar(kind, label) {
    const doc = frameEl.contentDocument;
    const bar = doc.createElement("div");
    bar.setAttribute("data-xnd-export", kind);
    bar.style.cssText = "display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:12px 0 4px;padding:10px 14px;border:1px solid var(--line);border-radius:8px;background:var(--card);";
    const btn = doc.createElement("button");
    btn.type = "button";
    btn.textContent = label;
    btn.style.cssText = "border:1px solid var(--accent);background:var(--accent);color:var(--on-ink);border-radius:8px;padding:6px 14px;font-size:12px;font-weight:600;cursor:pointer;";
    const tip = doc.createElement("span");
    tip.style.cssText = "font-size:12px;color:var(--mut);";
    tip.textContent = kind === "voice"
      ? t("按顺序导出到 音频生成 → 自定义音色；每个音色一个提示词框", "Export in order to Audio → Voice Gen")
      : kind === "h3"
        ? t("只导出 H3 英文投喂（中文对照仅作参考，不导出）到 视频生成 → 分段提示词（含每段时长）", "Export English H3 feed only (Chinese reference excluded) into Video generation segment prompts")
        : t("按顺序导出到 图像生成 → 资产图提示词（Qwen2.1）；每个资产一个提示词框", "Export in order to Image generation → Asset image prompts (Qwen2.1)");
    bar.appendChild(btn);
    bar.appendChild(tip);
    btn.addEventListener("click", async () => {
      let items;
      try {
        items = collectItems(kind);
      } catch (err) {
        setStatus(String(err?.message || err), "err");
        return;
      }
      if (!items.length) { setStatus(t("当前看板没有可导出的提示词", "No prompts to export"), "err"); return; }
      // 看板选中的画面比例 / 百万像素预算同步给视频生成，避免故事板与视频时间线分辨率不一致
      const boardResolution = {
        aspectRatio: String(doc.querySelector("#aspectSel")?.value || ""),
        megapixels: Number(doc.querySelector("#mpSel")?.value) || null,
      };
      const ok = typeof onExport === "function" ? await onExport(kind, items, boardResolution) : false;
      if (ok) {
        setStatus(t(`已导出 ${items.length} 条提示词`, `Exported ${items.length} prompts`), "ok");
        tip.textContent = kind === "h3"
          ? t(`已导出 ${items.length} 条英文投喂到视频生成分段提示词（中文参考未导出）`, `Exported ${items.length} English prompts to video segments (Chinese reference excluded)`)
          : t(`已导出 ${items.length} 条，点击右上「图像生成 / 音频生成」查看`, `Exported ${items.length} prompts`);
      } else {
        setStatus(t("导出失败：生成模块尚未就绪", "Export failed: generation module not ready"), "err");
      }
    });
    return bar;
  }

  /**
   * 识别看板版式：
   * - new6pair：左英右中并排六标签（t3 资产图 / t4 音色 / t5 并排对照；只导出 .card.h3-en）
   * - new7：七标签（t5 中文参考 / t6 英文投喂；只导出 t6）
   * - old8：旧八标签（t5 资产图 / t6 音色 / t7 中文参考 / t8 英文投喂；只导出 t8）
   * - new6：旧六标签仅中文（资产/音色可导，H3 报缺英文投喂，不回退中文卡片）
   * 先读 customizeBoard 写入的标记（保证改造后幂等），再按 DOM 语义 + 标签存在性判定。
   */
  function getBoardLayout(doc) {
    const make = (layout) => {
      if (layout === "new6pair") return { layout, assetTab: "t3", voiceTab: "t4", h3Tab: "t5", source: "pair" };
      if (layout === "new7") return { layout, assetTab: "t3", voiceTab: "t4", refTab: "t5", enH3Tab: "t6", source: "enTab" };
      if (layout === "old8") return { layout, assetTab: "t5", voiceTab: "t6", zhH3Tab: "t7", enH3Tab: "t8", source: "enTab" };
      return { layout: "new6", assetTab: "t3", voiceTab: "t4", h3Tab: "t5", source: "none" };
    };
    const marked = doc?.documentElement?.dataset?.xndBoardLayout;
    if (marked === "new6pair" || marked === "new7" || marked === "old8" || marked === "new6") return make(marked);
    if (!doc) return make("new6");
    const navText = (id) => String(doc.querySelector(`nav button[data-t="${id}"]`)?.textContent || "");
    const noteText = (id) => String(doc.getElementById(id)?.querySelector(".note")?.textContent || "");
    const t5El = doc.getElementById("t5");
    if (t5El && t5El.querySelector(".h3-en")) return make("new6pair");
    const t6Text = navText("t6") + " " + noteText("t6");
    if (doc.querySelector('nav button[data-t="t6"]') && /H3\s*英文投喂|English\s*H3\s*Feed/i.test(t6Text)) return make("new7");
    if (doc.getElementById("t7")) return make("old8");
    return make("new6");
  }

  function collectItems(kind) {
    const data = currentData || {};
    if (kind === "moss" || kind === "qwen") {
      const assets = data.assets && typeof data.assets === "object" ? data.assets : {};
      const list = Array.isArray(assets[kind]) ? assets[kind] : [];
      return list.map((item) => ({ name: String(item.name || ""), prompt: String(item.prompt || "") }))
        .filter((item) => item.name && item.prompt);
    }
    if (kind === "voice") {
      const list = Array.isArray(data.voices) ? data.voices : [];
      return list.map((item) => ({ name: String(item.name || ""), prompt: String(item.prompt || "") }))
        .filter((item) => item.name && item.prompt);
    }
    if (kind === "h3") {
      // H3 英文投喂原文不在 storyboard.json 里，直接从 iframe 看板逐字读取英文投喂卡片：
      // new6pair 读 #t5 左栏 .card.h3-en；new7 读 #t6；old8 读 #t8 英文投喂。
      // 中文对照（.card.h3-zh / t5 / t7）只展示，不参与导出；缺英文源一律报错，不回退中文。
      let doc;
      try { doc = frameEl.contentDocument; } catch (_) { throw new Error(missingEnglishFeed()); }
      if (!doc) throw new Error(missingEnglishFeed());
      const layout = getBoardLayout(doc);
      if (layout.source === "none") throw new Error(missingEnglishFeed());
      const enTab = doc.getElementById(layout.source === "pair" ? layout.h3Tab : layout.enH3Tab);
      const cardSelector = layout.source === "pair" ? ".card.h3-en" : ".card";
      const cards = enTab ? Array.from(enTab.querySelectorAll(cardSelector)) : [];
      const prompts = cards.map((card) => String(card.querySelector("pre")?.textContent || ""));
      if (!cards.length || prompts.some((p) => !p.trim())) throw new Error(missingEnglishFeed());
      return cards.map((card) => {
        const name = String(card.querySelector(".ct")?.textContent || "").trim();
        const prompt = String(card.querySelector("pre")?.textContent || "");
        const meta = String(card.querySelector(".cm")?.textContent || "");
        const secMatch = meta.match(/(\d+(?:\.\d+)?)\s*s/);
        // v0.44.3：看板 .cm 元信息携带 xiaoneng-duanju 规则的段间引导裁定——
        // 「段间引导开/关」= D.shot_guide(s)（同场景＋人物连续才开），
        // 「N帧/24fps」= 该缝引导帧档。导出时两者都带上，时间线按规则排重叠。
        const guideOnMatch = meta.match(/段间引导(开|关)/);
        const guideMatch = meta.match(/(\d+)\s*帧/);
        const frames = guideMatch ? Number(guideMatch[1]) : null;
        return {
          name,
          prompt,
          seconds: secMatch ? Number(secMatch[1]) : null,
          guideOn: guideOnMatch ? guideOnMatch[1] === "开" : null,
          guideFrames: guideOnMatch ? (guideOnMatch[1] === "开" ? frames : 0) : frames,
        };
      }).filter((item) => item.name && item.prompt);
    }
    return [];
  }

  /** 新七标签看板改造：t3/t4/t5/t6 已是正确版式，保留全部内容（含 skill 直出的英文投喂），只注入导出按钮。 */
  function customizeNewBoard(doc) {
    const sub = doc.querySelector("header .sub");
    if (sub) {
      let text = sub.textContent || "";
      text = text.replace(/\s*→\s*\d*\s*Moss资产图/g, "");
      text = text.replace(/\s*→\s*\d*\s*H3Image资产图/g, "");
      sub.textContent = text;
    }
  }

  /** 旧八标签看板改造：删 Moss/H3Image、Qwen 页改名、t7 中文对照保留作参考；只导出 t8 英文投喂（缺则报错）。 */
  function customizeOldBoard(doc, layout) {
    // 1) 删除 Moss / H3Image 资产图标签（导航按钮 + 内容区）
    for (const el of Array.from(doc.querySelectorAll('nav button[data-t="t3"], #t3, nav button[data-t="t4"], #t4'))) el.remove();
    // 2) Qwen 资产图标签改名为「资产图提示词」
    const assetNav = doc.querySelector('nav button[data-t="t5"]');
    if (assetNav) assetNav.textContent = assetNav.textContent.replace(/Qwen\s*资产图|资产图提示词/, "资产图提示词");
    const assetNote = doc.getElementById(layout.assetTab)?.querySelector(".note");
    if (assetNote) assetNote.textContent = t(
      "Qwen Image 2.1 规范（资产图提示词）：画种定调句 + 主体细节 + 环境 + 光线镜头 + 末尾一行描述性风格标签；比例不写正文、禁评分型标签。外观事实与剧本/分镜一致。",
      "Qwen Image 2.1 spec (Asset Image Prompts): style anchor + subject details + environment + lighting/camera + descriptive style tags; no aspect ratio in body, no scoring tags.",
    );
    // 3) H3 旧中文版标签改名（保留中文原文作对照/质检）
    const cnNav = doc.querySelector('nav button[data-t="t7"]');
    if (cnNav) cnNav.textContent = cnNav.textContent.replace(/H3\s*投喂原文|H3\s*中文对照/, "H3 中文对照");
    // 4) 保留旧看板已有 t8 英文投喂（若有）；若旧看板没有英文投喂，不伪造中文兜底，导出时提示缺英文投喂
    const navButtons = Array.from(doc.querySelectorAll("nav button"));
    navButtons.forEach((btn, index) => {
      const label = String(btn.textContent || "").trim().replace(/^\d+\s*/, "");
      btn.textContent = `${String(index).padStart(2, "0")} ${label}`;
    });
    // 5) 头部副标题去掉 Moss/H3Image 并列出中英双版本
    const sub = doc.querySelector("header .sub");
    if (sub) {
      let text = sub.textContent || "";
      text = text.replace(/\s*→\s*\d*\s*Moss资产图/g, "");
      text = text.replace(/\s*→\s*\d*\s*H3Image资产图/g, "");
      text = text.replace(/\d*\s*Qwen资产图/g, "03 资产图提示词");
      text = text.replace(/\d*\s*音色(?:参考提示词)?/g, "04 音色参考提示词");
      text = text.replace(/\d*\s*H3\s*(?:视频提示词|投喂原文|中文对照)(?:\s*→\s*\d*\s*H3\s*英文投喂)?/g,
        "05 H3 中文对照 → 06 H3 英文投喂");
      sub.textContent = text;
    }
  }

  /** 按版式把导出按钮挂到对应标签页；H3 导出一律取英文投喂版（new6pair t5 左栏 / new7 t6 / old8 t8）。 */
  function installExportBars(doc, layout) {
    const h3Label = t("导出 H3 英文投喂到视频生成", "Export English H3 feed to video generation");
    const bars = [
      ["qwen", layout.assetTab, t("导出资产图提示词到图像生成", "Export asset image prompts to image generation")],
      ["voice", layout.voiceTab, t("导出音色提示词到音频生成", "Export voice prompts to audio generation")],
    ];
    if (layout.source === "enTab") {
      bars.push(["h3", layout.enH3Tab, h3Label]);
      // 旧八标签看板保留中文对照页上的导出按钮（点击仍只导出英文 t8，缺英文则报错）
      if (layout.layout === "old8") bars.push(["h3", layout.zhH3Tab, h3Label]);
    } else {
      // new6pair 挂在并排对照页 t5；旧六纯中文看板按钮仍可见，但点击会明确提示缺少英文投喂
      bars.push(["h3", layout.h3Tab, h3Label]);
    }
    for (const [kind, tabId, label] of bars) {
      const tab = doc.getElementById(tabId);
      if (!tab || tab.querySelector(`[data-xnd-export="${kind}"]`)) continue;
      const bar = makeExportBar(kind, label);
      // 只按标签页直接子节点锚定插入（new6pair 的 .card 嵌在 .h3-pair 里，不能对嵌套节点 insertBefore）
      const anchor = Array.from(tab.children).find((el) => !el.classList.contains("note"));
      if (anchor) tab.insertBefore(bar, anchor);
      else tab.insertBefore(bar, tab.firstChild);
    }
  }

  /** iframe 看板改造：兼容 new6pair / new7 / old8；导出 H3 一律英文投喂，中文版仅作参考。 */
  function customizeBoard() {
    let doc;
    try { doc = frameEl.contentDocument; } catch (_) { return; }
    if (!doc || !doc.querySelector("nav")) return;
    const layout = getBoardLayout(doc);
    doc.documentElement.dataset.xndBoardLayout = layout.layout;
    if (layout.layout === "new7") customizeNewBoard(doc);
    else if (layout.layout === "old8") customizeOldBoard(doc, layout);
    // new6pair：左英右中并排对照页原样保留；new6：旧六纯中文看板不改版，导出 H3 时报缺英文投喂
    installExportBars(doc, layout);
  }

  frameEl.addEventListener("load", () => {
    customizeBoard();
    syncBoardTheme();
  });

  // v0.33.0（用户指令）：故事看板主题颜色同步导演台全局颜色。
  // 看板 HTML 自带 html[data-theme="dark"] 变量组；这里把外壳主题写进
  // iframe 的 documentElement，并同步看板自己的主题按钮文案。
  function syncBoardTheme() {
    const host = document.getElementById("xnd-shell");
    const theme = host && host.dataset.theme === "light" ? "light" : "dark";
    try {
      const doc = frameEl.contentDocument;
      if (!doc || !doc.documentElement) return;
      doc.documentElement.dataset.theme = theme;
      const btn = doc.querySelector("#themeBtn");
      if (btn) btn.textContent = theme === "dark" ? t("浅色模式", "Light mode") : t("深色模式", "Dark mode");
    } catch (_) { /* iframe 未就绪时忽略 */ }
  }
  window.addEventListener("xnd-theme", () => syncBoardTheme());

  async function loadData(id) {
    const resp = await fetch(`/xiaoneng-director/storyboards/${encodeURIComponent(id)}/data`, { cache: "no-store" });
    const payload = await resp.json();
    if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
    currentData = payload.storyboard || null;
    renderMeta();
  }

  async function selectStoryboard(id, { forceReload = false } = {}) {
    if (!id) return;
    if (id === currentId && !forceReload && frameEl.dataset.loaded === "1") return;
    currentId = id;
    try {
      await loadData(id);
      writeSelected({ id, title: currentData?.title || "" });
      renderTitle();
      showEmpty(false);
      frameEl.dataset.loaded = "";
      frameEl.src = `/xiaoneng-director/storyboards/${encodeURIComponent(id)}/board?t=${Date.now()}`;
    } catch (err) {
      setStatus(t("读取故事看板失败：", "Failed to load storyboard: ") + (err?.message || err), "err");
    }
  }

  async function loadList({ silent = false } = {}) {
    try {
      const resp = await fetch("/xiaoneng-director/storyboards", { cache: "no-store" });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) throw new Error(payload?.error || `HTTP ${resp.status}`);
      storyboards = Array.isArray(payload.storyboards) ? payload.storyboards : [];
    } catch (err) {
      storyboards = [];
      setStatus(t("读取故事看板列表失败：", "Failed to load storyboard list: ") + (err?.message || err), "err");
    }
    if (!storyboards.length) {
      currentId = "";
      currentData = null;
      renderTitle();
      renderMeta();
      showEmpty(true);
      setStatus("");
      return;
    }
    const saved = readSelected();
    const wanted = storyboards.find((s) => s.id === saved.id)?.id || storyboards[0].id;
    renderTitle();
    showEmpty(false);
    await selectStoryboard(wanted);
    if (!silent) setStatus(t(`看板库共 ${storyboards.length} 个 · 批量管理请用顶栏「项目管理」`, `${storyboards.length} boards in library · use Projects for batch management`));
  }

  panel.querySelector('[data-action="story-refresh"]').addEventListener("click", () => {
    loadList();
  });

  frameEl.addEventListener("load", () => {
    if (currentId) frameEl.dataset.loaded = "1";
  });

  return {
    /** 切到故事看板时调用：无数据则加载，已有数据保持现状 */
    show() {
      if (!storyboards.length) loadList({ silent: true });
      else if (currentId && frameEl.dataset.loaded !== "1") selectStoryboard(currentId, { forceReload: true });
    },
    reload() {
      return loadList({ silent: true });
    },
    /** v0.32.0：Agent 生成看板后直接选中并加载指定看板 */
    open(id) {
      if (!id) return loadList({ silent: true });
      writeSelected({ id, title: "" });
      return loadList({ silent: true });
    },
    getSelected() {
      return currentId ? { id: currentId, title: currentData?.title || "" } : null;
    },
  };
}
