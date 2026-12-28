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
assert(jsSrc.includes('syncGenTabHighlight()'), 'lower segment tab buttons must mirror the running GEN highlight');
assert(jsSrc.includes('m3td-segment-tab-btn.gen-running'), 'running segment tab button must have a flashing style');
assert(jsSrc.includes('this.syncGenTabHighlight()'), 'progress updates must refresh the lower tab highlight');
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

// --- Generation-stage text progress (model load / low-res / high-res / VAE decode) ---
const liveSrc = readFileSync(new URL('../live_preview.py', import.meta.url), 'utf8');
assert(liveSrc.includes('def push_stage('), 'backend must expose a best-effort stage broadcaster');
assert(liveSrc.includes('STAGE_MODEL_LOAD') && liveSrc.includes('STAGE_LOW_SAMPLE') &&
       liveSrc.includes('STAGE_HIGH_SAMPLE') && liveSrc.includes('STAGE_VAE_DECODE') &&
       liveSrc.includes('STAGE_DONE'), 'all four stages plus done must be defined');
assert(liveSrc.includes('"phase": "stage"'), 'stage payload must ride the progress event channel');
assert(pySrc.includes('stage_segment=number'), 'composition must pass segment id to the sampler for stage reports');
assert(pySrc.includes('stage=_lp.STAGE_VAE_DECODE'), 'VAE decode stage must be broadcast after decode');
assert(pySrc.includes('payload["stage"] = _lp.STAGE_DONE'), 'finish must mark the panel done');
assert(pySrc.includes('stage=_lp.STAGE_LOW_SAMPLE') || liveSrc.includes('STAGE_LOW_SAMPLE'),
  'low-res sampling stage must be available');

assert(jsSrc.includes('m3td-gen-stage'), 'frontend must render the generation-stage panel');
assert(jsSrc.includes('data-stage="model_load"') && jsSrc.includes('data-stage="low_sample"') &&
       jsSrc.includes('data-stage="high_sample"') && jsSrc.includes('data-stage="vae_decode"'),
  'panel must contain all four stage rows');
assert(jsSrc.includes('setGenStage(detail)'), 'UI must expose setGenStage');
assert(jsSrc.includes('resetGenStage()'), 'UI must reset the panel when idle');
assert(jsSrc.includes('detail?.stage != null'), 'setGenProgress must forward stage events to the panel');
assert(jsSrc.includes('this.setGenStage({stage: "done"'), 'finish must mark the panel done');
assert(zhLoc.includes('"genStageTitle": "生成阶段进度"'), 'Chinese locale must carry the stage panel title');
assert(enLoc.includes('"genStageTitle": "Generation progress"'), 'English locale must carry the stage panel title');

// --- New Project: one-click full editor reset (timeline / assets / prompts) ---
assert(jsSrc.includes('data-action="newProject"'), 'New Project button must exist');
assert(jsSrc.indexOf('data-action="newProject"') < jsSrc.indexOf('data-action="video"'),
  'New Project button must sit before the +Video button');
assert(jsSrc.includes('async newProject()'), 'UI must expose newProject()');
assert(jsSrc.includes('window.confirm(tr("newProjectConfirm"))'),
  'New Project must ask for confirmation before wiping state');
assert(jsSrc.includes('this.state = normalizeState(emptyState())'),
  'New Project must reset to a fresh empty state');
assert(jsSrc.includes('this.clearGenPreview()') && jsSrc.includes('this.clearGenProgress()'),
  'New Project must clear generation overlays');
assert(jsSrc.includes('clearSegmentCache({quiet:true,skipConfirm:true})'),
  'New Project must silently clear stale caches (no second prompt)');
assert(jsSrc.includes('!options.skipConfirm&&!window.confirm(message)'),
  'clearSegmentCache must support skipConfirm for the New Project flow');
assert(zhLoc.includes('"newProject": "⟳ 刷新页面"') && enLoc.includes('"newProject": "⟳ Refresh Page"'),
  'both locales must carry the Refresh Page button label');

console.log('segment_progress.test.mjs: ALL CHECKS PASSED');
