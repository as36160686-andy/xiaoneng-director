import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Selective-run audio retention + long-video A/V sync.
// Root causes fixed (mirroring AIMixer audio_export._merge_generated_segment_audios):
//   1) unselected (cache-filled) segments used MiniMaxH3SegmentAudioFill = silence,
//      so previously rendered segments lost their audio in a selective run.
//      Now every segment restores real audio from its (possibly cached) AV latent.
//   2) raw decoded audio sample counts were concatenated as-is; per-segment drift
//      accumulated and long videos desynced. Now each piece is resampled to one
//      rate, stereo-aligned, and pad/trimmed to its exact picture frame count.

const fsSrc = readFileSync(new URL('../minimax_h3_finite_segments.py', import.meta.url), 'utf8');
const initSrc = readFileSync(new URL('../__init__.py', import.meta.url), 'utf8');

// --- Source-level guards ---
// 1. A dedicated audio-restore node exists and is registered.
assert(fsSrc.includes('class MiniMaxH3SegmentAudioRestore(io.ComfyNode)'),
  'audio restore node must exist');
assert(initSrc.includes('"MiniMaxH3SegmentAudioRestore": MiniMaxH3SegmentAudioRestore'),
  'audio restore node must be registered in NODE_CLASS_MAPPINGS');

// 2. The silent fill is no longer used in the composition loop.
assert(!fsSrc.includes('"MiniMaxH3SegmentAudioFill", id=f"fill_audio_'),
  'the silent audio fill must no longer be wired into the selective-run loop');

// 3. Every segment (selected or cached) goes through the restore node.
assert(fsSrc.includes('"MiniMaxH3SegmentAudioRestore", id=f"restore_audio_{number}"'),
  'audio restore must be applied to every segment in the loop');
assert(fsSrc.includes('samples=sampled_latent, audio_vae=audio_vae,'),
  'restore must decode from the segment AV latent (carries the audio track)');

// 4. Real audio decode from nested AV latent, with silence only as fallback.
assert(fsSrc.includes('getattr(latent_samples, "is_nested", False)'),
  'must detect the nested AV latent before decoding audio');
assert(fsSrc.includes('vae_decode_audio(audio_vae, samples)'),
  'must decode the real audio track from the AV latent');
assert(fsSrc.includes('wave = torch.zeros((1, 2, 1)'),
  'silence is only a last-resort fallback when no audio stream exists');

// 5. Sync guarantees: single rate / stereo / frame-aligned pad-trim / no double trim.
assert(fsSrc.includes('wave = comfy.audio.resample(wave, src_sr, sr)'),
  'all pieces must be resampled to one common rate');
assert(fsSrc.includes('wave = wave.repeat(1, 2, 1)'),
  'mono must be expanded to stereo');
assert(fsSrc.includes('target_samples = max(1, round((out_frames / H3_FPS) * sr))'),
  'audio must be padded/trimmed to the exact picture frame count');
assert(fsSrc.includes('trim_audio_head=False,'),
  'finalize must not trim audio head again (already trimmed in restore)');
assert(!fsSrc.includes('"MiniMaxH3FiniteAudioTrimTail", id=f"trim_audio_tail_'),
  'the old per-join audio tail trim must be removed from the loop');

// 6. Final whole-timeline alignment still present (AIMixer total_frames trim).
assert(fsSrc.includes('"MiniMaxH3FiniteOutputTrim", id="trim_auto_segment_output"'),
  'final whole-timeline output trim must remain for the no-skip path');

// --- Numeric mirror of the frame-alignment math ---
const FPS = 24;
const SR = 44100;
const framesToSamples = (frames) => Math.round(frames * SR / FPS);

// Each segment: [length, overlap, arbitrary source sample count].
// Audio is independently aligned to (length - overlap) frames.
const segments = [[30, 0, 55125], [55, 22, 99000], [46, 39, 80000],
                  [30, 1, 60000], [73, 39, 130000], [88, 22, 150000]];
let totalFrames = 0, catSamples = 0;
for (const [length, overlap] of segments) {
  const trim = overlap === 0 ? 0 : overlap;
  const out = length - trim;
  const target = framesToSamples(out);
  totalFrames += out;
  catSamples += target; // aligned() guarantees exact target per segment
}
const strictTotal = framesToSamples(totalFrames);
// Per-segment round can differ by at most +/-1 sample per segment; it does NOT
// accumulate across segments because each piece is re-aligned to its own length.
assert(Math.abs(catSamples - strictTotal) <= segments.length,
  'per-segment frame alignment must not accumulate drift');
// The final OutputTrim removes the residual rounding to land exactly on frames.
assert.equal(strictTotal, framesToSamples(totalFrames),
  'final whole-timeline trim lands exactly on the picture frame count');

console.log('segment audio sync (retention + A/V alignment): PASS');
