import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

// A prompt's <Picture N>/<Audio N> addresses a slot of the independent library.
// Per-segment bins override their matching slots (AIMixer merge_indexed_refs),
// all other slots keep the independent asset.  The old prompt→segment
// assignment helpers were removed; this test guards that removal, the slot
// merge wiring, and the still-live segment select-all helper.

const js = readFileSync(new URL('../js/minimax_h3_timeline_director.js', import.meta.url), 'utf8');
const py = readFileSync(new URL('../minimax_h3_timeline_director.py', import.meta.url), 'utf8');

// 1. Segment-level prompt→asset assignment helpers must be gone from the UI.
for (const gone of [
  'parsePromptAssetRefs', 'resolvePromptAssetIds',
  'assignSegmentAssetsFromPrompt', 'applyPromptAssetsToSegments',
  'reassignFromPrompt', 'promptAssetsApplied',
]) {
  assert(!js.includes(gone), `stale segment asset helper remains in JS: ${gone}`);
}

// 2. The UI points users at the global libraries instead.
assert(js.includes('segmentNoteGlobal'), 'global-material note key missing in JS');
assert(!js.includes('assignByPrompt")</strong><button'), 'stale reassign button still rendered');

// 3. Backend: segmented planning merges this segment's bins into the
//    independent library by slot (segment wins on conflict).
assert(
  py.includes('result["images"] = _merge_indexed_segment_assets(') &&
  py.includes('result["audios"] = _merge_indexed_segment_assets('),
  'backend must merge segment bins into the independent library by slot'
);
assert(py.includes('skip_locked_audio=True'),
  'locked soundtrack slots must survive the segment merge');
assert(!py.includes('result["images"] = _ordered_segment_assets('),
  'backend still filters images by segment bins');

// 4. Raised material limits: 30 images, 20 standalone audios (2026-12-18).
assert(/MAX_REF_IMAGES\s*=\s*30/.test(py), 'MAX_REF_IMAGES must be 30');
assert(/MAX_REF_AUDIOS\s*=\s*20/.test(py), 'MAX_REF_AUDIOS must be 20');
assert(/MAX_SEGMENT_IMAGES\s*=\s*30/.test(js), 'MAX_SEGMENT_IMAGES must be 30');
assert(/MAX_SEGMENT_AUDIOS\s*=\s*20/.test(js), 'MAX_SEGMENT_AUDIOS must be 20');
const comfyNodes = readFileSync(new URL('../../../comfy_extras/nodes_minimax_h3.py', import.meta.url), 'utf8');
assert(comfyNodes.includes('prefix="ref_image_", min=0, max=30'), 'H3 node Autogrow image max must be 30');
assert(comfyNodes.includes('prefix="ref_audio_", min=0, max=20'), 'H3 node Autogrow audio max must be 20');

// 5. Extract and exercise the still-live select-all helper.
const start = js.indexOf('// Select-all / clear-all');
const end = js.indexOf('function normalizeState(');
assert(start > 0 && end > start, 'setAllSegmentsRun helper not found');
const ctx = {Array, console};
runInNewContext(js.slice(start, end) + '\nglobalThis.helper=setAllSegmentsRun;', ctx);
const {helper: setAllSegmentsRun} = ctx;
const snap = value => JSON.parse(JSON.stringify(value));

const segs = [{run: true}, {run: false}, {}, {run: false}];
assert.equal(setAllSegmentsRun(segs, true), 2); // missing run already counts as selected
assert.deepEqual(snap(segs.map(s => s.run)), [true, true, null, true]);
assert.equal(setAllSegmentsRun(segs, true), 0); // idempotent
assert.equal(setAllSegmentsRun(segs, false), 4);
assert.deepEqual(snap(segs.map(s => s.run)), [false, false, false, false]);
assert.equal(setAllSegmentsRun(null, true), 0);

console.log('slot-merged segment materials + segment select-all: PASS');
