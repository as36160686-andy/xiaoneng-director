import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import vm from 'node:vm';

// Offline regression: ComfyUI in-page director entry (solution A+D).
// Does not start ComfyUI or touch port 8188; evaluates plugin JS in a DOM stub.
const root = new URL('../', import.meta.url);
const read = (p) => readFileSync(new URL(p, root), 'utf8');
const entrySrc = read('js/xiaoneng_director_entry.js');
const entryCode = entrySrc.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
const standaloneSrc = read('js/director_standalone.js');

// ── 1. Static guards: extension packaging & forbidden files ─────────────────
const jsFiles = readdirSync(new URL('js/', root)).sort();
assert(jsFiles.includes('xiaoneng_director_entry.js'), 'entry extension must be a .js file under js/');
assert.deepEqual(jsFiles.filter((f) => f.endsWith('.mjs')),
  ['resolution_selector.mjs', 'segment_windows.mjs', 'xnd_global.mjs'],
  'ComfyUI WEB_DIRECTORY only injects **/*.js; no new .mjs may be added under js/');
assert(!entryCode.includes('__xiaonengDirector ='), 'entry must not redefine window.__xiaonengDirector');
assert(!entryCode.includes('director_standalone.js'), 'entry must not re-inject director_standalone.js');
assert(!/<iframe|WebSocket|addEventListener\(\s*["']message/i.test(entryCode),
  'entry must not add iframes or WebSocket / global message listeners');
assert(entryCode.includes('sessionStorage.setItem("xnd.standalone", "1")'),
  'entry must set xnd.standalone=1');
assert(entryCode.includes('location.href = "/?xiaoneng_director=1"'),
  'entry must navigate to /?xiaoneng_director=1');
assert(entryCode.includes('app.registerExtension') && entryCode.includes('"Xiaoneng.Director.Entry"'),
  'entry must register one named ComfyUI extension');
assert(entryCode.includes('addMenuItem'), 'entry must prefer app.ui.menu.addMenuItem when available');
assert(standaloneSrc.includes('location.href = "/?xiaoneng_director=1"') &&
  !standaloneSrc.includes('location.reload(); },\n  exit:'),
  'director_standalone.js enter() must explicitly navigate to /?xiaoneng_director=1');

const FORBIDDEN_HASHES = {
  '__init__.py': '651ff9de266c2692a46af528b476c2102fa329fda877b23f2ea04cfa3cf2904d',
  'standalone_app.py': 'a0f6b8eac2cb696d06ca859a60b1e98f277e77bd57f36b36b72ca260a6a93a6c',
  'standalone/app.html': 'c7b37c438f2a7b1ce3dcb0894e9a849bb13204f7af46698485085eab0534d3f5',
  'director_physical_delete.py': '9867350d5e48c4bd708d4d8d1261e86d4cb4b2f4efc6b86ff0689f25e3da8e41',
  'js/director_generation.js': '6ffd2d1aa6f44f0ff2b4043ec3e859df937b8faf2dfc05a3c2e687bb5b9b6911',
  'js/director_edit.js': '31c81f2ed8c2f3cb58475c75066f4a1b6d36641bfca566f8e383853c26935bd0',
  'js/director_project.js': '9c601020a85a4c55d22975d4644f83d36fbea18a4ebc9c27635f1cdb82b404b2',
};
for (const [rel, expected] of Object.entries(FORBIDDEN_HASHES)) {
  const actual = createHash('sha256').update(read(rel)).digest('hex');
  assert.equal(actual, expected, `forbidden file must stay unchanged: ${rel}`);
}

// ── 2. Minimal DOM / ComfyUI harness ────────────────────────────────────────
function matches(el, selector) {
  if (selector === '*') return true;
  if (selector.startsWith('#')) return el.id === selector.slice(1);
  if (selector.startsWith('.')) {
    const [cls, attr] = selector.slice(1).split('[');
    if (!el.classList?.includes(cls)) return false;
    if (attr) {
      const m = /^([^=]+)="([^"]+)"\]$/.exec(attr);
      return m ? el.attributes[m[1]] === m[2] : false;
    }
    return true;
  }
  const attr = /^\[([^=]+)="([^"]+)"\]$/.exec(selector);
  if (attr) return el.attributes[attr[1]] === attr[2];
  const compound = /^\.([^[]+)\[([^=]+)="([^"]+)"\]$/.exec(selector);
  if (compound) {
    return el.classList?.includes(compound[1]) && el.attributes[compound[2]] === compound[3];
  }
  return false;
}

