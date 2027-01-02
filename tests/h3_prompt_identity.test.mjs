import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

// v0.44.21 regression:
// 1) Storyboard H3 export keeps the feeding copy's global <Picture N>/<audio N> labels
//    (no more renumbering to local 1,2,3…), keeps globalIndex on pool assets and still
//    attaches the right assets to each segment.
// 2) "一键导入" imports generated assets into the timeline even when a director pack
//    already filled those segment slots (append, dedupe, capacity and counters).
// 3) @ mention tokens use globalIndex when present, positional labels for manual assets.

const gen = readFileSync(new URL('../js/director_generation.js', import.meta.url), 'utf8');
const standalone = readFileSync(new URL('../js/director_standalone.js', import.meta.url), 'utf8');
const timelineJs = readFileSync(new URL('../js/minimax_h3_timeline_director.js', import.meta.url), 'utf8');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;

function sliceBetween(src, startMarker, endMarker) {
  const s = src.indexOf(startMarker);
  assert(s >= 0, `missing start marker: ${startMarker}`);
  const e = src.indexOf(endMarker, s + startMarker.length);
  assert(e > s, `missing end marker: ${endMarker}`);
  return src.slice(s, e);
}

const snap = (v) => JSON.parse(JSON.stringify(v));

// ── 1. exportH3Prompts ───────────────────────────────────────────────────────
{
  const exportSrc = sliceBetween(
    gen,
    '  /** 故事看板 H3 投喂原文 → 视频生成分段提示词',
    '\n  // 调试钩子：导出/重排后核对各段帧窗与引导字段',
  );
  assert(!exportSrc.includes('relabel('), 'global→local prompt rewrite must be gone from the export');
  const build = new AsyncFunction('env', `
    const {getDirectorUI, setMode, setStatus, t, fetch} = env;
    ${exportSrc}
    return exportH3Prompts;
  `);
  const boardPrompt1 = '<Picture 1> <Picture 3> <Picture 5> <audio 1> <audio 3>';
  const boardPrompt2 = '<Picture 3> 特写 <audio 3>';
  const state = {
    fps: 24,
    images: [
      {id: 'old_g3', file: 'stage/g3.png', name: '图3_场景.png'},
      {id: 'old_99', file: 'stage/g99.png', name: '图99_闲置.png'},
    ],
    audios: [{id: 'old_a3', file: 'stage/a3.wav', name: '音频2_陈默.wav'}],
    segmentConfig: {count: 0, activeIndex: 0, mode: 'timeline', segments: []},
  };
  const ui = {state, widthWidget: {value: 864}, heightWidget: {value: 480}};
  let fetchCalls = 0;
  const env = {
    getDirectorUI: () => ui,
    setMode: (m) => { env.mode = m; },
    setStatus: (msg, cls) => { env.status = msg; env.cls = cls; },
    t: (zh) => zh,
    fetch: async (url, opts) => {
      fetchCalls++;
      assert.equal(url, '/xiaoneng-director/project/asset-slots');
      assert.deepEqual(snap(JSON.parse(opts.body).refs), [
        {pics: [1, 3, 5], auds: [1, 3]},
        {pics: [3], auds: [3]},
      ]);
      return {json: async () => ({
        ok: true,
        images: [
          {id: 'img_g1', file: 'stage/g1.png', name: '图1_陈默.png', globalIndex: 1},
          {id: 'img_g3', file: 'stage/g3.png', name: '图3_场景.png', globalIndex: 3},
          {id: 'img_g5', file: 'stage/g5.png', name: '图5_道具.png', globalIndex: 5},
        ],
        audios: [
          {id: 'aud_g1', file: 'stage/a1.wav', name: '音频0_旁白.wav', globalIndex: 1},
          {id: 'aud_g3', file: 'stage/a3.wav', name: '音频2_陈默.wav', globalIndex: 3},
        ],
        seg: [[['img_g1', 'img_g3', 'img_g5'], ['aud_g1', 'aud_g3']], [['img_g3'], ['aud_g3']]],
      })};
    },
  };
  const exportH3Prompts = await build(env);
  const ok = await exportH3Prompts([
    {name: 'S01', prompt: boardPrompt1, seconds: 5},
    {name: 'S02', prompt: boardPrompt2, seconds: 5},
  ], null);
  assert.equal(ok, true);
  assert.equal(fetchCalls, 1);
  assert.equal(env.mode, 'video');
  assert.equal(env.cls, 'ok');
  const segs = state.segmentConfig.segments;
  assert.equal(segs.length, 2);
  // Prompts stay verbatim: sparse global labels are NOT rewritten to 1,2,3.
  assert.equal(segs[0].prompt, boardPrompt1);
  assert.equal(segs[1].prompt, boardPrompt2);
  // Segment slots reference the pool asset kept by canon (remapped to old_g3).
  assert.deepEqual(snap(segs[0].images), ['img_g1', 'old_g3', 'img_g5']);
  assert.deepEqual(snap(segs[0].audios), ['aud_g1', 'old_a3']);
  assert.deepEqual(snap(segs[1].images), ['old_g3']);
  assert.deepEqual(snap(segs[1].audios), ['old_a3']);
  const poolIds = new Set(state.images.map((a) => a.id));
  for (const seg of segs) for (const id of seg.images) assert(poolIds.has(id), `dangling pool id ${id}`);
  // Pool: globalIndex backfilled on existing same-file assets, sorted/deduped by global number.
  assert.deepEqual(state.images.map((a) => a.id), ['img_g1', 'old_g3', 'img_g5', 'old_99']);
  assert.equal(state.images[1].globalIndex, 3);
  assert.equal(state.images[3].globalIndex, undefined);
  assert.deepEqual(state.audios.map((a) => a.id), ['aud_g1', 'old_a3']);
  assert.equal(state.audios[1].globalIndex, 3);
}

