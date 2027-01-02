import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// Offline regression: frontend deletion paths must call the real physical-delete
// endpoints, and must update UI only for files the backend confirms deleted.
const root = new URL('../', import.meta.url);
const read = (p) => readFileSync(new URL(p, root), 'utf8');
const gen = read('js/director_generation.js');
const edit = read('js/director_edit.js');
const proj = read('js/director_project.js');
const timeline = read('js/minimax_h3_timeline_director.js');
const zh = JSON.parse(read('locales/zh/main.json'));
const en = JSON.parse(read('locales/en/main.json'));

// Extract a top-level function by brace matching, skipping strings/comments.
function extractFunction(src, signature) {
  const start = src.indexOf(signature);
  assert.notEqual(start, -1, `missing function ${signature}`);
  let depth = 0, quote = '', lineComment = false, blockComment = false;
  for (let i = src.indexOf('{', start); i < src.length; i++) {
    const c = src[i], n = src[i + 1];
    if (lineComment) { if (c === '\n') lineComment = false; continue; }
    if (blockComment) { if (c === '*' && n === '/') { blockComment = false; i++; } continue; }
    if (quote) {
      if (c === '\\') { i++; continue; }
      if (c === quote) quote = '';
      continue;
    }
    if (c === '/' && n === '/') { lineComment = true; i++; continue; }
    if (c === '/' && n === '*') { blockComment = true; i++; continue; }
    if (c === '"' || c === "'" || c === '`') { quote = c; continue; }
    if (c === '{') depth++;
    else if (c === '}') {
      depth--;
      if (depth === 0) return src.slice(start, i + 1);
    }
  }
  throw new Error(`unbalanced braces for ${signature}`);
}

// 1. Source-level guards: all four delete entry points hit a physical-delete API.
assert(gen.includes('"/xiaoneng-director/project/file-delete"'), 'generation delete must call file-delete');
assert(!gen.includes('referencedElsewhere'), 'generation must not skip unlink because another list references the file');
assert(edit.includes('"/xiaoneng-director/edit/delete"'), 'edit delete must call /edit/delete');
assert(proj.includes('"/xiaoneng-director/project/delete"'), 'project delete must call /project/delete');
assert(proj.includes('"/xiaoneng-director/project/delete-boards"'), 'board delete must call /project/delete-boards');
assert(timeline.includes('"/minimax_h3_timeline/asset-delete"'), 'timeline removeAssets must call asset-delete');
assert(gen.includes('将从硬盘永久删除') && gen.includes('Permanently delete'), 'generation confirm must state permanent disk deletion');
assert(edit.includes('将从硬盘永久删除') && edit.includes('Permanently delete'), 'edit confirm must state permanent disk deletion');
assert(proj.includes('将从硬盘永久删除') && proj.includes('Permanently delete'), 'project confirm must state permanent disk deletion');
assert(zh.MiniMaxH3TimelineDirector.timeline.deleteAssetsConfirm.includes('将从硬盘永久删除'),
  'zh locale confirm must state permanent disk deletion');
assert(en.MiniMaxH3TimelineDirector.timeline.deleteAssetsConfirm.includes('Permanently delete'),
  'en locale confirm must state permanent disk deletion');
assert.deepEqual(
  Object.keys(zh.MiniMaxH3TimelineDirector.timeline).sort(),
  Object.keys(en.MiniMaxH3TimelineDirector.timeline).sort(),
  'zh/en timeline locale keys must match',
);
for (const key of ['deleteAssetsConfirm', 'assetsDeleted', 'assetsDeleteFailed']) {
  assert(zh.MiniMaxH3TimelineDirector.timeline[key], `missing zh locale ${key}`);
  assert(en.MiniMaxH3TimelineDirector.timeline[key], `missing en locale ${key}`);
}