function makeEl(tag, doc) {
  const el = {
    tagName: tag.toUpperCase(),
    id: '',
    type: '',
    textContent: '',
    title: '',
    className: '',
    hidden: false,
    isConnected: true,
    style: { cssText: '' },
    dataset: {},
    attributes: {},
    classList: [],
    children: [],
    parentElement: null,
    listeners: new Map(),
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] ?? null; },
    appendChild(child) {
      child.parentElement = this;
      child.isConnected = true;
      this.children.push(child);
      return child;
    },
    remove() {
      if (this.parentElement) {
        this.parentElement.children = this.parentElement.children.filter((c) => c !== this);
        this.parentElement = null;
      }
      this.isConnected = false;
    },
    addEventListener(type, fn) {
      if (!this.listeners.has(type)) this.listeners.set(type, []);
      this.listeners.get(type).push(fn);
    },
    dispatch(type, extra = {}) {
      const evt = { preventDefault() {}, stopPropagation() {}, target: this, ...extra };
      for (const fn of this.listeners.get(type) || []) fn(evt);
      return evt;
    },
    closest(sel) {
      let cur = this;
      while (cur) { if (matches(cur, sel)) return cur; cur = cur.parentElement; }
      return null;
    },
    querySelector(sel) {
      const walk = (node) => {
        for (const child of node.children) {
          if (matches(child, sel)) return child;
          const found = walk(child);
          if (found) return found;
        }
        return null;
      };
      return walk(this);
    },
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const child of node.children) {
          if (matches(child, sel)) out.push(child);
          walk(child);
        }
      };
      walk(this);
      return out;
    },
  };
  return el;
}

function makeDoc() {
  const doc = {
    body: null,
    documentElement: null,
    createElement(tag) { return makeEl(tag, doc); },
  };
  doc.body = makeEl('body', doc);
  doc.documentElement = makeEl('html', doc);
  const all = () => [doc.documentElement, ...doc.documentElement.querySelectorAll('*')];
  doc.getElementById = (id) => all().find((e) => e.id === id) || null;
  doc.querySelector = (sel) => {
    const hit = all().find((e) => matches(e, sel));
    return hit || null;
  };
  return doc;
}

function makeStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  };
}

function makeHarness({ withTopbar = true, addMenuItem = false, vueNodes = false, iframe = false } = {}) {
  const doc = makeDoc();
  const topbar = makeEl('div', doc);
  topbar.setAttribute('data-testid', 'legacy-topbar-container');
  doc.body.appendChild(topbar);
  doc.documentElement.appendChild(doc.body);
  if (!withTopbar) topbar.remove();

  const storage = makeStorage();
  const location = { href: '/', search: '' };
  const timers = [];
  const calls = { addMenuItem: 0 };
  const extensions = [];
  const app = {
    ui: {
      menu: {
        element: topbar.isConnected ? topbar : null,
        addMenuItem: addMenuItem ? (cfg) => {
          calls.addMenuItem++;
          const item = makeEl('button', doc);
          item.textContent = cfg.name;
          item.addEventListener('click', () => cfg.callback());
          calls.lastMenuItem = item;
          return item;
        } : undefined,
      },
      settings: { getSettingValue: () => vueNodes },
    },
    graph: { nodes: [] },
    registerExtension(ext) { extensions.push(ext); },
  };
  const ctx = {
    document: doc,
    sessionStorage: storage,
    location,
    app,
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout() {},
    URLSearchParams,
    LiteGraph: { NODE_TITLE_HEIGHT: 30 },
    console,
  };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  if (iframe) ctx.top = { __launcherWindow: true }; // simulate launcher iframe: window.top !== window.self
  vm.createContext(ctx);
  vm.runInContext(entrySrc, ctx, { filename: 'xiaoneng_director_entry.js' });
  assert.equal(extensions.length, 1, 'entry must register exactly one extension');
  const flushTimers = (times = 1) => {
    for (let i = 0; i < times; i++) {
      const batch = timers.splice(0, timers.length);
      for (const t of batch) t.fn();
    }
  };
  return { ctx, doc, topbar, storage, location, timers, calls, app, ext: extensions[0], flushTimers };
}

function assertEntered(h) {
  assert.equal(h.storage.getItem('xnd.standalone'), '1', 'click must set xnd.standalone=1');
  assert.equal(h.location.href, '/?xiaoneng_director=1', 'click must navigate to /?xiaoneng_director=1');
}

