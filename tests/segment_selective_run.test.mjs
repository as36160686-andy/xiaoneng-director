import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Selective run — AIMixer (AIMixer/ComfyUI_MiniMaxH3_Director) segments semantics:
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
assert(fsSrc.includes('AIMixer segments semantics'),
  'status must state the segments-semantics explicitly');
assert(fsSrc.includes('无缓存跳过段'),
  'console must report skipped (no cache) segments');

// 6b. 醒目警告 + 汇总 + 全空硬报错（AIMixer skipped_no_cache 语义移植）。
// 这三条是「改提示词后点运行、0.01 秒静默空跑」那类问题的防线：
//   ① 逐段跳过时高亮打印，不被 seeder/进度日志淹没；
//   ② 轮末汇总列出全部跳过段号与处置指引；
//   ③ 全部段都被跳过时直接 raise，而不是静默产出空成片。
assert(fsSrc.includes('[H3跳过警告]'),
  'per-segment skip must print a loud highlighted warning');
assert(fsSrc.includes('[H3汇总]'),
  'end-of-run must print an aggregated skip summary');
assert(fsSrc.includes('if not composed_indices:'),
  'all-skipped run must hard-error instead of emitting an empty film');
assert(fsSrc.includes('[H3空跑]'),
  'all-skipped error must be labelled so users can find it in logs');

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

// 7. Export mode: "segments" vs "all" (AIMixer exportMode 语义移植).
// segments mode: unchecked segments are ALWAYS skipped (no cache fill).
// all mode: existing behavior preserved (cache fill for unchecked segments).
assert(fsSrc.includes('export_mode = str(finite.get("export_mode") or "all").lower()'),
  'export mode must be read from the finite plan');
assert(fsSrc.includes('segments_export = export_mode == "segments"'),
  'segments_export flag must be derived from export mode');
assert(fsSrc.includes('if segments_export:\n                    skipped_numbers.append(number)\n                    continue'),
  'in segments mode, unchecked segments are skipped without cache lookup');
assert(fsSrc.includes('[H3分段导出]'),
  'segments export mode must print a distinct console report');

// Pure mirror: in segments mode, unchecked segments are ALWAYS skipped.
const decideSegments = (flags) => {
  const sampled = [], skipped = [];
  flags.forEach((f, i) => { if (f) sampled.push(i); else skipped.push(i); });
  return {sampled, skipped};
};
const segCases = [
  {flags: [true, false, false], label: 'segments: only first checked -> skip seg2+seg3 (no cache)'},
  {flags: [false, true, false], label: 'segments: only middle checked -> skip seg1+seg3'},
  {flags: [true, true, true], label: 'segments: all checked -> no skips'},
];
for (const c of segCases) {
  const d = decideSegments(c.flags);
  assert.deepEqual(d.sampled, c.flags.flatMap((f, i) => f ? [i] : []), c.label + ' (sampled)');
  assert.deepEqual(d.skipped, c.flags.flatMap((f, i) => !f ? [i] : []), c.label + ' (skipped)');
}

console.log('segment selective run (AIMixer segments semantics): PASS');