// ── 2. importBatch ───────────────────────────────────────────────────────────
const importSrc = sliceBetween(
  gen,
  '  /**\n   * 一键导入：把一键生成的全部结果按看板顺序导入导演台素材库',
  '\n  /**\n   * 停止本次生成（模块级）',
);
assert(!importSrc.includes('slot.length === 0'), 'empty-slot-only guard must be removed');

async function runImport({segs, batches, hidden = [], failIds = [], activeMode = 'image'}) {
  const results = batches.flatMap((b) => b.entries);
  const env = {
    batchResults: batches,
    activeMode,
    results,
    hiddenResultKeys: new Set(hidden),
    fileKey: (e) => e.filename,
    getDirectorUI: () => env.ui,
    setStatus: (msg, cls) => { env.status = msg; env.cls = cls; },
    t: (zh) => zh,
    importToDirector: async (entry, opts) => {
      assert.equal(opts.autoAssignSegment, false);
      if (failIds.includes(entry.filename)) return null;
      const id = 'new_' + entry.filename.replace(/\.[^.]+$/, '');
      const kind = entry.kind === 'audio' ? 'audios' : 'images';
      const state = env.ui.state;
      if (!state[kind].some((a) => a.id === id)) state[kind].push({id, file: 'gen/' + entry.filename, name: entry.filename});
      return id;
    },
  };
  env.ui = {
    state: {
      images: [],
      audios: [],
      segmentConfig: {count: segs.length, activeIndex: 0, mode: 'timeline', segments: segs},
    },
    sync() { this.synced = (this.synced || 0) + 1; },
    render() { this.rendered = (this.rendered || 0) + 1; },
  };
  const build = new AsyncFunction('env', `
    const {getDirectorUI, setStatus, t} = env;
    const batchResults = env.batchResults, results = env.results;
    const activeMode = env.activeMode;
    const hiddenResultKeys = env.hiddenResultKeys, fileKey = env.fileKey;
    const importToDirector = env.importToDirector;
    ${importSrc}
    return importBatch;
  `);
  const importBatch = await build(env);
  await importBatch();
  return env;
}

// 2a. Pack already filled the slots → generated assets are appended to their segments.
{
  const segs0 = [
    {images: ['pack0'], audios: ['packA0']},
    {images: ['pack1a', 'pack1b'], audios: ['packA1']},
    {images: [], audios: []},
  ];
  const batches = [{mode: 'image', entries: [{kind: 'image', filename: 'gen1.png'}, {kind: 'image', filename: 'gen2.png'}, {kind: 'image', filename: 'gen3.png'}]}];
  // capture initial lengths before runImport mutates them
  const init = snap(segs0);
  const env = await runImport({segs: segs0, batches});
  const segs = env.ui.state.segmentConfig.segments;
  assert.deepEqual(snap(segs[0].images), [...init[0].images, 'new_gen1']);
  assert.deepEqual(snap(segs[1].images), [...init[1].images, 'new_gen2']);
  assert.deepEqual(snap(segs[2].images), ['new_gen3']);
  // Existing audios untouched.
  assert.deepEqual(snap(segs[0].audios), ['packA0']);
  assert.equal(env.cls, 'ok');
  assert(env.status.includes('挂入分段 3 个'), env.status);

  // 2b. Clicking again reuses the same ids → no duplicates, counted as already linked.
  env.importToDirector = async (entry, opts) => {
    assert.equal(opts.autoAssignSegment, false);
    return 'new_' + entry.filename.replace(/\.[^.]+$/, '');
  };
  const again = await runImport({segs: snap(segs), batches});
  const segs2 = again.ui.state.segmentConfig.segments;
  assert.deepEqual(snap(segs2), snap(segs));
  assert.equal(again.cls, 'ok');
  assert(again.status.includes('已在槽内 3'), again.status);
}

