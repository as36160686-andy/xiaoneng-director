import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Selective run — 搅拌手 (AIMixer/ComfyUI_MiniMaxH3_Director) segments semantics:
//   "Strictly honor 选择运行 — never force-sample unselected segments."
// Only checked segments are re-sampled. Unchecked segments are filled from a
// resolution-matched on-disk cache; if no cache exists they are SKIPPED from the
// output (not re-sampled, not failed). The composed film may be shorter than the
// full timeline. Source-level guards + pure truth-table mirror.

const fsSrc = readFileSync(new URL('../minimax_h3_finite_segments.py', import.meta.url), 'utf8');

// 1. Selective detection + strict active-index selection.
assert(fsSrc.includes('selective = not all(run_flags)'),
  'selective must be derived from run_flags (any unchecked -> selective)');
assert(fsSrc.includes('active_indices = [i for i, flag in enumerate(run_flags) if flag]'),
  'only checked segments are collected as active indices');
assert(fsSrc.includes('if not active_indices:'),
  'empty selection must raise a clear error');
assert(fsSrc.includes('selected_set = set(active_indices)'),
  'a selected set drives the per-segment decision');

// 2. NO force-sample fallback for unchecked segments.
assert(!fsSrc.includes('if run_this or not cache_hit:'),
  'force-sample-on-cache-miss must be removed (never re-sample unchecked segments)');
assert(!fsSrc.includes('自动改为重新采样'), 'old auto-resample log line must be gone');

// 3. Checked segments always sampled and cached; the loop walks the whole timeline.
assert(fsSrc.includes('is_selected = index in selected_set'),
  'per-segment decision is driven by the selected set');
assert(fsSrc.includes('if is_selected:'),
  'checked segments take the sampling branch');
assert(fsSrc.includes('MiniMaxH3SegmentLatentCacheSave'),
  'sampled results still written to cache');

// 4. Unchecked segments: cache fill, else skip (no fail, no sample).
assert(fsSrc.includes('has_cache = _segment_has_usable_cache'),
  'unchecked segments must consult the on-disk cache');
assert(fsSrc.includes('skipped_numbers.append(number)'),
  'unchecked + no cache segments are recorded as skipped');
assert(fsSrc.includes('continue\n'),
  'skipped segments continue (not fail the run)');
assert(fsSrc.includes('compose_index = len(composed_indices)'),
  'composed index re-indexes participating segments continuously');

// 5. Selective mode skips full-duration trim and audio master rebuild when there are skips.
assert(fsSrc.includes('if target_output_frames > 0 and not had_skips:'),
  'full-duration output trim must be skipped when segments were omitted');
assert(fsSrc.includes('if not had_skips:\n            if locked_audio is not None:'),
  'locked audio master rebuild must be skipped when segments were omitted');

// 6. Status + console report reflect strict selection.
assert(fsSrc.includes('搅拌手 segments semantics'),
  'status must state the segments-semantics explicitly');
assert(fsSrc.includes('无缓存跳过段'),
  'console must report skipped (no cache) segments');

// Pure mirror of the decision truth table.
// run_flags: per-segment checkbox. selective == any false.
// Cache state decides fill vs skip for unchecked segments; never re-sample.
const decide = (flags, cacheStates) => {
  const sampled = [], filled = [], skipped = [];
  flags.forEach((f, i) => {
    if (f) sampled.push(i);
    else if (cacheStates[i]) filled.push(i);
    else skipped.push(i);
  });
  return {sampled, filled, skipped};
};
const cases = [
  {flags: [true, true, true], cache: [false, false, false], label: 'all checked -> normal full run'},
  {flags: [true, false, false], cache: [true, false, false], label: 'only first checked, seg2 cached -> fill seg2, skip seg3'},
  {flags: [false, false, true], cache: [false, true, false], label: 'only last checked, seg2 cached -> skip seg1, fill seg2'},
  {flags: [true, false, true], cache: [false, false, false], label: 'non-adjacent, no cache -> skip middle'},
];
for (const c of cases) {
  const d = decide(c.flags, c.cache);
  assert.deepEqual(d.sampled, c.flags.flatMap((f, i) => f ? [i] : []), c.label + ' (sampled set)');
  // unchecked segments are never in sampled set regardless of cache
  c.flags.forEach((f, i) => { if (!f) assert(!d.sampled.includes(i), c.label + ' (unchecked never sampled)'); });
}

console.log('segment selective run (搅拌手 segments semantics): PASS');
