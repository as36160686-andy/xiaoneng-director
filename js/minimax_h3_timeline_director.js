import { app } from "/scripts/app.js";
import { api } from "/scripts/api.js";
import { createWindows, editWindow, resizeWindow, reorderDropRank, insertIndex, wantsGuide, alignedLength, GUIDE_FRAME_CHOICES, GUIDE_OVERLAP, guideFramesFor, setGuideFrames } from "./segment_windows.mjs";
import { setupDirectorPreview, rememberDirectorOutput, restoreDirectorPreview, hideDirectorAdvancedWidgets } from "./director_video_preview.js";
import {
  RESOLUTION_ASPECTS, DEFAULT_ASPECT_RATIO, CUSTOM_ASPECT_RATIO, DEFAULT_MEGAPIXELS,
  MIN_MEGAPIXELS, MAX_MEGAPIXELS, MINIMAX_CANVAS_MULTIPLE,
  clampMegapixels, parseMegapixelsInput, normalizeAspectRatioLabel,
  isCustomAspectRatio, inferAspectRatioLabel, snapResolutionDim, resolutionFromSelector,
} from "./resolution_selector.mjs";

const TIMELINE_NODE_NAMES = new Set(["MiniMaxH3TimelinePlanner", "MiniMaxH3TimelineDirector"]);
// dev-only 内建节点（不出现在画布节点菜单，只作为导演台子图成员执行）
const DEV_ONLY_NODE_NAMES = new Set(["MiniMaxH3DirectorSaveVideo"]);
const STYLE_ID = "m3td-style";
const MAX_UPLOAD_BYTES = 512 * 1024 * 1024;
const UPLOAD_SUBFOLDER = "minimax_h3_timeline_director";
const DIRECTOR_HEIGHT = 674;
const MAX_SEGMENT_IMAGES = 30;
const MAX_SEGMENT_AUDIOS = 20;
let selfLiftUpscalerModels = [];
const preferredH3Upscaler = () => selfLiftUpscalerModels.find(name => /(?:minimax|h3)/i.test(name)) || selfLiftUpscalerModels[0] || "";
const shouldRepairUpscalerSelection = name => !selfLiftUpscalerModels.includes(name) || (!/(?:minimax|h3)/i.test(name) && /(?:minimax|h3)/i.test(preferredH3Upscaler()));

const TIMELINE_EN = {
  globalPrompt: "Global prompt", globalPromptHint: "Used for the current GEN region and reused by every segment when all segment prompts are empty.",
  globalPromptInactive: "Inactive because segment prompt mode is enabled; complete every segment prompt.",
  segmentPrompt: "Prompt for this segment", segmentTiming: "{start}–{end}s · {frames} frames · overlap {overlap} frames",
  segmentBoundary: "Touching: independently generated, no previous-segment guidance or frame removal",
  segmentTimelineHelp: "H3 frame snapping · Moving/resizing ripples later windows · No gaps",
  segmentTabs: "Segment windows and prompts", segmentPlanHint: "Connect Segment Plan directly to Finite Segment Sampler",
  runThisSegment: "Run this segment", selectAllSegments: "Select all", allSegmentsSelected: "All {count} segments selected", allSegmentsCleared: "All {count} segments cleared", noSegmentSelected: "Select at least one segment to run", segmentRunOn: "RUN", segmentRunOff: "SKIP",
  brandPlanner: "MiniMax H3 Director", brandDirector: "MiniMax H3 Timeline Director (Compatibility)",
  addVideo: "＋ Video", addImage: "＋ Image", addAudio: "＋ Audio", splitAtPlayhead: "✂ Split at Playhead", ready: "Ready",
  newProject: "⟳ Refresh Page", newProjectHint: "Refresh this video page: clear the timeline, assets and prompts (saved projects are not affected).",
  newProjectConfirm: "Refresh this page? This clears the timeline, all videos/images/audio, every segment and prompt, and removes cached segment files. Saved projects are not affected. This cannot be undone.",
  newProjectCancelled: "Refresh cancelled", newProjectDone: "Page refreshed — timeline, assets and prompts cleared",
  presetLoaded: "Loaded preset: {name}",
  clearCache: "Clear cache",
  clearCacheConfirm: "Found {count} segment cache files ({size}). Clear all of them? After clearing, run ALL segments once (select all) to rebuild caches — until then, unchecked segments have no cache to fill from.",
  clearCacheCancelled: "Cache cleanup cancelled", clearingCache: "Clearing segment caches…",
  cacheCleared: "Cleared {count} cache files ({size}) — run all segments once to rebuild caches", clearCachePartial: " ({count} files could not be removed)",
  clearCacheStatsFailed: "Cannot inspect cache: HTTP {status}", clearCacheFailed: "Cache cleanup failed: {error}",
  packImportClearCacheConfirm: "Director pack imported. {count} segment cache file(s) ({size}) detected. Clear them now? Stale caches may not match the new timeline and could cause skipped or incorrectly reused segments.",
  packImportCacheCleared: "Director pack imported; cleared {count} old cache files.",
  selectionStart: "Selection start", selectionEnd: "Selection end", zoom: "Zoom", fitAll: "Fit all", matchNearestGap: "Match nearest gap",
  materialSegments: "Material segments", updateSegments: "Update segments", secondPass: "Two-stage sampling", secondPassModel: "Upscaler", secondPassHighSteps: "High-res steps", secondPassModelMissing: "No latent upscaler found", secondPassOn: "Two-stage sampling enabled for every segment", secondPassOff: "Two-stage sampling disabled", secondPassModelChanged: "Two-stage upscaler: {model}", secondPassHighStepsChanged: "High-res sampling steps: {steps}", enableLora: "Enable LoRA", enableLoraHint: "Apply the LoRA stack configured in Settings when checked", enableLoraOn: "LoRA enabled", enableLoraOff: "LoRA disabled", exportMode: "Export mode", exportModeAll: "Export all", exportModeSegments: "Export by segment", exportModeAllOn: "Export mode: Export all (unchecked segments filled from cache)", exportModeSegmentsOn: "Export mode: Export by segment (only checked segments, no cache fill)", timelineHelp: "Drag clips/playhead · Edge snapping · Selection duration = generation duration",
  referenceVideo: "Reference video", videoAudio: "Video audio", off: "Off", on: "On", noClipSelected: "No clip selected",
  previewEmpty: "Move the red playhead over a video clip to preview that position", previewTitle: "Low-resolution monitor · up to 480×270 / 12 fps",
  finalVideoTitle: "Final video · playback", finalVideoEmpty: "The finished video will appear here after rendering", finalVideoPlay: "▶ Play", finalVideoPause: "❚❚ Pause", finalVideoClear: "Clear",
  finalVideoMute: "Mute", finalVideoUnmute: "Unmute", autoplayBlocked: "The browser blocked auto-play with sound — click ▶ to play",
  noPreviewVideo: "No video is available for preview", playPreview: "▶ Play preview", pausePreview: "❚❚ Pause preview",
  previewNote: "Preview uses a low-resolution silent proxy only. Generation decodes the source at the selected reference size; the track switch controls source audio.",
  genStageTitle: "Generation progress", genStageIdle: "Idle · waiting for generation", genStageSegment: "Segment {seg}/{total}",
  stageModelLoad: "Model loading", stageLowSample: "Low-res sampling", stageHighSample: "High-res sampling", stageVaeDecode: "VAE decode", stageDone: "Done",
  stagePending: "Pending", stageRunning: "Running", stageComplete: "Complete", stageSteps: "{step}/{total} steps",
  independentImages: "Independent reference images ({count})", independentAudio: "Independent reference audio ({count})",
  selectAllAssets: "Select all", selectAsset: "Select this asset", deleteSelectedAssets: "Delete selected permanently",
  deleteAssetsConfirm: "Permanently delete {count} asset file(s) from disk? This cannot be undone.",
  assetsDeleted: "Permanently deleted {count} asset(s) from disk",
  assetsDeleteFailed: "Delete failed (files remain on disk): {error}",
  audioModeReference: "Reference", audioModeLocked: "Keep original", lockedAudio: "Locked original audio",
  audioModeHelp: "Reference may be regenerated by H3; Keep original injects the source into the target AV latent and returns the unchanged source waveform.",
  dragSortPictures: "Drag to reorder · <Picture i>", dragSortAudio: "Drag to reorder · <Audio j>", assignByPrompt: "Assign materials by prompt index",
  segmentNote: "Drag from the libraries above; Picture / Audio numbering restarts at 1 for each segment", promptLabels: "Prompt labels:",
  audioReferenceOn: "Video source audio enabled and locked", audioReferenceOff: "Video source audio disabled; output will be silent",
  externalDrop: "Drop to import video, reference images, or reference audio", uploadBusy: "A file is still uploading; try again shortly",
  unsupportedFile: "Unsupported file. Drop an image, audio file, or video.", importedSome: "Imported {accepted} files; ignored {rejected} unsupported files",
  disableVideoAudio: "Keep the video reference but output silence", enableVideoAudio: "Use and lock the exact source-audio timeline waveform",
  moveGenerationRegion: "Move generation region", adjustGenerationStart: "Adjust generation-region start", adjustGenerationEnd: "Adjust generation-region end", movePlayhead: "Move playhead",
  frames: "{count} frames", editable: "EDIT replaceable", clipMeta: "{duration}s · source {source}s",
  proxyGenerating: "Generating a low-resolution proxy; the first preview may take a moment…", proxyGeneratingStatus: "Generating low-resolution preview: {name}",
  proxyReady: "Low-resolution preview ready: {name}", proxyFailed: "Preview generation failed: {error}", previewFailed: "Preview failed: {error}",
  noClipAtPlayhead: "No video clip at the red playhead", timelineAndSourceTime: "{timeline} · source {source}", movePlayheadFirst: "Move the red playhead onto a video clip first",
  noClipInspector: "No clip selected. Click a video clip to enter its position and trim values precisely.", start: "Start", sourceIn: "Source in", clipDuration: "Clip duration",
  videoPurpose: "Video purpose", fixedGuide: "Fixed Guide", editableReference: "Editable reference", boundaryOnly: "Fixed boundaries only",
  referenceWidth: "Reference W", referenceHeight: "Reference H",
  sourceAudioOn: "✓ Source audio on · locked", sourceAudioOff: "⊘ Source audio off · silent", noSourceAudio: "— No source audio",
  editableModeStatus: "Editable reference: the original subject is not fixed", boundaryModeStatus: "Only the first/last boundary frames are fixed", fixedGuideStatus: "Fixed Guide: preserve the original image frame by frame",
  dragReorder: "Drag to reorder references", imageOrderUpdated: "Image reference order updated", audioOrderUpdated: "Audio reference order updated",
  segmentsCreated: "Created {count} material segments. Drag images and audio into the corresponding segment.", segmentsDisabled: "Material segmentation requires at least one segment.",
  segmentAssetTitle: "Drag to reorder within this segment, or reuse in another segment", segmentTitle: "Segment {index}", segmentPromptMatch: "Matches prompt index {index} · numbering starts at 1",
  segmentImages: "Reference images (drop here)", segmentAudio: "Reference audio (drop here)", segmentUpdated: "Segment {index} materials updated", segmentOrderUpdated: "Segment {index} material order updated",
  deleteSegment: "Delete segment", deleteCurrentSegment: "✕ Delete selected segment", insertBeforeSegment: "＋ Insert before selected segment", insertAtStart: "＋ Insert at start", insertAtEnd: "＋ Append at end", insertAfterSegment: "＋ Insert after",
  segmentBodyDrag: "GEN {index} · drag body to reorder", segmentOpsHelp: "Reorder by dragging a segment block on the timeline · ＋ insert before selected · ✕ delete (prompt removed with segment)",
  contJointHelp: "Segment {index}: 引用上段 (previous-segment guidance). Click to pick a frame window; green=on, grey=off.", contGuideOn: "Segment {index}: guidance on ({frames} frames)", contGuideOff: "Segment {index}: previous-segment guidance off", guideFrames: "Guide frames", guideApplyAll: "Apply guide to all", guideDisableAll: "Disable all guides", guideOff: "Off", guideSetFor: "Segment {index}: {frames}", reorderDropHere: "Drop here",
  segmentDeleted: "Deleted segment {index}", segmentInserted: "Inserted a new segment at position {index}", segmentReordered: "Segment order updated", segmentDeleteLast: "Keep at least one segment", segmentLimit: "Up to 64 segments",
  normalVideoRefs: "Standard video references <Video 1..{count}>", noNormalVideoRefs: "No standard video references", independentPictures: "Independent images <Picture 1..{count}>", noIndependentPictures: "No independent images",
  nativeFixed: "native fixed {count} segment(s)", boundaryFixed: "boundary fixed {count} segment(s)", guideSummary: "{parts}/{frames} frames", gapGuide: "gap boundary Guide {count} frames", noFixedGuide: "No fixed Guide",
  standaloneAudioRefs: "Independent audio <Audio 1..{count}>", noStandaloneAudio: "No independent audio", lockedAudioCount: "Locked original audio {count}", videoAudioDisabled: "Video audio: reference disabled", pairedVideoAudio: "Video audio <Audio {start}..{end}>", noVideoAudioLabels: "No video-audio labels",
  segmentFilterSummary: "{count} material segments (filtered by prompt index)", noSegmentFilter: "Material segmentation not enabled",
  playheadInsideClip: "The playhead must be inside the selected clip", noMatchingGap: "There is no gap between current video clips", selectionMatchedGap: "Generation selection matched a {duration}-second gap",
  maxImages: "Up to 30 reference images are supported", maxAudio: "Up to 20 reference audio clips are supported", emptyFile: "The file is empty", tooLarge: "The file exceeds the plug-in's 512 MiB safety limit",
  uploading: "Uploading {name} through ComfyUI", uploadSizeHint: "; adjust ComfyUI --max-upload-size and restart", uploadFailed: "ComfyUI upload failed: HTTP {status}{hint}", checking: "Inspecting {name}", mediaCheckFailed: "Media inspection failed: HTTP {status}",
  noVideoTrack: "The uploaded file contains no video track", noAudioTrack: "The uploaded file contains no audio track", addedFile: "Added {name}", failed: "Failed: {error}",
  engineForce: "Engine", engineForceAuto: "Auto", engineForceTela: "Tela", engineForceComfyUI: "ComfyUI",
  engineForceHint: "Force a specific engine: Auto prefers the measured faster engine (ComfyUI by default), Tela forces C++ DLL, ComfyUI forces Python path",
  resolutionLabel: "Aspect", megapixelsLabel: "MP", customWhLabel: "W × H",
  resolutionHint: "Pick an aspect preset and a megapixel budget; width/height are derived and snapped to 32.",
  megapixelsHint: "Total pixel budget (0.1–16 MP). 0.4 MP at 16:9 = 864×480.",
  customWhLabelHint: "Custom width and height (snapped to 32).",
  resolutionReadoutHint: "Current output resolution derived from the selector.",
  resolutionApplied: "Resolution: {width}×{height} ({aspect} @ {mp} MP)",
  resolutionCustomApplied: "Resolution: {width}×{height} (custom)",
  accelAutoTela: "Tela native acceleration: auto",
  accelAutoTelaHint: "Tela path: Spark sparse attention + cross-step x0 cache + block-level KV reuse + CUDA Graph. No extra LoRA, sampler stays euler.",
  accelAutoComfy: "ComfyUI accelerators: auto",
  accelAutoComfyHint: "ComfyUI path: TeaCache + SageAttention + BlockSparseAttention injected automatically.",
  accelEngineHint: "Engine changed to {engine}; the acceleration profile follows the engine automatically.",
};

// Refresh Page (formerly New Project) labels are pinned to Chinese: the button
// and its confirmation dialog stay Chinese regardless of the UI language.
const TIMELINE_NEW_PROJECT_ZH = {
  newProject: "⟳ 刷新页面",
  newProjectHint: "刷新当前视频生成页面：清空时间线、所有素材和提示词（不影响已保存的项目）。",
  newProjectConfirm: "确定刷新页面吗？这将清空当前视频时间线、全部视频/图片/音频、所有分段与提示词，并清理已生成的分段缓存。已保存的项目不受影响，此操作不可撤销。",
  newProjectCancelled: "已取消刷新页面",
  newProjectDone: "已刷新页面：时间线、素材和提示词已清空",
};

// Engine selector is pinned to Chinese as requested: "Engine" must read "引擎"
// regardless of the ComfyUI UI language or locale pack state.
const TIMELINE_ENGINE_ZH = {
  engineForce: "引擎",
  engineForceHint: "选择引擎：自动优先本机实测更快的引擎（默认 ComfyUI），Tela 强制 C++ DLL，ComfyUI 强制 Python 路径",
  accelAutoTela: "Tela 原生加速：自动",
  accelAutoTelaHint: "走 Tela 时自动生效：Spark 稀疏注意力 + 跨步 x0 缓存 + 块级 KV 复用 + CUDA Graph。不加 LoRA、采样器保持 euler。",
  accelAutoComfy: "ComfyUI 加速：自动",
  accelAutoComfyHint: "走 ComfyUI 时自动注入：TeaCache + SageAttention + BlockSparseAttention 三个加速插件。",
  accelEngineHint: "引擎已切换为 {engine}，加速方案随引擎自动切换。",
};
// Resolution selector labels are pinned to Chinese to match the rest of the UI.
const TIMELINE_RESOLUTION_ZH = {
  resolutionLabel: "比例",
  megapixelsLabel: "百万像素",
  customWhLabel: "宽 × 高",
  resolutionHint: "选择画面比例与像素总量，宽和高自动计算并对齐到 32 的倍数。",
  megapixelsHint: "像素总量预算（0.1–16 MP）。16:9 下 0.4 MP = 864×480。",
  customWhLabelHint: "自定义宽和高（对齐到 32 的倍数）。",
  resolutionReadoutHint: "当前由选择器推导出的输出分辨率。",
  resolutionApplied: "分辨率：{width}×{height}（{aspect} · {mp} MP）",
  resolutionCustomApplied: "分辨率：{width}×{height}（自定义）",
};
const TIMELINE_PLAYER_ZH = {
  finalVideoMute: "静音",
  finalVideoUnmute: "取消静音",
  autoplayBlocked: "浏览器拦截了有声自动播放，请点 ▶ 播放",
};
const TIMELINE_PINNED_ZH = { ...TIMELINE_NEW_PROJECT_ZH, ...TIMELINE_ENGINE_ZH, ...TIMELINE_RESOLUTION_ZH, ...TIMELINE_PLAYER_ZH };
let timelineMessages = { ...TIMELINE_EN, ...TIMELINE_PINNED_ZH };
let timelineLocalePromise;
const activeLocale = () => {
  const raw = app.ui?.settings?.getSettingValue?.("Comfy.Locale") || app.ui?.settings?.getSettingValue?.("Comfy.Locale.Language") || navigator.language || "en";
  return String(raw).toLowerCase().startsWith("zh") ? "zh" : "en";
};
async function ensureTimelineLocale() {
  if (!timelineLocalePromise) timelineLocalePromise = (async () => {
    try {
      const response = await api.fetchApi("/i18n");
      if (!response.ok) return;
      const translations = await response.json();
      const messages = translations?.[activeLocale()]?.MiniMaxH3TimelineDirector?.timeline;
      if (messages && typeof messages === "object") timelineMessages = { ...TIMELINE_EN, ...messages, ...TIMELINE_PINNED_ZH };
    } catch (error) { console.warn("[xiaoneng_director] Unable to load localization", error); }
  })();
  return timelineLocalePromise;
}
function tr(key, values = {}) {
  const message = TIMELINE_PINNED_ZH[key] ?? timelineMessages[key] ?? TIMELINE_EN[key] ?? key;
  return String(message).replace(/\{(\w+)\}/g, (_, name) => values[name] ?? `{${name}}`);
}

function installStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
    .m3td { --bg:#11141b; --panel:#191e28; --line:#30384a; --text:#e9eef8; --muted:#919bad;
      --cyan:#43d9d1; --blue:#477ff0; --amber:#f3af4e; --red:#ef6a77; box-sizing:border-box;
      position:relative; width:100%; max-width:100%; height:auto; min-height:0; color:var(--text); background:var(--bg); border:1px solid #2b3241;
      border-radius:9px; overflow:hidden; font:12px/1.35 Inter,Segoe UI,Arial,sans-serif; user-select:none; }
    .m3td-widget-host { pointer-events:none !important; }
    /* 独立软件模式：面板根节点被搬进工作台外壳（#xnd-shell）后，面板原宿主（.dom-widget）
       上残留的节点尺寸内联样式（width/min-width/height !important）不应再约束面板。
       另：面板被搬走/重建时，代码里的 closest(".dom-widget") 可能一路走到 <body>，
       误把 .m3td-widget-host 加到 body 上——这里同样中和掉，避免整页被钉成节点宽度。 */
    body.m3td-widget-host:has(.m3td-standalone), .m3td-widget-host:not(#xnd-shell):has(> .m3td-standalone) {
      width:auto !important; min-width:0 !important; height:auto !important; min-height:0 !important; max-height:none !important; }
    .m3td-widget-host .m3td { pointer-events:auto; touch-action:none; }
    .m3td * { box-sizing:border-box; }
    .m3td button,.m3td input { font:inherit; }
    .m3td-head { display:flex; align-items:center; gap:6px; padding:8px; background:linear-gradient(180deg,#242a37,#1c222d);
      border-bottom:1px solid var(--line); flex-wrap:wrap; }
    .m3td-brand { font-weight:700; letter-spacing:.2px; color:#fff; margin-right:8px; }
    .m3td-btn { height:28px; border:1px solid #3b4558; color:#dce5f5; background:#252d3a; border-radius:5px;
      padding:0 9px; cursor:pointer; display:inline-flex; align-items:center; gap:5px; }
    .m3td-btn:hover { background:#303a4b; border-color:#516079; }
    .m3td-btn.danger:hover { color:#fff; background:#6d2833; border-color:#a64250; }
    .m3td-btn:disabled { opacity:.42; cursor:default; }
    .m3td-spacer { flex:1; }
    .m3td-status { color:var(--muted); max-width:220px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .m3td-engine-lights { display:flex; align-items:center; gap:4px; margin-right:6px; }
    .m3td-engine-label { font-size:10px; color:var(--muted); margin-right:2px; }
    .m3td-engine-light { width:10px; height:10px; border-radius:50%; background:#3a4050; border:1px solid #4a5268; transition:background .25s,border-color .25s,box-shadow .25s; margin-right:6px; }
    .m3td-engine-light.on-tela { background:#43d9d1; border-color:#43d9d1; box-shadow:0 0 6px #43d9d1; }
    .m3td-engine-light.on-comfyui { background:#477ff0; border-color:#477ff0; box-shadow:0 0 6px #477ff0; }
    .m3td-settings { display:flex; align-items:center; gap:8px 12px; padding:7px 10px; border-bottom:1px solid var(--line); background:#151a22; flex-wrap:wrap; }
    .m3td-field { display:flex; flex:0 0 auto; align-items:center; gap:5px; color:var(--muted); white-space:nowrap; }
    .m3td-field input,.m3td-field select { width:72px; height:25px; padding:2px 5px; color:var(--text); background:#0d1118;
      border:1px solid #333d50; border-radius:4px; outline:none; user-select:text; }
    .m3td-field .m3td-upscaler-select { width:280px; max-width:38vw; }
    .m3td-field .m3td-export-mode-select { width:108px; }
    /* 引擎下拉：通用宽度 72px 装不下 "ComfyUI"，这里单独放宽。 */
    .m3td-field .m3td-engine-select { width:112px; }
    /* 分辨率选择器：比例下拉 + 百万像素 / 自定义宽高 + 实时读数。 */
    .m3td-field .m3td-resolution-select { width:132px; }
    .m3td-custom-wh { display:none; gap:4px; }
    .m3td-custom-wh.visible { display:flex; }
    .m3td-mp-field.hidden { display:none; }
    .m3td-resolution-readout { padding:2px 8px; border:1px solid #333d50; border-radius:4px;
      background:#1a2029; color:#7fd4c8; font-size:12px; font-weight:700; white-space:nowrap; }
    /* 加速状态标签：面板隐藏后只显示一行当前生效的加速方案。 */
    .m3td-accel-status { padding:2px 8px; border:1px solid #333d50; border-radius:4px;
      background:#1a2029; color:#8fa1bb; font-size:12px; white-space:nowrap; }
    .m3td-field input:focus,.m3td-field select:focus { border-color:var(--cyan); }
    .m3td-help { flex:0 1 auto; color:#9da9bc; text-align:left; }
    .m3td-timeline-shell { display:grid; grid-template-columns:108px minmax(0,1fr); border-bottom:1px solid var(--line); }
    .m3td-labels { background:#151a22; border-right:1px solid var(--line); padding-top:26px; }
    .m3td-track-label { display:flex; height:94px; align-items:center; padding:0 10px; border-top:1px solid #272e3b; color:#aab5c7; }
    .m3td-track-label.audio { height:50px; color:#c0a36f; }
    .m3td-audio-toggle { margin-left:auto; height:22px; padding:0 6px; border:1px solid #6c5638; border-radius:4px;
      color:#f3cf92; background:#382d20; cursor:pointer; font-size:10px; }
    .m3td-audio-toggle.off { color:#c3cad5; background:#282d36; border-color:#4c5565; }
    .m3td-viewport { position:relative; overflow:auto; background:#0e1219; scrollbar-color:#49556a #171c25; }
    .m3td-stage { position:relative; min-width:100%; height:170px; touch-action:none; }
    .m3td-ruler { position:relative; height:26px; border-bottom:1px solid #2c3443; background:#131821; }
    .m3td-tick { position:absolute; bottom:0; width:1px; height:8px; background:#556074; color:#8490a4; }
    .m3td-tick.major { height:13px; background:#78849a; }
    .m3td-tick span { position:absolute; left:4px; top:-11px; white-space:nowrap; font-size:10px; }
    .m3td-track { position:relative; height:94px; border-bottom:1px solid #262d3a;
      background-image:linear-gradient(90deg,rgba(255,255,255,.027) 1px,transparent 1px); }
    .m3td-track.audio { height:50px; background-color:#111720; }
    .m3td-track.audio.muted .m3td-audio-clip { opacity:.28; filter:grayscale(1); }
    .m3td-clip { position:absolute; top:8px; height:78px; min-width:10px; overflow:hidden; border:1px solid #5688ec;
      border-radius:5px; background:#223c6e; cursor:grab; box-shadow:0 3px 10px #0007; touch-action:none; }
    .m3td-clip.selected { border:2px solid #b9ddff; box-shadow:0 0 0 2px #328bff99,0 5px 14px #0009; }
    .m3td-clip video { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; opacity:.62; pointer-events:none; }
    .m3td-clip-shade { position:absolute; inset:0; background:linear-gradient(180deg,#0002,#061329cc); }
    .m3td-clip-name { position:absolute; left:9px; right:8px; top:7px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
      font-weight:600; text-shadow:0 1px 2px #000; }
    .m3td-clip-meta { position:absolute; left:9px; bottom:6px; color:#c8d9f7; text-shadow:0 1px 2px #000; }
    .m3td-clip-ref { position:absolute; right:6px; top:6px; z-index:3; padding:1px 4px; border-radius:3px;
      color:#dffcff; background:#102432dc; font-size:10px; font-weight:700; }
    .m3td-clip-ref.guide { top:24px; color:#78fff5; border:1px solid #43d9d177; }
    .m3td-clip-ref.edit { top:24px; color:#ffd58a; border:1px solid #f3af4e88; }
    .m3td-clip-ref.boundary { top:24px; color:#c7b7ff; border:1px solid #987cff88; }
    .m3td-handle { position:absolute; top:0; bottom:0; width:12px; z-index:4; cursor:ew-resize; touch-action:none; }
    .m3td-handle.left { left:0; } .m3td-handle.right { right:0; }
    .m3td-audio-clip { position:absolute; top:5px; height:40px; overflow:hidden; border:1px solid #a77636; border-radius:4px;
      background:#44351f; opacity:.92; }
    .m3td-wave { width:100%; height:100%; display:block; }
    .m3td-selection { position:absolute; top:26px; height:144px; z-index:8; border:2px solid var(--cyan);
      background:rgba(35,211,199,.10); box-shadow:inset 0 0 25px #43d9d116; pointer-events:none; cursor:move; }
    .m3td-selection .m3td-sel-move { position:absolute; top:0; left:12px; right:12px; height:18px; padding:1px 4px 0;
      pointer-events:auto; cursor:grab; touch-action:none; font-size:9px; line-height:14px; font-weight:800; color:#72fff5;
      background:linear-gradient(90deg,#123f43e6,#123f4366 34px,transparent 96px); border-radius:0 0 3px 3px; }
    .m3td-selection .m3td-sel-handle { position:absolute; top:0; bottom:0; width:12px; pointer-events:auto; touch-action:none;
      background:#43d9d166; cursor:ew-resize; }
    .m3td-selection .left { left:0; } .m3td-selection .right { right:0; }
    /* Body of a segment block is the reorder handle; edges still resize. */
    .m3td-window { pointer-events:auto; }
    .m3td-window .m3td-sel-move { cursor:grab; }
    .m3td-window.drag-source { opacity:.35 !important; }
    .m3td-window.drop-target { outline:2px dashed #4fff8f; outline-offset:-2px; background:rgba(79,255,143,.14) !important; }
    .m3td-stage.m3td-reordering, .m3td-reordering { cursor:grabbing; }
    .m3td-reorder-guide { position:absolute; top:26px; bottom:0; width:2px; z-index:12; pointer-events:none;
      background:#4fff8f; box-shadow:0 0 8px #4fff8fcc; }
    .m3td-reorder-guide::after { content:attr(data-label); }
    /* Seam guidance chip: shows the selected frame window (↔ when off). */
    .m3td-cont-joint { position:absolute; top:26px; margin-left:-13px; min-width:26px; height:18px; z-index:13;
      border:1px solid #46536a; border-radius:4px; background:#1b2330ee; color:#8b98ab; cursor:pointer;
      font-size:10px; line-height:16px; padding:0 3px; pointer-events:auto; }
    .m3td-cont-joint:hover { border-color:#7fd8c4; color:#dff8f4; }
    .m3td-cont-joint.on { border-color:#4fff8f; color:#7dffb2; background:#123b26ee; }
    .m3td-guide-menu { position:absolute; z-index:60; display:flex; flex-direction:column; min-width:96px;
      background:#1b2330; border:1px solid #46536a; border-radius:6px; padding:4px; box-shadow:0 6px 18px #0009; pointer-events:auto; }
    .m3td-guide-menu button { background:transparent; color:#d7dfec; border:0; border-radius:4px; padding:5px 8px; text-align:left; font-size:11px; cursor:pointer; }
    .m3td-guide-menu button:hover { background:#2b3b52; }
    .m3td-guide-menu button.active { background:#123b26; color:#7dffb2; }
    /* 生成进度：当前正在生成的段 GEN N 亮起并闪烁，便于识别跑到哪段 */
    .m3td-selection.gen-running { border-color:#7dffb2 !important; z-index:10 !important;
      box-shadow:inset 0 0 30px #4fff8f55, 0 0 14px #4fff8f88; animation:m3td-gen-glow 1s ease-in-out infinite; }
    .m3td-selection.gen-running .m3td-sel-move { color:#062b14; font-weight:900;
      background:linear-gradient(90deg,#7dffb2,#4fff8f 34px,transparent 96px); animation:m3td-gen-badge 1s ease-in-out infinite; }
    .m3td-selection.gen-done { border-color:#4fff8f !important; }
    .m3td-selection.gen-done .m3td-sel-move { color:#7dffb2; }
    @keyframes m3td-gen-glow { 0%,100% { box-shadow:inset 0 0 22px #4fff8f44, 0 0 8px #4fff8f66; }
      50% { box-shadow:inset 0 0 40px #4fff8f88, 0 0 22px #4fff8fcc; } }
    @keyframes m3td-gen-badge { 0%,100% { filter:brightness(1); } 50% { filter:brightness(1.6); } }
    /* 下方「分段时间与提示词」的段落按钮：当前运行段同样闪烁，便于和运行中的时间线块对应 */
    .m3td-segment-tab-btn.gen-running { border-color:#7dffb2 !important; color:#7dffb2 !important;
      background:#123b26ee !important; animation:m3td-gen-glow 1s ease-in-out infinite; }
    .m3td-segment-tab:has(.m3td-segment-tab-btn.gen-running) { border-color:#7dffb2 !important;
      box-shadow:0 0 10px #4fff8f88; }
    .m3td-playhead { position:absolute; top:0; bottom:0; width:9px; margin-left:-4px; z-index:11; cursor:ew-resize; touch-action:none; }
    .m3td-playhead::before { content:""; position:absolute; left:0; top:0; border-left:4px solid transparent;
      border-right:4px solid transparent; border-top:7px solid #ff737d; }
    .m3td-playhead::after { content:""; position:absolute; left:4px; top:0; bottom:0; width:1px; background:#ff737d; }
    .m3td-snap-guide { position:absolute; top:0; bottom:0; width:1px; z-index:12; pointer-events:none;
      background:#ffe178; box-shadow:0 0 5px #ffe178; }
    .m3td-inspector { display:flex; flex-wrap:wrap; gap:6px 10px; align-items:center; min-height:38px; padding:6px 10px; background:#171c25;
      border-bottom:1px solid var(--line); color:var(--muted); }
    .m3td-inspector strong { color:#dfe8f7; max-width:190px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .m3td-inspector .m3td-help { margin-left:0; }
    .m3td-inspector .m3td-field input { width:66px; }
    .m3td-inspector .m3td-field select { width:98px; }
    .m3td-preview { display:grid; grid-template-columns:minmax(240px,340px) minmax(0,1fr) minmax(220px,300px); gap:10px; min-height:236px;
      padding:8px 10px; border-bottom:1px solid var(--line); background:#0d1118; }
    .m3td-preview-screen { position:relative; display:flex; align-items:center; justify-content:center; height:220px; overflow:hidden;
      border:1px solid #30394a; border-radius:6px; background:#05070a; }
    .m3td-preview-video { display:none; width:100%; height:100%; object-fit:contain; background:#000; }
    .m3td-preview-empty { padding:15px; text-align:center; color:#717d91; }
    .m3td-preview-final { position:relative; display:flex; flex-direction:column; gap:6px; min-width:0; }
    .m3td-final-screen { position:relative; display:flex; align-items:center; justify-content:center; height:196px; overflow:hidden;
      border:1px solid #30394a; border-radius:6px; background:#05070a; }
    .m3td-final-video { display:none; width:100%; height:100%; object-fit:contain; background:#000; }
    .m3td-final-empty { padding:12px; text-align:center; color:#717d91; font-size:12px; line-height:1.5; }
    /* 成片播放控制条：放在 .m3td-final-screen 内部，全屏时随视频一起放大 */
    .m3td-final-ctl { position:absolute; left:0; right:0; bottom:0; z-index:6; display:flex; align-items:center; gap:7px;
      padding:4px 8px 5px; color:#dce8f8; font-size:11px;
      background:linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,.82) 45%); }
    .m3td-final-ctl-btn { flex:none; width:24px; height:24px; display:flex; align-items:center; justify-content:center;
      border:1px solid #46536b; border-radius:6px; background:rgba(24,30,42,.9); color:#dce8f8;
      font-size:11px; line-height:1; cursor:pointer; padding:0; }
    .m3td-final-ctl-btn:hover { border-color:#6f8cc0; background:rgba(38,48,66,.95); }
    .m3td-final-time { flex:none; font:11px/1 ui-monospace,Consolas,monospace; color:#a9b8cc; white-space:nowrap; }
    .m3td-final-seek { flex:1 1 auto; min-width:30px; height:14px; accent-color:#4fe0d8; cursor:pointer; }
    .m3td-final-vol { flex:none; width:62px; height:14px; accent-color:#4fe0d8; cursor:pointer; }
    .m3td-final-screen:fullscreen .m3td-final-ctl { padding:10px 18px 12px; font-size:13px; gap:11px; }
    .m3td-final-screen:fullscreen .m3td-final-ctl-btn { width:32px; height:32px; font-size:14px; }
    .m3td-final-screen:fullscreen .m3td-final-vol { width:110px; height:18px; }
    .m3td-final-bar { display:flex; align-items:center; gap:8px; min-width:0; }
    .m3td-final-title { flex:0 0 auto; color:#dce8f8; font-weight:700; font-size:12px; }
    .m3td-final-name { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:#98a5b9; font-size:11px; }
    .m3td-final-btn { flex:0 0 auto; padding:2px 8px; border:1px solid #394459; border-radius:4px; background:#1a2130; color:#c8d4e6;
      font-size:11px; cursor:pointer; }
    .m3td-final-btn:hover { background:#232c3e; }
    .m3td-preview-side { min-width:0; display:flex; flex-direction:column; justify-content:center; align-items:flex-start; gap:9px; }
    .m3td-preview-title { color:#dce8f8; font-weight:700; }
    .m3td-preview-time { color:#69e4dc; font:600 18px/1.1 ui-monospace,Consolas,monospace; }
    .m3td-preview-name { max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:#98a5b9; }
    .m3td-preview-name:empty { display:none; }
    .m3td-preview-note { color:#718096; line-height:1.45; }
    .m3td-gen-stage { width:auto; max-width:100%; border:1px solid #2f394b; border-radius:5px; background:#0b1017; padding:6px 8px; }
    .m3td-gen-stage-head { display:flex; justify-content:flex-start; gap:14px; color:#dce8f8; font-weight:700;
      font-size:11px; margin-bottom:5px; padding-bottom:4px; border-bottom:1px solid #263044; }
    .m3td-gen-stage-head span:last-child { color:#69e4dc; font-weight:600; }
    .m3td-gen-stage-row { display:flex; align-items:center; gap:7px; font-size:11px; line-height:1.7; color:#8b97ab; }
    .m3td-gen-stage-dot { flex:0 0 8px; width:8px; height:8px; border-radius:50%; background:#3a4658; box-shadow:none; }
    .m3td-gen-stage-name { flex:1 1 auto; min-width:0; }
    .m3td-gen-stage-state { flex:0 0 auto; color:#6f7b8f; font:600 10px/1 ui-monospace,Consolas,monospace; }
    .m3td-gen-stage-row.is-running .m3td-gen-stage-dot { background:#4fff8f; animation:m3td-stage-pulse 1s ease-in-out infinite; }
    .m3td-gen-stage-row.is-running .m3td-gen-stage-name { color:#dff5e9; }
    .m3td-gen-stage-row.is-running .m3td-gen-stage-state { color:#4fff8f; }
    .m3td-gen-stage-row.is-done .m3td-gen-stage-dot { background:#39c98a; }
    .m3td-gen-stage-row.is-done .m3td-gen-state-state,
    .m3td-gen-stage-row.is-done .m3td-gen-stage-state { color:#39c98a; }
    @keyframes m3td-stage-pulse { 0%,100% { box-shadow:0 0 0 0 #4fff8f88; opacity:1; } 50% { box-shadow:0 0 8px 2px #4fff8f66; opacity:.55; } }
    .m3td-assets { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:8px; padding:8px; height:154px; background:#10151d; }
    .m3td-global-prompt { padding:8px 10px; border-bottom:1px solid var(--line); background:#10151d; }
    .m3td-global-prompt-head { display:flex; justify-content:space-between; gap:12px; margin-bottom:5px; color:#cbd6e7; }
    .m3td-global-prompt-head span { color:var(--muted); text-align:right; }
    .m3td-global-prompt textarea { box-sizing:border-box; width:100%; height:140px; resize:vertical; overflow:auto;
      color:#dce6f6; background:#0d1219; border:1px solid #394459; padding:8px; }
    .m3td-global-prompt.inactive textarea { opacity:.58; border-color:#7a5a34; }
    @media (max-width:680px) { .m3td-preview { grid-template-columns:1fr; min-height:260px; } .m3td-preview-screen { height:190px; } }
    .m3td-bin { min-width:0; border:1px solid #2d3545; border-radius:6px; overflow:hidden; background:#151a23; }
    .m3td-bin-title { display:flex; align-items:center; justify-content:space-between; height:27px; padding:0 8px; color:#b9c4d6;
      background:#202633; border-bottom:1px solid #30394a; }
    .m3td-bin-tools { display:flex; align-items:center; gap:5px; min-width:0; flex:1; }
    .m3td-bin-all { display:inline-flex; align-items:center; gap:4px; min-width:0; flex:1; cursor:pointer; white-space:nowrap; }
    .m3td-bin-all input { width:12px; height:12px; margin:0; padding:0; flex:none; accent-color:#43d9d1; cursor:pointer; }
    .m3td-bin-count { overflow:hidden; text-overflow:ellipsis; }
    .m3td-bin-del { flex:none; height:19px; padding:0 6px; border:1px solid #5a2a35; border-radius:3px; color:#ffc9d0; background:#3a1f27;
      font-size:10px; line-height:17px; white-space:nowrap; cursor:pointer; }
    .m3td-bin-del:hover:not(:disabled) { background:#5a2632; }
    .m3td-bin-del:disabled { opacity:.45; cursor:default; }
    .m3td-bin .m3td-asset.selected { border-color:var(--cyan); box-shadow:0 0 0 1px var(--cyan); }
    .m3td-bin .m3td-asset-name { left:20px; }
    .m3td-asset-check { position:absolute; left:2px; bottom:2px; z-index:4; width:13px; height:13px; margin:0; padding:0; accent-color:#43d9d1; cursor:pointer; }
    .m3td-bin-list { height:116px; overflow:auto; padding:5px; display:flex; flex-wrap:wrap; align-content:flex-start; gap:5px; }
    .m3td-asset { position:relative; width:82px; height:50px; border:1px solid #394459; border-radius:4px; overflow:hidden;
      background:#242c39; cursor:grab; }
    .m3td-asset:active { cursor:grabbing; }
    .m3td-asset.dragging { opacity:.38; }
    .m3td-asset.drop-before { box-shadow:-3px 0 0 var(--cyan); }
    .m3td-asset.drop-after { box-shadow:3px 0 0 var(--cyan); }
    .m3td-asset img { width:100%; height:100%; object-fit:cover; }
    .m3td-asset.audio { width:150px; height:68px; color:#e0c28e; padding:7px 20px 5px 7px; }
    .m3td-audio-mode { position:absolute; left:4px; right:4px; top:25px; z-index:3; width:calc(100% - 8px); height:20px;
      color:#e9eef8; background:#171d27; border:1px solid #46536a; border-radius:3px; font-size:10px; cursor:pointer; }
    .m3td-audio-mode.locked { color:#91f1d7; border-color:#3fae91; }
    .m3td-mode-badge { position:absolute; right:3px; top:22px; z-index:2; padding:1px 3px; border-radius:3px;
      color:#91f1d7; background:#103b34; font-size:9px; }
    .m3td-asset-tag { position:absolute; left:3px; top:2px; z-index:2; padding:1px 3px; border-radius:3px;
      color:#fff4c9; background:#111c; font-size:10px; font-weight:700; }
    .m3td-asset-name { position:absolute; left:3px; right:3px; bottom:2px; padding:1px 2px; overflow:hidden; text-overflow:ellipsis; pointer-events:none;
      white-space:nowrap; background:#000a; color:#fff; font-size:10px; }
    .m3td-asset-x { position:absolute; right:2px; top:2px; width:17px; height:17px; border:0; border-radius:50%; color:#fff;
      background:#9c3345cc; cursor:pointer; z-index:20; pointer-events:auto; }
    .m3td-segments { padding:8px; border-top:1px solid var(--line); background:#0d1219; }
    .m3td-segments[hidden] { display:none; }
    .m3td-segment-head { display:flex; align-items:center; justify-content:flex-start; gap:12px; margin-bottom:7px;
      color:#cbd6e7; flex-wrap:wrap; }
    .m3td-segment-note { color:#7f8ba0; }
    .m3td-segment-list { display:grid; gap:7px; }
    .m3td-segment-tabs { display:flex; flex-wrap:wrap; gap:6px; }
    .m3td-segment-tab { display:inline-flex; align-items:center; gap:3px; border:1px solid #3b4558; border-radius:5px; padding:0 3px 0 5px; background:#252d3a; height:28px; transition:border-color .12s, box-shadow .12s; }
    .m3td-segment-tab-btn { border:0 !important; background:transparent !important; height:24px; padding:0 3px; }
    /* Mixer-style card reorder: only the title handle is the drag source;
       the dragged card dims and the hovered card gets a highlight outline. */
    .m3td-segment-tab.dragging { opacity:.4; }
    .m3td-segment-tab.drop-target { border-color:#5ec8ff !important; box-shadow:0 0 0 1px rgba(94,200,255,.45); }
    .m3td-segment-handle { display:inline-flex; align-items:center; cursor:grab; color:#9fb0c6; font-size:12px; padding:0 4px; user-select:none; line-height:1; }
    .m3td-segment-handle:hover { color:#dff8f4; }
    .m3td-segment-handle:active { cursor:grabbing; }
    .m3td-segment-op { border:1px solid #3b4558; background:#1d2531; color:#a9c4d6; border-radius:4px; height:20px; min-width:20px; padding:0 4px; cursor:pointer; font-size:12px; line-height:1; }
    .m3td-segment-op:hover { color:#fff; border-color:var(--cyan); }
    .m3td-segment-op-del:hover { color:#ff9aa2; border-color:#b4485a; background:#3a1c24; }
    .m3td-segment-insert { display:inline-flex; align-items:center; gap:4px; border:1px dashed #46607a; background:#131b25; color:#8fb6cf; border-radius:5px; height:28px; padding:0 8px; cursor:pointer; font-size:11px; }
    .m3td-segment-insert:hover { border-color:var(--cyan); color:#dff8f4; }
    .m3td-segment-run { display:inline-flex; align-items:center; gap:3px; cursor:pointer; font-size:10px; color:#9fb0c6; white-space:nowrap; }
    .m3td-segment-run input { width:13px; height:13px; margin:0; cursor:pointer; accent-color:var(--cyan); }
    .m3td-segment-run-badge { font-weight:700; color:#7fd8c4; }
    .m3td-segment-title .m3td-segment-run { margin-right:auto; margin-left:8px; }
    .m3td-segment-list p { margin:4px 8px; color:var(--muted); }
    .m3td-prompt-label { display:block; padding:8px; }
    .m3td-segment-prompt { display:block; box-sizing:border-box; width:100%; height:180px; margin-top:5px;
      resize:none; overflow:auto; color:#dce6f6; background:#0d1219; border:1px solid #394459; padding:8px; }
    .m3td-window { background:transparent; }
    .m3td-window.active { background:#1b9a9420; }
    .m3td-segment { min-width:0; border:1px solid #313a4c; border-radius:6px; overflow:hidden; background:#141a23; }
    .m3td-segment-title { display:flex; align-items:center; justify-content:space-between; min-height:28px; padding:5px 8px;
      color:#dce6f6; background:#202735; border-bottom:1px solid #30394a; }
    .m3td-segment-title small { color:#7f8ba0; }
    .m3td-segment-bins { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:6px; padding:6px; }
    .m3td-segment-bin { min-width:0; min-height:68px; padding:4px; border:1px dashed #3a465b; border-radius:5px;
      background:#101620; }
    .m3td-segment-bin.drag-over { border-color:var(--cyan); background:#102421; }
    .m3td-segment-bin-label { margin:0 0 4px 2px; color:#8e9bb0; font-size:10px; }
    .m3td-segment-bin-list { min-height:46px; display:flex; flex-wrap:wrap; align-content:flex-start; gap:4px; }
    .m3td-segment .m3td-asset { width:72px; height:44px; }
    .m3td-segment .m3td-asset.audio { width:112px; }
    .m3td-foot { display:flex; align-items:center; gap:9px; min-height:31px; padding:5px 9px; color:#8f9bad; background:#141922; }
    .m3td-tags { color:#a9d8d4; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .m3td-progress { width:90px; height:4px; overflow:hidden; border-radius:2px; background:#303746; }
    .m3td-progress > i { display:block; height:100%; width:0; background:var(--cyan); }
    .m3td.external-file-drag::after { content:attr(data-drop-label); position:absolute; inset:7px; z-index:50; display:flex;
      align-items:center; justify-content:center; padding:20px; border:2px dashed var(--cyan); border-radius:8px;
      color:#dffffc; background:#071918ef; box-shadow:inset 0 0 40px #43d9d133; font-size:18px; font-weight:700;
      text-align:center; pointer-events:none; }
  `;
  document.head.appendChild(style);
}

const uid = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
const num = (value, fallback = 0) => Number.isFinite(Number(value)) ? Number(value) : fallback;
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const alignReferenceDimension = (value, fallback = 32) => clamp(Math.round(num(value, fallback) / 32) * 32, 32, 16384);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const formatBytes = (value) => {
  const bytes = Math.max(0, num(value, 0));
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${Math.round(bytes)} B`;
};

async function responseJSON(response) {
  try { return await response.json(); }
  catch (_) { return {}; }
}

function uploadedRelativePath(payload) {
  const name = String(payload?.name || "").replace(/[\\/]+/g, "_");
  const subfolder = String(payload?.subfolder || "").replace(/\\/g, "/").replace(/^\/+|\/+$/g, "");
  if (!name) throw new Error("ComfyUI did not return an uploaded filename");
  return subfolder ? `${subfolder}/${name}` : name;
}

function reorderById(items, draggedId, targetId, after = false) {
  const sourceIndex = items.findIndex(item => item.id === draggedId);
  if (sourceIndex < 0 || draggedId === targetId) return false;
  const [moved] = items.splice(sourceIndex, 1);
  const targetIndex = items.findIndex(item => item.id === targetId);
  if (targetIndex < 0) { items.splice(sourceIndex, 0, moved); return false; }
  items.splice(targetIndex + (after ? 1 : 0), 0, moved);
  return true;
}

function isExternalFileDrag(event) {
  const transfer = event.dataTransfer;
  return !!transfer && (transfer.files?.length > 0 || Array.from(transfer.types || []).includes("Files"));
}

function uploadKindForFile(file) {
  const mime = String(file?.type || "").toLowerCase();
  if (mime.startsWith("image/")) return "image";
  if (mime.startsWith("audio/")) return "audio";
  if (mime.startsWith("video/")) return "video";
  const extension = String(file?.name || "").split(".").pop()?.toLowerCase() || "";
  if (["png","jpg","jpeg","webp","bmp","gif","tif","tiff"].includes(extension)) return "image";
  if (["mp3","wav","flac","m4a","aac","ogg","opus","wma"].includes(extension)) return "audio";
  if (["mp4","mov","mkv","webm","avi","m4v","mpeg","mpg"].includes(extension)) return "video";
  return null;
}

function forwardWheelEvent(event, canvas, focusedInput = null) {
  const input = focusedInput || event.target?.closest?.("textarea");
  if (input && document.activeElement === input) {
    event.preventDefault();
    event.stopImmediatePropagation();
    const unit = event.deltaMode === 1 ? 18 : event.deltaMode === 2 ? input.clientHeight : 1;
    input.scrollTop += event.deltaY * unit;
    input.scrollLeft += event.deltaX * unit;
    return true;
  }
  // v0.27：提示词框等容器改为内部滚动后，滚轮不能一律吞给画布（否则框内无法滚动）。
  // 从事件目标向上找第一个"真正可滚动"的祖先；时间线视口除外（那里滚轮仍归画布缩放）。
  let el = event.target instanceof Element ? event.target : null;
  while (el && el !== document.body) {
    if (el.matches?.(".m3td-viewport, .m3td-stage")) break;
    try {
      const cs = getComputedStyle(el);
      if ((cs.overflowY === "auto" || cs.overflowY === "scroll") && el.scrollHeight > el.clientHeight + 1) return false;
    } catch (_) { /* ignore */ }
    el = el.parentElement;
  }
  if (!canvas) return false;
  event.preventDefault();
  event.stopPropagation();
  return canvas.dispatchEvent(new WheelEvent("wheel", {
    bubbles:true, cancelable:true, composed:true,
    deltaX:event.deltaX, deltaY:event.deltaY, deltaZ:event.deltaZ, deltaMode:event.deltaMode,
    clientX:event.clientX, clientY:event.clientY, screenX:event.screenX, screenY:event.screenY,
    ctrlKey:event.ctrlKey, shiftKey:event.shiftKey, altKey:event.altKey, metaKey:event.metaKey
  }));
}

// Register before node mounting: Nodes 2.0 can remount nodes and forwards DOM
// wheel events at an ancestor before listeners installed on individual widgets.
window.addEventListener("wheel",event=>{
  const input=document.activeElement;
  if(input?.tagName!=="TEXTAREA")return;
  if(!input.closest(".m3td") && !input.matches("[data-m3td-prompt]") && !input.closest('[node-type="MiniMaxH3TimelineDirector"]'))return;
  const r=input.getBoundingClientRect();
  if(event.clientX<r.left || event.clientX>r.right || event.clientY<r.top || event.clientY>r.bottom)return;
  forwardWheelEvent(event,app.canvas?.canvas,input);
},{capture:true,passive:false});

function emptyState() {
  // v0.44.5：二采默认开启＋BF16 潜空间放大模型＋高清 2 步（用户裁定默认值）
  return { version: 10, fps: 24, globalPrompt:"", secondPass:true, secondPassModel:"minimax_h3_latent_upscaler_3d_bf16.safetensors", secondPassHighSteps:2, enableLora:false, exportMode:"all", engineForce:"comfyui", telaAccel:{enabled:true,spark:true,sparkTopk:0.2,stepCache:"tea",stepCacheThresh:0.22,reuse:true,refCache:"auto",cudaGraph:true}, resolution:{aspectRatio:DEFAULT_ASPECT_RATIO,megapixels:DEFAULT_MEGAPIXELS}, selection: { start: 0, duration: 5 }, videoAudioEnabled: true, videoClips: [], images: [], audios: [], segmentConfig:{count:1,activeIndex:0,mode:"timeline",segments:createWindows([],1,5*24)} };
}

// Tela's native acceleration switches. They are pure runtime optimisations:
// no extra LoRA, and the sampler stays euler.
const TELA_STEP_CACHE_MODES = ["off","tea","taylor","reuse","reuse+tea","reuse+taylor"];
const TELA_REF_CACHE_MODES = ["off","auto","dna"];

function defaultTelaAccel() {
  return { enabled:true, spark:true, sparkTopk:0.2, stepCache:"tea", stepCacheThresh:0.22, reuse:true, refCache:"auto", cudaGraph:true };
}

function normalizeTelaAccel(raw) {
  const base = defaultTelaAccel();
  if (!raw || typeof raw !== "object") return base;
  base.enabled = raw.enabled !== false;
  base.spark = raw.spark !== false;
  base.sparkTopk = clamp(num(raw.sparkTopk, 0.2), 0.01, 1);
  base.stepCache = TELA_STEP_CACHE_MODES.includes(raw.stepCache) ? raw.stepCache : "tea";
  base.stepCacheThresh = clamp(num(raw.stepCacheThresh, 0.22), 0.01, 1);
  base.reuse = raw.reuse !== false;
  base.refCache = TELA_REF_CACHE_MODES.includes(raw.refCache) ? raw.refCache : "auto";
  base.cudaGraph = raw.cudaGraph !== false;
  return base;
}

function normalizedAssetIds(values, validIds) {
  const result=[];
  for(const value of Array.isArray(values)?values:[]){
    const id=String(value);
    if(validIds.has(id)&&!result.includes(id))result.push(id);
  }
  return result;
}

// Mirror the backend _merge_indexed_segment_assets slot merge (AIMixer
// merge_indexed_refs): the segment bin overrides matching slots, all other
// slots keep the independent library. Used only for accurate tag counts.
function mergedAssetIds(allAssets, binIds, limit, skipLocked=false) {
  const usable=skipLocked?allAssets.filter(item=>item.audioMode!=="locked"):allAssets;
  const result=usable.slice(0,limit).map(item=>String(item.id));
  const valid=new Set(usable.map(item=>String(item.id)));
  for(const [slot,raw] of (Array.isArray(binIds)?binIds:[]).entries()){
    if(slot>=limit)break;
    const id=String(raw);
    if(valid.has(id))result[slot]=id;
  }
  return result;
}

// Select-all / clear-all for the per-segment RUN checkbox. Returns how many
// segments actually changed so the caller can skip a redundant sync/render.
function setAllSegmentsRun(segments, run) {
  if(!Array.isArray(segments))return 0;
  let changed=0;
  for(const segment of segments){
    if(!segment)continue;
    if((segment.run!==false)!==run){segment.run=run;changed++;}
  }
  return changed;
}

function normalizeState(raw) {
  const base = emptyState();
  if (!raw || typeof raw !== "object") return base;
  base.globalPrompt = String(raw.globalPrompt || "");
  base.secondPass = raw.secondPass === true;
  base.secondPassModel = String(raw.secondPassModel || "");
  base.secondPassHighSteps = Math.max(1, Math.floor(num(raw.secondPassHighSteps, 4)));
  base.enableLora = raw.enableLora === true;
  base.exportMode = raw.exportMode === "segments" ? "segments" : "all";
  base.engineForce = ["auto","tela","comfyui"].includes(raw.engineForce) ? raw.engineForce : "auto";
  base.telaAccel = normalizeTelaAccel(raw.telaAccel);
  // Resolution selector: prefer the saved selection; otherwise infer from the
  // node's current width/height widgets so an existing workflow keeps its size.
  // ``_explicit`` records whether the workflow actually carried a resolution
  // block, so older workflows (no block) can be backfilled from W/H instead of
  // being silently defaulted to 16:9.
  const rawRes = raw.resolution && typeof raw.resolution === "object" ? raw.resolution : null;
  base.resolution = {
    aspectRatio: normalizeAspectRatioLabel(rawRes?.aspectRatio),
    megapixels: clampMegapixels(rawRes?.megapixels, DEFAULT_MEGAPIXELS),
    _explicit: rawRes != null,
  };
  base.selection.start = Math.max(0, num(raw.selection?.start, 0));
  base.selection.duration = Math.max(5 / 24, num(raw.selection?.duration, 5));
  base.videoAudioEnabled = raw.videoAudioEnabled !== false;
  base.videoClips = Array.isArray(raw.videoClips) ? raw.videoClips.filter(x => x?.file).map(c => ({
    id: c.id || uid(), file: c.file, name: c.name || c.file.split(/[\\/]/).pop(), start: Math.max(0, num(c.start)),
    duration: Math.max(5 / 24, num(c.duration, 5)), trimStart: Math.max(0, num(c.trimStart)),
    sourceDuration: Math.max(0, num(c.sourceDuration, c.duration)), hasAudio: c.hasAudio !== false,
    referenceMode: ["guide","edit","boundary"].includes(c.referenceMode) ? c.referenceMode : "guide",
    referenceWidth: num(c.referenceWidth) > 0 ? alignReferenceDimension(c.referenceWidth) : 0,
    referenceHeight: num(c.referenceHeight) > 0 ? alignReferenceDimension(c.referenceHeight) : 0,
    proxy: c.proxy || "",
    peaks: Array.isArray(c.peaks) ? c.peaks : [],
  })) : [];
  base.images = Array.isArray(raw.images) ? raw.images.filter(x => x?.file).map(a => ({ id:a.id || uid(), ...a })) : [];
  base.audios = Array.isArray(raw.audios) ? raw.audios.filter(x => x?.file).map(a => ({ ...a, id:a.id || uid(), audioMode:a.audioMode==="locked"?"locked":"reference" })) : [];
  const imageIds=new Set(base.images.map(a=>String(a.id))),audioIds=new Set(base.audios.map(a=>String(a.id)));
  const rawConfig=raw.segmentConfig&&typeof raw.segmentConfig==="object"?raw.segmentConfig:{};
  const rawCount=Math.floor(num(rawConfig.count,0));
  const count=clamp(rawCount,1,64);
  const sourceSegments=Array.isArray(rawConfig.segments)?rawConfig.segments:[];
  const migratedFromUnsegmented=rawCount<1;
  const defaultWindows=createWindows([],count,base.selection.duration*24);
  base.segmentConfig={count,activeIndex:clamp(Math.floor(num(rawConfig.activeIndex)),0,count-1),mode:migratedFromUnsegmented||rawConfig.mode==="timeline"?"timeline":"legacy",segments:Array.from({length:count},(_,index)=>{
    const segment=sourceSegments[index]&&typeof sourceSegments[index]==="object"?sourceSegments[index]:{};
    const fallback=defaultWindows[index];
    return {...fallback,...segment,
      images:(migratedFromUnsegmented&&index===0?[...imageIds]:normalizedAssetIds(segment.images,imageIds)).slice(0,MAX_SEGMENT_IMAGES),
      audios:(migratedFromUnsegmented&&index===0?[...audioIds]:normalizedAssetIds(segment.audios,audioIds)).slice(0,MAX_SEGMENT_AUDIOS),
      prompt:String(segment.prompt||""),run:segment.run!==false};
  })};
  return base;
}

function viewURL(relative) {
  const parts = String(relative).replace(/\\/g, "/").split("/");
  const filename = parts.pop();
  const params = new URLSearchParams({ filename, type: "input" });
  if (parts.length) params.set("subfolder", parts.join("/"));
  return api.apiURL(`/view?${params.toString()}`);
}

class TimelineDirectorUI {
  constructor(node, root, widget, brand = "MiniMax H3 Director", isPlanner = true) {
    this.node = node;
    this.root = root;
    this.widget = widget;
    this.brand = brand;
    this.isPlanner = isPlanner;
    this.state = normalizeState(this.readWidget());
    this.zoom = 64;
    this.selectedId = null;
    this.playhead = this.state.selection.start;
    this.drag = null;
    this.snapGuide = null;
    this.generationSecondsWidget = this.node.widgets?.find(w => w.name === "generation_seconds");
    this.widthWidget = this.node.widgets?.find(w => w.name === "width");
    this.heightWidget = this.node.widgets?.find(w => w.name === "height");
    // Backfill the resolution selector from the node's current width/height when
    // the saved state carries no usable selection (older workflows). Done once at
    // construction; afterwards the selector is the source of truth.
    // 2026-12-29: also reconcile STALE blocks (saved megapixels contradicting
    // the node's W/H widgets — e.g. a 0.4 MP preset saved while the node still
    // renders 1280×736) and keep the selector in sync when the user edits
    // width/height by hand.
    this._applyingResolution = false;
    if (this.isPlanner) {
      this._bootstrapResolutionFromWidgets();
      this._bindResolutionWidgets();
    }
    this._syncingGeneration = false;
    this.uploading = false;
    this.proxyRequests = new Map();
    this.previewRAF = 0;
    this.dragRAF = 0;
    this.layoutRAF = 0;
    this.previewClipId = null;
    this.segmentCountDraft = this.state.segmentConfig.count;
    this.activeSegment=this.state.segmentConfig.activeIndex||0;
    this.genSegment=-1; // 1-based segment currently being generated (from backend progress event)
    this.genPreviewActive=false; // true while a generated segment preview occupies the monitor panel
    this.upscalerSelectionRepaired=false;
    this.build();
    if(this.upscalerSelectionRepaired)this.sync(false);
    this.contentResizeObserver = new ResizeObserver(() => this.scheduleNodeHeightSync());
    this.contentResizeObserver.observe(this.root);
    this.bindGenerationWidget();
    this.syncGenerationWidget();
    this.render();
    this.attachGlobalPointerHandlers();
    this.bindExternalFileDrop();
  }

  readWidget() {
    try { return JSON.parse(this.widget?.value || "{}"); } catch (_) { return {}; }
  }

  bindGenerationWidget() {
    const widget = this.generationSecondsWidget;
    if (!widget || widget.__m3tdBound) return;
    const original = widget.callback;
    widget.callback = (...args) => {
      const result = original?.apply(widget, args);
      if (!this._syncingGeneration) {
        const seconds = Math.max(5 / 24, num(widget.value, num(args[0], 5)));
        if(this.hasSegmentWindows()) { this.editActiveWindow("right",this.activeWindow().startFrame+seconds*24); return result; }
        if (Math.abs(seconds - this.state.selection.duration) > 0.0001) {
          this.state.selection.duration = seconds;
          this.sync(false);
          this.render();
        }
      }
      return result;
    };
    widget.__m3tdBound = true;
  }

  syncGenerationWidget() {
    const widget = this.generationSecondsWidget;
    if (!widget) return;
    const seconds = Math.round(this.state.selection.duration * 1000) / 1000;
    if (Math.abs(num(widget.value, seconds) - seconds) < 0.0001) return;
    this._syncingGeneration = true;
    widget.value = seconds;
    try { widget.callback?.(seconds); } finally { this._syncingGeneration = false; }
  }

  // ── Resolution selector ──────────────────────────────────────────────
  // The user picks an aspect preset + megapixel budget (or a custom W×H); we
  // derive width/height and write them back to the node's width/height widgets,
  // which are what the backend actually consumes. The selection itself is
  // persisted in the timeline state so it survives reloads.

  _bootstrapResolutionFromWidgets() {
    const res = this.state.resolution || {};
    const w = num(this.widthWidget?.value, 0);
    const h = num(this.heightWidget?.value, 0);
    const haveWH = w > 0 && h > 0;
    // 2026-12-29: an explicit block is honoured as-is ONLY when it agrees with
    // the node's W/H widgets. The widgets are what the backend actually
    // consumes; on disagreement the widgets win, the block is re-derived, and
    // the repaired state is persisted back into the widget JSON — otherwise the
    // queued graph keeps serializing the stale block (the old early-return made
    // the selector lie about the real output size, e.g. showing 0.4 MP while
    // rendering 1280×736).
    if (res._explicit) {
      if (!haveWH || isCustomAspectRatio(res.aspectRatio)) return;
      const derived = resolutionFromSelector(
        normalizeAspectRatioLabel(res.aspectRatio),
        clampMegapixels(res.megapixels, DEFAULT_MEGAPIXELS),
        MINIMAX_CANVAS_MULTIPLE,
      );
      if (derived
        && Math.round(derived.width) === Math.round(w)
        && Math.round(derived.height) === Math.round(h)) return;
    }
    // Older workflows (no block) get the normalizeState default (16:9 @ 0.4 MP),
    // which may not match the node's stored W/H — backfill from the widgets so
    // the selector reflects the size the workflow will actually render.
    if (haveWH) {
      const label = inferAspectRatioLabel(w, h) || CUSTOM_ASPECT_RATIO;
      this.state.resolution = {
        aspectRatio: label,
        megapixels: isCustomAspectRatio(label)
          ? clampMegapixels(res.megapixels, DEFAULT_MEGAPIXELS)
          : Math.round(clampMegapixels((w * h) / (1024 * 1024), DEFAULT_MEGAPIXELS) * 10) / 10,
        _explicit: true,
      };
      if (this.widget) this.widget.value = JSON.stringify(this.state);
    }
  }

  /** 2026-12-29: keep the resolution selector honest when the user edits the
   *  node's width/height widgets by hand — re-derive the block from the new
   *  W/H instead of letting selector and widgets drift apart. */
  _bindResolutionWidgets() {
    for (const widget of [this.widthWidget, this.heightWidget]) {
      if (!widget || widget.__m3tdResBound) continue;
      const original = widget.callback;
      widget.callback = (...args) => {
        const result = original?.apply(widget, args);
        if (!this._applyingResolution) {
          try { this._syncResolutionFromWidgets(); } catch (_) { /* never break a manual edit */ }
        }
        return result;
      };
      widget.__m3tdResBound = true;
    }
  }

  _syncResolutionFromWidgets() {
    const w = num(this.widthWidget?.value, 0);
    const h = num(this.heightWidget?.value, 0);
    if (!(w > 0 && h > 0)) return;
    const res = this.state.resolution || {};
    const label = inferAspectRatioLabel(w, h) || CUSTOM_ASPECT_RATIO;
    const mp = isCustomAspectRatio(label)
      ? clampMegapixels(res.megapixels, DEFAULT_MEGAPIXELS)
      : Math.round(clampMegapixels((w * h) / (1024 * 1024), DEFAULT_MEGAPIXELS) * 10) / 10;
    this.state.resolution = { aspectRatio: label, megapixels: mp, _explicit: true };
    if (this.widget) this.widget.value = JSON.stringify(this.state);
    this._updateResolutionReadout(w, h, label, mp);
    this.node.setDirtyCanvas?.(true, true);
  }

  _setWidgetValue(widget, value) {
    if (!widget) return;
    widget.value = value;
    widget.callback?.(value);
  }

  /** Write derived width/height to the node widgets + refresh the readout. */
  _applyDerivedResolution(width, height, aspectLabel, mp) {
    // Flag so the bound width/height callbacks don't re-derive the block from
    // the very values we just wrote (the selector stays the source of truth).
    this._applyingResolution = true;
    try {
      this._setWidgetValue(this.widthWidget, width);
      this._setWidgetValue(this.heightWidget, height);
    } finally {
      this._applyingResolution = false;
    }
    this._updateResolutionReadout(width, height, aspectLabel, mp);
    this.node.setDirtyCanvas?.(true, true);
  }

  _updateResolutionReadout(width, height, aspectLabel, mp) {
    const readout = this.root?.querySelector('[data-role="resolution-readout"]');
    if (!readout) return;
    const w = Math.round(num(width, 0));
    const h = Math.round(num(height, 0));
    if (w <= 0 || h <= 0) { readout.textContent = ""; return; }
    readout.textContent = isCustomAspectRatio(aspectLabel)
      ? tr("resolutionCustomApplied", { width: w, height: h })
      : tr("resolutionApplied", { width: w, height: h, aspect: aspectLabel, mp: num(mp, DEFAULT_MEGAPIXELS) });
  }

  /** Apply a preset aspect + megapixels -> derived W/H on the widgets. */
  applyResolutionSelector(aspectRatio = null, megapixels = null) {
    const res = this.state.resolution || {};
    const label = normalizeAspectRatioLabel(aspectRatio ?? res.aspectRatio ?? DEFAULT_ASPECT_RATIO);
    const mp = clampMegapixels(megapixels ?? res.megapixels ?? DEFAULT_MEGAPIXELS);
    this.state.resolution = { aspectRatio: label, megapixels: mp, _explicit: res._explicit === true };
    if (isCustomAspectRatio(label)) {
      // Entering custom mode: keep the current derived size as the custom base.
      const w = snapResolutionDim(num(this.widthWidget?.value, 864), MINIMAX_CANVAS_MULTIPLE);
      const h = snapResolutionDim(num(this.heightWidget?.value, 480), MINIMAX_CANVAS_MULTIPLE);
      this._applyDerivedResolution(w, h, CUSTOM_ASPECT_RATIO, mp);
      return { width: w, height: h, megapixels: mp, aspectRatio: CUSTOM_ASPECT_RATIO };
    }
    const resolved = resolutionFromSelector(label, mp, MINIMAX_CANVAS_MULTIPLE);
    if (!resolved) return null;
    this._applyDerivedResolution(resolved.width, resolved.height, resolved.aspectRatio, resolved.megapixels);
    return resolved;
  }

  /** Apply an explicit custom W×H (snapped to 32). */
  applyCustomResolution(width = null, height = null) {
    const res = this.state.resolution || {};
    const w = snapResolutionDim(width ?? num(this.widthWidget?.value, 864), MINIMAX_CANVAS_MULTIPLE);
    const h = snapResolutionDim(height ?? num(this.heightWidget?.value, 480), MINIMAX_CANVAS_MULTIPLE);
    this.state.resolution = { aspectRatio: CUSTOM_ASPECT_RATIO, megapixels: clampMegapixels(res.megapixels, DEFAULT_MEGAPIXELS), _explicit: res._explicit === true };
    this._applyDerivedResolution(w, h, CUSTOM_ASPECT_RATIO, res.megapixels);
    return { width: w, height: h, aspectRatio: CUSTOM_ASPECT_RATIO };
  }

  /** Show/hide the megapixels vs custom-W×H inputs and sync their values. */
  syncResolutionControls() {
    const res = this.state.resolution || {};
    const isCustom = isCustomAspectRatio(res.aspectRatio);
    const aspectSelect = this.root?.querySelector('[data-field="aspectRatio"]');
    const mpWrap = this.root?.querySelector('[data-role="mp-wrap"]');
    const customWrap = this.root?.querySelector('[data-role="custom-wh-wrap"]');
    const mpInput = this.root?.querySelector('[data-field="megapixels"]');
    const cwInput = this.root?.querySelector('[data-field="customWidth"]');
    const chInput = this.root?.querySelector('[data-field="customHeight"]');
    if (aspectSelect) aspectSelect.value = isCustom ? CUSTOM_ASPECT_RATIO : normalizeAspectRatioLabel(res.aspectRatio);
    if (mpWrap) mpWrap.classList.toggle("hidden", isCustom);
    if (customWrap) customWrap.classList.toggle("visible", isCustom);
    if (mpInput && document.activeElement !== mpInput) mpInput.value = String(clampMegapixels(res.megapixels, DEFAULT_MEGAPIXELS));
    if (cwInput) cwInput.value = String(Math.round(num(this.widthWidget?.value, 864)));
    if (chInput) chInput.value = String(Math.round(num(this.heightWidget?.value, 480)));
    this._updateResolutionReadout(this.widthWidget?.value, this.heightWidget?.value, res.aspectRatio, res.megapixels);
  }

  sync(updateGeneration = true) {
    if(this.hasSegmentWindows())this.selectWindowGeometry();
    if (updateGeneration) this.syncGenerationWidget();
    if (this.widget) {
      this.widget.value = JSON.stringify(this.state);
      this.widget.callback?.(this.widget.value);
    }
    this.node.setDirtyCanvas?.(true, true);
  }

  canvasScale() {
    const rect = this.stage?.getBoundingClientRect();
    return rect ? rect.width / Math.max(1, this.stage.offsetWidth) : 1;
  }

  timeFromClientX(clientX) {
    const rect = this.stage.getBoundingClientRect();
    return clamp((clientX - rect.left) / (this.zoom * this.canvasScale()), 0, this.timelineDuration());
  }

  referencePlan() {
    const start = this.state.selection.start;
    const end = start + this.state.selection.duration;
    const ordered = [...this.state.videoClips].sort((a,b) => a.start - b.start);
    const epsilon = 1 / 24;
    const clipEnd = c => c.start + c.duration;
    const guidePieces = [];
    const videoPieces = [];
    let pairedAudioCount = 0;
    let hasOverlap = false;
    for (const clip of ordered) {
      const overlapStart = Math.max(start, clip.start), overlapEnd = Math.min(end, clipEnd(clip));
      const overlap = overlapEnd - overlapStart;
      if (overlap <= 0) continue;
      hasOverlap = true;
      const guideFrames = Math.max(1, Math.round(overlap * 24));
      const mode = clip.referenceMode || "guide";
      if (mode === "guide") guidePieces.push({clipId:clip.id, frames:guideFrames, mode, hasAudio:this.state.videoAudioEnabled && !!clip.hasAudio});
      else if (mode === "boundary") guidePieces.push({clipId:clip.id, frames:Math.min(2,guideFrames), mode, hasAudio:false});
      // Only the intersection with the cyan generation range is prompt- and
      // H3-addressable.  Unselected source frames never become Video N.
      for (let remaining of [overlap]) while (remaining >= 5/24 && videoPieces.length < 3) {
        const seconds = Math.min(15, remaining);
        const hasAudio = this.state.videoAudioEnabled && !!clip.hasAudio;
        videoPieces.push({clipId: clip.id, seconds, hasAudio, mode});
        if (hasAudio) pairedAudioCount++;
        remaining -= seconds;
      }
    }
    let gapGuideCount = 0;
    if (!hasOverlap) {
      if (ordered.some(c => clipEnd(c) <= start + epsilon)) gapGuideCount++;
      if (ordered.some(c => c.start >= end - epsilon)) gapGuideCount++;
    }
    return {guidePieces, gapGuideCount, videoPieces, pairedAudioCount};
  }

  snapPoints(excludeClipId = null, includeSelection = true) {
    const points = [0];
    for (const clip of this.state.videoClips) {
      if (clip.id === excludeClipId) continue;
      points.push(clip.start, clip.start + clip.duration);
    }
    if (includeSelection) points.push(this.state.selection.start, this.state.selection.start + this.state.selection.duration);
    return [...new Set(points.map(value => Math.max(0, value)))];
  }

  snapValue(value, points) {
    const threshold = 10 / Math.max(24, this.zoom);
    let best = value, distance = threshold + 1, snapAt = null;
    for (const point of points) {
      const current = Math.abs(point - value);
      if (current <= threshold && current < distance) { best = point; distance = current; snapAt = point; }
    }
    return {value: Math.max(0, best), snapAt};
  }

  snapInterval(start, duration, points) {
    const left = this.snapValue(start, points);
    const right = this.snapValue(start + duration, points);
    if (left.snapAt != null && (right.snapAt == null || Math.abs(left.value - start) <= Math.abs(right.value - (start + duration)))) {
      return {start: Math.max(0, left.value), snapAt: left.snapAt};
    }
    if (right.snapAt != null) return {start: Math.max(0, right.value - duration), snapAt: right.snapAt};
    return {start: Math.max(0, start), snapAt: null};
  }

  timelineGaps() {
    const intervals = [...this.state.videoClips]
      .map(c => ({start:c.start, end:c.start + c.duration}))
      .sort((a,b) => a.start - b.start);
    if (intervals.length < 2) return [];
    const merged = [intervals[0]];
    for (const current of intervals.slice(1)) {
      const last = merged[merged.length - 1];
      if (current.start <= last.end + 1/24) last.end = Math.max(last.end, current.end);
      else merged.push({...current});
    }
    const gaps = [];
    for (let i=0; i<merged.length-1; i++) {
      if (merged[i+1].start - merged[i].end >= 5/24) gaps.push({start:merged[i].end, duration:merged[i+1].start-merged[i].end});
    }
    return gaps;
  }

  build() {
    if(this.isPlanner && shouldRepairUpscalerSelection(this.state.secondPassModel)){
      this.state.secondPassModel=preferredH3Upscaler();
      this.upscalerSelectionRepaired=true;
    }
    const upscalerOptions=selfLiftUpscalerModels.length
      ? selfLiftUpscalerModels.map(name=>`<option value="${esc(name)}">${esc(name)}</option>`).join("")
      : `<option value="">${esc(tr("secondPassModelMissing"))}</option>`;
    this.root.className = "m3td";
    this.root.innerHTML = `
      <div class="m3td-head">
        <span class="m3td-brand">${esc(this.brand)}</span>
        <button class="m3td-btn danger" data-action="newProject" title="${esc(tr("newProjectHint"))}">${esc(tr("newProject"))}</button>
        <button class="m3td-btn" data-action="video">${esc(tr("addVideo"))}</button>
        <button class="m3td-btn" data-action="image">${esc(tr("addImage"))}</button>
        <button class="m3td-btn" data-action="audio">${esc(tr("addAudio"))}</button>
        <button class="m3td-btn" data-action="packImport" title="${esc(tr("packImportHint"))}">${esc(tr("packImport"))}</button>
        <button class="m3td-btn" data-action="packExport" title="${esc(tr("packExportHint"))}">${esc(tr("packExport"))}</button>
        <button class="m3td-btn danger" data-action="clearCache">${esc(tr("clearCache"))}</button>
        <button class="m3td-btn" data-action="split">${esc(tr("splitAtPlayhead"))}</button>
        <button class="m3td-btn danger" data-action="deleteSegment">${esc(tr("deleteCurrentSegment"))}</button>
        <button class="m3td-btn" data-action="insertSegmentBefore">${esc(tr("insertBeforeSegment"))}</button>
        ${this.isPlanner?`<label class="m3td-field">${esc(tr("engineForce"))} <select class="m3td-engine-select" data-field="engineForce" title="${esc(tr("engineForceHint"))}"><option value="auto">${esc(tr("engineForceAuto"))}</option><option value="tela">${esc(tr("engineForceTela"))}</option><option value="comfyui">${esc(tr("engineForceComfyUI"))}</option></select></label>`:""}
        ${this.isPlanner?`<span class="m3td-accel-status" data-role="accel-status" title="${esc(this.state.engineForce==="comfyui"?tr("accelAutoComfyHint"):tr("accelAutoTelaHint"))}">${esc(this.state.engineForce==="comfyui"?tr("accelAutoComfy"):tr("accelAutoTela"))}</span>`:""}
        ${this.isPlanner?`<label class="m3td-field" title="${esc(tr("resolutionHint"))}">${esc(tr("resolutionLabel"))} <select class="m3td-resolution-select" data-field="aspectRatio">${RESOLUTION_ASPECTS.map(([label])=>`<option value="${esc(label)}">${esc(label)}</option>`).join("")}<option value="${esc(CUSTOM_ASPECT_RATIO)}">${esc(CUSTOM_ASPECT_RATIO)}</option></select></label>`:""}
        ${this.isPlanner?`<label class="m3td-field m3td-mp-field" data-role="mp-wrap" title="${esc(tr("megapixelsHint"))}">${esc(tr("megapixelsLabel"))} <input data-field="megapixels" type="number" min="${MIN_MEGAPIXELS}" max="${MAX_MEGAPIXELS}" step="0.1" style="width:56px"></label>`:""}
        ${this.isPlanner?`<span class="m3td-field m3td-custom-wh" data-role="custom-wh-wrap">${esc(tr("customWhLabel"))} <input data-field="customWidth" type="number" min="32" max="16384" step="32" style="width:64px"> × <input data-field="customHeight" type="number" min="32" max="16384" step="32" style="width:64px"></span>`:""}
        ${this.isPlanner?`<span class="m3td-resolution-readout" data-role="resolution-readout" title="${esc(tr("resolutionReadoutHint"))}"></span>`:""}
        <span class="m3td-spacer"></span><span class="m3td-status">${esc(tr("ready"))}</span>
        <span class="m3td-engine-lights" data-role="engine-lights"><span class="m3td-engine-label">Tela</span><span class="m3td-engine-light" data-engine="tela" title="Tela"></span><span class="m3td-engine-label">ComfyUI</span><span class="m3td-engine-light" data-engine="comfyui" title="ComfyUI"></span></span>
        <span class="m3td-progress"><i></i></span>
      </div>
      <div class="m3td-settings">
        <label class="m3td-field">${esc(tr("selectionStart"))} <input data-field="selectionStart" type="number" min="0" step="0.04"></label>
        <label class="m3td-field">${esc(tr("selectionEnd"))} <input data-field="selectionEnd" type="number" min="0" step="0.04"></label>
        <label class="m3td-field">${esc(tr("zoom"))} <input data-field="zoom" type="range" min="24" max="180" step="4"></label>
        <button class="m3td-btn" data-action="fit">${esc(tr("fitAll"))}</button>
        <button class="m3td-btn" data-action="fitGap">${esc(tr("matchNearestGap"))}</button>
        <label class="m3td-field">${esc(tr("materialSegments"))} <input data-field="segmentCount" type="number" min="1" max="64" step="1"></label>
        <button class="m3td-btn" data-action="applySegments">${esc(tr("updateSegments"))}</button>
        <label class="m3td-field m3td-guide-field">${esc(tr("guideFrames"))} <select data-field="guideFrames">${GUIDE_FRAME_CHOICES.map(f=>`<option value="${f}" ${f===39?"selected":""}>${f}</option>`).join("")}</select></label>
        <button class="m3td-btn" data-action="guideApplyAll">${esc(tr("guideApplyAll"))}</button>
        <button class="m3td-btn" data-action="guideDisableAll">${esc(tr("guideDisableAll"))}</button>
        ${this.isPlanner?`<label class="m3td-field"><input data-field="secondPass" type="checkbox"> ${esc(tr("secondPass"))}</label>`:""}
        ${this.isPlanner?`<label class="m3td-field">${esc(tr("secondPassModel"))} <select class="m3td-upscaler-select" data-field="secondPassModel">${upscalerOptions}</select></label>`:""}
        ${this.isPlanner?`<label class="m3td-field">${esc(tr("secondPassHighSteps"))} <input data-field="secondPassHighSteps" type="number" min="1" step="1" style="width:4.5em"></label>`:""}
        ${this.isPlanner?`<label class="m3td-field m3td-enable-lora-field" title="${esc(tr("enableLoraHint"))}"><input type="checkbox" data-field="enableLora"> ${esc(tr("enableLora"))}</label>`:""}
      </div>
      <div class="m3td-timeline-shell">
        <div class="m3td-labels"><div class="m3td-track-label">${esc(tr("referenceVideo"))}</div><div class="m3td-track-label audio"><span>${esc(tr("videoAudio"))}</span><button class="m3td-audio-toggle" data-action="videoAudioToggle" type="button">${esc(tr("off"))}</button></div></div>
        <div class="m3td-viewport"><div class="m3td-stage"></div></div>
      </div>
      <div class="m3td-inspector"><span>${esc(tr("noClipSelected"))}</span><span class="m3td-help">${esc(tr("timelineHelp"))}</span></div>
      <div class="m3td-preview">
        <div class="m3td-preview-screen"><video class="m3td-preview-video" muted playsinline preload="metadata"></video><img class="m3td-preview-gen" alt="" style="display:none;width:100%;height:100%;object-fit:contain;background:#000;"><div class="m3td-preview-empty">${esc(tr("previewEmpty"))}</div></div>
        <div class="m3td-preview-side">
          <div class="m3td-preview-title">${esc(tr("previewTitle"))}</div>
          <div class="m3td-preview-time">00:00.00</div>
          <div class="m3td-preview-name"></div>
          <div class="m3td-gen-stage" data-role="gen-stage">
            <div class="m3td-gen-stage-head"><span>${esc(tr("genStageTitle"))}</span><span data-role="stage-seg">${esc(tr("genStageIdle"))}</span></div>
            <div class="m3td-gen-stage-row" data-stage="model_load"><span class="m3td-gen-stage-dot"></span><span class="m3td-gen-stage-name">${esc(tr("stageModelLoad"))}</span><span class="m3td-gen-stage-state">${esc(tr("stagePending"))}</span></div>
            <div class="m3td-gen-stage-row" data-stage="low_sample"><span class="m3td-gen-stage-dot"></span><span class="m3td-gen-stage-name">${esc(tr("stageLowSample"))}</span><span class="m3td-gen-stage-state">${esc(tr("stagePending"))}</span></div>
            <div class="m3td-gen-stage-row" data-stage="high_sample"><span class="m3td-gen-stage-dot"></span><span class="m3td-gen-stage-name">${esc(tr("stageHighSample"))}</span><span class="m3td-gen-stage-state">${esc(tr("stagePending"))}</span></div>
            <div class="m3td-gen-stage-row" data-stage="vae_decode"><span class="m3td-gen-stage-dot"></span><span class="m3td-gen-stage-name">${esc(tr("stageVaeDecode"))}</span><span class="m3td-gen-stage-state">${esc(tr("stagePending"))}</span></div>
          </div>
          <div class="m3td-preview-note">${esc(tr("previewNote"))}</div>
        </div>
        <div class="m3td-preview-final">
          <div class="m3td-final-screen">
            <video class="m3td-final-video" playsinline preload="metadata"></video>
            <div class="m3td-final-empty">${esc(tr("finalVideoEmpty"))}</div>
            <div class="m3td-final-ctl">
              <button type="button" class="m3td-final-ctl-btn" data-action="finalVideoToggle" title="${esc(tr("播放 / 暂停", "Play / Pause"))}">▶</button>
              <span class="m3td-final-time" data-role="final-time">0:00 / 0:00</span>
              <input type="range" class="m3td-final-seek" data-role="final-seek" min="0" max="1000" step="1" value="0" title="${esc(tr("播放进度", "Seek"))}">
              <button type="button" class="m3td-final-ctl-btn" data-action="finalVideoMute" title="${esc(tr("静音 / 取消静音", "Mute / Unmute"))}">🔊</button>
              <input type="range" class="m3td-final-vol" data-role="final-vol" min="0" max="100" step="1" value="100" title="${esc(tr("音量", "Volume"))}">
            </div>
          </div>
          <div class="m3td-final-bar">
            <span class="m3td-final-title">${esc(tr("finalVideoTitle"))}</span>
            <span class="m3td-final-name"></span>
          </div>
        </div>
      </div>
      <div class="m3td-assets">
        <section class="m3td-bin"><div class="m3td-bin-title"><div class="m3td-bin-tools"><label class="m3td-bin-all" title="${esc(tr("selectAllAssets"))}"><input type="checkbox" draggable="false" data-bin-all="images" title="${esc(tr("selectAllAssets"))}"><span class="m3td-bin-count">${esc(tr("independentImages",{count:0}))}</span></label><button type="button" class="m3td-bin-del" data-bin-del="images" disabled title="${esc(tr("deleteSelectedAssets"))}">${esc(tr("deleteSelectedAssets"))}</button></div></div><div class="m3td-bin-list" data-bin="images" title="${esc(tr("dragSortPictures"))}"></div></section>
        <section class="m3td-bin"><div class="m3td-bin-title"><div class="m3td-bin-tools"><label class="m3td-bin-all" title="${esc(tr("selectAllAssets"))}"><input type="checkbox" draggable="false" data-bin-all="audios" title="${esc(tr("selectAllAssets"))}"><span class="m3td-bin-count">${esc(tr("independentAudio",{count:0}))}</span></label><button type="button" class="m3td-bin-del" data-bin-del="audios" disabled title="${esc(tr("deleteSelectedAssets"))}">${esc(tr("deleteSelectedAssets"))}</button></div></div><div class="m3td-bin-list" data-bin="audios" title="${esc(tr("dragSortAudio"))}"></div></section>
      </div>
      <div class="m3td-segments" hidden>
        <div class="m3td-segment-head"><strong>${esc(tr("assignByPrompt"))}</strong><label class="m3td-segment-run m3td-select-all" ><input type="checkbox" data-action="selectAllSegments">${esc(tr("selectAllSegments"))}</label><label class="m3td-field">${esc(tr("exportMode"))} <select class="m3td-export-mode-select" data-field="exportMode"><option value="all">${esc(tr("exportModeAll"))}</option><option value="segments">${esc(tr("exportModeSegments"))}</option></select></label></div>
        <div class="m3td-segment-list"></div>
      </div>
      <div class="m3td-foot"><strong>${esc(tr("promptLabels"))}</strong><span class="m3td-tags"></span></div>
      <input hidden data-upload="video" type="file" accept="video/*" multiple>
      <input hidden data-upload="image" type="file" accept="image/*" multiple>
      <input hidden data-upload="audio" type="file" accept="audio/*" multiple>
      <input hidden data-upload="pack" type="file" accept=".zip,application/zip">
    `;
    this.stage = this.root.querySelector(".m3td-stage");
    this.viewport = this.root.querySelector(".m3td-viewport");
    this.status = this.root.querySelector(".m3td-status");
    this.progress = this.root.querySelector(".m3td-progress i");
    this.engineLights = {
      tela: this.root.querySelector('[data-engine="tela"]'),
      comfyui: this.root.querySelector('[data-engine="comfyui"]'),
    };
    this.inspector = this.root.querySelector(".m3td-inspector");
    this.previewVideo = this.root.querySelector(".m3td-preview-video");
    this.previewGen = this.root.querySelector(".m3td-preview-gen");
    this.previewEmpty = this.root.querySelector(".m3td-preview-empty");
    this.previewTime = this.root.querySelector(".m3td-preview-time");
    this.previewName = this.root.querySelector(".m3td-preview-name");
    this.previewPlay = this.root.querySelector('[data-action="previewPlay"]');
    this.finalVideo = this.root.querySelector(".m3td-final-video");
    this.finalVideoEmpty = this.root.querySelector(".m3td-final-empty");
    this.finalVideoName = this.root.querySelector(".m3td-final-name");
    this.finalToggleBtn = this.root.querySelector('[data-action="finalVideoToggle"]');
    this.finalMuteBtn = this.root.querySelector('[data-action="finalVideoMute"]');
    this.finalSeek = this.root.querySelector('[data-role="final-seek"]');
    this.finalVol = this.root.querySelector('[data-role="final-vol"]');
    this.finalTime = this.root.querySelector('[data-role="final-time"]');
    this.finalVideoUrl = "";
    this.finalSeeking = false;
    this.bindFinalControls();
    this.genStageEl = this.root.querySelector('[data-role="gen-stage"]');
    this.stageSegEl = this.root.querySelector('[data-role="stage-seg"]');
    this.stageRows = this.genStageEl ? Array.from(this.genStageEl.querySelectorAll("[data-stage]")) : [];
    this.resetGenStage();
    this.videoAudioToggle = this.root.querySelector('[data-action="videoAudioToggle"]');
    this.globalPromptInput = this.root.querySelector('[data-global-prompt]');
    if(this.globalPromptInput){
      this.globalPromptInput.value=this.state.globalPrompt;
      this.globalPromptInput.oninput=()=>{this.state.globalPrompt=this.globalPromptInput.value;this.sync();this.renderGlobalPromptState();};
      for(const event of ["pointerdown","keydown","keyup"])this.globalPromptInput.addEventListener(event,e=>e.stopPropagation());
    }
    const newProjectButton=this.root.querySelector('[data-action="newProject"]');
    if(newProjectButton)newProjectButton.onclick=()=>this.newProject();
    this.root.querySelector('[data-action="video"]').onclick = () => this.root.querySelector('[data-upload="video"]').click();
    this.root.querySelector('[data-action="image"]').onclick = () => this.root.querySelector('[data-upload="image"]').click();
    this.root.querySelector('[data-action="audio"]').onclick = () => this.root.querySelector('[data-upload="audio"]').click();
    const packImportButton=this.root.querySelector('[data-action="packImport"]');
    if(packImportButton)packImportButton.onclick=()=>this.root.querySelector('[data-upload="pack"]').click();
    const packExportButton=this.root.querySelector('[data-action="packExport"]');
    if(packExportButton)packExportButton.onclick=()=>this.exportDirectorPack();
    const clearCacheButton=this.root.querySelector('[data-action="clearCache"]');
    if(clearCacheButton)clearCacheButton.onclick=()=>this.clearSegmentCache();
    this.root.querySelector('[data-action="split"]').onclick = () => this.splitSelected();
    this.root.querySelector('[data-action="deleteSegment"]').onclick = () => this.deleteSegment(this.activeSegment||0);
    this.root.querySelector('[data-action="insertSegmentBefore"]').onclick = () => this.insertSegment({before: this.activeSegment||0});
    this.root.querySelector('[data-action="fit"]').onclick = () => this.fitTimeline();
    this.root.querySelector('[data-action="fitGap"]').onclick = () => this.fitSelectionToNearestGap();
    this.root.querySelector('[data-action="applySegments"]').onclick = () => this.applySegmentCount();
    this.root.querySelector('[data-action="guideApplyAll"]').onclick = () => this.applyGuideToAll();
    this.root.querySelector('[data-action="guideDisableAll"]').onclick = () => this.applyGuideToAll(true);
    this.videoAudioToggle.onclick = event => {
      event.stopPropagation();
      this.state.videoAudioEnabled = !this.state.videoAudioEnabled;
      this.sync(); this.render();
      this.setStatus(tr(this.state.videoAudioEnabled ? "audioReferenceOn" : "audioReferenceOff"));
    };
    this.previewVideo.ontimeupdate = () => this.followPreviewPlayback();
    for (const input of this.root.querySelectorAll("[data-upload]")) {
      if(input.dataset.upload==="pack")continue;
      input.onchange = async () => {
        const files = Array.from(input.files || []);
        input.value = "";
        for (const file of files) await this.addFile(input.dataset.upload, file);
      };
    }
    const packInput=this.root.querySelector('[data-upload="pack"]');
    if(packInput)packInput.onchange=async()=>{
      const file=Array.from(packInput.files||[])[0];
      packInput.value="";
      if(file)await this.importDirectorPack(file);
    };
    const startInput = this.root.querySelector('[data-field="selectionStart"]');
    const durInput = this.root.querySelector('[data-field="selectionEnd"]');
    const zoomInput = this.root.querySelector('[data-field="zoom"]');
    const segmentCountInput = this.root.querySelector('[data-field="segmentCount"]');
    const secondPassInput = this.root.querySelector('[data-field="secondPass"]');
    const secondPassModelInput = this.root.querySelector('[data-field="secondPassModel"]');
    const secondPassHighStepsInput = this.root.querySelector('[data-field="secondPassHighSteps"]');
    const enableLoraInput = this.root.querySelector('[data-field="enableLora"]');
    const exportModeSelect = this.root.querySelector('[data-field="exportMode"]');
    const engineForceSelect = this.root.querySelector('[data-field="engineForce"]');
    const aspectSelect = this.root.querySelector('[data-field="aspectRatio"]');
    const mpInput = this.root.querySelector('[data-field="megapixels"]');
    const customWidthInput = this.root.querySelector('[data-field="customWidth"]');
    const customHeightInput = this.root.querySelector('[data-field="customHeight"]');
    this.root.addEventListener("input", event => {
      if(this.hasSegmentWindows()&&(event.target===startInput||event.target===durInput))return;
      if (event.target === startInput) {
        this.state.selection.start = Math.max(0, num(startInput.value));
        this.playhead = this.state.selection.start;
        this.sync();
      } else if (event.target === durInput) {
        // The field shows the selection END (start + duration); store as duration.
        this.state.selection.duration = Math.max(5/24, num(durInput.value, 5) - this.state.selection.start);
        this.sync();
      } else if (event.target === segmentCountInput) {
        this.segmentCountDraft=clamp(Math.floor(num(segmentCountInput.value,1)),1,64);
      } else if (secondPassInput && event.target === secondPassInput) {
        this.state.secondPass=secondPassInput.checked;
        this.sync(false);
        this.render();
        this.setStatus(tr(this.state.secondPass?"secondPassOn":"secondPassOff"));
      } else if (secondPassModelInput && event.target === secondPassModelInput) {
        this.state.secondPassModel=secondPassModelInput.value;
        this.sync(false);
        this.setStatus(tr("secondPassModelChanged",{model:this.state.secondPassModel}));
      } else if (secondPassHighStepsInput && event.target === secondPassHighStepsInput) {
        this.state.secondPassHighSteps=Math.max(1,Math.floor(num(secondPassHighStepsInput.value,4)));
        this.sync(false);
        this.setStatus(tr("secondPassHighStepsChanged",{steps:this.state.secondPassHighSteps}));
      } else if (enableLoraInput && event.target === enableLoraInput) {
        this.state.enableLora=enableLoraInput.checked;
        this.sync(false);
        this.setStatus(tr(this.state.enableLora ? "enableLoraOn" : "enableLoraOff"));
      } else if (exportModeSelect && event.target === exportModeSelect) {
        this.state.exportMode = exportModeSelect.value === "segments" ? "segments" : "all";
        this.sync(false);
        this.setStatus(tr(this.state.exportMode === "segments" ? "exportModeSegmentsOn" : "exportModeAllOn"));
      } else if (engineForceSelect && event.target === engineForceSelect) {
        this.state.engineForce = ["auto","tela","comfyui"].includes(engineForceSelect.value) ? engineForceSelect.value : "auto";
        this.sync(false);
        this.setStatus(tr("accelEngineHint",{engine:tr("engineForce"+(this.state.engineForce[0].toUpperCase()+this.state.engineForce.slice(1)))}));
      } else if (mpInput && event.target === mpInput) {
        // Live megapixel typing: only apply complete values; incomplete drafts
        // ("0", "0.") are left alone so the field is not snapped back mid-typing.
        const parsed = parseMegapixelsInput(mpInput.value);
        if (parsed != null) {
          this.state.resolution = this.state.resolution || {};
          this.state.resolution.megapixels = parsed;
          if (isCustomAspectRatio(this.state.resolution.aspectRatio)) {
            this.state.resolution.megapixels = parsed;
          } else {
            this.applyResolutionSelector(null, parsed);
          }
          this.sync(false);
        }
      } else if ((customWidthInput && event.target === customWidthInput) || (customHeightInput && event.target === customHeightInput)) {
        this.applyCustomResolution(
          customWidthInput ? num(customWidthInput.value, num(this.widthWidget?.value, 864)) : null,
          customHeightInput ? num(customHeightInput.value, num(this.heightWidget?.value, 480)) : null,
        );
        this.sync(false);
      }
    });
    // Aspect dropdown: switching presets recomputes W/H; switching to custom keeps
    // the current derived size as the custom base.
    if (aspectSelect) {
      aspectSelect.onchange = () => {
        const value = aspectSelect.value;
        if (isCustomAspectRatio(value)) {
          this.applyCustomResolution(num(this.widthWidget?.value, 864), num(this.heightWidget?.value, 480));
        } else {
          this.applyResolutionSelector(value, null);
        }
        this.sync(false);
        this.render();
        const res = this.state.resolution || {};
        this.setStatus(isCustomAspectRatio(res.aspectRatio)
          ? tr("resolutionCustomApplied", { width: Math.round(num(this.widthWidget?.value, 0)), height: Math.round(num(this.heightWidget?.value, 0)) })
          : tr("resolutionApplied", { width: Math.round(num(this.widthWidget?.value, 0)), height: Math.round(num(this.heightWidget?.value, 0)), aspect: res.aspectRatio, mp: num(res.megapixels, DEFAULT_MEGAPIXELS) }));
      };
    }
    // Megapixel field: clamp/restore on blur or Enter (handles incomplete drafts).
    if (mpInput) {
      const commitMp = () => {
        const parsed = parseMegapixelsInput(mpInput.value);
        const restored = clampMegapixels(parsed ?? this.state.resolution?.megapixels ?? DEFAULT_MEGAPIXELS);
        mpInput.value = String(restored);
        this.state.resolution = this.state.resolution || {};
        this.state.resolution.megapixels = restored;
        if (!isCustomAspectRatio(this.state.resolution.aspectRatio)) this.applyResolutionSelector(null, restored);
        this.sync(false);
        this.render();
      };
      mpInput.onchange = commitMp;
      mpInput.onblur = commitMp;
      mpInput.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") commitMp(); };
    }
    // Custom W/H fields: commit on change/blur (snap to 32).
    for (const field of [customWidthInput, customHeightInput]) {
      if (!field) continue;
      const commitCustom = () => {
        this.applyCustomResolution(
          num(customWidthInput?.value, num(this.widthWidget?.value, 864)),
          num(customHeightInput?.value, num(this.heightWidget?.value, 480)),
        );
        this.sync(false);
        this.render();
      };
      field.onchange = commitCustom;
      field.onblur = commitCustom;
      field.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") commitCustom(); };
    }
    startInput.onchange = () => {if(this.hasSegmentWindows())this.editActiveWindow("move",num(startInput.value)*24);else this.render();};
    // durInput holds the selection END (seconds); convert back to a duration.
    durInput.onchange = () => {
      const duration = Math.max(5/24, num(durInput.value, 5) - this.state.selection.start);
      if(this.hasSegmentWindows()) this.editActiveWindow("right", this.activeWindow().startFrame + duration*24);
      else this.render();
    };
    zoomInput.oninput = () => { this.zoom = num(zoomInput.value, 64); this.renderTimeline(); };
    this.timelinePointerDown = e => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      const target = e.target instanceof Element ? e.target : null;
      // Seam guidance chip: let its click toggle the flag; never start a drag.
      if(target?.closest("[data-cont-joint]"))return;
      const windowPart=target?.closest("[data-window] [data-edge]");
      if(windowPart){
        const windowIndex=num(windowPart.closest("[data-window]").dataset.window);
        this.activeSegment=windowIndex;
        this.selectWindowGeometry();this.renderSegments();
        this.beginSelectionDrag(e,windowPart.dataset.edge||"right");return;
      }
      const windowBody=target?.closest("[data-window]");
      if(windowBody){
        const windowIndex=num(windowBody.dataset.window);
        this.activeSegment=windowIndex;
        this.selectWindowGeometry();this.renderSegments();
        this.beginSegmentReorderDrag(e,windowIndex);return;
      }
      const clipElement = target?.closest(".m3td-clip");
      if (clipElement && this.stage.contains(clipElement)) {
        const clip = this.state.videoClips.find(item => String(item.id) === clipElement.dataset.id);
        this.beginClipDrag(e, clip, target?.closest("[data-edge]")?.dataset.edge || "move");
        return;
      }
      const selectionPart = target?.closest(".m3td-selection [data-edge]");
      if (selectionPart && this.stage.contains(selectionPart)) {
        this.beginSelectionDrag(e, selectionPart.dataset.edge || "move");
        return;
      }
      if (target?.closest(".m3td-playhead")) {
        this.beginPlayheadDrag(e);
        return;
      }
      const stageRect = this.stage.getBoundingClientRect();
      const stageScale = stageRect.width / Math.max(1, this.stage.offsetWidth);
      const localY = (e.clientY - stageRect.top) / Math.max(.0001, stageScale);
      const time = this.timeFromClientX(e.clientX);
      const selection = this.state.selection;
      if (localY >= 26 && localY <= 170 && time >= selection.start && time <= selection.start + selection.duration) {
        this.beginSelectionDrag(e, "move");
        return;
      }
      this.beginPlayheadDrag(e);
    };
    // Nodes 2.0 wraps DOM widgets with its own canvas gestures. Capture the
    // press on the timeline so the editing gesture cannot be swallowed.
    this.stage.addEventListener("pointerdown", this.timelinePointerDown, true);
    this.viewport.addEventListener("dblclick", e => {
      if(this.hasSegmentWindows())return;
      if (e.target.closest(".m3td-clip")) return;
      this.fitSelectionToGapAt(this.timeFromClientX(e.clientX));
    });
    this.forwardWheel = event => forwardWheelEvent(event, app.canvas?.canvas);
    this.root.addEventListener("wheel", this.forwardWheel, {passive:false,capture:true});
  }

  bindExternalFileDrop() {
    const stopComfyDrop = event => {
      if (!isExternalFileDrag(event)) return false;
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      return true;
    };
    const showDropTarget = event => {
      if (!stopComfyDrop(event)) return;
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      this.root.dataset.dropLabel = tr("externalDrop");
      this.root.classList.add("external-file-drag");
    };
    const hideDropTarget = event => {
      if (!isExternalFileDrag(event)) return;
      if (event.relatedTarget && this.root.contains(event.relatedTarget)) return;
      stopComfyDrop(event);
      this.root.classList.remove("external-file-drag");
    };
    const receiveFiles = async event => {
      if (!isExternalFileDrag(event)) return;
      const files = Array.from(event.dataTransfer?.files || []);
      stopComfyDrop(event);
      this.root.classList.remove("external-file-drag");
      if (this.uploading) { this.setStatus(tr("uploadBusy")); return; }
      const supported = files.map(file => ({file, kind:uploadKindForFile(file)})).filter(item => item.kind);
      const rejected = files.length - supported.length;
      if (!supported.length) { this.setStatus(tr("unsupportedFile")); return; }
      for (const item of supported) await this.addFile(item.kind, item.file);
      if (rejected) this.setStatus(tr("importedSome", {accepted:supported.length,rejected}));
    };
    this.externalDropHandlers = {showDropTarget, hideDropTarget, receiveFiles};
    this.root.addEventListener("dragenter", showDropTarget, true);
    this.root.addEventListener("dragover", showDropTarget, true);
    this.root.addEventListener("dragleave", hideDropTarget, true);
    this.root.addEventListener("drop", receiveFiles, true);
  }

  // (The per-switch input handler was removed together with the panel; the
  // engine selector alone drives acceleration now.)

  // The panel is hidden: acceleration follows the engine selector automatically.
  // Show which profile the current engine choice maps to so the user can see
  // what will happen without a wall of switches.
  renderTelaAccel() {
    const badge = this.root.querySelector('[data-role="accel-status"]');
    if (!badge) return;
    const engine = this.state.engineForce || "auto";
    const key = engine === "comfyui" ? "accelAutoComfy" : "accelAutoTela";
    badge.textContent = tr(key);
    badge.title = tr(engine === "comfyui" ? "accelAutoComfyHint" : "accelAutoTelaHint");
  }

  timelineDuration() {    let end = this.state.selection.start + this.state.selection.duration;
    if(this.hasSegmentWindows())end=Math.max(end,this.state.segmentConfig.segments.at(-1).endFrame/24);
    for (const clip of this.state.videoClips) end = Math.max(end, clip.start + clip.duration);
    return Math.max(10, end + 1);
  }

  render() {
    if(this.hasSegmentWindows())this.selectWindowGeometry();
    this.root.querySelector('[data-action="fitGap"]').disabled=this.hasSegmentWindows();
    this.root.querySelector('[data-field="selectionStart"]').value = this.state.selection.start.toFixed(2);
    const secondPassInput=this.root.querySelector('[data-field="secondPass"]');
    if(secondPassInput)secondPassInput.checked = this.state.secondPass === true;
    const secondPassModelInput=this.root.querySelector('[data-field="secondPassModel"]');
    if(secondPassModelInput){
      secondPassModelInput.value=this.state.secondPassModel;
      secondPassModelInput.disabled=!this.state.secondPass||!selfLiftUpscalerModels.length;
    }
    const secondPassHighStepsInput=this.root.querySelector('[data-field="secondPassHighSteps"]');
    if(secondPassHighStepsInput){
      secondPassHighStepsInput.value=this.state.secondPassHighSteps;
      secondPassHighStepsInput.disabled=!this.state.secondPass;
    }
    const enableLoraInput=this.root.querySelector('[data-field="enableLora"]');
    if(enableLoraInput)enableLoraInput.checked=this.state.enableLora===true;
    const exportModeSelect=this.root.querySelector('[data-field="exportMode"]');
    if(exportModeSelect)exportModeSelect.value=this.state.exportMode==="segments"?"segments":"all";
    const engineForceSelect=this.root.querySelector('[data-field="engineForce"]');
    if(engineForceSelect)engineForceSelect.value=["auto","tela","comfyui"].includes(this.state.engineForce)?this.state.engineForce:"auto";
    this.renderTelaAccel();
    this.syncResolutionControls();
    this.root.querySelector('[data-field="selectionEnd"]').value = (this.state.selection.start + this.state.selection.duration).toFixed(2);
    this.root.querySelector('[data-field="zoom"]').value = this.zoom;
    this.root.querySelector('[data-field="segmentCount"]').value = this.segmentCountDraft;
    this.renderGlobalPromptState();
    if (this.videoAudioToggle) {
      this.videoAudioToggle.textContent = tr(this.state.videoAudioEnabled ? "off" : "on");
      this.videoAudioToggle.classList.toggle("off", !this.state.videoAudioEnabled);
      this.videoAudioToggle.title = tr(this.state.videoAudioEnabled ? "disableVideoAudio" : "enableVideoAudio");
      this.videoAudioToggle.setAttribute("aria-pressed", String(this.state.videoAudioEnabled));
    }
    this.renderTimeline();
    this.renderInspector();
    this.renderAssets();
    this.renderSegments();
    this.renderTags();
    this.scheduleNodeHeightSync();
  }

  segmentPromptMode() {
    return (this.state.segmentConfig?.segments||[]).some(segment=>String(segment.prompt||"").trim());
  }

  renderGlobalPromptState() {
    if(!this.globalPromptInput)return;
    if(document.activeElement!==this.globalPromptInput)this.globalPromptInput.value=this.state.globalPrompt;
    const inactive=this.segmentPromptMode();
    const section=this.globalPromptInput.closest(".m3td-global-prompt");
    section?.classList.toggle("inactive",inactive);
    const hint=section?.querySelector("[data-global-prompt-hint]");
    if(hint)hint.textContent=tr(inactive?"globalPromptInactive":"globalPromptHint");
  }

  requiredDirectorHeight() {
    const foot = this.root.querySelector(".m3td-foot");
    if (!foot) return DIRECTOR_HEIGHT;
    const contentHeight = Math.ceil(foot.offsetTop + foot.offsetHeight + 2);
    return Math.max(DIRECTOR_HEIGHT, contentHeight);
  }

  scheduleNodeHeightSync() {
    // 独立软件模式下面板不在节点里，节点高度无需跟随面板。
    if (this.root?.classList?.contains("m3td-standalone")) return;
    cancelAnimationFrame(this.layoutRAF);
    this.layoutRAF = requestAnimationFrame(() => {
      this.node.__m3tdSyncPrompt?.();
      const desiredHeight = this.requiredDirectorHeight();
      if (this.directorWidget) this.directorWidget.__m3tdHeight = desiredHeight;
      const widgetHost = this.root.closest?.(".dom-widget") || this.root.parentElement;
      // 独立工作台里面板已被搬进 .xnd-main（主区），此时 parentElement 是主容器而不是
      // 节点宿主 —— 把节点宽度钉上去会把整个工作台压成一条、右侧留大片空白。
      // 只有真正的 .dom-widget 宿主才做尺寸钉定。
      const inStandalone = !!widgetHost?.closest?.("#xnd-shell");
      if (widgetHost && !inStandalone) {
        widgetHost.classList.add("m3td-widget-host");
        // The frontend can leave a stale inline `width` on the .dom-widget host
        // (observed 321px, captured before the node reached its real width) and
        // keeps re-applying it on every layout pass, which leaves the right side
        // of the node uncovered. It never manages min-width, so pin the width
        // through min-width to match the widget's own computeSize().
        const hostWidth = Math.max(100, (Number(this.node.size?.[0]) || 860) - 20);
        widgetHost.style.setProperty("width", `${hostWidth}px`, "important");
        widgetHost.style.setProperty("min-width", `${hostWidth}px`, "important");
        widgetHost.style.setProperty("height", `${desiredHeight}px`, "important");
        widgetHost.style.setProperty("min-height", `${desiredHeight}px`, "important");
        widgetHost.style.setProperty("max-height", "none", "important");
        widgetHost.style.setProperty("overflow", "visible", "important");
      }
      const computed = this.node.computeSize?.();
      const currentWidth = this.node.size?.[0] || computed?.[0] || 860;
      const currentHeight = this.node.size?.[1] || 0;
      const computedHeight = Number(computed?.[1]) || 0;
      // Do not clamp the node back to its previous minimum while the user is
      // dragging a resize handle. onResize converts the vertical delta into
      // prompt height; after release, the normal layout minimum is recomputed.
      if(this.node.__m3tdIsResizing){
        this.node.setDirtyCanvas?.(true,true);
        return;
      }
      const chromeCandidate = computedHeight - desiredHeight;
      if (chromeCandidate >= 36 && chromeCandidate <= 600) {
        this.node.__m3tdChromeHeight = chromeCandidate;
      }
      const chromeHeight = Number(this.node.__m3tdChromeHeight) || 120;
      const minimumHeight = Math.ceil(Math.max(computedHeight, desiredHeight + chromeHeight));
      if (Math.abs(currentHeight - minimumHeight) > 1) {
        this.node.__m3tdApplyingLayout = true;
        try { this.node.setSize?.([currentWidth, minimumHeight]); }
        finally { this.node.__m3tdApplyingLayout = false; }
      }
      this.node.__m3tdLastLayoutHeight = this.node.size?.[1];
      this.node.setDirtyCanvas?.(true, true);
    });
  }

  renderTimeline() {
    const duration = this.timelineDuration();
    const plan = this.referencePlan();
    const width = Math.max(this.viewport?.clientWidth || 500, Math.ceil(duration * this.zoom));
    this.stage.style.width = `${width}px`;
    let html = '<div class="m3td-ruler">';
    const tickStep = this.zoom >= 100 ? .5 : this.zoom >= 48 ? 1 : 2;
    for (let t = 0; t <= duration; t += tickStep) {
      const major = Math.abs(t - Math.round(t)) < .001;
      html += `<i class="m3td-tick ${major ? "major" : ""}" style="left:${t*this.zoom}px">${major ? `<span>${t.toFixed(0)}s</span>` : ""}</i>`;
    }
    html += '</div><div class="m3td-track">';
    for (const clip of this.state.videoClips) html += this.clipHTML(clip, plan);
    html += `</div><div class="m3td-track audio ${this.state.videoAudioEnabled ? "" : "muted"}">`;
    for (const clip of this.state.videoClips) if (clip.hasAudio) html += this.audioClipHTML(clip);
    html += '</div>';
    const windows=this.hasSegmentWindows()?this.state.segmentConfig.segments.map((s,i)=>({start:s.startFrame/24,duration:(s.endFrame-s.startFrame)/24,index:i})):[this.state.selection];
    for(const sel of windows){
      const segmented=sel.index!=null, active=!segmented||sel.index===(this.activeSegment||0);
      const genRunning=segmented&&(sel.index+1)===this.genSegment;
      // Body = reorder handle (mixer style); only the two edges resize duration.
      html += `<div class="m3td-selection ${segmented?"m3td-window":""} ${active?"active":""} ${genRunning?"gen-running":""}" ${segmented?`data-window="${sel.index}"`:""} data-role="selection" style="left:${sel.start*this.zoom}px;width:${Math.max(8,sel.duration*this.zoom)}px;${segmented?`border-color:hsl(${this._segHue(sel.index)} 75% 55%);z-index:${genRunning?10:(active?7:4)};`:""}"><b class="m3td-sel-move" ${segmented?"":"data-edge=\"move\""}>${segmented?esc(tr("segmentBodyDrag",{index:sel.index+1})):esc(tr("moveGenerationRegion"))}</b><i class="m3td-sel-handle left" data-edge="left" title="${esc(tr("adjustGenerationStart"))}"></i><i class="m3td-sel-handle right" data-edge="right" title="${esc(tr("adjustGenerationEnd"))}"></i></div>`;
    }
    // Seam guidance chips (mixer-style): one per joint, owned by the segment on
    // its right. Shows the selected frame window; clicking opens a per-segment
    // menu with 关闭 / 1 / 5 / 22 / 39 / 56 so a single seam can be set directly.
    if(this.hasSegmentWindows()){
      const segs=this.state.segmentConfig.segments;
      for(let i=1;i<segs.length;i++){
        const on=wantsGuide(segs[i],i), frames=guideFramesFor(segs[i]), x=segs[i-1].endFrame/24*this.zoom;
        html += `<button type="button" class="m3td-cont-joint ${on?"on":""}" data-cont-joint="${i}" style="left:${x}px" title="${esc(tr("contJointHelp",{index:i+1}))}" aria-label="${esc(tr("contJointHelp",{index:i+1}))}">${on?frames:"↔"}</button>`;
      }
    }
    html += `<div class="m3td-snap-guide" style="left:${(this.snapGuide ?? 0)*this.zoom}px;${this.snapGuide == null ? "display:none" : ""}"></div>`;
    html += `<div class="m3td-playhead" data-role="playhead" title="${esc(tr("movePlayhead"))}" style="left:${this.playhead*this.zoom}px"></div>`;
    this.stage.innerHTML = html;
    for(const chip of this.stage.querySelectorAll("[data-cont-joint]")){
      chip.addEventListener("pointerdown",e=>e.stopPropagation());
      chip.onclick=e=>{e.stopPropagation();this.openGuideMenu(num(chip.dataset.contJoint),chip);};
    }
    for (const el of this.stage.querySelectorAll(".m3td-clip")) {
      const clip = this.state.videoClips.find(c => c.id === el.dataset.id);
      const video = el.querySelector("video");
      if (video && clip) video.addEventListener("loadedmetadata", () => { try { video.currentTime = Math.min(clip.trimStart + .05, Math.max(0, video.duration-.05)); } catch (_) {} }, {once:true});
    }
    this.drawWaveforms();
    this.schedulePreviewUpdate();
  }

  clipHTML(clip, plan) {
    const left = clip.start * this.zoom, width = Math.max(10, clip.duration * this.zoom);
    const videoIndex = plan.videoPieces.findIndex(piece => piece.clipId === clip.id);
    const guide = plan.guidePieces.find(piece => piece.clipId === clip.id);
    const mode = clip.referenceMode || "guide";
    const modeTag = guide ? `<span class="m3td-clip-ref ${mode === "boundary" ? "boundary" : "guide"}">${mode === "boundary" ? `EDGE ${esc(tr("frames",{count:guide.frames}))}` : `GUIDE ${esc(tr("frames",{count:guide.frames}))}`}</span>` : (mode === "edit" && videoIndex >= 0 ? `<span class="m3td-clip-ref edit">${esc(tr("editable"))}</span>` : "");
    const refTag = `${videoIndex >= 0 ? `<span class="m3td-clip-ref">&lt;Video ${videoIndex+1}&gt;</span>` : ""}${modeTag}`;
    return `<div class="m3td-clip ${clip.id === this.selectedId ? "selected" : ""}" data-id="${esc(clip.id)}" style="left:${left}px;width:${width}px">
      <video muted preload="metadata" src="${esc(viewURL(clip.file))}"></video><div class="m3td-clip-shade"></div>
      <i class="m3td-handle left" data-edge="left"></i><i class="m3td-handle right" data-edge="right"></i>
      <span class="m3td-clip-name">${esc(clip.name)}</span>${refTag}<span class="m3td-clip-meta">${esc(tr("clipMeta",{duration:clip.duration.toFixed(2),source:clip.trimStart.toFixed(2)}))}</span></div>`;
  }

  audioClipHTML(clip) {
    return `<div class="m3td-audio-clip" style="left:${clip.start*this.zoom}px;width:${Math.max(10,clip.duration*this.zoom)}px"><canvas class="m3td-wave" data-wave="${esc(clip.id)}"></canvas></div>`;
  }

  drawWaveforms() {
    for (const canvas of this.stage.querySelectorAll("canvas[data-wave]")) {
      const clip = this.state.videoClips.find(c => c.id === canvas.dataset.wave);
      const rect = canvas.getBoundingClientRect();
      canvas.width = Math.max(1, Math.floor(rect.width * devicePixelRatio)); canvas.height = Math.max(1, Math.floor(rect.height * devicePixelRatio));
      const ctx = canvas.getContext("2d"); ctx.scale(devicePixelRatio, devicePixelRatio); ctx.strokeStyle = "#e3ae58"; ctx.globalAlpha=.8;
      const peaks = clip?.peaks?.length ? clip.peaks : Array.from({length:80}, (_,i) => .18 + Math.abs(Math.sin(i*.47))*.22);
      const h = rect.height, w = rect.width; ctx.beginPath();
      for (let x=0; x<w; x+=2) { const p=peaks[Math.min(peaks.length-1,Math.floor(x/w*peaks.length))]||0; ctx.moveTo(x,h/2-p*h*.45); ctx.lineTo(x,h/2+p*h*.45); }
      ctx.stroke();
    }
  }

  clipAtPlayhead() {
    const epsilon = 1 / 48;
    const matches = this.state.videoClips.filter(clip =>
      this.playhead >= clip.start - epsilon && this.playhead <= clip.start + clip.duration + epsilon
    );
    return matches.find(clip => clip.id === this.selectedId) || matches[matches.length - 1] || null;
  }

  previewSourceTime(clip) {
    return clamp(clip.trimStart + this.playhead - clip.start, clip.trimStart, clip.trimStart + clip.duration);
  }

  formatPreviewTime(seconds) {
    const safe = Math.max(0, num(seconds));
    const minutes = Math.floor(safe / 60);
    const rest = safe - minutes * 60;
    return `${String(minutes).padStart(2,"0")}:${rest.toFixed(2).padStart(5,"0")}`;
  }

  schedulePreviewUpdate(forceSeek = false) {
    cancelAnimationFrame(this.previewRAF);
    this.previewRAF = requestAnimationFrame(() => this.updatePreview(forceSeek));
  }

  async ensurePreviewProxy(clip) {
    if (clip.proxy) return clip.proxy;
    if (this.proxyRequests.has(clip.id)) return this.proxyRequests.get(clip.id);
    const request = (async () => {
      this.previewEmpty.textContent = tr("proxyGenerating");
      this.setStatus(tr("proxyGeneratingStatus",{name:clip.name}));
      const response = await api.fetchApi("/minimax_h3_timeline/preview_proxy", {
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({filename:clip.file}),
      });
      const payload = await responseJSON(response);
      if (!response.ok || payload.error) throw new Error(payload.error || `HTTP ${response.status}`);
      clip.proxy = payload.proxy;
      this.sync();
      this.setStatus(tr("proxyReady",{name:clip.name}));
      return clip.proxy;
    })().catch(error => {
      console.error("[xiaoneng_director] preview proxy", error);
      this.previewEmpty.textContent = tr("proxyFailed",{error:error.message});
      this.setStatus(tr("previewFailed",{error:error.message}));
      throw error;
    }).finally(() => this.proxyRequests.delete(clip.id));
    this.proxyRequests.set(clip.id, request);
    return request;
  }

  async updatePreview(forceSeek = false) {
    // 生成预览占用监看面板期间，源视频预览让位，避免播放头移动覆盖生成画面。
    if (this.genPreviewActive) return;
    const clip = this.clipAtPlayhead();
    if (!clip) {
      this.previewVideo.pause();
      this.previewVideo.style.display = "none";
      this.previewEmpty.style.display = "block";
      this.previewEmpty.textContent = tr("noClipAtPlayhead");
      this.previewName.textContent = "";
      this.previewTime.textContent = this.formatPreviewTime(this.playhead);
      this.previewClipId = null;
      return;
    }
    const sourceTime = this.previewSourceTime(clip);
    this.previewTime.textContent = tr("timelineAndSourceTime",{timeline:this.formatPreviewTime(this.playhead),source:this.formatPreviewTime(sourceTime)});
    this.previewName.textContent = clip.name;
    if (!clip.proxy) {
      this.previewVideo.style.display = "none";
      this.previewEmpty.style.display = "block";
      this.ensurePreviewProxy(clip).then(() => this.schedulePreviewUpdate(true)).catch(() => {});
      return;
    }
    const proxyURL = viewURL(clip.proxy);
    if (this.previewVideo.dataset.proxy !== clip.proxy) {
      this.previewVideo.pause();
      this.previewVideo.dataset.proxy = clip.proxy;
      this.previewVideo.src = proxyURL;
      this.previewVideo.load();
      this.previewClipId = clip.id;
      forceSeek = true;
    }
    if (this.previewClipId !== clip.id) forceSeek = true;
    this.previewClipId = clip.id;
    this.previewVideo.style.display = "block";
    this.previewEmpty.style.display = "none";
    if (forceSeek || this.previewVideo.paused) {
      const seek = () => {
        if (Number.isFinite(this.previewVideo.duration)) {
          this.previewVideo.currentTime = clamp(sourceTime, 0, Math.max(0, this.previewVideo.duration - .01));
        }
      };
      if (this.previewVideo.readyState >= 1) seek();
      else this.previewVideo.addEventListener("loadedmetadata", seek, {once:true});
    }
  }

  async togglePreviewPlayback() {
    if (!this.previewVideo.paused) { this.previewVideo.pause(); return; }
    const clip = this.clipAtPlayhead();
    if (!clip) { this.setStatus(tr("movePlayheadFirst")); return; }
    try {
      await this.ensurePreviewProxy(clip);
      await this.updatePreview(true);
      if (this.previewVideo.readyState < 1) {
        await new Promise(resolve => this.previewVideo.addEventListener("loadedmetadata", resolve, {once:true}));
      }
      this.previewVideo.currentTime = clamp(this.previewSourceTime(clip), 0, Math.max(0, this.previewVideo.duration - .01));
      await this.previewVideo.play();
    } catch (error) {
      this.setStatus(tr("previewFailed",{error:error.message}));
    }
  }

  followPreviewPlayback() {
    if (this.previewVideo.paused || !this.previewClipId) return;
    const clip = this.state.videoClips.find(item => item.id === this.previewClipId);
    if (!clip) { this.previewVideo.pause(); return; }
    const sourceEnd = clip.trimStart + clip.duration;
    if (this.previewVideo.currentTime >= sourceEnd - 1 / 24) {
      this.playhead = clip.start + clip.duration;
      this.previewVideo.pause();
    } else {
      this.playhead = clamp(clip.start + this.previewVideo.currentTime - clip.trimStart, clip.start, clip.start + clip.duration);
    }
    this.previewTime.textContent = tr("timelineAndSourceTime",{timeline:this.formatPreviewTime(this.playhead),source:this.formatPreviewTime(this.previewVideo.currentTime)});
    this.scheduleDragVisualUpdate();
  }

  beginClipDrag(event, clip, mode) {
    if (!clip) return;
    this.preparePointerDrag(event);
    this.previewVideo.pause();
    this.selectedId = clip.id;
    const rect = this.stage.getBoundingClientRect();
    const canvasScale = rect.width / Math.max(1, this.stage.offsetWidth);
    this.drag = { kind:"clip", mode, x:event.clientX, scale:canvasScale, start:clip.start, duration:clip.duration, trimStart:clip.trimStart, clip };
    for (const element of this.stage.querySelectorAll(".m3td-clip")) {
      element.classList.toggle("selected", element.dataset.id === clip.id);
    }
    this.renderInspector();
    this.scheduleNodeHeightSync();
  }

  // Mixer-style reorder: press a timeline segment body, move past a small
  // threshold, and drop at the target seam. The whole segment object (prompt,
  // assets, run flag, colour, guide flag) travels with it.
  beginSegmentReorderDrag(event, index) {
    this.preparePointerDrag(event);
    this.previewVideo.pause();
    const rect=this.stage.getBoundingClientRect();
    const scale=rect.width/Math.max(1,this.stage.offsetWidth);
    this.drag={kind:"segment-pending",from:index,dropRank:index,x0:event.clientX,y0:event.clientY,scale};
  }

  beginSelectionDrag(event, mode) {
    this.preparePointerDrag(event);
    this.previewVideo.pause();
    const rect = this.stage.getBoundingClientRect();
    const canvasScale = rect.width / Math.max(1, this.stage.offsetWidth);
    this.drag = { kind:"selection", mode, x:event.clientX, scale:canvasScale, start:this.state.selection.start, duration:this.state.selection.duration };
    if(this.hasSegmentWindows())this.drag.windows=this.state.segmentConfig.segments.map(s=>({...s}));
  }

  beginPlayheadDrag(event) {
    this.preparePointerDrag(event);
    this.previewVideo.pause();
    const snapped = this.snapValue(this.timeFromClientX(event.clientX), this.snapPoints(null, true));
    this.playhead = snapped.value;
    this.snapGuide = snapped.snapAt;
    this.drag = {kind:"playhead"};
    this.scheduleDragVisualUpdate();
  }

  selectHostNode() {
    const canvas = app.canvas;
    try {
      if (typeof canvas?.selectNode === "function") canvas.selectNode(this.node, false);
      else if (typeof canvas?.selectNodes === "function") canvas.selectNodes([this.node]);
    } catch (_) { /* Selection must never block timeline editing. */ }
    canvas?.setDirty?.(true, true);
    this.node.setDirtyCanvas?.(true, true);
  }

  preparePointerDrag(event) {
    event.preventDefault();
    event.stopPropagation();
    this.selectHostNode();
    this.dragPointerId = event.pointerId;
    try { this.stage.setPointerCapture?.(event.pointerId); } catch (_) {}
  }

  scheduleDragVisualUpdate() {
    if (this.dragRAF) return;
    this.dragRAF = requestAnimationFrame(() => {
      this.dragRAF = 0;
      this.updateDragVisuals();
    });
  }

  updateDragVisuals() {
    const reordering=this.drag?.kind==="segment-reorder";
    if(this.hasSegmentWindows())for(const el of this.stage.querySelectorAll("[data-window]")){
      const idx=num(el.dataset.window);
      const s=this.state.segmentConfig.segments[idx];
      el.style.left=`${s.startFrame/24*this.zoom}px`;el.style.width=`${(s.endFrame-s.startFrame)/24*this.zoom}px`;
      const isSource=reordering&&idx===this.drag.from;
      el.style.zIndex=isSource?9:(idx===(this.activeSegment||0)?7:4);
      el.classList.toggle("drag-source",isSource);
    }
    if(reordering){
      // Highlight the segment currently occupying the drop rank as a whole card.
      const segs=this.state.segmentConfig.segments;
      const ordered=segs.map((s,i)=>({i,start:s.startFrame})).sort((a,b)=>a.start-b.start).filter(o=>o.i!==this.drag.from);
      const target=ordered[Math.min(this.drag.dropRank,ordered.length-1)];
      for(const el of this.stage.querySelectorAll("[data-window]")){
        el.classList.toggle("drop-target",!!target&&num(el.dataset.window)===target.i);
      }
      let guide=this.stage.querySelector(".m3td-reorder-guide");
      const frame=target?segs[target.i].startFrame:0;
      if(!guide){guide=document.createElement("div");guide.className="m3td-reorder-guide";this.stage.appendChild(guide);}
      guide.style.display="block";guide.style.left=`${frame/24*this.zoom}px`;
      guide.dataset.label=tr("reorderDropHere");
    }else{
      for(const el of this.stage.querySelectorAll("[data-window]"))el.classList.remove("drop-target");
      this.stage.querySelector(".m3td-reorder-guide")?.remove();
    }
    const selection = this.hasSegmentWindows()?null:this.stage.querySelector(".m3td-selection");
    if (selection) {
      selection.style.left = `${this.state.selection.start * this.zoom}px`;
      selection.style.width = `${Math.max(8, this.state.selection.duration * this.zoom)}px`;
    }
    const playhead = this.stage.querySelector(".m3td-playhead");
    if (playhead) playhead.style.left = `${this.playhead * this.zoom}px`;
    const snap = this.stage.querySelector(".m3td-snap-guide");
    if (snap) {
      snap.style.display = this.snapGuide == null ? "none" : "block";
      if (this.snapGuide != null) snap.style.left = `${this.snapGuide * this.zoom}px`;
    }
    const startInput = this.root.querySelector('[data-field="selectionStart"]');
    const durationInput = this.root.querySelector('[data-field="selectionEnd"]');
    if (startInput) startInput.value = this.state.selection.start.toFixed(2);
    if (durationInput) durationInput.value = (this.state.selection.start + this.state.selection.duration).toFixed(2);

    const clip = this.drag?.kind === "clip" ? this.drag.clip : null;
    if (clip) {
      const clipElement = Array.from(this.stage.querySelectorAll(".m3td-clip"))
        .find(element => element.dataset.id === String(clip.id));
      if (clipElement) {
        clipElement.style.left = `${clip.start * this.zoom}px`;
        clipElement.style.width = `${Math.max(10, clip.duration * this.zoom)}px`;
        const meta = clipElement.querySelector(".m3td-clip-meta");
        if (meta) meta.textContent = tr("clipMeta",{duration:clip.duration.toFixed(2),source:clip.trimStart.toFixed(2)});
      }
      const wave = Array.from(this.stage.querySelectorAll("canvas[data-wave]"))
        .find(element => element.dataset.wave === String(clip.id));
      const audioElement = wave?.closest(".m3td-audio-clip");
      if (audioElement) {
        audioElement.style.left = `${clip.start * this.zoom}px`;
        audioElement.style.width = `${Math.max(10, clip.duration * this.zoom)}px`;
      }
      for (const input of this.inspector.querySelectorAll("input[data-edit]")) {
        if (input.dataset.edit === "start") input.value = clip.start.toFixed(2);
        if (input.dataset.edit === "trimStart") input.value = clip.trimStart.toFixed(2);
        if (input.dataset.edit === "duration") input.value = clip.duration.toFixed(2);
      }
    }
    if (this.drag?.kind === "playhead") this.schedulePreviewUpdate();
  }

  attachGlobalPointerHandlers() {
    this.pointerMove = e => {
      if (!this.drag) return;
      if (this.dragPointerId != null && e.pointerId !== this.dragPointerId) return;
      e.preventDefault();
      e.stopPropagation();
      if (this.drag.kind === "playhead") {
        const snapped = this.snapValue(this.timeFromClientX(e.clientX), this.snapPoints(null, true));
        this.playhead = snapped.value; this.snapGuide = snapped.snapAt; this.scheduleDragVisualUpdate(); return;
      }
      if(this.drag.kind==="segment-pending"){
        if(Math.hypot(e.clientX-this.drag.x0,e.clientY-this.drag.y0)>6){
          this.drag.kind="segment-reorder";
          this.stage.classList.add("m3td-reordering");
        }else return;
      }
      if(this.drag.kind==="segment-reorder"){
        const frame=this.timeFromClientX(e.clientX)*24;
        this.drag.dropRank=reorderDropRank(this.state.segmentConfig.segments,frame,this.drag.from);
        this.scheduleDragVisualUpdate();return;
      }
      const delta = (e.clientX - this.drag.x) / (this.zoom * (this.drag.scale || 1));
      if(this.drag.windows){
        const frame=(this.drag.start+(this.drag.mode==="right"?this.drag.duration:0)+delta)*24;
        const defaults=this.state.selection.duration*24;
        this.state.segmentConfig.segments=(this.drag.mode==="left"||this.drag.mode==="right")
          ?resizeWindow(this.drag.windows,this.activeSegment||0,this.drag.mode,frame,defaults)
          :editWindow(this.drag.windows,this.activeSegment||0,this.drag.mode,frame,defaults);
        this.selectWindowGeometry();this.scheduleDragVisualUpdate();return;
      }
      if (this.drag.kind === "selection") {
        const points = this.snapPoints(null, false);
        if (this.drag.mode === "move") {
          const snapped = this.snapInterval(this.drag.start + delta, this.drag.duration, points);
          this.state.selection.start = snapped.start; this.snapGuide = snapped.snapAt;
        }
        else if (this.drag.mode === "left") {
          const end = this.drag.start + this.drag.duration;
          const snapped = this.snapValue(clamp(this.drag.start + delta, 0, end - 5/24), points);
          const start = clamp(snapped.value, 0, end - 5/24); this.snapGuide = snapped.snapAt;
          this.state.selection.start = start; this.state.selection.duration = end - start;
        } else {
          const proposedEnd = this.drag.start + Math.max(5/24, this.drag.duration + delta);
          const snapped = this.snapValue(proposedEnd, points);
          this.state.selection.duration = Math.max(5/24, snapped.value - this.drag.start); this.snapGuide = snapped.snapAt;
        }
      } else {
        const clip = this.drag.clip;
        const points = this.snapPoints(clip.id, true);
        if (this.drag.mode === "move") {
          const snapped = this.snapInterval(this.drag.start + delta, this.drag.duration, points);
          clip.start = snapped.start; this.snapGuide = snapped.snapAt;
        }
        else if (this.drag.mode === "left") {
          const end = this.drag.start + this.drag.duration;
          const maxTrim = this.drag.trimStart + this.drag.duration - 5/24;
          const snapped = this.snapValue(clamp(this.drag.start + delta, 0, end - 5/24), points);
          const newStart = clamp(snapped.value, 0, end - 5/24); this.snapGuide = snapped.snapAt;
          const applied = newStart - this.drag.start;
          clip.start = newStart; clip.duration = end - newStart; clip.trimStart = clamp(this.drag.trimStart + applied, 0, maxTrim);
        } else {
          const available = Math.max(5/24, clip.sourceDuration - this.drag.trimStart);
          const proposedEnd = this.drag.start + clamp(this.drag.duration + delta, 5/24, available);
          const snapped = this.snapValue(proposedEnd, points);
          clip.duration = clamp(snapped.value - this.drag.start, 5/24, available); this.snapGuide = snapped.snapAt;
        }
      }
      this.scheduleDragVisualUpdate();
    };
    this.pointerUp = e => {
      if (!this.drag) return;
      if (this.dragPointerId != null && e?.pointerId != null && e.pointerId !== this.dragPointerId) return;
      e?.preventDefault?.();
      e?.stopPropagation?.();
      if (this.dragRAF) {
        cancelAnimationFrame(this.dragRAF);
        this.dragRAF = 0;
        this.updateDragVisuals();
      }
      const reorder=this.drag.kind==="segment-reorder"?{from:this.drag.from,to:this.drag.dropRank}:null;
      this.drag = null;
      const pointerId = this.dragPointerId;
      this.dragPointerId = null;
      try { if (pointerId != null && this.stage.hasPointerCapture?.(pointerId)) this.stage.releasePointerCapture(pointerId); } catch (_) {}
      this.stage.classList.remove("m3td-reordering");
      this.stage.querySelector(".m3td-reorder-guide")?.remove();
      for(const el of this.stage.querySelectorAll("[data-window]"))el.classList.remove("drag-source","drop-target");
      this.snapGuide = null;
      if(reorder&&reorder.to!==reorder.from)this.reorderSegment(reorder.from,reorder.to);
      else {this.sync();this.render();}
    };
    window.addEventListener("pointermove", this.pointerMove, true);
    window.addEventListener("pointerup", this.pointerUp, true);
    window.addEventListener("pointercancel", this.pointerUp, true);
  }

  renderInspector() {
    const clip = this.state.videoClips.find(c => c.id === this.selectedId);
    const helpHtml = `<span class="m3td-help">${esc(tr("timelineHelp"))}</span>`;
    if (!clip) { this.inspector.innerHTML = `<span>${esc(tr("noClipInspector"))}</span>${helpHtml}`; return; }
    const nodeWidth=this.node.widgets?.find(widget=>widget.name==="width")?.value;
    const nodeHeight=this.node.widgets?.find(widget=>widget.name==="height")?.value;
    const referenceWidth=alignReferenceDimension(clip.referenceWidth||nodeWidth||832);
    const referenceHeight=alignReferenceDimension(clip.referenceHeight||nodeHeight||480);
    this.inspector.innerHTML = `<strong title="${esc(clip.name)}">${esc(clip.name)}</strong>
      <label class="m3td-field">${esc(tr("start"))} <input data-edit="start" type="number" min="0" step="0.04" value="${clip.start.toFixed(2)}"></label>
      <label class="m3td-field">${esc(tr("sourceIn"))} <input data-edit="trimStart" type="number" min="0" step="0.04" value="${clip.trimStart.toFixed(2)}"></label>
      <label class="m3td-field">${esc(tr("clipDuration"))} <input data-edit="duration" type="number" min="0.21" step="0.04" value="${clip.duration.toFixed(2)}"></label>
      <label class="m3td-field">${esc(tr("videoPurpose"))} <select data-mode><option value="guide" ${clip.referenceMode === "guide" ? "selected" : ""}>${esc(tr("fixedGuide"))}</option><option value="edit" ${clip.referenceMode === "edit" ? "selected" : ""}>${esc(tr("editableReference"))}</option><option value="boundary" ${clip.referenceMode === "boundary" ? "selected" : ""}>${esc(tr("boundaryOnly"))}</option></select></label>
      <label class="m3td-field">${esc(tr("referenceWidth"))} <input data-reference-size="referenceWidth" type="number" min="32" max="16384" step="32" value="${referenceWidth}"></label>
      <label class="m3td-field">${esc(tr("referenceHeight"))} <input data-reference-size="referenceHeight" type="number" min="32" max="16384" step="32" value="${referenceHeight}"></label>
      <span>${esc(clip.hasAudio ? tr(this.state.videoAudioEnabled ? "sourceAudioOn" : "sourceAudioOff") : tr("noSourceAudio"))}</span>
      ${helpHtml}`;
    for (const input of this.inspector.querySelectorAll("input[data-edit]")) input.onchange = () => {
      const key=input.dataset.edit, value=Math.max(0,num(input.value));
      if (key === "duration") clip.duration=clamp(value,5/24,Math.max(5/24,clip.sourceDuration-clip.trimStart));
      else if (key === "trimStart") { clip.trimStart=clamp(value,0,Math.max(0,clip.sourceDuration-5/24)); clip.duration=Math.min(clip.duration,clip.sourceDuration-clip.trimStart); }
      else clip.start=value;
      this.sync(); this.render();
    };
    this.inspector.querySelector("select[data-mode]").onchange = event => {
      clip.referenceMode=event.target.value;
      this.setStatus(tr(clip.referenceMode === "edit" ? "editableModeStatus" : (clip.referenceMode === "boundary" ? "boundaryModeStatus" : "fixedGuideStatus")));
      this.sync();this.render();
    };
    for(const input of this.inspector.querySelectorAll("input[data-reference-size]"))input.onchange=()=>{
      const key=input.dataset.referenceSize;
      clip[key]=alignReferenceDimension(input.value,key==="referenceWidth"?referenceWidth:referenceHeight);
      this.sync();this.render();
    };
  }

  renderAssets() {
    const imageBin = this.root.querySelector('[data-bin="images"]');
    const audioBin = this.root.querySelector('[data-bin="audios"]');
    this.root.querySelectorAll(".m3td-bin-count")[0].textContent = tr("independentImages",{count:this.state.images.length});
    this.root.querySelectorAll(".m3td-bin-count")[1].textContent = tr("independentAudio",{count:this.state.audios.length});
    const check = (kind, a) => `<input type="checkbox" draggable="false" class="m3td-asset-check" data-asset-check="${esc(a.id)}" title="${esc(tr("selectAsset"))}"${this.assetSelectionFor(kind).has(String(a.id)) ? " checked" : ""}>`;
    imageBin.innerHTML = this.state.images.map((a,i) => {const g=Number(a.globalIndex);const tag=Number.isInteger(g)&&g>0?g:i+1;return `<div class="m3td-asset" draggable="true" data-asset-id="${esc(a.id)}" data-asset-kind="images" title="${esc(tr("dragReorder"))}"><img draggable="false" src="${esc(viewURL(a.file))}"><span class="m3td-asset-tag">&lt;Picture ${tag}&gt;</span>${check("images",a)}<span class="m3td-asset-name">${esc(a.name)}</span><button type="button" draggable="false" class="m3td-asset-x" data-remove-image="${esc(a.id)}">×</button></div>`;}).join("");
    audioBin.innerHTML = this.state.audios.map((a,i) => {const ordinal=this.state.audios.slice(0,i+1).filter(item=>item.audioMode!=="locked").length;const g=Number(a.globalIndex);const tag=Number.isInteger(g)&&g>0?g:ordinal;return `<div class="m3td-asset audio" draggable="true" data-asset-id="${esc(a.id)}" data-asset-kind="audios" title="${esc(tr("audioModeHelp"))}"><span class="m3td-asset-tag">${a.audioMode==="locked"?esc(tr("lockedAudio")):`&lt;Audio ${tag}&gt;`}</span><select draggable="false" class="m3td-audio-mode ${a.audioMode==="locked"?"locked":""}" data-audio-mode="${esc(a.id)}"><option value="reference" ${a.audioMode!=="locked"?"selected":""}>${esc(tr("audioModeReference"))}</option><option value="locked" ${a.audioMode==="locked"?"selected":""}>${esc(tr("audioModeLocked"))}</option></select>${check("audios",a)}<span class="m3td-asset-name">${esc(a.name)}</span><button type="button" draggable="false" class="m3td-asset-x" data-remove-audio="${esc(a.id)}">×</button></div>`;}).join("");
    for (const b of imageBin.querySelectorAll("[data-remove-image]")) {b.onpointerdown=e=>e.stopPropagation();b.onclick=e=>{e.stopPropagation();this.removeAssets("images",[b.dataset.removeImage]);};}
    for (const b of audioBin.querySelectorAll("[data-remove-audio]")) {b.onpointerdown=e=>e.stopPropagation();b.onclick=e=>{e.stopPropagation();this.removeAssets("audios",[b.dataset.removeAudio]);};}
    for (const select of audioBin.querySelectorAll("[data-audio-mode]")) {
      for(const event of ["pointerdown","click","wheel"])select.addEventListener(event,e=>e.stopPropagation());
      select.onchange=()=>{const asset=this.state.audios.find(a=>String(a.id)===String(select.dataset.audioMode));if(!asset)return;asset.audioMode=select.value==="locked"?"locked":"reference";this.sync();this.render();this.setStatus(tr(asset.audioMode==="locked"?"audioModeLocked":"audioModeReference"));};
    }
    for (const kind of ["images","audios"]) {
      const bin = kind==="images"?imageBin:audioBin;
      const section = bin.closest(".m3td-bin");
      const selectAll = section?.querySelector(`[data-bin-all="${kind}"]`);
      const delBtn = section?.querySelector(`[data-bin-del="${kind}"]`);
      if (selectAll) {
        selectAll.onpointerdown=e=>e.stopPropagation();
        selectAll.onchange=e=>{e.stopPropagation();const sel=this.assetSelectionFor(kind);if(selectAll.checked)for(const a of this.state[kind])sel.add(String(a.id));else sel.clear();this.syncAssetBinChrome(kind);};
      }
      if (delBtn) {
        delBtn.onpointerdown=e=>e.stopPropagation();
        delBtn.onclick=e=>{e.stopPropagation();this.removeAssets(kind,[...this.assetSelectionFor(kind)]);};
      }
      for (const box of bin.querySelectorAll("[data-asset-check]")) {
        box.onpointerdown=e=>e.stopPropagation();
        box.onchange=e=>{e.stopPropagation();const sel=this.assetSelectionFor(kind);const id=String(box.dataset.assetCheck||"");if(box.checked)sel.add(id);else sel.delete(id);this.syncAssetBinChrome(kind);};
      }
      this.syncAssetBinChrome(kind);
    }
    this.bindAssetReorder(imageBin,"images","imageOrderUpdated");
    this.bindAssetReorder(audioBin,"audios","audioOrderUpdated");
  }

  /** 左侧素材栏的选中集合（按 kind 分桶；素材被移除/重载后自动剪掉陈旧 id）。 */
  assetSelectionFor(kind) {
    const key = kind === "audios" ? "audios" : "images";
    if (!this.assetSelections) this.assetSelections = {};
    let set = this.assetSelections[key];
    if (!(set instanceof Set)) set = this.assetSelections[key] = new Set();
    const live = new Set((this.state[key] || []).map((a) => String(a.id)));
    for (const id of [...set]) if (!live.has(id)) set.delete(id);
    return set;
  }

  /** 刷新全选框（含半选态）、删除按钮计数与卡片选中高亮。 */
  syncAssetBinChrome(kind) {
    const key = kind === "audios" ? "audios" : "images";
    const bin = this.root.querySelector(`[data-bin="${key}"]`);
    const section = bin?.closest(".m3td-bin");
    if (!bin || !section) return;
    const list = this.state[key] || [];
    const selected = this.assetSelectionFor(key);
    const selectAll = section.querySelector(`[data-bin-all="${key}"]`);
    const delBtn = section.querySelector(`[data-bin-del="${key}"]`);
    if (selectAll) {
      selectAll.disabled = list.length === 0;
      selectAll.checked = list.length > 0 && selected.size === list.length;
      selectAll.indeterminate = selected.size > 0 && selected.size < list.length;
    }
    if (delBtn) {
      delBtn.disabled = selected.size === 0;
      delBtn.textContent = tr("deleteSelectedAssets") + (selected.size ? ` (${selected.size})` : "");
    }
    for (const card of bin.querySelectorAll(".m3td-asset")) {
      const on = selected.has(String(card.dataset.assetId || ""));
      card.classList.toggle("selected", on);
      const box = card.querySelector(".m3td-asset-check");
      if (box) box.checked = on;
    }
  }

  /** 从硬盘永久删除一个或多个素材文件，成功后同步清理素材栏与段槽位引用。 */
  async removeAssets(kind, ids) {
    const key = kind === "audios" ? "audios" : "images";
    const drop = new Set((ids || []).map(String));
    if (!drop.size) return 0;
    const targets = (this.state[key] || []).filter((a) => drop.has(String(a.id)) && a?.file);
    const files = [...new Set(targets.map((a) => String(a.file).replace(/\\/g, "/")))];
    if (!files.length) return 0;
    if (!window.confirm(tr("deleteAssetsConfirm", { count: files.length }))) return 0;
    try {
      const response = await api.fetchApi("/minimax_h3_timeline/asset-delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files }),
      });
      const payload = await responseJSON(response);
      const failed = !response.ok || payload?.ok !== true;
      const deleted = new Set((payload?.deleted || []).map((f) => String(f).replace(/\\/g, "/")));
      if (failed && !deleted.size) {
        const detail = payload?.error || (Array.isArray(payload?.errors) && payload.errors.join("; "))
          || `HTTP ${response.status}`;
        this.setStatus(tr("assetsDeleteFailed", { error: detail }), 0);
        return 0;
      }
      // 只有后端确认物理删除成功的 file 才清理前端状态/widget；失败的文件仍留在硬盘与素材栏。
      const before = (this.state[key] || []).length;
      this.state[key] = (this.state[key] || []).filter(
        (a) => !deleted.has(String(a?.file || "").replace(/\\/g, "/")));
      const removed = before - this.state[key].length;
      const selected = this.assetSelectionFor(key);
      for (const asset of targets) {
        if (deleted.has(String(asset.file).replace(/\\/g, "/"))) selected.delete(String(asset.id));
      }
      if (removed) {
        this.pruneSegmentAssignments();
        this.sync();
        this.render();
      }
      if (failed || removed < files.length) {
        const detail = payload?.error || (Array.isArray(payload?.errors) && payload.errors.join("; "))
          || `${files.length - removed}/${files.length}`;
        this.setStatus(tr("assetsDeleteFailed", { error: detail }), 0);
      } else {
        this.setStatus(tr("assetsDeleted", { count: removed }));
      }
      return removed;
    } catch (err) {
      this.setStatus(tr("assetsDeleteFailed", { error: err?.message || String(err) }), 0);
      return 0;
    }
  }

  bindAssetReorder(bin, kind, label) {
    const clearMarkers=()=>{for(const card of bin.querySelectorAll(".m3td-asset"))card.classList.remove("dragging","drop-before","drop-after");};
    for(const card of bin.querySelectorAll(".m3td-asset")){
      card.ondragstart=e=>{
        if(e.target.closest?.("button,select,input")){e.preventDefault();return;}
        this.assetDrag={kind,id:card.dataset.assetId,source:"library"};card.classList.add("dragging");
        // Library cards are moved when reordered inside the library, but copied
        // when assigned to one or more prompt segments.  `move` alone makes a
        // segment's `dropEffect = "copy"` invalid, so Chromium shows drag-over
        // feedback yet cancels the final drop.
        e.dataTransfer.effectAllowed="copyMove";e.dataTransfer.setData("text/plain",card.dataset.assetId);
      };
      card.ondragover=e=>{
        if(!this.assetDrag||this.assetDrag.kind!==kind||this.assetDrag.id===card.dataset.assetId)return;
        e.preventDefault();e.dataTransfer.dropEffect="move";
        const rect=card.getBoundingClientRect(),after=e.clientX>=rect.left+rect.width/2;
        for(const other of bin.querySelectorAll(".m3td-asset"))other.classList.remove("drop-before","drop-after");
        card.classList.add(after?"drop-after":"drop-before");
      };
      card.ondrop=e=>{
        if(!this.assetDrag||this.assetDrag.kind!==kind)return;
        e.preventDefault();const rect=card.getBoundingClientRect(),after=e.clientX>=rect.left+rect.width/2;
        const changed=reorderById(this.state[kind],this.assetDrag.id,card.dataset.assetId,after);
        this.assetDrag=null;clearMarkers();
        if(changed){this.sync();this.render();this.setStatus(tr(label));}
      };
      card.ondragend=()=>{this.assetDrag=null;clearMarkers();};
    }
  }

  hasSegmentWindows() { return this.state.segmentConfig?.mode==="timeline"&&this.state.segmentConfig.count>0; }

  activeWindow() { return this.state.segmentConfig.segments[this.activeSegment||0]; }

  selectWindowGeometry() {
    this.activeSegment=clamp(this.activeSegment||0,0,this.state.segmentConfig.count-1);
    this.state.segmentConfig.activeIndex=this.activeSegment;
    const s=this.activeWindow();
    this.state.selection={start:s.startFrame/24,duration:(s.endFrame-s.startFrame)/24};
  }

  editActiveWindow(mode,frame) {
    const defaults=this.state.selection.duration*24;
    this.state.segmentConfig.segments=editWindow(this.state.segmentConfig.segments,this.activeSegment||0,mode,frame,defaults);
    this.selectWindowGeometry();this.sync();this.render();
  }

  applySegmentCount() {
    const count=clamp(Math.floor(num(this.segmentCountDraft,1)),1,64);
    const previous=Array.isArray(this.state.segmentConfig?.segments)?this.state.segmentConfig.segments:[];
    this.state.segmentConfig={count,mode:"timeline",segments:createWindows(previous,count,this.state.selection.duration*24)};
    this.activeSegment=Math.min(this.activeSegment||0,count-1);
    this.selectWindowGeometry();
    this.segmentCountDraft=count;
    this.pruneSegmentAssignments();
    this.sync();this.render();
    this.setStatus(tr("segmentsCreated",{count}));
  }

  // A segment's colour belongs to the segment object, not to its position.
  // Assign once, then reuse, so deleting/inserting/reordering visibly moves
  // the colour with the segment instead of leaving the palette in place.
  _segHue(index) {
    const segments=this.state.segmentConfig?.segments||[];
    const segment=segments[index];
    if(segment&&Number.isInteger(segment.hue))return segment.hue;
    const hue=(index*97+175)%360;
    if(segment)segment.hue=hue;
    return hue;
  }

  // Reflow segment windows from an arbitrary segment list. Each entry keeps
  // its own prompt/images/audios/run; geometry is recomputed by createWindows
  // so the timeline stays contiguous with no gaps (same rules as Update segments).
  _reflowSegments(segments, activeIndex) {
    const count=clamp(segments.length,1,64);
    const previous=segments.slice(0,count).map((s,i)=>({...s,hue:Number.isInteger(s.hue)?s.hue:(i*97+175)%360,images:[...(s.images||[])],audios:[...(s.audios||[])]}));
    this.state.segmentConfig.count=count;
    this.state.segmentConfig.mode="timeline";
    this.state.segmentConfig.segments=createWindows(previous,count,this.state.selection.duration*24);
    this.state.segmentConfig.activeIndex=clamp(activeIndex,0,count-1);
    this.activeSegment=clamp(activeIndex,0,count-1);
    this.segmentCountDraft=count;
    this.selectWindowGeometry();
    this.pruneSegmentAssignments();
    this.sync();this.render();
    return count;
  }

  deleteSegment(index) {
    if(!this.hasSegmentWindows()){this.setStatus(tr("segmentsDisabled"));return;}
    const segments=this.state.segmentConfig.segments;
    if(segments.length<=1){this.setStatus(tr("segmentDeleteLast"));return;}
    const idx=clamp(Math.floor(num(index,0)),0,segments.length-1);
    const next=segments.slice();
    next.splice(idx,1); // prompt/images/audios travel with the segment object
    const active=this.activeSegment>idx?this.activeSegment-1:Math.min(this.activeSegment,next.length-1);
    this._reflowSegments(next,active);
    this.setStatus(tr("segmentDeleted",{index:idx+1}));
  }

  // mode: {before:index} inserts in front of the selected segment; "start" /
  // "end" are shortcuts; a plain number keeps the legacy "insert after index".
  insertSegment(mode) {
    if(!this.hasSegmentWindows()){this.setStatus(tr("segmentsDisabled"));return;}
    const segments=this.state.segmentConfig.segments;
    if(segments.length>=64){this.setStatus(tr("segmentLimit"));return;}
    const next=segments.slice();
    const at=insertIndex(segments,mode);
    const defaultFrames=alignedLength(this.state.selection.duration*24);
    next.splice(at,0,{prompt:"",images:[],audios:[],run:true,continuityFromPrev:true,startFrame:0,endFrame:defaultFrames});
    this._reflowSegments(next,at);
    this.setStatus(tr("segmentInserted",{index:at+1}));
  }

  // Per-seam frame-window menu (关闭 / 1 / 5 / 22 / 39 / 56). Geometry is
  // rebuilt from the flag + frame count, so guidance never comes from a
  // hand-dragged overlap.
  openGuideMenu(index, chip) {
    if(!this.hasSegmentWindows())return;
    const segments=this.state.segmentConfig.segments;
    const idx=clamp(Math.floor(num(index,-1)),1,segments.length-1);
    if(idx<1)return;
    this.closeGuideMenu();
    const current=wantsGuide(segments[idx],idx)?guideFramesFor(segments[idx]):0;
    const menu=document.createElement("div");
    menu.className="m3td-guide-menu";
    menu.dataset.guideMenu="1";
    const items=[{value:0,label:tr("guideOff")},...GUIDE_FRAME_CHOICES.map(f=>({value:f,label:String(f)}))];
    menu.innerHTML=items.map(item=>`<button type="button" data-guide-value="${item.value}" class="${item.value===current?"active":""}">${esc(item.label)}</button>`).join("");
    for(const btn of menu.querySelectorAll("[data-guide-value]")){
      btn.addEventListener("pointerdown",e=>e.stopPropagation());
      btn.onclick=e=>{
        e.stopPropagation();
        this.setSegmentGuide(idx,num(btn.dataset.guideValue,0));
        this.closeGuideMenu();
      };
    }
    const rect=chip.getBoundingClientRect(), host=this.root.getBoundingClientRect();
    menu.style.left=`${Math.max(4,Math.min(rect.left-host.left,host.width-104))}px`;
    menu.style.top=`${rect.bottom-host.top+4}px`;
    this.root.appendChild(menu);
    this.guideMenu=menu;
    if(!this._closeGuideMenuOutside){
      this._closeGuideMenuOutside=e=>{
        if(this.guideMenu && !this.guideMenu.contains(e.target) && !e.target.closest?.("[data-cont-joint]"))this.closeGuideMenu();
      };
    }
    setTimeout(()=>document.addEventListener("pointerdown",this._closeGuideMenuOutside),0);
  }
  closeGuideMenu(){
    if(this._closeGuideMenuOutside){document.removeEventListener("pointerdown",this._closeGuideMenuOutside);}
    if(this.guideMenu){this.guideMenu.remove();this.guideMenu=null;}
  }
  setSegmentGuide(index, frames) {
    if(!this.hasSegmentWindows())return;
    const segments=this.state.segmentConfig.segments;
    const idx=clamp(Math.floor(num(index,-1)),1,segments.length-1);
    if(idx<1)return;
    const next=setGuideFrames(segments,frames||GUIDE_OVERLAP,"one",idx,frames>0);
    this._reflowSegments(next,this.activeSegment||0);
    this.setStatus(frames>0?tr("contGuideOn",{index:idx+1,frames}):tr("contGuideOff",{index:idx+1}));
  }
  applyGuideToAll(disable=false) {
    if(!this.hasSegmentWindows())return;
    const frames=disable?0:num(this.root.querySelector('[data-field="guideFrames"]')?.value,39);
    const segments=this.state.segmentConfig.segments;
    const next=disable?setGuideFrames(segments,GUIDE_OVERLAP,"all",-1,false):setGuideFrames(segments,frames||GUIDE_OVERLAP,"all",-1,true);
    this._reflowSegments(next,this.activeSegment||0);
    this.setStatus(disable?tr("guideDisableAll"):tr("guideSetFor",{index:tr("guideApplyAll"),frames}));
  }

  reorderSegment(from,to) {
    if(!this.hasSegmentWindows())return;
    const segments=this.state.segmentConfig.segments;
    const src=clamp(Math.floor(num(from,-1)),0,segments.length-1);
    let dst=clamp(Math.floor(num(to,-1)),0,segments.length-1);
    if(src===dst||src<0)return;
    const next=segments.slice();
    const [moved]=next.splice(src,1);
    next.splice(dst,0,moved); // prompt/images/audios move together with the segment
    this._reflowSegments(next,dst);
    this.setStatus(tr("segmentReordered"));
  }

  // Mixer-style reorder: dropping one segment card onto another swaps the two
  // segment objects in place (prompt / assets / run / hue travel with them),
  // mirroring AIMixer's swapFl2vShots(). Window geometry is recomputed after.
  swapSegments(from,to) {
    if(!this.hasSegmentWindows())return;
    const segments=this.state.segmentConfig.segments;
    const a=clamp(Math.floor(num(from,-1)),0,segments.length-1);
    const b=clamp(Math.floor(num(to,-1)),0,segments.length-1);
    if(a===b||a<0||b<0)return;
    const next=segments.slice();
    const tmp=next[a];next[a]=next[b];next[b]=tmp;
    this._reflowSegments(next,b);
    this.setStatus(tr("segmentReordered"));
  }

  pruneSegmentAssignments() {
    const imageIds=new Set(this.state.images.map(item=>String(item.id)));
    const audioIds=new Set(this.state.audios.map(item=>String(item.id)));
    for(const segment of this.state.segmentConfig?.segments||[]){
      segment.images=normalizedAssetIds(segment.images,imageIds);
      segment.audios=normalizedAssetIds(segment.audios,audioIds);
    }
  }

  segmentAssetHTML(kind,id,localIndex,segmentIndex) {
    const asset=this.state[kind].find(item=>String(item.id)===String(id));
    if(!asset)return "";
    const isImage=kind==="images";
    const audioOrdinal=isImage?0:(this.state.segmentConfig.segments[segmentIndex]?.audios||[]).slice(0,localIndex+1).map(assetId=>this.state.audios.find(item=>String(item.id)===String(assetId))).filter(item=>item&&item.audioMode!=="locked").length;
    return `<div class="m3td-asset ${isImage?"":"audio"}" draggable="true" data-segment-asset="${esc(id)}" data-segment-kind="${kind}" data-segment-index="${segmentIndex}" title="${esc(tr("segmentAssetTitle"))}">
      ${isImage?`<img draggable="false" src="${esc(viewURL(asset.file))}">`:""}
      <span class="m3td-asset-tag">${!isImage&&asset.audioMode==="locked"?esc(tr("lockedAudio")):`&lt;${isImage?"Picture":"Audio"} ${isImage?localIndex+1:audioOrdinal}&gt;`}</span>
      ${!isImage&&asset.audioMode==="locked"?`<span class="m3td-mode-badge">LOCK</span>`:""}
      <span class="m3td-asset-name">${esc(asset.name)}</span>
      <button type="button" draggable="false" class="m3td-asset-x" data-remove-segment-asset="${esc(id)}">×</button></div>`;
  }

  renderSegments() {
    const section=this.root.querySelector(".m3td-segments"),list=this.root.querySelector(".m3td-segment-list");
    const count=this.state.segmentConfig?.count||0;
    section.hidden=count<=0;
    if(count<=0){list.innerHTML="";return;}
    const timelineMode=this.hasSegmentWindows();
    const runCount=this.state.segmentConfig.segments.filter(s=>s.run!==false).length;
    section.querySelector(".m3td-segment-head strong").textContent=tr(timelineMode?"segmentTabs":"assignByPrompt");
    const selectAll=section.querySelector('[data-action="selectAllSegments"]');
    if(selectAll){
      selectAll.checked=runCount===count;
      selectAll.indeterminate=runCount>0&&runCount<count;
      selectAll.onchange=()=>{
        const changed=setAllSegmentsRun(this.state.segmentConfig.segments,selectAll.checked);
        if(changed){this.sync();this.render();}
        this.setStatus(tr(selectAll.checked?"allSegmentsSelected":"allSegmentsCleared",{count}));
      };
    }
    const tabs=timelineMode?`<div class="m3td-segment-tabs">${this.state.segmentConfig.segments.map((s,i)=>`<span class="m3td-segment-tab" style="border-color:hsl(${this._segHue(i)} 75% 55%);${i===(this.activeSegment||0)?"background:#34505b":""}"><label class="m3td-segment-run" ><input type="checkbox" data-segment-run="${i}" ${s.run!==false?"checked":""}><span class="m3td-segment-run-badge">${esc(tr(s.run!==false?"segmentRunOn":"segmentRunOff"))}</span></label><button type="button" class="m3td-btn m3td-segment-tab-btn ${(i+1)===(this.genSegment||-1)?"gen-running":""}" data-select-segment="${i}">${esc(tr("segmentTitle",{index:i+1}))}</button></span>`).join("")}</div>`:"";
    list.innerHTML=tabs+this.state.segmentConfig.segments.map((segment,index)=>{
      if(timelineMode&&index!==(this.activeSegment||0))return "";
      const overlap=index?this.state.segmentConfig.segments[index-1].endFrame-segment.startFrame:0;
      const timing=timelineMode?tr("segmentTiming",{start:(segment.startFrame/24).toFixed(3),end:(segment.endFrame/24).toFixed(3),frames:segment.endFrame-segment.startFrame,overlap}):tr("segmentPromptMatch",{index:index+1});
      return `<section class="m3td-segment" data-segment="${index}">
      <div class="m3td-segment-title"><strong>${esc(tr("segmentTitle",{index:index+1}))}</strong>${timelineMode?"":`<label class="m3td-segment-run"><input type="checkbox" data-segment-run="${index}" ${segment.run!==false?"checked":""}>${esc(tr("runThisSegment"))}</label>`}<span>${esc(timing)}</span></div>
      <div class="m3td-segment-bins">
        <div class="m3td-segment-bin" data-segment-drop="images" data-segment-index="${index}"><label class="m3td-segment-bin-label">${esc(tr("segmentImages"))}</label><div class="m3td-segment-bin-list">${segment.images.map((id,i)=>this.segmentAssetHTML("images",id,i,index)).join("")}</div></div>
        <div class="m3td-segment-bin" data-segment-drop="audios" data-segment-index="${index}"><label class="m3td-segment-bin-label">${esc(tr("segmentAudio"))}</label><div class="m3td-segment-bin-list">${segment.audios.map((id,i)=>this.segmentAssetHTML("audios",id,i,index)).join("")}</div></div>
      </div>${timelineMode?`<label class="m3td-prompt-label">${esc(tr("segmentPrompt"))}<textarea class="m3td-segment-prompt" data-segment-prompt="${index}" placeholder="${esc(tr("segmentPrompt"))}">${esc(segment.prompt||"")}</textarea></label>`:""}</section>`;
    }).join("");
    for(const button of list.querySelectorAll("[data-select-segment]"))button.onclick=()=>{
      this.activeSegment=num(button.dataset.selectSegment);this.selectWindowGeometry();this.sync();this.render();
    };
    // Segment tabs are selection / prompt only. Insert, delete and reorder are
    // all performed on the timeline blocks (mixer style), not in this panel.
    for(const input of list.querySelectorAll("[data-segment-prompt]")){
      input.oninput=()=>{
        this.state.segmentConfig.segments[num(input.dataset.segmentPrompt)].prompt=input.value;
        this.sync();this.renderGlobalPromptState();
      };
      // Keep text editing inside the DOM widget under Nodes 2.0.
      for(const event of ["pointerdown","keydown","keyup"])input.addEventListener(event,e=>e.stopPropagation());
    }
    for(const input of list.querySelectorAll("[data-segment-run]")){
      input.onchange=()=>{this.state.segmentConfig.segments[num(input.dataset.segmentRun)].run=input.checked;this.sync();this.render();};
      for(const event of ["pointerdown","keydown","keyup"])input.addEventListener(event,e=>e.stopPropagation());
    }
    for(const button of list.querySelectorAll("[data-remove-segment-asset]")){button.onpointerdown=event=>event.stopPropagation();button.onclick=event=>{
      event.stopPropagation();
      const card=button.closest("[data-segment-asset]"),segment=this.state.segmentConfig.segments[num(card.dataset.segmentIndex)];
      segment[card.dataset.segmentKind]=segment[card.dataset.segmentKind].filter(id=>String(id)!==String(card.dataset.segmentAsset));
      this.sync();this.render();
    };}
    const clear=()=>{for(const item of list.querySelectorAll(".drag-over,.drop-before,.drop-after,.dragging"))item.classList.remove("drag-over","drop-before","drop-after","dragging");};
    const place=(kind,segmentIndex,targetId=null,after=true)=>{
      if(!this.assetDrag||this.assetDrag.kind!==kind)return false;
      const segment=this.state.segmentConfig.segments[segmentIndex];if(!segment)return false;
      let values=segment[kind].filter(id=>String(id)!==String(this.assetDrag.id));
      const limit=kind==="images"?MAX_SEGMENT_IMAGES:MAX_SEGMENT_AUDIOS;
      if(values.length>=limit){this.setStatus(tr(kind==="images"?"maxImages":"maxAudio"));return false;}
      if(targetId==null)values.push(this.assetDrag.id);
      else {const at=values.findIndex(id=>String(id)===String(targetId));values.splice(at<0?values.length:at+(after?1:0),0,this.assetDrag.id);}
      segment[kind]=values;return true;
    };
    for(const bin of list.querySelectorAll("[data-segment-drop]")){
      const kind=bin.dataset.segmentDrop,index=num(bin.dataset.segmentIndex);
      bin.ondragover=event=>{if(!this.assetDrag||this.assetDrag.kind!==kind)return;event.preventDefault();event.stopPropagation();event.dataTransfer.dropEffect=this.assetDrag.source==="library"?"copy":"move";bin.classList.add("drag-over");};
      bin.ondragleave=event=>{if(!bin.contains(event.relatedTarget))bin.classList.remove("drag-over");};
      bin.ondrop=event=>{if(!this.assetDrag||this.assetDrag.kind!==kind)return;event.preventDefault();event.stopPropagation();if(event.target.closest?.("[data-segment-asset]"))return;if(place(kind,index)){this.assetDrag=null;clear();this.sync();this.render();this.setStatus(tr("segmentUpdated",{index:index+1}));}};
    }
    for(const card of list.querySelectorAll("[data-segment-asset]")){
      const kind=card.dataset.segmentKind,index=num(card.dataset.segmentIndex),id=card.dataset.segmentAsset;
      card.ondragstart=event=>{if(event.target.closest?.("button,select,input")){event.preventDefault();return;}this.assetDrag={kind,id,source:"segment",segmentIndex:index};card.classList.add("dragging");event.dataTransfer.effectAllowed="copyMove";event.dataTransfer.setData("text/plain",id);};
      card.ondragover=event=>{if(!this.assetDrag||this.assetDrag.kind!==kind||this.assetDrag.id===id)return;event.preventDefault();event.stopPropagation();const rect=card.getBoundingClientRect(),after=event.clientX>=rect.left+rect.width/2;for(const other of card.parentElement.querySelectorAll("[data-segment-asset]"))other.classList.remove("drop-before","drop-after");card.classList.add(after?"drop-after":"drop-before");};
      card.ondrop=event=>{if(!this.assetDrag||this.assetDrag.kind!==kind)return;event.preventDefault();event.stopPropagation();const rect=card.getBoundingClientRect(),after=event.clientX>=rect.left+rect.width/2;if(place(kind,index,id,after)){this.assetDrag=null;clear();this.sync();this.render();this.setStatus(tr("segmentOrderUpdated",{index:index+1}));}};
      card.ondragend=()=>{this.assetDrag=null;clear();};
    }
  }

  renderTags() {
    const plan=this.referencePlan();
    const segment=this.hasSegmentWindows()?this.activeWindow():null;
    // Tag counts must reflect the slot-merged material actually sent to H3:
    // a segment bin overrides matching slots, other slots stay independent.
    const pictureIds=segment?mergedAssetIds(this.state.images,segment.images,MAX_SEGMENT_IMAGES):this.state.images.slice(0,MAX_SEGMENT_IMAGES).map(item=>String(item.id));
    const independentPictures=pictureIds.length;
    const videoText=plan.videoPieces.length ? tr("normalVideoRefs",{count:plan.videoPieces.length}) : tr("noNormalVideoRefs");
    const audioIds=segment?mergedAssetIds(this.state.audios,segment.audios,MAX_SEGMENT_AUDIOS,true):this.state.audios.filter(item=>item.audioMode!=="locked").slice(0,MAX_SEGMENT_AUDIOS).map(item=>String(item.id));
    const byId=new Map(this.state.audios.map(item=>[String(item.id),item]));
    const selectedAudios=audioIds.map(id=>byId.get(id)).filter(Boolean);
    const audioCount=selectedAudios.filter(item=>item.audioMode!=="locked").length;
    const lockedAudioCount=this.state.audios.filter(item=>item.audioMode==="locked").length;
    const audioTotal=plan.pairedAudioCount+audioCount;
    const pictureText=independentPictures ? tr("independentPictures",{count:independentPictures}) : tr("noIndependentPictures");
    const guideFrames=plan.guidePieces.reduce((sum,item)=>sum+item.frames,0);
    const fullGuides=plan.guidePieces.filter(item=>item.mode==="guide").length;
    const edgeGuides=plan.guidePieces.filter(item=>item.mode==="boundary").length;
    const guideParts=[fullGuides?tr("nativeFixed",{count:fullGuides}):"",edgeGuides?tr("boundaryFixed",{count:edgeGuides}):""].filter(Boolean).join(" + ");
    const guideText=plan.guidePieces.length ? tr("guideSummary",{parts:guideParts,frames:guideFrames}) : (plan.gapGuideCount ? tr("gapGuide",{count:plan.gapGuideCount}) : tr("noFixedGuide"));
    const standaloneAudio=[audioCount?tr("standaloneAudioRefs",{count:audioCount}):tr("noStandaloneAudio"),lockedAudioCount?tr("lockedAudioCount",{count:lockedAudioCount}):""].filter(Boolean).join(" + ");
    const pairedAudio=!this.state.videoAudioEnabled ? tr("videoAudioDisabled") : (plan.pairedAudioCount ? tr("pairedVideoAudio",{start:audioCount+1,end:audioTotal}) : tr("noVideoAudioLabels"));
    const segmentText=this.state.segmentConfig.count?tr("segmentFilterSummary",{count:this.state.segmentConfig.count}):tr("noSegmentFilter");
    this.root.querySelector(".m3td-tags").textContent = `${segmentText} · ${pictureText} · ${guideText} · ${videoText} · ${standaloneAudio} · ${pairedAudio}`;
  }

  splitSelected() {
    const index=this.state.videoClips.findIndex(c=>c.id===this.selectedId); if(index<0)return;
    const clip=this.state.videoClips[index], cut=this.playhead-clip.start;
    if(cut<=5/24 || cut>=clip.duration-5/24){this.setStatus(tr("playheadInsideClip"));return;}
    const right={...clip,id:uid(),start:this.playhead,duration:clip.duration-cut,trimStart:clip.trimStart+cut};
    clip.duration=cut; this.state.videoClips.splice(index+1,0,right); this.selectedId=right.id; this.sync();this.render();
  }

  fitTimeline() {
    const duration=this.timelineDuration(), available=Math.max(300,this.viewport.clientWidth-10);this.zoom=clamp(available/duration,24,180);this.render();
  }

  fitSelectionToGapAt(time) {
    if(this.hasSegmentWindows())return;
    const gaps=this.timelineGaps();
    if(!gaps.length){this.setStatus(tr("noMatchingGap"));return;}
    const gap=gaps.reduce((best,current)=>{
      const distance=time<current.start?current.start-time:time>current.start+current.duration?time-current.start-current.duration:0;
      const bestDistance=time<best.start?best.start-time:time>best.start+best.duration?time-best.start-best.duration:0;
      return distance<bestDistance?current:best;
    });
    this.state.selection.start=gap.start;this.state.selection.duration=gap.duration;this.playhead=gap.start;
    this.sync();this.render();this.setStatus(tr("selectionMatchedGap",{duration:gap.duration.toFixed(2)}));
  }

  fitSelectionToNearestGap() {
    const anchor=this.state.selection.start+this.state.selection.duration/2;
    this.fitSelectionToGapAt(anchor);
  }

  setStatus(message, progress=null) { this.status.textContent=message; if(progress!=null)this.progress.style.width=`${clamp(progress,0,1)*100}%`; }
  setEngine(name) {
    const tela=this.engineLights&&this.engineLights.tela;
    const comfyui=this.engineLights&&this.engineLights.comfyui;
    if(!tela||!comfyui)return;
    tela.classList.remove("on-tela");
    comfyui.classList.remove("on-comfyui");
    const n=(name||"").toLowerCase();
    if(n.includes("tela"))tela.classList.add("on-tela");
    else if(n.includes("comfyui")||n.includes("selflift"))comfyui.classList.add("on-comfyui");
  }
  // 生成阶段进度面板（模型加载 / 低清采样 / 高清采样 / VAE 解码）。
  // 复用段进度事件的 stage 字段，前面的阶段自动标记完成，当前阶段高亮闪烁。
  static get STAGE_ORDER() { return ["model_load", "low_sample", "high_sample", "vae_decode"]; }
  resetGenStage() {
    if (!this.genStageEl) return;
    this.stageSegEl.textContent = tr("genStageIdle");
    for (const row of this.stageRows) {
      row.classList.remove("is-running", "is-done");
      const state = row.querySelector(".m3td-gen-stage-state");
      if (state) state.textContent = tr("stagePending");
    }
  }
  setGenStage(detail) {
    if (!this.genStageEl) return;
    const stage = String(detail?.stage || "");
    const seg = Math.max(0, num(detail?.segment));
    const total = Math.max(0, num(detail?.segment_total));
    if (seg > 0 && total > 0) this.stageSegEl.textContent = tr("genStageSegment", {seg, total});
    const order = TimelineDirectorUI.STAGE_ORDER;
    if (stage === "done") {
      for (const row of this.stageRows) {
        row.classList.remove("is-running");
        row.classList.add("is-done");
        const state = row.querySelector(".m3td-gen-stage-state");
        if (state) state.textContent = tr("stageComplete");
      }
      this.stageSegEl.textContent = tr("stageDone");
      return;
    }
    const idx = order.indexOf(stage);
    if (idx < 0) return;
    const step = Math.max(0, num(detail?.step));
    const stepTotal = Math.max(0, num(detail?.step_total));
    for (let i = 0; i < this.stageRows.length; i++) {
      const row = this.stageRows[i];
      const state = row.querySelector(".m3td-gen-stage-state");
      const stageKey = row.dataset.stage;
      const stageIdx = order.indexOf(stageKey);
      row.classList.remove("is-running", "is-done");
      if (stageIdx < idx) {
        row.classList.add("is-done");
        if (state) state.textContent = tr("stageComplete");
      } else if (stageIdx === idx) {
        row.classList.add("is-running");
        if (state) state.textContent = (stage !== "model_load" && stepTotal > 0)
          ? tr("stageSteps", {step, total: stepTotal}) : tr("stageRunning");
      } else if (state) {
        state.textContent = tr("stagePending");
      }
    }
  }
  // 只切换下方段落按钮的 gen-running 类，不重建 DOM（避免打断正在编辑的提示词）。
  syncGenTabHighlight() {
    const tabs = this.root.querySelectorAll(".m3td-segment-tab-btn[data-select-segment]");
    for (const btn of tabs) {
      const running = (num(btn.dataset.selectSegment) + 1) === this.genSegment;
      btn.classList.toggle("gen-running", running);
    }
  }
  // 后端段进度事件：更新 GEN N 高亮段 + 状态栏/进度条。finish 时清除高亮。
  setGenProgress(detail) {
    const phase = String(detail?.phase || "");
    const segment = Math.max(0, num(detail?.segment));
    const total = Math.max(0, num(detail?.segment_total));
    // 2026-12-29: informational events (reference-image encoding progress, skip
    // warnings, selection-run summaries) carry no stage/segment. Surface them in
    // the status ticker so the panel is never silent during the long pre-sampling
    // phase — that silence used to read as "clicked run, nothing happened".
    if (phase === "info") {
      if (detail?.msg) this.setStatus(String(detail.msg));
      return;
    }
    // 任务结束事件必须最先处理：后端 finish 事件同时带 stage="done"，
    // 若先判断 stage 就会在这里提前 return，引擎指示灯永远等不到熄灭。
    if (phase === "finish") {
      this.genSegment = -1;
      this.setEngine("");
      this.setGenStage({stage: "done", segment, segment_total: total});
      this.clearGenPreview();
      this.setStatus("", 1);
      this.renderTimeline();
      this.syncGenTabHighlight();
      return;
    }
    if (detail?.engine) this.setEngine(detail.engine);
    // 阶段文字进度（phase=stage）：广播阶段给面板，同时点亮对应 GEN N 段。
    if (detail?.stage != null) {
      this.setGenStage(detail);
      if (detail.stage === "done") { this.setEngine(""); return; }
    }
    if (segment < 1) return;
    this.genSegment = segment;
    this.setStatus("", total > 0 ? segment/total : null);
    this.renderTimeline();
    this.syncGenTabHighlight();
  }
  clearGenProgress() {
    const hadSegment = this.genSegment !== -1;
    this.genSegment = -1;
    this.resetGenStage();
    // 兜底：队列被取消或异常中断时同样熄灭引擎指示灯。
    this.setEngine("");
    if (hadSegment) { this.renderTimeline(); this.syncGenTabHighlight(); }
  }

  // 后端段画面预览事件：把低清动图放进「低清视频监看」面板。
  // detail.live=true 表示采样过程中（含低分辨率前 6 步）的实时预览；
  // detail.live=false 是本段采样+解码完成后的最终预览。
  // 预览期间暂停源视频预览并隐藏播放按钮，结束后由 clearGenPreview 恢复。
  showGenPreview(detail) {
    if (!this.previewGen) return;
    const b64 = String(detail?.image_b64 || "");
    if (!b64) return;
    const seg = Math.max(0, num(detail?.segment));
    const total = Math.max(0, num(detail?.segment_total));
    const mime = String(detail?.mime || "image/webp");
    const src = b64.startsWith("data:") ? b64 : `data:${mime};base64,${b64}`;
    const live = detail?.live === true;
    // 同一张图（相同 base64）重复推送时不要重设 src，避免动画每步从头播放闪烁。
    const unchanged = this.previewGen.dataset.srcKey === b64 && this.previewGen.style.display === "block";
    this.genPreviewActive = true;
    this.previewVideo?.pause();
    this.previewVideo.style.display = "none";
    this.previewEmpty.style.display = "none";
    if (this.previewPlay) this.previewPlay.style.display = "none";
    this.previewGen.dataset.seg = String(seg);
    this.previewGen.dataset.live = live ? "1" : "0";
    if (!unchanged) {
      this.previewGen.dataset.srcKey = b64;
      this.previewGen.src = src;
    }
    this.previewGen.style.display = "block";
    this.previewName.textContent = "";
    this.previewTime.textContent = "";
  }

  clearGenPreview() {
    if (!this.previewGen) return;
    const wasActive = this.genPreviewActive;
    this.genPreviewActive = false;
    if (this.previewGen.dataset.seg) delete this.previewGen.dataset.seg;
    if (this.previewGen.dataset.live) delete this.previewGen.dataset.live;
    if (this.previewGen.dataset.srcKey) delete this.previewGen.dataset.srcKey;
    this.previewGen.removeAttribute("src");
    this.previewGen.style.display = "none";
    if (this.previewPlay) this.previewPlay.style.display = "";
    if (wasActive) this.schedulePreviewUpdate(true);
  }

  // 成片播放区：渲染完成后由 onExecuted 钩子调用，把保存的视频放进
  // 「低清视频监看」右侧的独立播放区（不占用监看面板本身）。
  showFinalVideo(entry, options = {}) {
    if (!this.finalVideo) return;
    const filename = String(entry?.filename || "");
    const subfolder = String(entry?.subfolder || "");
    const type = String(entry?.type || "output");
    if (!filename) return;
    const url = `/view?filename=${encodeURIComponent(filename)}&subfolder=${encodeURIComponent(subfolder)}&type=${encodeURIComponent(type)}`;
    if (url === this.finalVideoUrl) return; // 同一文件重复推送不重设 src
    this.finalVideoUrl = url;
    try { this.finalVideo.pause(); } catch (_) { /* ignore */ }
    this.finalVideo.src = url;
    this.finalVideo.style.display = "block";
    if (this.finalVideoEmpty) this.finalVideoEmpty.style.display = "none";
    if (this.finalVideoName) this.finalVideoName.textContent = filename;
    this.setFinalPlayButton(false);
    this.resetFinalControls();
    const autoplay = (this.node.widgets || []).some((w) => w.name === "autoplay" && w.value === true);
    if (autoplay && options?.autoplay !== false) {
      const p = this.finalVideo.play?.();
      // 有声自动播放常被浏览器拦截 → 明确提示用户点播放，而不是静默失败
      if (p?.catch) p.catch(() => { this.setStatus(tr("autoplayBlocked")); });
    }
  }

  /** 换片/清空时把进度条、时间、音量控件复位 */
  resetFinalControls() {
    if (this.finalSeek) this.finalSeek.value = "0";
    if (this.finalTime) this.finalTime.textContent = "0:00 / 0:00";
    this.finalSeeking = false;
  }

  clearFinalVideo() {
    if (!this.finalVideo) return;
    this.finalVideoUrl = "";
    try { this.finalVideo.pause(); } catch (_) { /* ignore */ }
    this.finalVideo.removeAttribute("src");
    this.finalVideo.style.display = "none";
    if (this.finalVideoEmpty) {
      this.finalVideoEmpty.style.display = "block";
      this.finalVideoEmpty.textContent = tr("finalVideoEmpty");
    }
    if (this.finalVideoName) this.finalVideoName.textContent = "";
    this.setFinalPlayButton(false);
    this.resetFinalControls();
  }

  toggleFinalPlayback() {
    if (!this.finalVideo) return;
    if (!this.finalVideo.src) return;
    if (this.finalVideo.paused) {
      const p = this.finalVideo.play?.();
      if (p?.catch) p.catch(() => {
        // 浏览器拦截了自动播放（有声时常见）：提示用户手动点播放
        this.setStatus(tr("autoplayBlocked"));
      });
      this.setFinalPlayButton(true);
    } else {
      this.finalVideo.pause();
      this.setFinalPlayButton(false);
    }
  }

  setFinalPlayButton(playing) {
    if (this.finalVideoPlayBtn) {
      this.finalVideoPlayBtn.textContent = playing ? tr("finalVideoPause") : tr("finalVideoPlay");
    }
    if (this.finalToggleBtn) {
      this.finalToggleBtn.textContent = playing ? "❚❚" : "▶";
      this.finalToggleBtn.title = playing ? tr("finalVideoPause") : tr("finalVideoPlay");
    }
  }

  /** 成片播放控制条：播放/暂停、音量（记忆偏好）、静音、进度拖动 */
  bindFinalControls() {
    const v = this.finalVideo;
    if (!v) return;
    // 音量偏好记忆（跨会话保留）
    // 注意：localStorage 没有记录时 getItem 返回 null，而 Number(null) === 0，
    // 直接用会把音量变成 0（静音）—— 必须先判空。
    let vol = 1;
    try {
      const raw = localStorage.getItem("xnd.finalVolume");
      if (raw !== null && raw !== "") {
        const saved = Number(raw);
        if (Number.isFinite(saved) && saved >= 0 && saved <= 1) vol = saved;
      }
    } catch (_) { /* ignore */ }
    v.volume = vol;
    v.muted = false;
    if (this.finalVol) this.finalVol.value = String(Math.round(vol * 100));

    const fmt = (sec) => {
      const s = Math.max(0, Math.floor(Number(sec) || 0));
      return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    };
    const paintTime = () => {
      if (!this.finalTime) return;
      const dur = Number.isFinite(v.duration) ? v.duration : 0;
      this.finalTime.textContent = `${fmt(v.currentTime)} / ${fmt(dur)}`;
      if (this.finalSeek && !this.finalSeeking && dur > 0) {
        this.finalSeek.value = String(Math.round((v.currentTime / dur) * 1000));
      }
    };
    const paintMute = () => {
      if (!this.finalMuteBtn) return;
      const silent = v.muted || v.volume === 0;
      this.finalMuteBtn.textContent = silent ? "🔇" : "🔊";
      this.finalMuteBtn.title = silent ? tr("finalVideoUnmute") : tr("finalVideoMute");
    };
    paintTime();
    paintMute();

    if (this.finalToggleBtn) {
      this.finalToggleBtn.onclick = (e) => { e.stopPropagation(); this.toggleFinalPlayback(); };
    }
    if (this.finalMuteBtn) {
      this.finalMuteBtn.onclick = (e) => {
        e.stopPropagation();
        v.muted = !v.muted;
        if (!v.muted && v.volume === 0) {
          v.volume = 1;
          if (this.finalVol) this.finalVol.value = "100";
        }
        paintMute();
      };
    }
    if (this.finalVol) {
      this.finalVol.oninput = (e) => {
        e.stopPropagation();
        const val = Math.max(0, Math.min(1, Number(this.finalVol.value) / 100));
        v.volume = val;
        if (val > 0 && v.muted) v.muted = false;
        try { localStorage.setItem("xnd.finalVolume", String(val)); } catch (_) { /* ignore */ }
        paintMute();
      };
    }
    if (this.finalSeek) {
      this.finalSeek.oninput = (e) => {
        e.stopPropagation();
        this.finalSeeking = true;
        const dur = Number.isFinite(v.duration) ? v.duration : 0;
        if (dur > 0) v.currentTime = (Number(this.finalSeek.value) / 1000) * dur;
      };
      this.finalSeek.onchange = () => { this.finalSeeking = false; };
    }
    v.addEventListener("timeupdate", paintTime);
    v.addEventListener("loadedmetadata", paintTime);
    v.addEventListener("durationchange", paintTime);
    v.addEventListener("play", () => this.setFinalPlayButton(true));
    v.addEventListener("pause", () => this.setFinalPlayButton(false));
    v.addEventListener("volumechange", paintMute);
    // 控制条上的交互不要冒泡到画布（否则会拖动节点）
    const ctl = this.root.querySelector(".m3td-final-ctl");
    if (ctl) for (const event of ["pointerdown", "keydown", "keyup", "wheel"]) {
      ctl.addEventListener(event, (e) => e.stopPropagation());
    }
  }

  applyPresetPayload(payload) {
    if(!payload?.timeline||typeof payload.timeline!=="object")throw new Error("Preset timeline is missing");
    this.state=normalizeState(payload.timeline);
    if(this.isPlanner&&shouldRepairUpscalerSelection(this.state.secondPassModel)){
      this.state.secondPassModel=preferredH3Upscaler();
    }
    // Reset all selection-dependent UI state before widget callbacks run. A
    // previous four-segment preset can leave activeSegment=3; importing a
    // one-segment preset must not let generation_seconds edit that stale slot.
    this.activeSegment=this.state.segmentConfig.activeIndex||0;
    this.segmentCountDraft=this.state.segmentConfig.count;
    this.selectedId=null;
    this.playhead=this.state.selection.start;
    this.previewClipId=null;
    for(const [name,value] of [["width",payload.width],["height",payload.height],["generation_seconds",payload.generation_seconds]]){
      const widget=this.node.widgets?.find(item=>item.name===name);
      if(!widget||value==null)continue;
      widget.value=value;
      if(name==="generation_seconds"){
        this._syncingGeneration=true;
        try{widget.callback?.(value);}finally{this._syncingGeneration=false;}
      }else widget.callback?.(value);
    }
    // Re-sync the resolution selector to the preset's W/H. A preset may carry a
    // saved resolution selection (honoured as-is); otherwise infer from W/H.
    if(this.isPlanner){
      const presetRes=payload.timeline?.resolution;
      const w=num(this.widthWidget?.value,0), h=num(this.heightWidget?.value,0);
      if(presetRes&&typeof presetRes==="object"&&!isCustomAspectRatio(presetRes.aspectRatio)&&w>0&&h>0){
        this.state.resolution={aspectRatio:normalizeAspectRatioLabel(presetRes.aspectRatio),megapixels:clampMegapixels(presetRes.megapixels,DEFAULT_MEGAPIXELS)};
        this.applyResolutionSelector(this.state.resolution.aspectRatio,this.state.resolution.megapixels);
      }else if(w>0&&h>0){
        const label=inferAspectRatioLabel(w,h)||CUSTOM_ASPECT_RATIO;
        this.state.resolution={aspectRatio:label,megapixels:isCustomAspectRatio(label)?clampMegapixels(presetRes?.megapixels,DEFAULT_MEGAPIXELS):Math.round(clampMegapixels((w*h)/(1024*1024),DEFAULT_MEGAPIXELS)*10)/10};
        if(!isCustomAspectRatio(label))this.applyResolutionSelector(label,this.state.resolution.megapixels);
      }
    }
    this.sync(false);
    this.render();
    this.setStatus(tr("presetLoaded",{name:payload.name||"preset"}));
  }

  // Start a fresh task: reset every piece of editor state back to emptyState
  // (timeline clips, images, audios, all segment windows/prompts, global prompt,
  // selection, export mode), clear the generation/preview overlays, persist to
  // the widget and re-render. Old segment caches are cleared best-effort so a
  // new task cannot reuse stale generated frames.
  async newProject() {
    if(!window.confirm(tr("newProjectConfirm"))){this.setStatus(tr("newProjectCancelled"));return;}
    try{this.previewVideo?.pause();}catch(_){}
    // Fresh state object, normalized exactly like a brand-new node. Reset all
    // selection-dependent UI state first (mirrors applyPresetPayload) so any
    // async preview refresh triggered by clearGenPreview reads the empty state.
    this.state = normalizeState(emptyState());
    this.activeSegment = 0;
    this.segmentCountDraft = this.state.segmentConfig.count;
    this.selectedId = null;
    this.playhead = this.state.selection.start;
    this.previewClipId = null;
    for(const widget of this.node.widgets||[]){
      if(widget.name==="generation_seconds"){
        this._syncingGeneration=true;
        widget.value=this.state.selection.duration;
        try{widget.callback?.(widget.value);}finally{this._syncingGeneration=false;}
      }
    }
    this.clearGenProgress();
    this.clearGenPreview();
    try{this.clearFinalVideo();}catch(_){}
    this.sync(false);
    this.render();
    this.setStatus(tr("newProjectDone"),1);
    // Best-effort cache cleanup: a fresh task must not reuse stale segment frames.
    try{await this.clearSegmentCache({quiet:true,skipConfirm:true});}catch(_){}
  }

  async exportDirectorPack() {
    if(this.uploading){this.setStatus(tr("uploadBusy"));return;}
    this.uploading=true;
    this.setStatus(tr("packExporting"),0.2);
    try{
      const response=await api.fetchApi("/minimax_h3_timeline/pack/export",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({timeline:this.state}),
      });
      if(!response.ok){
        let payload={};try{payload=await response.json();}catch(_){}
        throw new Error(payload?.error||`HTTP ${response.status}`);
      }
      const blob=await response.blob();
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;
      link.download=`timeline_director_pack_${Date.now()}.m3tdpack.zip`;
      document.body.appendChild(link);link.click();link.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
      this.setStatus(tr("packExported",{count:(this.state.images?.length||0)+(this.state.audios?.length||0)+(this.state.videoClips?.length||0)}));
    }catch(error){
      console.error("[xiaoneng_director] Pack export failed",error);
      this.setStatus(tr("packExportFailed",{error:error.message}));
    }finally{this.uploading=false;setTimeout(()=>{this.progress.style.width="0";},800);}
  }

  async importDirectorPack(file) {
    if(this.uploading){this.setStatus(tr("uploadBusy"));return;}
    if(file.size>MAX_UPLOAD_BYTES){this.setStatus(tr("tooLarge"));return;}
    const confirmed=window.confirm(tr("packImportConfirm"));
    if(!confirmed)return;
    this.uploading=true;
    this.setStatus(tr("packImporting"),0.2);
    try{
      const form=new FormData();
      form.append("pack",file,file.name);
      const response=await api.fetchApi("/minimax_h3_timeline/pack/import",{method:"POST",body:form});
      let payload={};try{payload=await response.json();}catch(_){}
      if(!response.ok)throw new Error(payload?.error||`HTTP ${response.status}`);
      const timeline=payload.state||payload.timeline;
      if(!timeline||typeof timeline!=="object")throw new Error(tr("packImportFailed",{error:"invalid timeline"}));
      // 导演包后端已把 output.width/height 写入 state；提取出来传给 widget，
      // 否则 applyPresetPayload 读不到 payload.width/height，字段保持旧值。
      const packPayload={timeline,name:payload.format||"pack"};
      if(timeline.width!=null)packPayload.width=timeline.width;
      if(timeline.height!=null)packPayload.height=timeline.height;
      this.applyPresetPayload(packPayload);
      const missingCount=Array.isArray(payload.missing)?payload.missing.length:0;
      this.setStatus(tr("packImported",{format:payload.format||"pack",missing:missingCount}));
      // 导入新导演包后，旧的分段缓存往往与新时间线不匹配，可能让未勾选段
      // 无缓存可填充或被错误复用。询问是否清理（复用清理按钮的同一套逻辑）。
      try{
        const cleared=await this.clearSegmentCache({
          confirmMessage:tr("packImportClearCacheConfirm"),
          silentCancel:true,
          quiet:true,
        });
        if(cleared&&cleared.deleted>0){
          this.setStatus(tr("packImportCacheCleared",{count:cleared.deleted}),1);
        }
      }catch(cacheError){
        console.warn("[xiaoneng_director] post-import cache cleanup skipped",cacheError);
      }
    }catch(error){
      console.error("[xiaoneng_director] Pack import failed",error);
      this.setStatus(tr("packImportFailed",{error:error.message}));
    }finally{this.uploading=false;setTimeout(()=>{this.progress.style.width="0";},800);}
  }

  async clearSegmentCache(options={}) {
    // options.confirmMessage: 自定义确认文案（导入导演包后复用本函数时给出语境提示）
    // options.silentCancel:   取消时是否不弹"已取消"状态（导入流程静默取消）
    // options.quiet:          成功后是否不改动状态栏（由调用方自行汇报）
    if(this.clearingCache)return false;
    this.clearingCache=true;
    try{
      const statsResponse=await api.fetchApi("/minimax_h3_timeline/cache/stats",{
        method:"POST",headers:{"Content-Type":"application/json"},body:"{}",
      });
      const stats=await responseJSON(statsResponse);
      if(!statsResponse.ok||stats.error){
        throw new Error(stats.error||tr("clearCacheStatsFailed",{status:statsResponse.status}));
      }
      const size=formatBytes(stats.bytes);
      if(!Number(stats.count||0)){
        // 没有缓存文件则无需打扰用户（含导入导演包场景）：静默略过、不弹确认。
        if(!options.quiet)this.setStatus(tr("cacheCleared",{count:0,size}));
        return {deleted:0,freed:0,noCache:true};
      }
      const message=options.confirmMessage||tr("clearCacheConfirm",{count:stats.count,size});
      // skipConfirm: caller already obtained consent (e.g. New Project clears
      // caches as part of its own confirmed reset) — do not prompt twice.
      if(!options.skipConfirm&&!window.confirm(message)){
        if(!options.silentCancel&&!options.quiet)this.setStatus(tr("clearCacheCancelled"));
        return false;
      }
      if(!options.quiet)this.setStatus(tr("clearingCache"),0.25);
      const response=await api.fetchApi("/minimax_h3_timeline/cache/clear",{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({scope:"all"}),
      });
      const result=await responseJSON(response);
      if(!response.ok||result.error){
        throw new Error(result.error||tr("clearCacheFailed",{status:response.status}));
      }
      const note=Array.isArray(result.errors)&&result.errors.length
        ?tr("clearCachePartial",{count:result.errors.length}):"";
      if(!options.quiet)this.setStatus(tr("cacheCleared",{count:result.deleted,size:formatBytes(result.freed)})+note,1);
      return {...result,note};
    }catch(error){
      console.error("[xiaoneng_director] Cache clear failed",error);
      if(!options.quiet)this.setStatus(tr("clearCacheFailed",{error:error.message}),0);
      return false;
    }finally{this.clearingCache=false;setTimeout(()=>{this.progress.style.width="0";},800);}
  }

  async addFile(kind,file) {
    if(this.uploading)return;
    this.uploading=true;
    try{
      if(file.size<=0)throw new Error(tr("emptyFile"));
      if(file.size>MAX_UPLOAD_BYTES)throw new Error(tr("tooLarge"));
      const serverName=`${Date.now()}_${Math.random().toString(36).slice(2,7)}_${file.name.replace(/[^\w.()\-\u4e00-\u9fff]+/gu,"_")}`;
      const data=new FormData();
      data.append("image",file,serverName);
      data.append("type","input");
      data.append("subfolder",UPLOAD_SUBFOLDER);
      this.setStatus(tr("uploading",{name:file.name}),0.15);
      const uploadResponse=await api.fetchApi("/upload/image",{method:"POST",body:data});
      const uploadPayload=await responseJSON(uploadResponse);
      if(!uploadResponse.ok){
        const hint=uploadResponse.status===413?tr("uploadSizeHint"):"";
        throw new Error(uploadPayload.error||tr("uploadFailed",{status:uploadResponse.status,hint}));
      }
      const uploadedFile=uploadedRelativePath(uploadPayload);
      this.setStatus(tr("checking",{name:file.name}),0.75);
      const infoResponse=await api.fetchApi("/minimax_h3_timeline/media_info",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({filename:uploadedFile,kind}),
      });
      const info=await responseJSON(infoResponse);
      if(!infoResponse.ok||info.error)throw new Error(info.error||tr("mediaCheckFailed",{status:infoResponse.status}));
      if(kind==="video"){
        if(!info.hasVideo)throw new Error(tr("noVideoTrack"));
        const start=this.state.videoClips.reduce((m,c)=>Math.max(m,c.start+c.duration),0);
        const duration=Math.max(5/24,num(info.duration,5));
        const referenceWidth=alignReferenceDimension(this.node.widgets?.find(widget=>widget.name==="width")?.value||info.width||832);
        const referenceHeight=alignReferenceDimension(this.node.widgets?.find(widget=>widget.name==="height")?.value||info.height||480);
        const clip={id:uid(),file:info.filename,name:file.name,start,duration,trimStart:0,sourceDuration:duration,hasAudio:!!info.hasAudio,referenceMode:"edit",referenceWidth,referenceHeight,peaks:info.peaks||[],proxy:""};
        this.state.videoClips.push(clip);this.selectedId=clip.id;
      }else if(kind==="image"){
        const asset={id:uid(),file:info.filename,name:file.name,width:info.width||0,height:info.height||0};
        this.state.images.push(asset);
        if(this.state.segmentConfig.count===1&&this.state.segmentConfig.segments[0].images.length<MAX_SEGMENT_IMAGES)this.state.segmentConfig.segments[0].images.push(asset.id);
      }else {
        if(!info.hasAudio)throw new Error(tr("noAudioTrack"));
        const asset={id:uid(),file:info.filename,name:file.name,duration:info.duration||0,trimStart:0,audioMode:"reference"};
        this.state.audios.push(asset);
        if(this.state.segmentConfig.count===1&&this.state.segmentConfig.segments[0].audios.length<MAX_SEGMENT_AUDIOS)this.state.segmentConfig.segments[0].audios.push(asset.id);
      }
      this.sync();this.render();this.setStatus(tr("addedFile",{name:file.name}),1);
    }catch(error){console.error("[xiaoneng_director]",error);this.setStatus(tr("failed",{error:error.message}),0);}
    finally{this.uploading=false;setTimeout(()=>{this.progress.style.width="0";},800);}
  }

  reload() {
    this.previewVideo?.pause();this.state=normalizeState(this.readWidget());
    const repaired=this.isPlanner&&shouldRepairUpscalerSelection(this.state.secondPassModel);
    if(repaired)this.state.secondPassModel=preferredH3Upscaler();
    this.activeSegment=this.state.segmentConfig.activeIndex||0;this.segmentCountDraft=this.state.segmentConfig.count;this.selectedId=null;this.playhead=this.state.selection.start;this.previewClipId=null;this.bindGenerationWidget();this.syncGenerationWidget();
    if(repaired)this.sync(false);
    this.render();
  }
  destroy() {
    cancelAnimationFrame(this.previewRAF);cancelAnimationFrame(this.dragRAF);cancelAnimationFrame(this.layoutRAF);this.contentResizeObserver?.disconnect();this.previewVideo?.pause();window.removeEventListener("pointermove",this.pointerMove,true);window.removeEventListener("pointerup",this.pointerUp,true);window.removeEventListener("pointercancel",this.pointerUp,true);
    this.stage?.removeEventListener("pointerdown",this.timelinePointerDown,true);
    this.root.removeEventListener("wheel",this.forwardWheel,true);
    if(this.externalDropHandlers){
      this.root.removeEventListener("dragenter",this.externalDropHandlers.showDropTarget,true);
      this.root.removeEventListener("dragover",this.externalDropHandlers.showDropTarget,true);
      this.root.removeEventListener("dragleave",this.externalDropHandlers.hideDropTarget,true);
      this.root.removeEventListener("drop",this.externalDropHandlers.receiveFiles,true);
    }
  }
}

// 段生成进度（AIMixer同款）：后端构图展开后逐个执行段时广播，点亮时间线 GEN N。
// 进度事件来自内部展开节点、不带 planner node_id；同一时刻只有一轮生成，
// 故广播给所有导演台实例，各实例高亮自身对应的段号（无对应段则自然不亮）。
function broadcastGenProgress(detail){
  const nodes=app.graph?.nodes||[];
  for(const node of nodes){
    const ui=node?.__m3td;
    if(ui&&typeof ui.setGenProgress==="function"){
      try{ui.setGenProgress(detail);}catch(error){console.warn("[xiaoneng_director] progress",error);}
    }
  }
}
function clearAllGenProgress(){
  const nodes=app.graph?.nodes||[];
  for(const node of nodes){
    const ui=node?.__m3td;
    if(ui&&typeof ui.clearGenProgress==="function"){
      try{ui.clearGenProgress();}catch(_){}
    }
  }
}
api.addEventListener("minimax_h3_timeline_progress",event=>{
  const detail=event?.detail;
  if(!detail||typeof detail!=="object")return;
  broadcastGenProgress(detail);
});
// 2026-12-29：WS 补漏轮询。嵌入代理环境（DSH 面板 iframe）里 WS 可能丢事件或
// 中途断连，阶段面板与 GEN 段高亮会静止；后端 stage_state 事件环暴露
// /xiaoneng-director/stage-events?after=<seq>，这里按单调 seq 拉差量、走与 WS
// 完全相同的 dispatch 入口，两个界面因此收敛到同一份事实源。
(function(){
  let lastSeq=-1;
  async function pollStageEvents(){
    try{
      const r=await fetch("/xiaoneng-director/stage-events?after="+lastSeq,{cache:"no-store"});
      if(!r.ok)return;
      const j=await r.json();
      const evs=Array.isArray(j&&j.events)?j.events:[];
      for(const ev of evs){
        const s=Number(ev&&ev.seq);
        if(Number.isFinite(s)&&s>=0)lastSeq=Math.max(lastSeq,s);
        if(ev&&typeof ev==="object")broadcastGenProgress(ev);
      }
    }catch(_){/* 端点缺失时退回纯 WS 路径 */}
  }
  setInterval(pollStageEvents,2000);
})();
// 后端段画面预览事件：广播给所有导演台实例，把刚生成的段低清动图
// 显示进各自的「低清视频监看」面板（与进度事件同样不带 node_id）。
api.addEventListener("minimax_h3_timeline_preview",event=>{
  const detail=event?.detail;
  if(!detail||typeof detail!=="object")return;
  const nodes=app.graph?.nodes||[];
  for(const node of nodes){
    const ui=node?.__m3td;
    if(ui&&typeof ui.showGenPreview==="function"){
      try{ui.showGenPreview(detail);}catch(error){console.warn("[xiaoneng_director] preview",error);}
    }
  }
});
function clearAllGenPreview(){
  const nodes=app.graph?.nodes||[];
  for(const node of nodes){
    const ui=node?.__m3td;
    if(ui&&typeof ui.clearGenPreview==="function"){
      try{ui.clearGenPreview();}catch(_){}
    }
    // v0.44.10：成片播放区不再随队列结束清空——executing(null) 在全部 onExecuted
    // 之后才到，清早于展示会把刚放进来的新分段视频立刻抹掉（用户报「成品播放区
    // 没有更新新生成的视频分段」）。旧视频由下一次 showFinalVideo 覆盖。
  }
}
// 兜底：队列执行结束/被取消时清除残留高亮与预览（finish 未发出的异常路径）。
api.addEventListener("executing",event=>{
  if(event.detail!=null)return;
  clearAllGenProgress();
  clearAllGenPreview();
});

app.registerExtension({
  name: "Xiaoneng.Director",
  async beforeRegisterNodeDef(nodeType,nodeData) {
    if(nodeData.name==="MiniMaxH3TimelineSelfLiftSampler"){
      const values=nodeData?.input?.required?.upscaler_model?.[0];
      selfLiftUpscalerModels=Array.isArray(values)
        ? values.filter(name=>name!=="none")
        : [];
      return;
    }
    if(DEV_ONLY_NODE_NAMES.has(nodeData.name))return;
    if(nodeData.name==="MiniMaxH3FiniteSegmentSampler"){
      const originalConfigure=nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure=function(info){
        const result=originalConfigure?.apply(this,arguments);
        const legacy=Array.isArray(info?.widgets_values)&&info.widgets_values.length>=5?info.widgets_values:null;
        const named=info?.widgets_values_named;
        const values={
          seed:named?.seed??legacy?.[0],
          continue_audio_latent:named?.continue_audio_latent??legacy?.[2],
          ref_image_size:named?.ref_image_size??legacy?.[4],
        };
        for(const [name,value] of Object.entries(values)){
          const widget=this.widgets?.find(item=>item.name===name);
          if(widget&&value!==undefined)widget.value=value;
        }
        return result;
      };
      return;
    }
    if(!TIMELINE_NODE_NAMES.has(nodeData.name))return;
    await ensureTimelineLocale();
    installStyles();
    const originalCreated=nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated=function(){
      const result=originalCreated?.apply(this,arguments);
      const timelineWidget=this.widgets?.find(w=>w.name==="timeline_data");
      if(timelineWidget){
        timelineWidget.type="hidden"; timelineWidget.computeSize=()=>[0,-4];
        // Modern ComfyUI may recreate/reset DOM widget wrappers while a node is
        // resized.  Hiding the textarea only once therefore leaves an invisible
        // full-node overlay which still intercepts canvas drags.  Keep a small
        // idempotent hider on the node and run it after every relevant lifecycle
        // event.  Hide the real `.dom-widget` host, not its canvas transform
        // parent (`.isolate`).
        this.__m3tdHideTimelineWidget=()=>{
          const timelineElement=timelineWidget.element || timelineWidget.inputEl;
          if(!timelineElement)return false;
          const timelineHost=timelineElement.closest?.(".dom-widget") || timelineElement.parentElement;
          timelineElement.style.setProperty("display","none","important");
          timelineElement.style.setProperty("pointer-events","none","important");
          if(timelineHost){
            timelineHost.style.setProperty("display","none","important");
            timelineHost.style.setProperty("pointer-events","none","important");
            timelineHost.style.setProperty("height","0px","important");
            timelineHost.style.setProperty("min-height","0px","important");
          }
          return true;
        };
        this.__m3tdHideTimelineWidget();
      }
      this.size=[Math.max(this.size?.[0]||0,860),this.size?.[1]||0];
      // 导演台内建视频预览：子图 OUTPUT_NODE（save_video）的 executed 事件带
      // display_node 指回本节点，前端已把输出按 display_node 归并进本节点；
      // 这里负责记录（随工作流保存）、载入还原、自动播放/悬停出声与尺寸钉住。
      try{ setupDirectorPreview(this); }catch(e){ console.warn("[H3导演台] 视频预览初始化失败",e); }
      // 高级参数控件隐藏（值保留）：Nodes 2.0 会在布局时重建 DOM 部件，
      // 与 timeline_data 同样用幂等隐藏器在每次生命周期事件后反复执行。
      this.__m3tdHideAdvancedWidgets=()=>{ try{ hideDirectorAdvancedWidgets(this); }catch(_){} };
      this.__m3tdHideAdvancedWidgets();
      // 子图 OUTPUT_NODE 完成后前端把输出按 display_node 归并进本节点；
      // 这里把它记进 properties（随工作流/剪贴板走），载入时再还原。
      const originalExecuted=nodeType.prototype.onExecuted;
      nodeType.prototype.onExecuted=function(output){
        try{ rememberDirectorOutput(this,output); }catch(_){}
        // 成片播放区：子图 OUTPUT_NODE 保存完成后，前端按 display_node 把
        // 输出归并进本节点，这里把视频放进监看栏右侧的成片播放区。
        try{
          const ui=this.__m3td;
          if(ui&&typeof ui.showFinalVideo==="function"){
            const list=output?.images||output?.video||[];
            const entry=Array.isArray(list)?list[0]:list;
            if(entry&&entry.filename)ui.showFinalVideo(entry);
          }
        }catch(_){}
        return originalExecuted?.apply(this,arguments);
      };
      const root=document.createElement("div");
      const directorWidget=this.addDOMWidget("minimax_h3_timeline","div",root,{serialize:false,hideOnZoom:false});
      requestAnimationFrame(()=>root.parentElement?.classList.add("m3td-widget-host"));
      directorWidget.computeSize=width=>[Math.max(100,(this.size?.[0]||width||860)-20),directorWidget.__m3tdHeight||DIRECTOR_HEIGHT];
      const brand=tr(nodeData.name==="MiniMaxH3TimelinePlanner"?"brandPlanner":"brandDirector");
      this.__m3td=new TimelineDirectorUI(this,root,timelineWidget,brand,nodeData.name==="MiniMaxH3TimelinePlanner");
      this.__m3td.directorWidget=directorWidget;
      this.__m3tdFocusedTextWheel=e=>{
        let input=e.target?.closest?.("textarea");
        // Vue may forward the wheel to the canvas before this listener runs.
        // Consume that forwarded event when it still points at our focused text.
        if(!input && e.target===app.canvas?.canvas && document.activeElement?.tagName==="TEXTAREA"){
          const active=document.activeElement,r=active.getBoundingClientRect();
          if(e.clientX>=r.left && e.clientX<=r.right && e.clientY>=r.top && e.clientY<=r.bottom)input=active;
        }
        const nativePrompt=this.widgets?.find(w=>w.name==="prompt");
        if(input && document.activeElement===input && (root.contains(input) || input===nativePrompt?.element || input===nativePrompt?.inputEl || input.closest(`[node-id="${this.id}"][node-type="${nodeData.name}"]`)))forwardWheelEvent(e,app.canvas?.canvas,input);
      };
      window.addEventListener("wheel",this.__m3tdFocusedTextWheel,{capture:true,passive:false});
      const promptWidget=this.widgets?.find(w=>w.name==="prompt");
      if(promptWidget){
        this.properties ||= {};
        this.properties.m3tdPromptHeight ||= 120;
        // While resizing, expose the true minimum rather than locking the node
        // to its currently expanded prompt height. Layout restores the chosen height.
        promptWidget.computeSize=width=>[width,this.__m3tdIsResizing?60:Math.max(60,Number(this.properties.m3tdPromptHeight)||120)];
        const promptElement=promptWidget.element || promptWidget.inputEl;
        if(promptElement)promptElement.dataset.m3tdPrompt="true";
        promptElement?.addEventListener("wheel",e=>forwardWheelEvent(e,app.canvas?.canvas),{passive:false,capture:true});
        // Nodes 2.0 renders a Vue textarea instead of promptWidget.element.
        this.__m3tdSyncPrompt=()=>{
          for(const input of document.querySelectorAll(`[node-id="${this.id}"][node-type="${nodeData.name}"] textarea`)){
            if(input.closest(".m3td") || input.placeholder==="timeline_data")continue;
            input.style.setProperty("height",`${Math.max(60,Number(this.properties.m3tdPromptHeight)||120)}px`,"important");
          }
        };
        this.__m3tdPromptWheel=e=>{
          const input=e.target?.closest?.("textarea");
          if(input?.closest(`[node-id="${this.id}"][node-type="${nodeData.name}"]`) && !input.closest(".m3td"))forwardWheelEvent(e,app.canvas?.canvas);
        };
        document.addEventListener("wheel",this.__m3tdPromptWheel,{capture:true,passive:false});
        this.__m3tdResizePointerDown=e=>{
          this.__m3tdPointerHeld=true;
          const resizeHandle=e.target?.closest?.('[data-corner]');
          this.__m3tdResizeCandidate=!!resizeHandle;
          this.__m3tdResizeStartY=e.clientY;
          this.__m3tdResizeLastY=e.clientY;
          this.__m3tdResizeStartPromptHeight=Math.max(60,Number(this.properties.m3tdPromptHeight)||120);
          this.__m3tdIsResizing=false;
        };
        this.__m3tdResizePointerMove=e=>{if(this.__m3tdPointerHeld)this.__m3tdResizeLastY=e.clientY;};
        this.__m3tdResizePointerUp=()=>{
          this.__m3tdPointerHeld=false;this.__m3tdIsResizing=false;this.__m3tdResizeCandidate=false;
          this.__m3td?.scheduleNodeHeightSync();
        };
        window.addEventListener("pointerdown",this.__m3tdResizePointerDown,true);
        window.addEventListener("pointermove",this.__m3tdResizePointerMove,true);
        window.addEventListener("pointerup",this.__m3tdResizePointerUp,true);
        window.addEventListener("pointercancel",this.__m3tdResizePointerUp,true);
        for(const delay of [0,50,250,1000])setTimeout(()=>this.__m3td?.scheduleNodeHeightSync(),delay);
      }
      // The Vue DOM widget can mount one or more frames after onNodeCreated.
      // Retry after mount; subsequent resize/configure hooks keep it hidden.
      for(const delay of [0,50,250,1000])setTimeout(()=>{this.__m3tdHideTimelineWidget?.();this.__m3tdHideAdvancedWidgets?.();},delay);
      requestAnimationFrame(()=>{
        this.__m3td?.scheduleNodeHeightSync();
        const computed=this.computeSize?.()||[860,820];
        this.setSize?.([Math.max(860,this.size?.[0]||0,computed[0]||0),computed[1]||820]);
        this.setDirtyCanvas?.(true,true);
      });
      return result;
    };
    const originalResize=nodeType.prototype.onResize;
    nodeType.prototype.onResize=function(){
      const result=originalResize?.apply(this,arguments);
      const activelyResizing=this.__m3tdResizeCandidate || app.canvas?.resizing_node===this;
      if(!this.__m3tdApplyingLayout && this.__m3tdPointerHeld && activelyResizing && this.widgets?.some(w=>w.name==="prompt")){
        this.__m3tdIsResizing=true;
        const scale=Math.max(.05,Number(app.canvas?.ds?.scale)||1);
        const pointerDelta=(Number(this.__m3tdResizeLastY)||0)-(Number(this.__m3tdResizeStartY)||0);
        this.properties.m3tdPromptHeight=Math.max(60,(Number(this.__m3tdResizeStartPromptHeight)||120)+pointerDelta/scale);
        this.__m3tdSyncPrompt?.();
      }
      this.__m3tdHideTimelineWidget?.();this.__m3tdHideAdvancedWidgets?.();this.__m3td?.scheduleNodeHeightSync();return result;
    };
    const originalConfigure=nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure=function(){const result=originalConfigure?.apply(this,arguments);setTimeout(()=>{this.__m3tdHideTimelineWidget?.();this.__m3tdHideAdvancedWidgets?.();this.__m3td?.reload();this.__m3td?.scheduleNodeHeightSync();try{restoreDirectorPreview(this);}catch(_){}},0);return result;};
    const originalRemoved=nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved=function(){
      document.removeEventListener("wheel",this.__m3tdPromptWheel,true);
      window.removeEventListener("wheel",this.__m3tdFocusedTextWheel,true);
      window.removeEventListener("pointerdown",this.__m3tdResizePointerDown,true);
      window.removeEventListener("pointermove",this.__m3tdResizePointerMove,true);
      window.removeEventListener("pointerup",this.__m3tdResizePointerUp,true);
      window.removeEventListener("pointercancel",this.__m3tdResizePointerUp,true);
      this.__m3td?.destroy();return originalRemoved?.apply(this,arguments);
    };
  }
});
