import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Live per-segment generation progress (mirrors AIMixer report_director_progress):
//   1) backend broadcasts minimax_h3_timeline_progress from inside the expanded graph
//      so ComfyUI reports progress at execution time, not at composition time;
//   2) front end lights up the matching timeline "GEN N" badge and writes a log line;
//   3) finish clears the highlight.

const pySrc = readFileSync(new URL('../minimax_h3_finite_segments.py', import.meta.url), 'utf8');
const jsSrc = readFileSync(new URL('../js/minimax_h3_timeline_director.js', import.meta.url), 'utf8');
const initSrc = readFileSync(new URL('../__init__.py', import.meta.url), 'utf8');
const enLoc = readFileSync(new URL('../locales/en/main.json', import.meta.url), 'utf8');
const zhLoc = readFileSync(new URL('../locales/zh/main.json', import.meta.url), 'utf8');

// --- Backend: progress node exists, registered, wired into both segment paths + finish ---
assert(pySrc.includes('class MiniMaxH3SegmentProgress(io.ComfyNode)'),
  'progress node class must exist');
assert(initSrc.includes('"MiniMaxH3SegmentProgress": MiniMaxH3SegmentProgress'),
  'progress node must be registered in NODE_CLASS_MAPPINGS');
assert(pySrc.includes('minimax_h3_timeline_progress'),
  'backend must broadcast the timeline progress event');
assert(pySrc.includes('[H3生成进度]'),
  'backend must print a per-segment progress log line');
// sample path (checked segment), placed before sampling
assert(pySrc.includes('"MiniMaxH3SegmentProgress", id=f"progress_{number}"'),
  'progress node must be wired into each segment');
assert(pySrc.includes('phase="sample"'), 'checked segments must report the sample phase');
assert(pySrc.includes('phase="cache"'), 'cached segments must report the cache phase');
assert(pySrc.includes('id="progress_finish"') && pySrc.includes('phase="finish"'),
  'a finish progress node must close the run');

// --- Frontend: listens to the event, updates GEN N + log, clears on finish/queue end ---
assert(jsSrc.includes('api.addEventListener("minimax_h3_timeline_progress"'),
  'frontend must listen for the progress event');
assert(jsSrc.includes('gen-running'), 'frontend must style the running GEN badge');
assert(jsSrc.includes('@keyframes m3td-gen-glow'), 'running GEN badge must animate/glow');
assert(jsSrc.includes('setGenProgress(detail)'), 'UI must expose setGenProgress');
assert(jsSrc.includes('this.genSegment = segment'), 'UI must track the current segment');
assert(jsSrc.includes('this.genSegment = -1'), 'UI must clear the current segment');
assert(jsSrc.includes('api.addEventListener("executing"'),
  'frontend must clear stale highlight when the queue finishes');

// --- Status-bar wording was intentionally removed; highlight + progress bar remain ---
assert(!jsSrc.includes('genRunning:') && !jsSrc.includes('genFinish:'),
  'status bar progress text keys must be removed');
assert(jsSrc.includes('this.setStatus("", total > 0 ? segment/total : null)'),
  'progress bar must still advance without status text');
assert(!enLoc.includes('"genRunning"') && !enLoc.includes('"genFinish"'),
  'English locale must not carry the removed status strings');
assert(!zhLoc.includes('"genRunning"') && !zhLoc.includes('"genFinish"'),
  'Chinese locale must not carry the removed status strings');

console.log('segment_progress.test.mjs: ALL CHECKS PASSED');
