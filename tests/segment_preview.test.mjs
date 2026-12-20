import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Per-segment low-resolution generation preview (mirrors AIMixer
// report_director_segment_preview → minimax_director_preview → live-sample panel):
//   1) backend splices a pass-through node after each segment's VAEDecode that
//      encodes a low-res animated WebP and broadcasts minimax_h3_timeline_preview;
//   2) frontend reuses the existing "低清视频监看" panel to show the generated frame;
//   3) preview yields to source-video preview and restores when the run ends.

const pySrc = readFileSync(new URL('../minimax_h3_finite_segments.py', import.meta.url), 'utf8');
const jsSrc = readFileSync(new URL('../js/minimax_h3_timeline_director.js', import.meta.url), 'utf8');
const initSrc = readFileSync(new URL('../__init__.py', import.meta.url), 'utf8');
const enLoc = readFileSync(new URL('../locales/en/main.json', import.meta.url), 'utf8');
const zhLoc = readFileSync(new URL('../locales/zh/main.json', import.meta.url), 'utf8');

// --- Backend node exists, registered, wired after VAEDecode, broadcasts event ---
assert(pySrc.includes('class MiniMaxH3SegmentPreviewPush(io.ComfyNode)'),
  'preview node class must exist');
assert(initSrc.includes('"MiniMaxH3SegmentPreviewPush": MiniMaxH3SegmentPreviewPush'),
  'preview node must be registered in NODE_CLASS_MAPPINGS');
assert(initSrc.includes('    MiniMaxH3SegmentPreviewPush,'),
  'preview node must be imported');
assert(pySrc.includes('"MiniMaxH3SegmentPreviewPush", id=f"preview_push_{number}"'),
  'preview node must be spliced into each segment');
assert(pySrc.includes('images=decoded_images.out(0)'),
  'preview node must consume the freshly decoded segment frames');
assert(pySrc.includes('"minimax_h3_timeline_preview"'),
  'backend must send the timeline preview event');
assert(pySrc.includes('format="WEBP"') && pySrc.includes('save_all=True'),
  'backend must encode an animated WebP for multi-frame preview');
assert(pySrc.includes('[H3生成预览]'),
  'backend must print a per-segment preview log line');
// pass-through: node output feeds finalize, not the VAEDecode directly
assert(pySrc.includes('sampled_latent=sampled_latent, images=images.out(0)'),
  'finalize must consume the preview node pass-through output');

// --- Frontend: DOM img, listener, show/clear methods, yields + restores ---
assert(jsSrc.includes('class="m3td-preview-gen"'),
  'monitor panel must have a generated-preview img element');
assert(jsSrc.includes('this.previewGen = this.root.querySelector(".m3td-preview-gen")'),
  'frontend must bind the generated-preview img element');
assert(jsSrc.includes('api.addEventListener("minimax_h3_timeline_preview"'),
  'frontend must listen for the preview event');
assert(jsSrc.includes('showGenPreview(detail)'),
  'frontend must implement showGenPreview');
assert(jsSrc.includes('clearGenPreview()'),
  'frontend must implement clearGenPreview');
assert(jsSrc.includes('if (this.genPreviewActive) return;'),
  'source-video preview must yield while generated preview is active');
assert(jsSrc.includes('clearAllGenPreview()'),
  'must provide a broadcast clear for abnormal exits');
assert(jsSrc.includes('data:${mime};base64,${b64}'),
  'frontend must build a data URL from the base64 payload');

// --- Preview caption wording was intentionally removed; the preview image stays ---
for (const [name, src] of [['TIMELINE_EN', jsSrc], ['en locale', enLoc], ['zh locale', zhLoc]]) {
  assert(!src.includes('genPreviewLabel'), `${name} must not define genPreviewLabel`);
  assert(!src.includes('genPreviewTime'), `${name} must not define genPreviewTime`);
}
assert(jsSrc.includes('this.previewName.textContent = ""'),
  'preview caption must be blanked during generation');

// --- Numeric: frame sampling spans the segment evenly and caps at 16 ---
function sampleIndices(count, cap) {
  const n = Math.min(cap, count);
  if (n >= count) return Array.from({length: count}, (_, i) => i);
  return Array.from({length: n}, (_, i) => Math.round((i * (count - 1)) / (n - 1)));
}
for (const count of [1, 12, 88]) {
  const idx = sampleIndices(count, 16);
  assert(idx.length === Math.min(16, count), `frame cap wrong for count=${count}`);
  assert(idx[0] === 0 && idx[idx.length - 1] === count - 1, `sample must span clip for count=${count}`);
}
console.log('segment_gen_preview.test: PASS');