// 2c. Deleted results are skipped; failed imports keep board order; counters reported.
{
  const segs = [{images: ['pack0']}, {images: []}, {images: []}];
  const batches = [{mode: 'image', entries: [{kind: 'image', filename: 'gen1.png'}, {kind: 'image', filename: 'gen2.png'}, {kind: 'image', filename: 'gen3.png'}]}];
  const env = await runImport({segs, batches, hidden: ['gen2.png'], failIds: ['gen1.png']});
  const out = env.ui.state.segmentConfig.segments;
  // gen2 skipped; gen1 failed (cursor moves on); gen3 lands on segment 3 by board order.
  assert.deepEqual(snap(out[0].images), ['pack0']);
  assert.deepEqual(snap(out[1].images), []);
  assert.deepEqual(snap(out[2].images), ['new_gen3']);
  assert(env.status.includes('已跳过已删除 1'), env.status);
  assert(env.status.includes('失败 1'), env.status);
  assert.equal(env.cls, 'err');
}

// 2d. Slot capacity (images 30 / audios 20) is respected; extras counted as full; extra pending unpaired.
{
  const fullImages = Array.from({length: 30}, (_, i) => 'pack' + i);
  const fullAudios = Array.from({length: 20}, (_, i) => 'packA' + i);
  const segs = [{images: [...fullImages], audios: [...fullAudios]}, {images: []}, {images: []}];
  const entries = ['a.png', 'b.png', 'c.png', 'd.png'].map((filename) => ({kind: 'image', filename}));
  const env = await runImport({segs, batches: [{mode: 'image', entries}]});
  const out = env.ui.state.segmentConfig.segments;
  assert.equal(out[0].images.length, 30);
  assert.deepEqual(snap(out[1].images), ['new_b']);
  assert.deepEqual(snap(out[2].images), ['new_c']);
  assert.equal(env.status.includes('槽位已满 1'), true, env.status);
  assert.equal(env.status.includes('无对应分段 1'), true, env.status);
  assert.equal(env.cls, 'err');

  const audioSegs = [{images: [], audios: [...fullAudios]}, {images: [], audios: []}];
  const audioEntries = [{kind: 'audio', filename: 'a1.wav'}, {kind: 'audio', filename: 'a2.wav'}];
  const aenv = await runImport({segs: audioSegs, batches: [{mode: 'audio', entries: audioEntries}], activeMode: 'audio'});
  const aout = aenv.ui.state.segmentConfig.segments;
  assert.equal(aout[0].audios.length, 20);
  assert.deepEqual(snap(aout[1].audios), ['new_a2']);
  assert(aenv.status.includes('槽位已满 1'), aenv.status);
}

// ── 3. @ mention tokens ──────────────────────────────────────────────────────
{
  const mentionSrc = sliceBetween(standalone, 'function xndMentionAssets(ui) {', '\nfunction xndMakeToken(token, asset) {');
  const ctx = {xndViewURL: (f) => '/view/' + f};
  runInNewContext(mentionSrc + '\nglobalThis.__mention = xndMentionAssets;', ctx);
  const mention = ctx.__mention;
  const ui = {state: {
    images: [
      {name: '图3.png', file: 'g3.png', globalIndex: 3},
      {name: '手传.png', file: 'm.png'},
      {name: 'dup.png', file: 'g3dup.png', globalIndex: 3},
    ],
    audios: [
      {name: '音频1.wav', file: 'a.wav', globalIndex: 2, audioMode: 'reference'},
      {name: 'bgm.wav', file: 'bgm.wav', audioMode: 'locked'},
      {name: '音色.wav', file: 'b.wav', globalIndex: 4},
    ],
  }};
  const {pics, auds, byToken} = mention(ui);
  assert.deepEqual(pics.map((p) => p.token), ['<Picture 3>', '<Picture 2>', '<Picture 3>']);
  assert.deepEqual(auds.map((p) => p.token), ['<Audio 2>', '<Audio 4>']);
  assert(byToken.has('<picture 3>'));
  assert(byToken.has('<audio 4>'));
  assert(!byToken.has('<audio 1>') && !byToken.has('<audio 3>'), 'positional audio labels must not leak');
  // Empty state stays harmless.
  assert.deepEqual(snap(mention({state: {}}).pics), []);
}

// ── 4. Left library tags show the global number when present ─────────────────
assert(timelineJs.includes('const g=Number(a.globalIndex);const tag=Number.isInteger(g)&&g>0?g:i+1;'), 'image bin tag must prefer globalIndex');
assert(timelineJs.includes('const g=Number(a.globalIndex);const tag=Number.isInteger(g)&&g>0?g:ordinal;'), 'audio bin tag must prefer globalIndex');
assert(timelineJs.includes('&lt;Picture ${tag}&gt;') && timelineJs.includes('&lt;Audio ${tag}&gt;'));

console.log('H3 prompt identity + batch import after pack + mention tokens: PASS');
