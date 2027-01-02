import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// v0.45.0 regression for "异乡除夕":
// H3 draws Chinese engineering directive roots ("台词", "口型", "说话", "字幕")
// into the frame as burned-in subtitles and speaks the wrong person's lines.
// Export must strip those directive roots while keeping <Picture N>/<audio N>/<d>
// global labels verbatim, clear stale segment slots, and cut continuity when the
// speaker's audio changes across segments.

const gen = readFileSync(new URL('../js/director_generation.js', import.meta.url), 'utf8');
const s = gen.indexOf('  /** 故事看板 H3 投喂原文');
const e = gen.indexOf('\n  // 调试钩子：导出/重排后核对各段帧窗与引导字段', s);
assert(s > 0 && e > s, 'exportH3Prompts slice missing');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;

const boards = [
  {
    name: 'S01', seconds: 10,
    prompt: [
      'subject_definitions:',
      '<Subject 1>=林远（来自 <Picture 1>）。参考音频 <audio 2>（仅作为声音参考）。',
      '<Subject 3>=工厂宿舍（来自 <Picture 3>）。',
      'summary:',
      '[reference generation] <Subject 1> 于工厂宿舍，10 秒，警觉的怔忡。参考音频仅取声音特征',
      '<audio 2>（出现于 [Shot 1] 至 [Shot 2]）：reference - 仅作为声音参考，不复制原声音内容。',
      '[Shot 1] 人声时段 00:05.000 至 00:09.000，其余时间画面安静。<Subject 1>严格对口型（lip-sync）；',
      '声音仅驱动口型，画面保持纯摄影影像。本段没有台词，画面中没有人开口，只保留环境声。',
      '口型锁定：画面中人物保持闭口，不做说话或口型动作。',
    ].join('\n'),
  },
  {
    name: 'S02', seconds: 5,
    prompt: [
      'subject_definitions:',
      '<Subject 2>=母亲（来自 <Picture 2>）。参考音频 <audio 3>（仅作为声音参考）。',
      '<Subject 4>=家乡灶间（来自 <Picture 4>）。',
      '<Subject 2>（人声 <audio 3>）开口说话，对口型：<d>[Chinese] 灶都点上了，饺子包好了，就等你回来吃。</d>',
    ].join('\n'),
  },
  {
    name: 'S03', seconds: 5,
    prompt: [
      'subject_definitions:',
      '<Subject 1>=林远（来自 <Picture 1>）。参考音频 <audio 2>（仅作为声音参考）。',
      '<Subject 3>=工厂宿舍（来自 <Picture 3>）。',
      '<Subject 1>（人声 <audio 2>）开口说话，对口型：<d>[Chinese] 妈，我在这儿挺好的。明年过年，我就回家。</d>',
    ].join('\n'),
  },
];

const state = {
  fps: 24,
  images: [
    {id: 'i1', file: 'a/图1.png', name: '图1 · 林远.png'},
    {id: 'i2', file: 'a/图2.png', name: '图2 · 母亲.png'},
    {id: 'i3', file: 'a/图3.png', name: '图3 · 工厂宿舍.png'},
    {id: 'i4', file: 'a/图4.png', name: '图4 · 家乡灶间.png'},
  ],
  audios: [
    {id: 'a1', file: 'a/音频1.flac', name: '音频1 · 林远.flac'},
    {id: 'a2', file: 'a/音频2.flac', name: '音频2 · 母亲.flac'},
  ],
  segmentConfig: {count: 0, activeIndex: 0, mode: 'timeline', segments: []},
};
const ui = {state, widthWidget: {value: 1152}, heightWidget: {value: 640}};
const env = {
  getDirectorUI: () => ui,
  setMode: () => {},
  setStatus: () => {},
  t: (zh) => zh,
  fetch: async () => ({ok: false, status: 503}),
};
const build = new AsyncFunction('env',
  'const {getDirectorUI,setMode,setStatus,t,fetch}=env;' + gen.slice(s, e) + '\nreturn exportH3Prompts;');
const exportH3Prompts = await build(env);
assert.equal(await exportH3Prompts(boards, null), true);
const segs = state.segmentConfig.segments;
assert.equal(segs.length, 3);

// 1. Chinese directive roots stripped; global labels and <d> remain verbatim.
const p1 = segs[0].prompt;
for (const forbidden of ['仅作为声音参考', '参考音频仅取声音特征', '不复制原声音内容',
  '人声时段', '严格对口型', '声音仅驱动口型', '本段没有台词', '口型锁定']) {
  assert(!p1.includes(forbidden), `S01 still contains directive root: ${forbidden}`);
}
assert(p1.includes('<Picture 1>') && p1.includes('<audio 2>'), 'global labels must stay verbatim');
assert(!segs[1].prompt.includes('开口说话，对口型'), 'S02 speaker directive must be stripped');
assert(segs[1].prompt.includes('<Subject 2> <audio 3><d>[Chinese] 灶都点上了'), 'S02 global <audio 3> and <d> must stay verbatim');

// 2. Fallback slot rebuild uses globalIndex from filenames (图片 图N, 音频 音频N -> N+1).
assert.deepEqual(segs[0].images, ['i1', 'i3']);
assert.deepEqual(segs[0].audios, ['a1']);
assert.deepEqual(segs[1].images, ['i2', 'i4']);
assert.deepEqual(segs[1].audios, ['a2']);
assert.deepEqual(segs[2].images, ['i1', 'i3']);
assert.deepEqual(segs[2].audios, ['a1']);

// 3. Speaker switch S02 (母亲/a2) -> S03 (林远/a1) cuts continuity.
assert.equal(segs[2].continuityFromPrev, false);
assert.equal(segs[2].guideFrames, 0);

console.log('h3_prompt_root_clean: PASS');
