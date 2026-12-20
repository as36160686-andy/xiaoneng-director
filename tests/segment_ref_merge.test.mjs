import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Per-segment image/audio bins are now a real generation input, merged into
// the independent library with AIMixer director.plan.merge_indexed_refs
// semantics: segment wins on the same slot, every other slot keeps the
// independent asset, and locked soundtrack slots are excluded from the merge.

const pySrc = readFileSync(new URL('../minimax_h3_timeline_director.py', import.meta.url), 'utf8');
const jsSrc = readFileSync(new URL('../js/minimax_h3_timeline_director.js', import.meta.url), 'utf8');

// --- Backend: slot merge helper is defined and applied to both material bins ---
assert(pySrc.includes('def _merge_indexed_segment_assets('),
  'backend must define the indexed slot-merge helper');
assert(pySrc.includes('merge_indexed_refs'),
  'backend docstring must reference AIMixer merge_indexed_refs semantics');
assert(pySrc.includes('result["images"] = _merge_indexed_segment_assets('),
  'segment image bin must merge into the independent image library');
assert(pySrc.includes('result["audios"] = _merge_indexed_segment_assets('),
  'segment audio bin must merge into the independent audio library');
assert(pySrc.includes('skip_locked_audio=True'),
  'locked soundtrack slots must be protected from segment overrides');
assert(!pySrc.includes('Segment-level material bins are no longer a generation input'),
  'the old "segment bins ignored" semantics must be gone');
assert(!pySrc.includes('list(result.get("images") or [])[:MAX_REF_IMAGES]'),
  'images must no longer pass through the global library untouched');

// --- Frontend: tag counts reflect the merged materials actually generated ---
assert(jsSrc.includes('function mergedAssetIds('),
  'frontend must mirror the backend slot merge for tag counts');
assert(jsSrc.includes('mergedAssetIds(this.state.images,segment.images,MAX_SEGMENT_IMAGES)'),
  'picture tag count must use the merged slot list');
assert(jsSrc.includes('mergedAssetIds(this.state.audios,segment.audios,MAX_SEGMENT_AUDIOS,true)'),
  'audio tag count must use the merged slot list with locked audio excluded');

// --- Behavioral check: exercise the real frontend helper from source ---
const fnStart = jsSrc.indexOf('function mergedAssetIds(');
assert(fnStart >= 0, 'mergedAssetIds must exist');
let depth = 0;
let fnEnd = -1;
for (let i = jsSrc.indexOf('{', fnStart); i < jsSrc.length; i++) {
  if (jsSrc[i] === '{') depth++;
  else if (jsSrc[i] === '}' && --depth === 0) { fnEnd = i + 1; break; }
}
assert(fnEnd > fnStart, 'mergedAssetIds body must be extractable');
const mergedAssetIds = new Function('return ' + jsSrc.slice(fnStart, fnEnd))();

const all = [{id:'a'}, {id:'b'}, {id:'c'}];
assert.deepEqual(mergedAssetIds(all, [], 3), ['a','b','c'], 'empty bin keeps the whole library');
assert.deepEqual(mergedAssetIds(all, ['c'], 3), ['c','b','c'], 'segment overrides slot 0 only');
assert.deepEqual(mergedAssetIds(all, ['b','a'], 3), ['b','a','c'], 'segment overrides slots 0 and 1');
assert.deepEqual(mergedAssetIds(all, ['x'], 3), ['a','b','c'], 'stale id leaves its slot untouched');
assert.deepEqual(mergedAssetIds(all, ['c','b','a','c'], 3), ['c','b','a'], 'over-length bin is truncated');
assert.deepEqual(mergedAssetIds(all, ['c'], 2), ['c','b'], 'id beyond limit may fill an earlier slot');
assert.notDeepEqual(mergedAssetIds(all, ['c'], 3), mergedAssetIds(all, ['a'], 3),
  'different segment bins must produce different generation materials');

const withLocked = [{id:'L', audioMode:'locked'}, {id:'a'}, {id:'b'}];
assert.deepEqual(mergedAssetIds(withLocked, ['b'], 3, true), ['b','b'],
  'locked audio is excluded from mergeable slots');
assert.deepEqual(mergedAssetIds(withLocked, ['L'], 3, true), ['a','b'],
  'locked id cannot occupy a reference slot');

console.log('segment_ref_merge.test.mjs PASS');