// 2. Behavioural: director_generation.js deleteEntries
const deleteEntriesFn = extractFunction(gen, 'async function deleteEntries(');
function makeGenEnv({ responses, confirm = true }) {
  const calls = [];
  const env = {
    window: { confirm: () => confirm },
    setTimeout: (fn) => fn(), // no real delay in offline test
    t: (a) => a,
    fileKey: (e) => `${e.subfolder || ''}/${e.filename}`,
    hiddenResultKeys: new Set(),
    finalVideoKeys: new Set(),
    enhanceOutputKeys: new Set(),
    sourceVideos: [],
    results: [],
    selectedSource: new Set(),
    selectedResults: new Set(),
    batchResults: [],
    importedMap: {},
    importedIdMap: {},
    STATE_KEYS: { sourceVideos: 'sv', imported: 'im', importedIds: 'ii' },
    writeJSON: () => {},
    saveHiddenResults: () => {},
    saveFinalVideoKeys: () => {},
    saveEnhanceOutputKeys: () => {},
    renderSourceGallery: () => { env.renders.push('source'); },
    renderGallery: () => { env.renders.push('gallery'); },
    setStatus: (msg, level) => { env.status = { msg, level }; },
    api: { fetchApi: async (url, opts) => {
      calls.push({ url, body: JSON.parse(opts.body) });
      return responses.shift();
    } },
    calls,
    renders: [],
  };
  vm.runInNewContext(deleteEntriesFn, env);
  env.deleteEntries = vm.runInNewContext('deleteEntries', env);
  return env;
}
const jsonResp = (status, payload) => ({ ok: status >= 200 && status < 300, status, json: async () => payload });
const entry = { filename: 'a.png', subfolder: '2026', kind: 'image' };
const key = '2026/a.png';

{
  // Same file in both lists: delete once, clean both lists and resurrection caches.
  const env = makeGenEnv({ responses: [jsonResp(200, { ok: true, deleted: key })] });
  env.results.push(entry);
  env.sourceVideos.push(entry);
  env.selectedResults.add(key);
  env.selectedSource.add(key);
  env.batchResults.push({ entries: [entry] });
  env.importedMap[key] = 'asset-1';
  env.importedIdMap[key] = 'asset-1';
  assert.equal(await env.deleteEntries('results', [entry]), true);
  assert.equal(env.calls.length, 1);
  assert.equal(env.calls[0].url, '/xiaoneng-director/project/file-delete');
  assert.equal(env.calls[0].body.filename, 'a.png');
  assert.equal(env.results.length, 0);
  assert.equal(env.sourceVideos.length, 0);
  assert.equal(env.selectedResults.size, 0);
  assert.equal(env.selectedSource.size, 0);
  assert.equal(env.batchResults[0].entries.length, 0);
  assert.equal(env.importedMap[key], undefined);
  assert.equal(env.hiddenResultKeys.has(key), true);
  assert(env.status.msg.includes('已从硬盘永久删除'));
}
{
  // Backend 500 WinError 32: UI must keep the card and report failure honestly.
  const env = makeGenEnv({ responses: [
    jsonResp(500, { ok: false, error: 'WinError 32' }),
    jsonResp(500, { ok: false, error: 'WinError 32' }),
    jsonResp(500, { ok: false, error: 'WinError 32' }),
    jsonResp(500, { ok: false, error: 'WinError 32' }),
  ] });
  env.results.push(entry);
  assert.equal(await env.deleteEntries('results', [entry]), false);
  assert.equal(env.calls.length, 4);
  assert.equal(env.results.length, 1);
  assert.equal(env.hiddenResultKeys.size, 0);
  assert.equal(env.status.level, 'err');
  assert(env.status.msg.includes('删除失败（文件仍留在硬盘）'));
  assert(env.status.msg.includes('WinError 32'));
}
{
  // Retry succeeds after a transient handle lock.
  const env = makeGenEnv({ responses: [
    jsonResp(500, { ok: false, error: 'WinError 32' }),
    jsonResp(200, { ok: true, deleted: key }),
  ] });
  env.results.push(entry);
  assert.equal(await env.deleteEntries('results', [entry]), true);
  assert.equal(env.calls.length, 2);
  assert.equal(env.results.length, 0);
}
{
  // 404 not found means file is already absent from disk, so clean stale UI.
  const env = makeGenEnv({ responses: [jsonResp(404, { ok: false, error: 'not found' })] });
  env.results.push(entry);
  assert.equal(await env.deleteEntries('results', [entry]), true);
  assert.equal(env.results.length, 0);
  assert(env.status.msg.includes('文件已不存在于硬盘'));
}
{
  // Cancelling the confirmation must not call the backend at all.
  const env = makeGenEnv({ responses: [], confirm: false });
  env.results.push(entry);
  assert.equal(await env.deleteEntries('results', [entry]), false);
  assert.equal(env.calls.length, 0);
  assert.equal(env.results.length, 1);
}