// ── 3. Topbar injection: menu API, DOM fallback, idempotency, retry fallback ─
{
  const h = makeHarness({ addMenuItem: true });
  h.ext.setup();
  h.ext.setup();
  assert.equal(h.calls.addMenuItem, 1, 'menu.addMenuItem must be used once (idempotent)');
  assert.equal(h.calls.lastMenuItem.id, 'xnd-director-entry-topbar');
  h.calls.lastMenuItem.dispatch('click');
  assertEntered(h);
}
{
  const h = makeHarness({ withTopbar: true, addMenuItem: false });
  h.ext.setup();
  h.ext.setup();
  const buttons = h.topbar.querySelectorAll('[data-xnd-entry="topbar"]');
  assert.equal(buttons.length, 1, 'DOM topbar button must be injected exactly once');
  assert.equal(buttons[0].textContent, '小能·导演台');
  buttons[0].dispatch('click');
  assertEntered(h);
}
{
  // Topbar container not ready at setup: retry installs once it appears.
  const h = makeHarness({ withTopbar: false });
  h.ext.setup();
  assert.ok(h.timers.some((t) => t.ms === 250), 'missing topbar host must schedule retry');
  const host = makeEl('div', h.doc);
  h.doc.body.appendChild(host);
  h.app.ui.menu.element = host;
  h.flushTimers(1);
  assert.equal(host.querySelectorAll('[data-xnd-entry="topbar"]').length, 1,
    'retry must inject button once topbar host appears');
  host.querySelector('[data-xnd-entry="topbar"]').dispatch('click');
  assertEntered(h);
}
{
  // Topbar host never appears: floating fallback button after retries exhausted.
  const h = makeHarness({ withTopbar: false });
  h.app.ui.menu.element = null;
  h.ext.setup();
  for (let i = 0; i < 30 && h.timers.length; i++) h.flushTimers(1);
  const float = h.doc.getElementById('xnd-director-entry-topbar');
  assert(float, 'floating fallback button must exist when topbar never appears');
  assert(float.style.cssText.includes('position:fixed'), 'fallback must be positioned');
  float.dispatch('click');
  assertEntered(h);
}

// ── 4. Classic canvas node foreground button ────────────────────────────────
{
  const h = makeHarness();
  const proto = {
    onDrawForeground() { return 'origDraw'; },
    onMouseDown() { return 'origMouse'; },
  };
  let hitCount = 0;
  // beforeRegisterNodeDef is async; its classic hook runs synchronously before any await.
  h.ext.beforeRegisterNodeDef({ prototype: proto }, { name: 'MiniMaxH3TimelineDirector' });
  assert.notEqual(proto.onDrawForeground.toString(), 'onDrawForeground() { return "origDraw"; }',
    'onDrawForeground must be wrapped for director node');
  const drawCalls = [];
  const ctx = {
    save() {}, restore() {}, beginPath() {}, roundRect() {}, fill() {}, stroke() {},
    fillRect() {}, strokeRect() {}, fillText(t) { drawCalls.push(t); },
  };
  const node = { size: [360, 420] };
  proto.onDrawForeground.call(node, ctx);
  assert(drawCalls.includes('▶ 打开导演台'), 'foreground badge must be drawn');

  // Rect: x = 360 - 124 - 8 = 228, y = -30 - 24 - 4 = -58, w=124, h=24
  proto.onMouseDown.call(node, {}, [230, -50]);
  assertEntered(h);
  h.storage.removeItem('xnd.standalone');
  h.location.href = '/';
  assert.equal(proto.onMouseDown.call(node, {}, [10, 10]), 'origMouse',
    'clicks outside badge must fall through to original onMouseDown');
  assert.equal(h.location.href, '/', 'outside click must not open director');

  // Non-director node types stay untouched.
  const other = { onDrawForeground: null, onMouseDown: null };
  h.ext.beforeRegisterNodeDef({ prototype: other }, { name: 'SomeOtherNode' });
  assert.equal(other.onDrawForeground, null, 'other node types must not be wrapped');
}

// ── 5. Nodes 2.0 DOM node button ────────────────────────────────────────────
{
  const h = makeHarness({ vueNodes: true });
  const lgNode = makeEl('div', h.doc);
  lgNode.classList.push('lg-node');
  lgNode.setAttribute('data-node-id', '17');
  const inner = makeEl('div', h.doc);
  lgNode.appendChild(inner);
  const head = makeEl('div', h.doc);
  head.classList.push('m3td-head');
  const uiRoot = makeEl('div', h.doc);
  uiRoot.appendChild(head);
  h.doc.body.appendChild(lgNode);
  h.doc.body.appendChild(uiRoot);
  const node = {
    id: 17,
    type: 'MiniMaxH3TimelineDirector',
    domElement: inner,
    __m3td: { root: uiRoot },
  };
  h.app.graph.nodes.push(node);
  h.ext.nodeCreated(node);
  h.ext.nodeCreated(node);
  const btns = head.querySelectorAll('[data-xnd-entry="node"]');
  assert.equal(btns.length, 1, 'DOM node button must be injected exactly once');
  btns[0].dispatch('click');
  assertEntered(h);
}

