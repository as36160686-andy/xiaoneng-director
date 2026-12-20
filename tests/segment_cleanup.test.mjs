import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Segment-boundary VRAM/RAM cleanup, modelled after AIMixer's XB_VRAM_Cleanup.
// These are source-level guards + a behavioural test of the pure mode selector,
// because the cleanup body itself needs ComfyUI's CUDA/model_management runtime.

const fsSrc = readFileSync(new URL('../minimax_h3_finite_segments.py', import.meta.url), 'utf8');
const initSrc = readFileSync(new URL('../__init__.py', import.meta.url), 'utf8');

// 1. Cleanup helper exists with all three mechanisms of the reference node.
assert(fsSrc.includes('def _segment_cleanup('), 'missing _segment_cleanup helper');
assert(fsSrc.includes('gc.collect()'), 'cleanup must call gc.collect (RAM)');
assert(/H3_SEGMENT_CLEANUP/.test(fsSrc), 'cleanup must be env-configurable');
assert(fsSrc.includes('unload_all_models()'), 'full mode must unload models');
assert(fsSrc.includes('soft_empty_cache()'), 'cleanup must call soft_empty_cache');
assert(fsSrc.includes('vbars_reset_watermark_limits()'), 'cleanup must reset aimdo VBAR watermark');

// 2. Mode selector guard: verify the Python source contains the right branches.
assert(fsSrc.includes('mode in ("off", "light", "full")'),
  'mode selector must validate against the three legal modes');
assert(fsSrc.includes('os.environ.get("H3_SEGMENT_CLEANUP", "light")'),
  'default mode must be light');

// Mirror of selector semantics (pure JS) for behavioural confidence.
const mode = env => {
  const m = String(env ?? 'light').trim().toLowerCase();
  return ['off', 'light', 'full'].includes(m) ? m : 'light';
};
assert.equal(mode('light'), 'light');
assert.equal(mode('full'), 'full');
assert.equal(mode('off'), 'off');
assert.equal(mode('bogus'), 'light');
assert.equal(mode(), 'light');

// 3. Cleanup node is defined and registered.
assert(fsSrc.includes('class MiniMaxH3SegmentVRAMCleanup(io.ComfyNode)'), 'cleanup node class missing');
assert(fsSrc.includes('node_id="MiniMaxH3SegmentVRAMCleanup"'), 'cleanup node id missing');
assert(initSrc.includes('MiniMaxH3SegmentVRAMCleanup'), 'cleanup node not registered in __init__');
assert((initSrc.match(/MiniMaxH3SegmentVRAMCleanup/g) || []).length >= 3,
  'cleanup node must appear in imports + NODE_CLASS_MAPPINGS + display names');

// 4. Segment loop inserts the cleanup node and routes previous_latent through it.
const loopAnchor = fsSrc.indexOf('cleanup = graph.node(');
assert(loopAnchor > 0, 'segment loop does not insert a cleanup node');
const loopSlice = fsSrc.slice(loopAnchor, loopAnchor + 500);
assert(loopSlice.includes('"MiniMaxH3SegmentVRAMCleanup"'), 'loop must reference cleanup node');
assert(loopSlice.includes('any_input=finalized.out(1)'), 'cleanup must depend on finalized image (ordering)');
assert(loopSlice.includes('previous_latent = cleanup.out(0)'),
  'next segment must consume cleanup passthrough latent (forces execution)');

console.log('segment VRAM cleanup: PASS');