// 3. Behavioural: director_edit.js deleteRel + deleteSelected
const deleteRelFn = extractFunction(edit, 'async function deleteRel(');
const deleteSelectedFn = extractFunction(edit, 'async function deleteSelected(');
function makeEditEnv({ responses, confirm = true }) {
  const calls = [];
  const env = {
    window: { confirm: () => confirm },
    setTimeout: (fn) => fn(),
    selRels: new Set(['a.mp4', 'b.mp4']),
    deletedRels: new Set(),
    tl: { video: [{ rel: 'a.mp4' }, { rel: 'b.mp4' }], audio: [] },
    undoCount: 0,
    pushUndo: () => { env.undoCount++; },
    rechainSnap: () => {},
    saveTimeline: () => {},
    refresh: () => {},
    setStatus: (msg, level) => { env.status = { msg, level }; },
    fetch: async (url, opts) => {
      calls.push({ url, body: JSON.parse(opts.body) });
      return responses.shift();
    },
    calls,
  };
  vm.runInNewContext(deleteRelFn, env);
  vm.runInNewContext(deleteSelectedFn, env);
  env.deleteSelected = vm.runInNewContext('deleteSelected', env);
  return env;
}
{
  // One failure out of two: failed rel must stay in timeline and in selection.
  const env = makeEditEnv({ responses: [
    jsonResp(200, { ok: true, deleted: 'a.mp4' }),
    jsonResp(500, { ok: false, error: 'PermissionError' }),
    jsonResp(500, { ok: false, error: 'PermissionError' }),
    jsonResp(500, { ok: false, error: 'PermissionError' }),
    jsonResp(500, { ok: false, error: 'PermissionError' }),
  ] });
  await env.deleteSelected();
  assert.equal(env.tl.video.length, 1);
  assert.equal(env.tl.video[0].rel, 'b.mp4');
  assert.equal(JSON.stringify([...env.selRels]), JSON.stringify(['b.mp4']));
  assert.equal(env.deletedRels.has('a.mp4'), true);
  assert.equal(env.status.level, 'err');
  assert(env.status.msg.includes('删除失败（文件仍留在硬盘）'));
  assert(env.calls.every((c) => c.url === '/xiaoneng-director/edit/delete'));
}
{
  // All succeed: both rels removed and undo snapshot pushed once.
  const env = makeEditEnv({ responses: [
    jsonResp(200, { ok: true, deleted: 'a.mp4' }),
    jsonResp(200, { ok: true, deleted: 'b.mp4' }),
  ] });
  await env.deleteSelected();
  assert.equal(env.tl.video.length, 0);
  assert.equal(env.selRels.size, 0);
  assert.equal(env.undoCount, 1);
  assert(env.status.msg.includes('已从硬盘永久删除：2'));
}
{
  // applySnapshot must not resurrect deleted rels through undo/redo.
  const applySnapshotFn = extractFunction(edit, 'function applySnapshot(');
  const snapEnv = {
    deletedRels: new Set(['a.mp4']),
    tl: { video: [], audio: [], subs: [], trans: [] },
    selected: null,
    selInfo: { textContent: '' },
    volWrap: { hidden: false },
    saveTimeline: () => {},
    renderTimeline: () => {},
  };
  vm.runInNewContext(applySnapshotFn, snapEnv);
  snapEnv.applySnapshot(JSON.stringify({ v: [{ rel: 'a.mp4' }, { rel: 'b.mp4' }], a: [], s: [], t: [] }));
  assert.equal(JSON.stringify(snapEnv.tl.video.map((c) => c.rel)), JSON.stringify(['b.mp4']));
}

