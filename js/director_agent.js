// 小能导演台 · Agent 对话模块（顶栏「故事看板」之前的新入口）
// ------------------------------------------------------------------
// 与内置 LLM（设置 · Agent API 配置的 OpenAI 兼容接口）对话；后端把
// xiaoneng-duanju 技能内嵌进系统提示词，回复里的 data.py 代码块会被
// 构建并发布到 ~/.xiaoneng-director/storyboards/，前端随即切到
// 「故事看板」直接显示新看板。对话历史存 localStorage。
// v0.32.2：界面美化（渐变标识、气泡对话、空状态、加大输入框）。
const AGENT_STYLE_ID = "xnd-agent-style";
const AGENT_PANEL_ID = "xnd-agent-panel";
const CHAT_KEY = "xnd.agent.chat.v1";
const API_KEY = "xnd.agent.api.v1";

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function readChat() {
  try {
    const raw = JSON.parse(localStorage.getItem(CHAT_KEY) || "[]");
    return Array.isArray(raw) ? raw : [];
  } catch (_) { return []; }
}
function writeChat(messages) {
  try { localStorage.setItem(CHAT_KEY, JSON.stringify(messages.slice(-60))); } catch (_) {}
}
export function readAgentApi() {
  try {
    const cfg = JSON.parse(localStorage.getItem(API_KEY) || "{}") || {};
    return {
      baseUrl: String(cfg.baseUrl || ""),
      apiKey: String(cfg.apiKey || ""),
      model: String(cfg.model || ""),
    };
  } catch (_) { return { baseUrl: "", apiKey: "", model: "" }; }
}
export function writeAgentApi(cfg) {
  try { localStorage.setItem(API_KEY, JSON.stringify(cfg || {})); } catch (_) {}
}

