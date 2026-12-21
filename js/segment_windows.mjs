// Shared, frame-based timeline geometry; also exercised without a browser.
export const FPS = 24;
export const MAX_LENGTH = 3592;
// Mixer-style seam guidance: an H3-legal frame window applied only when a
// segment explicitly opts into 引用上段 (continuityFromPrev). Guidance is a
// per-segment switch + per-segment frame count, never a geometric relation
// dragged into existence. All five official windows are selectable; 1 is the
// first-frame anchor, 5/22/39/56 are motion-context windows (all 5+17n).
export const GUIDE_FRAME_CHOICES = [1, 5, 22, 39, 56];
export const GUIDE_OVERLAP = 39;
export function alignedLength(frames, minimum = 5) {
  const lower = 5 + 17 * Math.max(0, Math.ceil((minimum - 5) / 17));
  return Math.min(MAX_LENGTH, Math.max(lower, 5 + 17 * Math.max(0, Math.round((frames - 5) / 17))));
}
export function nearestOverlap(frames, maximum) {
  const choices = [0, 1, ...Array.from({length:Math.max(0, Math.floor((maximum - 5) / 17) + 1)}, (_,i)=>5+17*i)]
    .filter(n=>n<=maximum);
  return choices.reduce((best,n)=>Math.abs(n-frames)<Math.abs(best-frames)?n:best,0);
}
export function wantsGuide(segment, index) {
  if (!(Number(index) > 0)) return false;
  if (!segment || typeof segment !== "object") return true;
  const value = segment.continuityFromPrev;
  if (value === undefined || value === null) return true;
  if (value === false || value === 0 || value === "false" || value === "0" || value === "off") return false;
  return true;
}
function hasGuideField(segment) {
  return !!segment && typeof segment === "object" && Object.prototype.hasOwnProperty.call(segment, "continuityFromPrev");
}
// Per-segment guide frame count. A segment may carry its own choice; packs and
// older states without the field fall back to the global default (39).
export function guideFramesFor(segment, fallback = GUIDE_OVERLAP) {
  const raw = segment && typeof segment === "object" ? segment.guideFrames : null;
  const value = Number(raw);
  return GUIDE_FRAME_CHOICES.includes(value) ? value : fallback;
}
// Select all seams at once, or just one, without touching prompts/assets.
export function setGuideFrames(windows, frames, target = "all", index = -1, on = true) {
  const value = GUIDE_FRAME_CHOICES.includes(Number(frames)) ? Number(frames) : GUIDE_OVERLAP;
  return windows.map((s, i) => {
    if (!i) return {...s}; // first segment has no previous seam
    const selected = target === "all" || i === Number(index);
    if (!selected) return {...s};
    return {...s, continuityFromPrev: !!on, guideFrames: value};
  });
}
// Rebuild all windows from per-segment durations + explicit guide switches.
// Segments with no guide field are legacy: keep their geometric overlap once,
// and materialise the flag so later edits are switch-driven.
export function createWindows(previous, count, defaultFrames, guideOverlap = GUIDE_OVERLAP) {
  const guide = Number.isFinite(guideOverlap) ? guideOverlap : GUIDE_OVERLAP;
  const result = [];
  for (let i = 0; i < count; i++) {
    const old = previous[i] || {}, prev = result[i - 1];
    const length = alignedLength(Number.isInteger(old.endFrame) ? old.endFrame - old.startFrame : defaultFrames);
    const cap = prev ? Math.min(length, prev.endFrame - prev.startFrame) - 1 : 0;
    let overlap, continuity;
    if (hasGuideField(old)) {
      continuity = wantsGuide(old, i);
      const wanted = guideFramesFor(old, guide);
      overlap = continuity && cap > 0 ? nearestOverlap(wanted, cap) : 0;
    } else {
      const legacy = prev && Number.isInteger(old.startFrame) ? nearestOverlap(prev.endFrame - old.startFrame, Math.max(0, cap)) : 0;
      overlap = legacy;
      continuity = overlap > 0;
    }
    const start = prev ? prev.endFrame - overlap : 0;
    result.push({ ...old, images:[...(old.images||[])], audios:[...(old.audios||[])],
      prompt: old.prompt || "", run: old.run !== false, continuityFromPrev: continuity,
      startFrame: start, endFrame: start + length });
  }
  return result;
}
// Edge drag changes only the segment's duration; seam overlaps stay switch-driven.
export function resizeWindow(windows, index, edge, frame, defaultFrames, guideOverlap = GUIDE_OVERLAP) {
  const result = windows.map(s => ({...s, images:[...(s.images||[])], audios:[...(s.audios||[])]}));
  const s = result[index];
  if (!s) return result;
  if (edge === "right") s.endFrame = s.startFrame + alignedLength(Math.max(5, Math.round(frame) - s.startFrame));
  else s.endFrame = s.startFrame + alignedLength(Math.max(5, (s.endFrame - s.startFrame) + (frame - s.startFrame)));
  return createWindows(result, result.length, defaultFrames, guideOverlap);
}
// Kept for the numeric start/duration fields and external callers.
export function editWindow(windows, index, mode, frame, defaultFrames, guideOverlap = GUIDE_OVERLAP) {
  const result = windows.map(s => ({...s}));
  const s = result[index];
  if (!s) return result;
  if (mode === "right") s.endFrame = s.startFrame + alignedLength(Math.max(5, Math.round(frame) - s.startFrame));
  else if (mode === "left") s.endFrame = s.startFrame + alignedLength(Math.max(5, s.endFrame - Math.round(frame)));
  return createWindows(result, result.length, defaultFrames, guideOverlap);
}
// Insertion target shared by the toolbar buttons. `before` inserts in front of
// the selected segment; a plain number keeps the legacy "insert after index"
// meaning, and start/end are explicit shortcuts.
const clampIndex = (value, length) => Math.max(0, Math.min(length, Number.isFinite(value) ? value : 0));
export function insertIndex(windows, mode) {
  const length = Array.isArray(windows) ? windows.length : 0;
  if (mode === "start") return 0;
  if (mode === "end") return length;
  if (mode && typeof mode === "object") {
    if (mode.before !== undefined) return clampIndex(Math.floor(Number(mode.before)), length);
    if (mode.after !== undefined) return clampIndex(Math.floor(Number(mode.after)) + 1, length);
  }
  return clampIndex(Math.floor(Number(mode)) + 1, length);
}
// Mixer reorder drop rank: final insertion index after removing the dragged
// item, so a forward move never collapses into a no-op.
export function reorderDropRank(windows, frame, fromIndex) {
  const ordered = windows.map((s,i)=>({i,start:s.startFrame,end:s.endFrame})).sort((a,b)=>a.start-b.start);
  const remaining = ordered.filter(o=>o.i!==fromIndex);
  let insert = 0;
  for (const o of remaining) {
    const mid = (o.start + o.end) / 2;
    if (frame < mid) return insert;
    insert++;
  }
  return insert;
}
