import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// 视频生成成片 vs 插帧放大产物：来源识别与互不串栏。
// 提取 director_generation.js 中的纯函数，在隔离上下文里验证 /history 来源判定。
const genSrc = readFileSync(new URL('../js/director_generation.js', import.meta.url), 'utf8');
const standaloneSrc = readFileSync(new URL('../js/director_standalone.js', import.meta.url), 'utf8');
const latestSrc = readFileSync(new URL('../latest_output.py', import.meta.url), 'utf8');
const projectSrc = readFileSync(new URL('../js/director_project.js', import.meta.url), 'utf8');

function extractSection(src, startMarker, endMarker) {
  const a = src.indexOf(startMarker);
  assert(a >= 0, `missing start marker: ${startMarker}`);
  const b = src.indexOf(endMarker, a + startMarker.length);
  assert(b > a, `missing end marker: ${endMarker}`);
  return src.slice(a, b);
}

const helpers = extractSection(genSrc, 'function fileKey(entry) {', 'export function installGenerationModes');
const ctx = new Function(`
  const VIDEO_RE = /\\.(mp4|webm|mov|mkv)$/i;
  const DIRECTOR_FINAL_NODE_TYPES = ["MiniMaxH3TimelinePlanner", "MiniMaxH3TimelineDirector", "MiniMaxH3DirectorSaveVideo"];
  ${helpers}
  return { fileKey, collectHistoryVideoOrigins, videoOriginKind };
`)();

const { fileKey, collectHistoryVideoOrigins, videoOriginKind } = ctx;

// 1. 导演台成片 /history 条目（提示词包含 MiniMaxH3TimelinePlanner，输出由内建 SaveVideo 发出）
const directorHistory = {
  p1: {
    status: { execution_start: 100 },
    prompt: [0, 'p1', {
      '42': { class_type: 'MiniMaxH3TimelinePlanner', inputs: {} },
      '42:save_video': { class_type: 'MiniMaxH3DirectorSaveVideo', inputs: {} },
    }, {}],
    outputs: {
      '42:save_video': { gifs: [{ filename: 'video/S01-S02.mp4', subfolder: 'video', type: 'output' }] },
    },
  },
};
// 2. 插帧放大 /history 条目
const enhanceHistory = {
  p2: {
    status: { execution_start: 200 },
    prompt: [0, 'p2', { '1': { class_type: 'xiaoneng_FrameInterpUpscale', inputs: {} } }, {}],
    outputs: {
      '1': { gifs: [{ filename: 'video/RelayVSR合并_00001_.mp4', subfolder: 'video', type: 'output' }] },
    },
  },
};
const origins = collectHistoryVideoOrigins({ ...directorHistory, ...enhanceHistory });
assert.equal(videoOriginKind(origins.get('output|video|video/S01-S02.mp4')), 'final');
assert.equal(videoOriginKind(origins.get('output|video|video/RelayVSR合并_00001_.mp4')), 'enhance');

// 仅有子图输出节点（无 prompt 节点类型）时退回整条 prompt 判定
const origins2 = collectHistoryVideoOrigins({
  p3: {
    status: { execution_start: 300 },
    prompt: [0, 'p3', { '9': { class_type: 'MiniMaxH3TimelineDirector', inputs: {} } }, {}],
    outputs: { '7': { video: [{ filename: 'video/S03.mp4', subfolder: 'video', type: 'output' }] } },
  },
});
assert.equal(videoOriginKind(origins2.get('output|video|video/S03.mp4')), 'final');
assert.equal(fileKey({ filename: 'a.mp4', subfolder: 'video' }), 'output|video|a.mp4');

// 成片轮询只接受导演台成片节点输出；扫盘兜底带 exclude/prefer 过滤
assert(standaloneSrc.includes('XND_FINAL_VIDEO_NODE_TYPES = ["MiniMaxH3TimelinePlanner", "MiniMaxH3TimelineDirector", "MiniMaxH3DirectorSaveVideo"]'));
assert(standaloneSrc.includes('xndHistoryPromptTypes(item).some((type) => XND_FINAL_VIDEO_NODE_TYPES.includes(type))'));
assert(standaloneSrc.includes('xnd.gen.enhanceOutputs.v1'));
assert(standaloneSrc.includes('xnd.gen.finalVideos.v1'));
assert(latestSrc.includes('exclude = [s for s in request.query.get("exclude", "").split(",") if s]'));
assert(latestSrc.includes('info = find_latest_video(exclude=exclude, prefer=prefer)'));

// 结果栏过滤、来源登记与项目快照同步
assert(genSrc.includes('wanted !== "enhance" || !finalVideoKeys.has(fileKey(r))'));
assert(genSrc.includes('if (origin === "final") {'));
assert(genSrc.includes('if (mode === "enhance") markEnhanceOutputs(outputs);'));
assert(projectSrc.includes('"xnd.gen.finalVideos.v1"'));
assert(projectSrc.includes('"xnd.gen.enhanceOutputs.v1"'));

console.log('video_source_separation: OK');