function installStyle() {
  if (document.getElementById(AGENT_STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = AGENT_STYLE_ID;
  style.textContent = `
    #xnd-shell[data-mode="agent"] .xnd-gen { display:none !important; }
    #xnd-shell:not([data-mode="agent"]) .xnd-agent { display:none !important; }
    /* 与故事看板同款覆盖层布局：铺满顶栏以下区域，避免主区留空带 */
    .xnd-agent { position:absolute; left:0; right:0; top:46px; bottom:0; z-index:12;
      display:flex; flex-direction:column; min-height:0; width:100%; padding:0; gap:0;
      background:var(--xb, #0b0e14); color:var(--xt, #e6edf3); }
    .xnd-agent-head { display:flex; align-items:center; gap:12px; padding:14px 18px; border-bottom:1px solid var(--xl); background:linear-gradient(180deg, rgba(79,224,216,.09), rgba(79,224,216,0)); }
    .xnd-agent-logo { width:36px; height:36px; border-radius:11px; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:12px; letter-spacing:.5px; color:#04211f; background:linear-gradient(135deg,#4fe0d8,#38bdf8); box-shadow:0 2px 12px rgba(56,189,248,.35); flex:none; }
    .xnd-agent-titles { display:flex; flex-direction:column; gap:2px; min-width:0; }
    .xnd-agent-titles b { font-size:14px; letter-spacing:.3px; }
    .xnd-agent-hint { font-size:11px; opacity:.72; line-height:1.5; }
    /* 注意：不要加 scroll-behavior:smooth —— 外壳的接管滚轮用 scrollTop 赋值滚动，
       smooth 在内嵌 iframe 里会让赋值不生效（用户反馈滚轮不能用）。 */
    .xnd-agent-log { flex:1 1 auto; min-height:0; overflow-y:auto; display:flex; flex-direction:column; gap:14px; padding:18px; }
    .xnd-agent-empty { margin:auto; text-align:center; opacity:.7; display:flex; flex-direction:column; gap:10px; align-items:center; padding:24px; }
    .xnd-agent-empty .big { font-size:15px; font-weight:700; }
    .xnd-agent-empty .small { font-size:12px; line-height:1.8; max-width:460px; }
    .xnd-agent-row { display:flex; flex-direction:column; gap:4px; max-width:min(78%, 720px); }
    .xnd-agent-row.user { align-self:flex-end; align-items:flex-end; }
    .xnd-agent-row.assistant { align-self:flex-start; align-items:flex-start; }
    .xnd-agent-row.sys { align-self:center; max-width:92%; }
    .xnd-agent-who { font-size:10px; opacity:.6; padding:0 4px; letter-spacing:.5px; }
    .xnd-agent-msg { padding:10px 14px; font-size:12.5px; line-height:1.65; white-space:pre-wrap; word-break:break-word; border-radius:14px; box-shadow:0 1px 4px rgba(0,0,0,.12); }
    .xnd-agent-row.user .xnd-agent-msg { background:linear-gradient(135deg, rgba(56,189,248,.22), rgba(79,224,216,.16)); border:1px solid rgba(56,189,248,.4); border-bottom-right-radius:4px; }
    .xnd-agent-row.assistant .xnd-agent-msg { background:var(--xbtn); border:1px solid var(--xl); border-bottom-left-radius:4px; }
    .xnd-agent-row.sys .xnd-agent-msg { background:rgba(250,204,21,.10); border:1px dashed rgba(250,204,21,.45); font-size:11px; border-radius:10px; }
    .xnd-agent-foot { border-top:1px solid var(--xl); padding:12px 16px 14px; display:flex; flex-direction:column; gap:8px; background:rgba(0,0,0,.06); }
    #xnd-shell[data-theme="light"] .xnd-agent-foot { background:rgba(255,255,255,.4); }
    .xnd-agent-composer textarea { width:100%; resize:vertical; min-height:112px; max-height:260px; padding:10px 12px; border-radius:10px; border:1px solid var(--xl2); background:var(--xbtn); color:inherit; font:inherit; font-size:13px; line-height:1.6; outline:none; transition:border-color .15s, box-shadow .15s; box-sizing:border-box; }
    .xnd-agent-composer textarea:focus { border-color:#4fe0d8; box-shadow:0 0 0 3px rgba(79,224,216,.15); }
    .xnd-agent-footrow { display:flex; align-items:center; gap:10px; }
    .xnd-agent-status { flex:1 1 auto; font-size:11px; opacity:.85; min-height:15px; }
    .xnd-agent-status.err { color:#f87171; opacity:1; }
    .xnd-agent-status.ok { color:#34d399; opacity:1; }
    .xnd-agent-send { flex:none; border:0; border-radius:10px; padding:9px 24px; font-size:13px; font-weight:700; cursor:pointer; color:#04211f; background:linear-gradient(135deg,#4fe0d8,#38bdf8); box-shadow:0 2px 10px rgba(56,189,248,.35); transition:filter .15s, transform .05s; }
    .xnd-agent-send:hover { filter:brightness(1.08); }
    .xnd-agent-send:active { transform:translateY(1px); }
    .xnd-agent-send:disabled { filter:grayscale(.5) brightness(.85); cursor:default; }
  `;
  document.head.appendChild(style);
}

/**
 * 安装 Agent 对话面板。
 * @param {{shell: HTMLElement, onBoardReady?: (board: {id: string, title: string}) => void}} opts
 */
export function installAgentPanel({ shell, onBoardReady } = {}) {
  if (!shell) return null;
  installStyle();
  const panel = document.createElement("section");
  panel.id = AGENT_PANEL_ID;
  panel.className = "xnd-agent";
  panel.innerHTML = `
    <div class="xnd-agent-head">
      <div class="xnd-agent-logo">AI</div>
      <div class="xnd-agent-titles">
        <b>Agent</b>
        <span class="xnd-agent-hint">自由 Agent · DSH 技能按需调用（点名即进入该技能流程）· 仅在你调用 xiaoneng-duanju 生成看板时写入「故事看板」。接口在「设置 · Agent API」配置。</span>
      </div>
    </div>
    <div class="xnd-agent-log" data-role="agent-log"></div>
    <div class="xnd-agent-foot">
      <div class="xnd-agent-composer">
        <textarea data-role="agent-input" placeholder="问什么都可以；点名技能即按其流程走（如「用 xiaoneng-duanju 生成看板」）。&#10;回车发送，Shift + 回车换行。"></textarea>
      </div>
      <div class="xnd-agent-footrow">
        <span class="xnd-agent-status" data-role="agent-status"></span>
        <button class="xnd-agent-send" type="button" data-action="agent-send">发送 ✈</button>
      </div>
    </div>`;
  shell.appendChild(panel);

  const logEl = panel.querySelector('[data-role="agent-log"]');
  const statusEl = panel.querySelector('[data-role="agent-status"]');
  const inputEl = panel.querySelector('[data-role="agent-input"]');
  const sendBtn = panel.querySelector('[data-action="agent-send"]');
  let messages = readChat();
  let busy = false;

  function setStatus(text, cls = "") {
    statusEl.textContent = text || "";
    statusEl.className = "xnd-agent-status" + (cls ? " " + cls : "");
  }

  function renderEmpty() {
    const has = messages.length > 0;
    let empty = logEl.querySelector(".xnd-agent-empty");
    if (!has) {
      if (!empty) {
        empty = document.createElement("div");
        empty.className = "xnd-agent-empty";
        empty.innerHTML = `
          <div class="big">✦ 自由 Agent · 技能按需调用</div>
          <div class="small">默认直接对话：创作咨询、剧本诊断、行业问题都可以问。点名调用技能（如「用 xiaoneng-duanju …」）时进入该技能流程：前置锁逐项提问、机检报告附回回复；只有你显式说「生成看板」时才把看板写入「故事看板」。</div>`;
        logEl.appendChild(empty);
      }
      return;
    }
    empty?.remove();
  }

  function renderMessage(role, content) {
    const who = role === "user" ? "你" : role === "assistant" ? "Agent" : "系统";
    const row = document.createElement("div");
    row.className = "xnd-agent-row " + (role === "user" ? "user" : role === "assistant" ? "assistant" : "sys");
    const tag = document.createElement("span");
    tag.className = "xnd-agent-who";
    tag.textContent = who;
    const bubble = document.createElement("div");
    bubble.className = "xnd-agent-msg";
    bubble.textContent = content;
    row.appendChild(tag);
    row.appendChild(bubble);
    logEl.appendChild(row);
    logEl.scrollTop = logEl.scrollHeight;
    return row;
  }

  function renderAll() {
    logEl.innerHTML = "";
    for (const msg of messages) renderMessage(msg.role, msg.content);
    renderEmpty();
  }
  renderAll();

  async function send() {
    if (busy) return;
    const text = String(inputEl.value || "").trim();
    if (!text) return;
    const api = readAgentApi();
    if (!api.baseUrl || !api.model) {
      setStatus("请先在「设置 · Agent API」填写接口地址与模型名。", "err");
      return;
    }
    busy = true;
    sendBtn.disabled = true;
    inputEl.value = "";
    messages.push({ role: "user", content: text });
    writeChat(messages);
    renderEmpty();
    renderMessage("user", text);
    setStatus("Agent 思考中…（生成看板约需数十秒）");
    try {
      const resp = await fetch("/xiaoneng-director/agent/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages, api }),
      });
      const payload = await resp.json();
      if (!resp.ok || !payload?.ok) {
        throw new Error(payload?.error || `HTTP ${resp.status}`);
      }
      const reply = String(payload.reply || "").trim();
      if (reply) {
        messages.push({ role: "assistant", content: reply });
        writeChat(messages);
        renderMessage("assistant", reply);
      }
      if (payload.board && payload.board.id) {
        setStatus(`看板已生成：《${payload.board.title}》，正在打开故事看板…`, "ok");
        try { onBoardReady?.(payload.board); } catch (_) {}
      } else if (payload.hint) {
        setStatus(payload.hint, "err");
      } else {
        setStatus("");
      }
    } catch (err) {
      setStatus("Agent 调用失败：" + (err?.message || err), "err");
    } finally {
      busy = false;
      sendBtn.disabled = false;
      inputEl.focus?.();
    }
  }

  sendBtn.addEventListener("click", () => { send(); });
  inputEl.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  });

  return {
    clearChat() { messages = []; writeChat(messages); renderAll(); setStatus(""); },
    getMessages() { return messages.slice(); },
  };
}