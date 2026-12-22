import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Director-builtin utility nodes absorb the last two non-director canvas nodes:
//   XB_VRAM_Cleanup(82)  -> MiniMaxH3VRAMCleanup
//   PlaySound|pysssss(88) -> MiniMaxH3PlaySound
// MarkdownNote(86) is intentionally kept.  After surgery the canvas only needs
// the director plugin plus XB_SaveVideo.

const pySrc = readFileSync(new URL('../director_utility_nodes.py', import.meta.url), 'utf8');
const jsSrc = readFileSync(new URL('../js/director_play_sound.js', import.meta.url), 'utf8');
const initSrc = readFileSync(new URL('../__init__.py', import.meta.url), 'utf8');
const wfSrc = readFileSync(new URL('../example_workflows/0.MiniMax H3导演台.json', import.meta.url), 'utf8');

// --- backend: both node classes exist with the right semantics -------------
assert(pySrc.includes('class MiniMaxH3VRAMCleanup(io.ComfyNode)'), 'VRAM cleanup node class missing');
assert(pySrc.includes('class MiniMaxH3PlaySound(io.ComfyNode)'), 'play sound node class missing');
assert(pySrc.includes('node_id="MiniMaxH3VRAMCleanup"'), 'cleanup node id missing');
assert(pySrc.includes('node_id="MiniMaxH3PlaySound"'), 'play sound node id missing');

// cleanup keeps XB's two-boolean semantics + passthrough + MB report
assert(pySrc.includes('"clean_ram"') && pySrc.includes('"clean_vram"'),
  'cleanup must keep the two-boolean (clean_ram/clean_vram) semantics');
assert(pySrc.includes('mm.unload_all_models()'), 'clean_vram must unload models');
assert(pySrc.includes('gc.collect()'), 'clean_ram must run gc.collect');
assert(pySrc.includes('soft_empty_cache()'), 'cleanup must call soft_empty_cache');
assert(pySrc.includes('vbars_reset_watermark_limits()'), 'cleanup must reset the aimdo VBAR watermark');
assert(pySrc.includes('free_before_mb') && pySrc.includes('free_after_mb'),
  'cleanup must report free VRAM before/after in MB');
assert(pySrc.includes('any_input') && pySrc.includes('any_output'),
  'cleanup must pass any_input through to any_output');

// play sound is a NOP that always re-executes + emits the ui event
assert(pySrc.includes('def fingerprint_inputs'), 'play sound must override fingerprint_inputs');
assert(pySrc.includes('return float("NaN")'), 'play sound fingerprint must be NaN (always re-run)');
assert(pySrc.includes('ui={"a": []}'), 'play sound must emit the {"a": []} ui event');

// --- registration in __init__.py -------------------------------------------
assert(initSrc.includes('from .director_utility_nodes import MiniMaxH3VRAMCleanup, MiniMaxH3PlaySound'),
  'utility nodes must be imported in __init__');
assert(initSrc.includes('"MiniMaxH3VRAMCleanup": MiniMaxH3VRAMCleanup'),
  'cleanup must be registered in NODE_CLASS_MAPPINGS');
assert(initSrc.includes('"MiniMaxH3PlaySound": MiniMaxH3PlaySound'),
  'play sound must be registered in NODE_CLASS_MAPPINGS');

// --- frontend play-sound hook ----------------------------------------------
assert(jsSrc.includes('NODE_TYPE = "MiniMaxH3PlaySound"'), 'frontend must target the new node type');
assert(jsSrc.includes('nodeType.prototype.onExecuted'), 'frontend must hook onExecuted to play');
assert(jsSrc.includes('new Audio('), 'frontend must create an Audio element');
assert(jsSrc.includes('assets/'), 'frontend must resolve the bundled assets/ folder');
assert(jsSrc.includes('lastQueueSize'), 'frontend must honour the on-empty-queue mode');
assert(jsSrc.includes('app.registerExtension'), 'frontend must register an extension');

// --- workflow surgery: single-node topology (0.13.0) ------------------------
// 0.13.0 absorbs #58/#82/#88/#90 into the director node (#11); the canvas keeps
// only MiniMaxH3TimelinePlanner (+ MarkdownNote 86 as a kept note) and no links.
const wf = JSON.parse(wfSrc);
const types = wf.nodes.map(n => n.type);
assert(!types.includes('XB_VRAM_Cleanup'), 'XB_VRAM_Cleanup must be gone from the workflow');
assert(!types.includes('PlaySound|pysssss'), 'PlaySound|pysssss must be gone from the workflow');
assert(!types.includes('XB_SaveVideo'), 'XB_SaveVideo must be gone from the workflow (absorbed into #11)');
assert(!types.includes('MiniMaxH3VRAMCleanup'), 'MiniMaxH3VRAMCleanup must be gone from the workflow (absorbed into #11)');
assert(!types.includes('MiniMaxH3PlaySound'), 'MiniMaxH3PlaySound must be gone from the workflow (absorbed into #11)');
assert(!types.includes('MiniMaxH3FiniteSegmentSampler'), 'FiniteSegmentSampler must be gone from the workflow (absorbed into #11)');
assert(types.includes('MiniMaxH3TimelinePlanner'), 'the director node must remain');
assert(types.includes('MarkdownNote'), 'MarkdownNote(86) must be kept');

// single-node topology: no links at all
assert(wf.links.length === 0, `expected zero links, got ${wf.links.length}`);
const n11 = wf.nodes.find(n => n.type === 'MiniMaxH3TimelinePlanner');
assert(n11, 'the director node must exist');
assert((n11.widgets_values || []).length >= 20,
  'the director node must carry the full absorbed control set in widgets_values');

// no dangling links / input.link references
const nodeIds = new Set(wf.nodes.map(n => n.id));
for (const l of wf.links) {
  assert(nodeIds.has(l[1]), `link ${l[0]} source node ${l[1]} missing`);
  assert(nodeIds.has(l[3]), `link ${l[0]} target node ${l[3]} missing`);
}
for (const n of wf.nodes) {
  for (const inp of (n.inputs || [])) {
    if (inp.link != null) assert(linkIds.has(inp.link), `node ${n.id} input link ${inp.link} dangling`);
  }
  for (const out of (n.outputs || [])) {
    for (const lk of (out.links || [])) assert(linkIds.has(lk), `node ${n.id} output link ${lk} dangling`);
  }
}

console.log('utility_nodes_absorb.test.mjs: ALL CHECKS PASSED');