// 4. Behavioural: minimax_h3_timeline_director.js removeAssets
const removeAssetsFn = extractFunction(timeline, 'async removeAssets(');
function makeTimelineEnv({ response, confirm = true }) {
  const calls = [];
  const status = [];
  const env = {
    tr: (key, vars) => `${key}:${vars?.error ?? vars?.count ?? ''}`,
    responseJSON: async (r) => r.json(),
    window: { confirm: () => confirm },
    api: { fetchApi: async (url, opts) => { calls.push({ url, body: JSON.parse(opts.body) }); return response; } },
  };
  const ctx = vm.createContext(env);
  const ui = vm.runInNewContext(`({
    state: { images: [{ id: '1', file: 'minimax_h3_timeline_director/a.png' }, { id: '2', file: 'minimax_h3_timeline_director/b.png' }], audios: [] },
    pruned: 0, synced: 0, rendered: 0,
    pruneSegmentAssignments() { this.pruned++; },
    sync() { this.synced++; },
    render() { this.rendered++; },
    assetSelectionFor() { return this.sel; },
    setStatus(msg) { status.push(msg); },
    ${removeAssetsFn}
  })`, Object.assign(ctx, { status }));
  ui.sel = new Set(['1', '2']);
  return { ui, calls, status };
}
{
  const { ui, calls, status } = makeTimelineEnv({
    response: { ok: false, status: 500, json: async () => ({ ok: false, error: 'WinError 32' }) },
  });
  assert.equal(await ui.removeAssets('images', ['1']), 0);
  assert.equal(calls[0].url, '/minimax_h3_timeline/asset-delete');
  assert.deepEqual(calls[0].body.files, ['minimax_h3_timeline_director/a.png']);
  assert.equal(ui.state.images.length, 2);
  assert.equal(ui.pruned, 0);
  assert.equal(ui.synced, 0);
  assert(status[0].includes('WinError 32'));
}
{
  const { ui, calls, status } = makeTimelineEnv({
    response: { ok: true, status: 200, json: async () => ({ ok: true, deleted: ['minimax_h3_timeline_director/a.png'], failed: [], errors: [] }) },
  });
  assert.equal(await ui.removeAssets('images', ['1', '2']), 1);
  assert.equal(ui.state.images.length, 1);
  assert.equal(ui.state.images[0].id, '2');
  assert.equal(ui.pruned, 1);
  assert.equal(ui.synced, 1);
  assert.equal(ui.rendered, 1);
  assert.equal(ui.sel.has('1'), false);
  assert.equal(ui.sel.has('2'), true);
  assert.equal(JSON.stringify(calls[0].body.files), JSON.stringify([
    'minimax_h3_timeline_director/a.png', 'minimax_h3_timeline_director/b.png',
  ]));
  assert(status[0].includes('assetsDeleteFailed'));
}
{
  // Partial backend failure (500 with deleted[]): clear confirmed files, keep failed ones.
  const { ui, status } = makeTimelineEnv({
    response: { ok: false, status: 500, json: async () => ({
      ok: false, deleted: ['minimax_h3_timeline_director/a.png'],
      failed: [{ file: 'minimax_h3_timeline_director/b.png', error: 'WinError 32' }],
      errors: ['minimax_h3_timeline_director/b.png: WinError 32'],
      error: 'minimax_h3_timeline_director/b.png: WinError 32',
    }) },
  });
  assert.equal(await ui.removeAssets('images', ['1', '2']), 1);
  assert.equal(ui.state.images.length, 1);
  assert.equal(ui.state.images[0].id, '2');
  assert.equal(ui.sel.has('2'), true);
  assert(status[0].includes('WinError 32'));
}
{
  const { ui, calls, status } = makeTimelineEnv({
    response: { ok: true, status: 200, json: async () => ({ ok: true, deleted: ['minimax_h3_timeline_director/a.png', 'minimax_h3_timeline_director/b.png'], failed: [], errors: [] }) },
  });
  assert.equal(await ui.removeAssets('images', ['1', '2']), 2);
  assert.equal(ui.state.images.length, 0);
  assert.equal(ui.sel.size, 0);
  assert(status[0].startsWith('assetsDeleted'));
}
{
  const { ui, calls } = makeTimelineEnv({ response: null, confirm: false });
  assert.equal(await ui.removeAssets('images', ['1']), 0);
  assert.equal(calls.length, 0);
  assert.equal(ui.state.images.length, 2);
}

console.log('physical delete frontend: PASS');
