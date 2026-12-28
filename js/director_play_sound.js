import { app } from "/scripts/app.js";

// ============================================================
// MiniMaxH3PlaySound — 工作流执行提示音（导演台内建）
//   替代 pysssss 的 PlaySound|pysssss。后端为 NOP，每次执行都会触发
//   executed 事件；本钩子在 onExecuted 中按 mode/volume/file 播放音频。
//   音频资源: js/assets/notify.mp3（随本插件分发，独立运行）。
// ============================================================

const NODE_TYPE = "MiniMaxH3PlaySound";
// 提示音节点不再需要独立出现在画布上：导演台（MiniMaxH3TimelinePlanner）
// 把它作为子图成员自动执行，其 executed 事件带 display_node 指回导演台，
// 因此按 display_node 归并后的导演台节点同样要触发提示音。
const PLAY_SOUND_PARENTS = new Set([
  "MiniMaxH3TimelinePlanner",
  "xiaoneng_Qwen2.1",
  "xiaoneng_Moss",
  "xiaoneng_VoiceClone",
  "xiaoneng_VoiceGen",
  "xiaoneng_FrameInterpUpscale",
]);

// 音频元素缓存：同一文件复用，避免重复 new Audio 造成的内存抖动。
const audioCache = new Map();
// v0.44.11：提示音去抖时间戳（成员派发与归并派发可能各到一次）。
let lastPlayAt = 0;

function getAudio(url) {
  const key = url.href;
  let audio = audioCache.get(key);
  if (!audio) {
    audio = new Audio(key);
    audioCache.set(key, audio);
  }
  return audio;
}

/** 队列是否已空（前端未暴露该字段时按“已空”处理，保证能响）。 */
function isQueueEmpty() {
  const size = app?.ui?.lastQueueSize;
  if (typeof size !== "number") return true;
  return size === 0;
}

/** 解析音频文件路径：完整网址直接用；裸文件名指向本插件 assets 目录。 */
function resolveAudioUrl(file) {
  let name = (file || "").trim();
  if (!name) name = "notify.mp3";
  if (/^https?:\/\//i.test(name)) return new URL(name);
  if (!name.includes("/")) name = "assets/" + name;
  // 相对本 JS 文件解析 → /extensions/xiaoneng-director/assets/xxx
  return new URL(name, import.meta.url);
}

/** 按 name 取 widget（兼容 any 端口是连线槽而非 widget 的差异）。 */
function getWidget(node, name) {
  return node.widgets?.find((w) => w.name === name);
}

/** 判断 mode 是否为 "on empty queue"（字面 + 索引双重判定）。 */
function isOnEmptyQueue(wMode) {
  if (!wMode) return false;
  const values = wMode.options?.values;
  if (Array.isArray(values)) {
    const idx = values.indexOf(wMode.value);
    if (idx >= 0) return idx === 1; // ["always", "on empty queue"]
  }
  return String(wMode.value).includes("empty");
}

/**
 * 从画布上的 MiniMaxH3PlaySound 节点读取提示音控件值；找不到时回退到
 * 导演台节点上的内建控件（sound_mode / sound_volume / sound_file）。
 */
function resolveSoundSettings() {
  const nodes = app?.graph?.nodes || [];
  for (const n of nodes) {
    if (n?.type === NODE_TYPE) {
      const mode = getWidget(n, "mode");
      const volume = getWidget(n, "volume");
      const file = getWidget(n, "file");
      if (mode || volume || file) return { mode, volume, file };
    }
  }
  for (const n of nodes) {
    if (PLAY_SOUND_PARENTS.has(n?.type)) {
      const mode = getWidget(n, "sound_mode");
      const volume = getWidget(n, "sound_volume");
      const file = getWidget(n, "sound_file");
      if (mode || volume || file) return { mode, volume, file };
    }
  }
  return { mode: null, volume: null, file: null };
}

app.registerExtension({
  name: "Xiaoneng.Director.PlaySound",

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE_TYPE && !PLAY_SOUND_PARENTS.has(nodeData?.name)) return;

    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = async function (output) {
      onExecuted?.apply(this, arguments);

      // 子图成员（提示音节点）的 executed 事件带 display_node 指回导演台；
      // 事件到达时前端已把输出按 display_node 归并进导演台节点，
      // 因此本函数在导演台节点上同样会被触发，控件值从画布节点读取。
      const { mode: wMode, volume: wVolume, file: wFile } = resolveSoundSettings();

      // v0.44.11 双响根治：导演台节点的 onExecuted 会对「每一个」归并进来的
      // 输出触发一次（SaveVideo 一次、PlaySound 一次）→ 一次运行响两声。
      // 只认携带提示音载荷的输出：整合节点 ui 带 sound 键；MiniMaxH3PlaySound
      // 成员 ui 带空列表 a 键。其余归并输出（video/images/text）一律不响。
      const out = output && typeof output === "object" ? output : {};
      const carriesSound = Array.isArray(out.sound) || Array.isArray(out.a);
      if (!carriesSound) return;
      // 同一时刻成员派发与归并派发可能各到一次 → 600ms 去抖只响一声。
      if (Date.now() - lastPlayAt < 600) return;
      lastPlayAt = Date.now();

      // ── “队列结束时播放” 判定 ──
      if (isOnEmptyQueue(wMode)) {
        if (!isQueueEmpty()) {
          // 队列还在跑，等一下再确认一次（防止前端计数延迟）。
          await new Promise((r) => setTimeout(r, 500));
          if (!isQueueEmpty()) return;
        }
      }

      // ── 解析并播放 ──
      let url;
      try {
        url = resolveAudioUrl(wFile?.value);
      } catch (e) {
        console.warn("[H3提示音] 音频路径无效:", wFile?.value, e);
        return;
      }

      try {
        const audio = getAudio(url);
        audio.volume = Math.min(1, Math.max(0, Number(wVolume?.value ?? 0.5)));
        audio.currentTime = 0;
        const p = audio.play();
        if (p?.catch) {
          p.catch((err) => {
            console.warn(
              "[H3提示音] 浏览器拦截了自动播放，请先与页面交互一次:",
              err?.message || err
            );
          });
        }
      } catch (e) {
        console.warn("[H3提示音] 播放失败:", e);
      }
    };
  },
});