// ── 6. Real enter()/exit() from director_standalone.js ──────────────────────
{
  const match = /window\.__xiaonengDirector\s*=\s*\{[\s\S]*?\n\};/.exec(standaloneSrc);
  assert(match, 'director_standalone.js must expose window.__xiaonengDirector');
  const storage = makeStorage();
  const location = { href: '/', search: '' };
  const ctx = { sessionStorage: storage, location, findDirectorNode: () => null };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(match[0], ctx, { filename: 'director_standalone.js#__xiaonengDirector' });
  ctx.__xiaonengDirector.enter();
  assert.equal(storage.getItem('xnd.standalone'), '1');
  assert.equal(location.href, '/?xiaoneng_director=1');
  location.href = '/';
  ctx.__xiaonengDirector.exit();
  assert.equal(storage.getItem('xnd.standalone'), null, 'exit must clear xnd.standalone');
  assert.equal(location.href, '/', 'exit must return to /');
}

// ── 7. In-page exit button: top-level standalone always; launcher iframe stays clean ──
const standaloneApiSrc = /window\.__xiaonengDirector\s*=\s*\{[\s\S]*?\n\};/.exec(standaloneSrc)[0];

{
  // Launcher iframe session (window.top !== window.self, no ComfyUI origin key) stays untouched.
  const h = makeHarness({ iframe: true });
  const storage = makeStorage();
  const location = { href: '/', search: '?xiaoneng_director=1' };
  const ctx = { sessionStorage: storage, location, findDirectorNode: () => null };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(standaloneApiSrc, ctx);

  storage.setItem('xnd.standalone', '1');
  h.ctx.document = ctx.document = h.doc;
  h.ctx.location = ctx.location = location;
  h.ctx.sessionStorage = ctx.sessionStorage = storage;
  h.ctx.__xiaonengDirector = ctx.__xiaonengDirector;
  h.ext.setup();
  h.ext.setup();
  assert.equal(h.doc.getElementById('xnd-director-entry-exit'), null,
    'launcher iframe UI must not gain a ComfyUI exit button');
  assert.equal(h.doc.getElementById('xnd-director-entry-topbar'), null,
    'topbar entry must be hidden in standalone mode');
}

function standaloneReturnHarness() {
  const h = makeHarness();
  const storage = makeStorage();
  const location = { href: '/', search: '?xiaoneng_director=1' };
  const ctx = { sessionStorage: storage, location, findDirectorNode: () => null };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(standaloneApiSrc, ctx);
  storage.setItem('xnd.standalone', '1');
  h.ctx.document = ctx.document = h.doc;
  h.ctx.location = ctx.location = location;
  h.ctx.sessionStorage = ctx.sessionStorage = storage;
  h.ctx.__xiaonengDirector = ctx.__xiaonengDirector;
  return { h, storage, location };
}

{
  // ComfyUI-originated top-level session gets a return button that calls the existing exit().
  const { h, storage, location } = standaloneReturnHarness();
  storage.setItem('xnd.entry.fromComfyUI', '1');
  h.ext.setup();
  const exitBtn = h.doc.getElementById('xnd-director-entry-exit');
  assert(exitBtn, 'ComfyUI-originated standalone session must show return button');
  exitBtn.dispatch('click');
  assert.equal(storage.getItem('xnd.standalone'), null, 'return button must clear xnd.standalone');
  assert.equal(location.href, '/', 'return button must go back to /');
  assert.equal(storage.getItem('xnd.entry.fromComfyUI'), null, 'origin marker must be cleared');
}

{
  // Direct-URL standalone session (no ComfyUI origin key, top-level) must still offer a way back.
  const { h, storage, location } = standaloneReturnHarness();
  h.ext.setup();
  const exitBtn = h.doc.getElementById('xnd-director-entry-exit');
  assert(exitBtn, 'top-level direct-URL standalone session must show return button');
  assert(exitBtn.style.cssText.includes('z-index:5000'), 'return button must sit above director overlays');
  exitBtn.dispatch('click');
  assert.equal(storage.getItem('xnd.standalone'), null, 'return button must clear xnd.standalone');
  assert.equal(location.href, '/', 'return button must go back to /');
}

console.log('comfyui_director_entry.test.mjs: ALL PASS');
