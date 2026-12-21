import assert from 'node:assert/strict';
import {
  createWindows, editWindow, alignedLength, insertIndex,
  GUIDE_FRAME_CHOICES, GUIDE_OVERLAP, guideFramesFor, setGuideFrames, wantsGuide,
} from '../js/segment_windows.mjs';

function valid(w) {
  assert.equal(w[0].startFrame, 0);
  w.forEach((s, i) => {
    const length = s.endFrame - s.startFrame;
    assert(length >= 5 && length <= 3609 && (length - 5) % 17 === 0);
    if (i) {
      const p = w[i - 1], o = p.endFrame - s.startFrame;
      assert(s.startFrame > p.startFrame && s.endFrame > p.endFrame);
      assert(o >= 0 && o < Math.min(length, p.endFrame - p.startFrame));
      assert(o === 0 || o === 1 || (o >= 5 && (o - 5) % 17 === 0));
    }
  });
}
const seeded = (n, frames = GUIDE_OVERLAP) => Array.from({length: n}, (_, i) => ({
  prompt: `S${i}`, continuityFromPrev: true, guideFrames: frames,
}));

// Explicit guide switches drive geometry; fresh default seams use 39 frames.
let w = createWindows(seeded(4), 4, 243);
valid(w);
assert.deepEqual(w.map(s => s.startFrame), [0, 204, 408, 612]);
const firstLength = w[0].endFrame - w[0].startFrame;
w = editWindow(w, 0, 'right', w[0].endFrame + 17);
valid(w);
assert.equal(w[0].endFrame - w[0].startFrame, firstLength + 17);
assert.equal(w[0].endFrame - w[1].startFrame, GUIDE_OVERLAP);
let seed = 123;
for (let i = 0; i < 3000; i++) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  const index = seed % 4, mode = ['right', 'left'][(seed >>> 3) % 2];
  w = editWindow(w, index, mode, (seed % 20000) - 1000);
  valid(w);
}
assert.equal(createWindows(w, 0, 243).length, 0);
assert.equal(alignedLength(360), 362);

// A segment without a prior seam never guides, even if the flag says on.
assert.equal(wantsGuide({}, 0), false);
assert.equal(wantsGuide({continuityFromPrev: false}, 1), false);
assert.equal(wantsGuide({continuityFromPrev: 0}, 1), false);
assert.equal(wantsGuide({}, 1), true);

// Per-segment legal frames: 1 / 5 / 22 / 39 / 56 only, illegal values fall back.
assert.deepEqual(GUIDE_FRAME_CHOICES, [1, 5, 22, 39, 56]);
for (const frames of GUIDE_FRAME_CHOICES) {
  assert.equal(guideFramesFor({guideFrames: frames}), frames);
  const built = createWindows(seeded(3, frames), 3, 243);
  assert.equal(built[1].startFrame, 243 - frames);
  assert.equal(built[2].startFrame, (243 - frames) + 243 - frames);
}
assert.equal(guideFramesFor({guideFrames: 7}), GUIDE_OVERLAP);
assert.equal(setGuideFrames(seeded(3), 7)[1].guideFrames, GUIDE_OVERLAP);
assert.equal(setGuideFrames(seeded(3), 5, 'one', 2)[1].guideFrames, GUIDE_OVERLAP);
assert.equal(setGuideFrames(seeded(3), 5, 'one', 2)[2].guideFrames, 5);
assert.equal(setGuideFrames(seeded(3), 56, 'all', -1, false)[2].continuityFromPrev, false);

// Toolbar insert: the selected segment is the anchor and the new segment lands
// in front of it; legacy numeric modes still mean "insert after".
const three = seeded(3);
assert.equal(insertIndex(three, {before: 1}), 1);
assert.equal(insertIndex(three, {before: 0}), 0);
assert.equal(insertIndex(three, {before: 99}), 3);
assert.equal(insertIndex(three, {after: 1}), 2);
assert.equal(insertIndex(three, 1), 2);
assert.equal(insertIndex(three, 'start'), 0);
assert.equal(insertIndex(three, 'end'), 3);
const at = insertIndex(three, {before: 1});
const inserted = three.slice();
inserted.splice(at, 0, {prompt: 'NEW', continuityFromPrev: true, guideFrames: GUIDE_OVERLAP});
const rebuilt = createWindows(inserted, inserted.length, 243);
valid(rebuilt);
assert.deepEqual(rebuilt.map(s => s.prompt), ['S0', 'NEW', 'S1', 'S2']);

console.log('segment windows + guide frames + insert position: PASS');
