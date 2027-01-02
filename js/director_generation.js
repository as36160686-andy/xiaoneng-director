// 小能导演台 · 顶端功能切换与图像/音频/插帧放大生成面板
// ------------------------------------------------------------------
// 把 xiaoneng-director 插件包内六个整合节点接入独立工作台：
//   图像生成：xiaoneng_Qwen2.1 / xiaoneng_Moss / xiaoneng_ReferenceImageGen
//   音频生成：xiaoneng_VoiceClone / xiaoneng_VoiceGen
//   插帧放大：xiaoneng_FrameInterpUpscale
//
// 设计要点：
//   1. 表单完全由 /object_info/<node> 动态生成（与后端 schema 永远同步），
//      不硬编码任何控件；参数值按节点类型保存在 localStorage。
//   2. 生成任务以单节点 prompt 直接提交 ComfyUI /prompt，轮询 /history 取输出；
//      不改动画布上的导演台工作流，也不影响原「视频生成」模式。
//   3. 生成结果区展示图片/音频/视频，点击卡片或「导入素材」即把文件经
//      /view → /upload/image → /minimax_h3_timeline/media_info 写入导演台
//      左侧素材库（图片/音频/参考视频），并自动挂到单段项目的首段。
//   4. 主表单与「设置」的分工：FORM_LAYOUTS 决定主表单字段与顺序（用户指定），
//      IMAGE_EXTRA_SETTINGS 决定「设置」里的附加参数分组；v0.31.1 按用户指令
//      把插帧放大的「保存视频」（merged_prefix）从设置移到主表单「上传视频文件」下方。
import { api } from "/scripts/api.js";
import { XND_GLOBAL, isGlobalBusy, onGlobalChange, setBatch, setGlobalBusy } from "./xnd_global.mjs";
import { installStoryboardPanel } from "./director_storyboard.js";

const STYLE_ID = "xnd-gen-style";
const PANEL_ID = "xnd-gen-panel";
const NODE_ID = "1";
const UPLOAD_SUBFOLDER = "minimax_h3_timeline_director";
const STATE_KEYS = {
  mode: "xnd.gen.mode.v1",
  tools: "xnd.gen.tools.v1",
  params: "xnd.gen.params.v1",
  imported: "xnd.gen.imported.v1",
  importedIds: "xnd.gen.importedIds.v1",
  sourceVideos: "xnd.gen.sourceVideos.v1",
  presets: "xnd.gen.presets.v1",
  hiddenResults: "xnd.gen.hiddenResults.v1",
  // v0.44.27：视频产物来源登记（fileKey 集合）——视频生成成片归「素材视频」，
  // 插帧放大产物归「生成结果」，刷新时据此互不串栏。
  finalVideos: "xnd.gen.finalVideos.v1",
  enhanceOutputs: "xnd.gen.enhanceOutputs.v1",
};
const IMG_LOG_KEY = "xnd.gen.runlog.v1";
export const IMAGE_MODEL_SETTINGS_KEY = "xnd.gen.imageModels.v1";
export const COMFYUI_MODEL_ROOT = "__COMFYUI__";

// 图像生成三个模块的「模型加载」字段：不再出现在生成表单，统一集中在
// 顶栏「设置」里，按模块分开，模型地址可手动选择（默认 ComfyUI 模型目录）。
export const IMAGE_MODEL_FIELDS = {
  "xiaoneng_Qwen2.1": [
    { name: "unet_name", label: "一采扩散模型 (UNET)", kind: "path", category: "diffusion_models" },
    { name: "clip_name", label: "一采文本编码器 (CLIP)", kind: "path", category: "text_encoders" },
    { name: "vae_name", label: "一采 VAE", kind: "path", category: "vae" },
    { name: "unet_weight_dtype", label: "一采 UNET 权重精度", kind: "combo" },
    { name: "clip_device", label: "一采 CLIP 设备", kind: "combo" },
    { name: "cache_device", label: "Qwen21Cache 设备", kind: "combo" },
    { name: "cache_dtype", label: "Qwen21Cache 精度", kind: "combo" },
    { name: "krea2_unet", label: "二采扩散模型 (Krea2 UNET)", kind: "path", category: "diffusion_models" },
    { name: "krea2_clip", label: "二采文本编码器 (Krea2 CLIP)", kind: "path", category: "text_encoders" },
    { name: "krea2_vae", label: "二采 VAE (Krea2)", kind: "path", category: "vae" },
    { name: "krea2_unet_weight_dtype", label: "二采 UNET 权重精度", kind: "combo" },
    { name: "krea2_clip_device", label: "二采 CLIP 设备", kind: "combo" },
  ],
  "xiaoneng_Moss": [
    { name: "unet_name", label: "一采扩散模型 (MOSS UNET)", kind: "path", category: "diffusion_models" },
    { name: "clip_name", label: "一采文本编码器 (CLIP)", kind: "path", category: "text_encoders" },
    { name: "vae_name", label: "一采 VAE", kind: "path", category: "vae" },
    { name: "unet_weight_dtype", label: "一采 UNET 权重精度", kind: "combo" },
    { name: "clip_device", label: "一采 CLIP 设备", kind: "combo" },
    { name: "krea2_unet", label: "二采扩散模型 (Krea2 UNET)", kind: "path", category: "diffusion_models" },
    { name: "krea2_clip", label: "二采文本编码器 (Krea2 CLIP)", kind: "path", category: "text_encoders" },
    { name: "krea2_vae", label: "二采 VAE (Krea2)", kind: "path", category: "vae" },
    { name: "krea2_unet_weight_dtype", label: "二采 UNET 权重精度", kind: "combo" },
    { name: "krea2_clip_device", label: "二采 CLIP 设备", kind: "combo" },
  ],
  "xiaoneng_ReferenceImageGen": [
    { name: "unet_name", label: "扩散模型 (UNET)", kind: "path", category: "diffusion_models" },
    { name: "clip_name", label: "文本编码器 (CLIP)", kind: "path", category: "text_encoders" },
    { name: "vae_name", label: "VAE", kind: "path", category: "vae" },
    { name: "lora_name", label: "LoRA 模型", kind: "path", category: "loras" },
    { name: "unet_weight_dtype", label: "UNET 权重精度", kind: "combo" },
    { name: "clip_device", label: "CLIP 设备", kind: "combo" },
  ],
};

// 图像生成各模块除模型加载外，归到对应「设置」框的参数（用户指令：
// 表单只保留指定常用项，其余全部进设置；按分组渲染，让「生成控制」直观可见）。
export const IMAGE_EXTRA_SETTINGS = {
  "xiaoneng_Qwen2.1": [
    {
      title: "生成控制",
      fields: [
        "sigmas", "multiple", "text_resolution",
        "sampler_name", "cfg",
        "krea2_upscale_method", "krea2_upscale_by",
        "krea2_steps", "krea2_cfg", "krea2_sampler", "krea2_scheduler",
        "krea2_start_step", "krea2_end_step", "krea2_denoise",
      ],
    },
    {
      title: "清理与提示音",
      fields: [
        "clean_ram", "clean_vram", "clean_ram_1st", "clean_vram_1st",
        "sound_mode", "sound_volume", "sound_file",
      ],
    },
  ],
  "xiaoneng_Moss": [
    {
      title: "生成控制",
      fields: [
        "multiple", "steps", "cfg", "sampler_name", "scheduler", "denoise",
        "spectrum_warmup_steps", "spectrum_detail_guard_steps", "spectrum_tail_actual_steps",
        "spectrum_post_guard_cap", "spectrum_window_size", "spectrum_flex_window",
        "spectrum_cache_device", "spectrum_debug", "spectrum_error_tolerance",
        "krea2_upscale_method", "krea2_upscale_by",
        "krea2_steps", "krea2_cfg", "krea2_sampler", "krea2_scheduler",
        "krea2_start_step", "krea2_end_step", "krea2_denoise",
      ],
    },
    {
      title: "清理与提示音",
      fields: [
        "clean_ram", "clean_vram", "clean_ram_1st", "clean_vram_1st",
        "sound_mode", "sound_volume", "sound_file",
      ],
    },
  ],
  "xiaoneng_ReferenceImageGen": [
    {
      title: "生成控制",
      fields: [
        "multiple", "lora_strength", "resize_method", "resize_keep_proportion",
        "grounding_px", "ref_boost", "ref_boost_a", "fit_mode",
        "steps", "cfg", "sampler_name", "scheduler", "denoise",
      ],
    },
    {
      title: "清理与提示音",
      fields: ["clean_ram", "clean_vram", "sound_mode", "sound_volume", "sound_file"],
    },
  ],
  "xiaoneng_VoiceClone": [
    {
      title: "音频克隆参数",
      fields: [
        "download_from", "clean_ram", "clean_vram",
        "sound_mode", "sound_volume", "sound_file",
      ],
    },
  ],
  "xiaoneng_VoiceGen": [
    {
      title: "模型与种子",
      fields: [
        "repo_id", "source", "precision", "attention", "local_model_path", "seed",
      ],
    },
    {
      title: "清理与提示音",
      fields: ["clean_ram", "clean_vram", "sound_mode", "sound_volume", "sound_file"],
    },
  ],
  "xiaoneng_FrameInterpUpscale": [
    {
      title: "模型加载",
      fields: ["ckpt_name", "unet_name", "unet_weight_dtype", "vae_name"],
    },
    {
      title: "视频加载与插帧",
      fields: [
        "force_rate", "custom_width", "custom_height", "frame_load_cap",
        "skip_first_frames", "select_every_nth", "autoplay",
        "clear_cache_after_n_frames", "multiplier", "fast_mode", "ensemble",
        "scale_factor", "dtype", "torch_compile", "batch_size", "fps",
      ],
    },
    {
      title: "放大与保存",
      fields: [
        "start_time", "duration", "count", "steps", "cfg", "seed",
        "seed_increment", "detail", "segment_prefix", "keep_segments",
      ],
    },
    {
      title: "清理与提示音",
      fields: [
        "clean_ram", "clean_vram", "clean_ram_1st", "clean_vram_1st",
        "sound_mode", "sound_volume", "sound_file",
      ],
    },
  ],
};

function extraSettingNames(type) {
  return (IMAGE_EXTRA_SETTINGS[type] || []).flatMap((group) => group.fields);
}

// 图像生成三个模块的表单字段顺序与中文显示名（用户指令）
const COMMON_FORM_ORDER = [
  { name: "aspect_ratio", label: "比例" },
  { name: "megapixels", label: "分辨率" },
  { name: "prompt", label: "正向提示词" },
  { name: "negative_prompt", label: "负向提示词" },
  { name: "seed", label: "一采种子" },
  { name: "seed2", label: "二采种子" },
  { name: "save_prefix", label: "图像命名" },
];
const FORM_LAYOUTS = {
  "xiaoneng_Qwen2.1": COMMON_FORM_ORDER,
  "xiaoneng_Moss": COMMON_FORM_ORDER,
  "xiaoneng_ReferenceImageGen": [
    { name: "image", label: "上传参考图" },
    { name: "aspect_ratio", label: "比例" },
    { name: "megapixels", label: "分辨率" },
    { name: "prompt_zh", label: "正向提示词" },
    { name: "negative_prompt", label: "负向提示词" },
    { name: "seed", label: "种子" },
    { name: "save_prefix", label: "图像命名" },
  ],
  "xiaoneng_VoiceClone": [
    { name: "text", label: "台词" },
    { name: "reference_voice", label: "参考音色" },
    { name: "seed", label: "种子" },
    { name: "save_prefix", label: "保存音频" },
  ],
  "xiaoneng_VoiceGen": [
    { name: "text", label: "台词" },
    { name: "instruct", label: "提示词" },
    { name: "language", label: "台词语言" },
    { name: "save_prefix", label: "保存音频" },
  ],
  "xiaoneng_FrameInterpUpscale": [
    { name: "video_file", label: "上传视频文件" },
    // 2026-12-25 v0.31.1（用户指令）：「保存视频」（合并前缀）从设置「插帧放大
    // 设置 · 放大与保存」 subgroup 移到主表单，紧跟「上传视频文件」下方。
    { name: "merged_prefix", label: "保存视频" },
  ],
};

// 各模式的生成阶段进度行（插帧放大专用 5 段；图像生成 4 段）
const STAGE_DEFS = {
  image: [
    { key: "model_load", label: "模型加载", en: "Model loading" },
    { key: "first_sample", label: "一采进度", en: "First pass" },
    { key: "second_pass", label: "二采进度", en: "Second pass" },
    { key: "save", label: "保存输出", en: "Save output" },
  ],
  enhance: [
    { key: "model_load", label: "模型加载", en: "Model loading" },
    { key: "interpolate", label: "插帧进度", en: "Frame interpolation" },
    { key: "combine", label: "整合进度", en: "Combine A/V" },
    { key: "upscale", label: "放大进度", en: "Upscale" },
    { key: "save", label: "保存输出", en: "Save output" },
  ],
  audio: [
    { key: "model_load", label: "模型加载", en: "Model loading" },
    { key: "generate", label: "生成进度", en: "Generating" },
    { key: "save", label: "保存输出", en: "Save output" },
  ],
};
const stageDefsFor = (mode) => STAGE_DEFS[mode] || STAGE_DEFS.image;

const imageModelDefaultsCache = Object.create(null);
let imageModelRootsCache = null;

export function readImageModelSettings() {
  try {
    return JSON.parse(localStorage.getItem(IMAGE_MODEL_SETTINGS_KEY) || "null") || {};
  } catch (_) { return {}; }
}

export function writeImageModelSettings(data) {
  try { localStorage.setItem(IMAGE_MODEL_SETTINGS_KEY, JSON.stringify(data)); } catch (_) {}
}

export function getImageModelModule(type) {
  const all = readImageModelSettings();
  return all[type] || { modelRoot: COMFYUI_MODEL_ROOT, values: {} };
}

export function setImageModelModule(type, patch) {
  const all = readImageModelSettings();
  const prev = all[type] || { modelRoot: COMFYUI_MODEL_ROOT, values: {} };
  all[type] = {
    modelRoot: patch.modelRoot !== undefined ? patch.modelRoot : (prev.modelRoot || COMFYUI_MODEL_ROOT),
    values: Object.assign({}, prev.values || {}, patch.values || {}),
  };
  writeImageModelSettings(all);
  return all[type];
}

export function clearImageModelSettings() {
  try { localStorage.removeItem(IMAGE_MODEL_SETTINGS_KEY); } catch (_) {}
}

export async function getImageModelRoots() {
  if (imageModelRootsCache) return imageModelRootsCache;
  try {
    const resp = await fetch("/xiaoneng-director/model-roots", { cache: "no-store" });
    if (resp.ok) {
      const data = await resp.json();
      if (data?.ok) {
        imageModelRootsCache = data;
        return data;
      }
    }
  } catch (_) {}
  return { ok: false, defaultRoot: "", roots: [], files: {} };
}

export async function getImageModelDefaults(type) {
  if (imageModelDefaultsCache[type]) return imageModelDefaultsCache[type];
  try {
    const resp = await fetch("/object_info/" + encodeURIComponent(type), { cache: "no-store" });
    const data = await resp.json();
    const required = data?.[type]?.input?.required || {};
    const defaults = {};
    for (const [name, spec] of Object.entries(required)) {
      const opts = Array.isArray(spec) ? spec[1] : (spec || {});
      defaults[name] = opts.default !== undefined ? opts.default : "";
    }
    imageModelDefaultsCache[type] = defaults;
    return defaults;
  } catch (_) { return {}; }
}

/** 返回 /object_info 的 required 定义，供设置面板渲染下拉选项与默认值。 */
export async function getImageModelSchema(type) {
  try {
    const resp = await fetch("/object_info/" + encodeURIComponent(type), { cache: "no-store" });
    const data = await resp.json();
    return data?.[type]?.input?.required || {};
  } catch (_) { return {}; }
}

/** 生成提交时把「设置」里的模型地址/加载选项合并进单节点 inputs。 */
export async function getImageModelInputs(type) {
  const fields = [
    ...(IMAGE_MODEL_FIELDS[type] || []).map((f) => f.name),
    ...extraSettingNames(type),
  ];
  if (!fields.length) return {};
  const defaults = await getImageModelDefaults(type);
  const saved = getImageModelModule(type).values || {};
  const inputs = {};
  for (const name of fields) {
    let val = saved[name];
    if (val === undefined || val === null || val === "") val = defaults[name];
    if (val === undefined) continue;
    // 数字/布尔控件从 input.value 读取时为字符串，提交前还原类型
    if (typeof val === "string" && typeof defaults[name] === "boolean") val = val === "true";
    else if (typeof val === "string" && typeof defaults[name] === "number" && val.trim() !== "") {
      const num = Number(val);
      if (Number.isFinite(num)) val = num;
    }
    inputs[name] = val;
  }
  return inputs;
}

const MODES = [
  { id: "storyboard", zh: "故事看板", en: "Storyboard" },
  { id: "image", zh: "图像生成", en: "Image" },
  { id: "audio", zh: "音频生成", en: "Audio" },
  { id: "video", zh: "视频生成", en: "Video" },
  { id: "enhance", zh: "插帧放大", en: "Upscale" },
  // v0.33.0（用户指令）：插帧放大之后新增「视频剪辑」板块
  { id: "edit", zh: "视频剪辑", en: "Edit" },
];
// 预设提示词导出目标：故事看板 Moss/Qwen/音色 → 对应生成模块与节点类型
const PRESET_TARGETS = {
  moss: { mode: "image", type: "xiaoneng_Moss" },
  qwen: { mode: "image", type: "xiaoneng_Qwen2.1" },
  voice: { mode: "audio", type: "xiaoneng_VoiceGen" },
};
// 项目打开时，各模块输出目录子目录（与后端 PROJECT_DIRS 对应）
const PROJECT_SUBDIRS = { image: "images", audio: "audio", enhance: "video" };

const TOOLS = {
  image: [
    { type: "xiaoneng_Qwen2.1", zh: "Qwen2.1 图像", en: "Qwen2.1" },
    { type: "xiaoneng_Moss", zh: "moss 图像", en: "Moss" },
    { type: "xiaoneng_ReferenceImageGen", zh: "参考生图", en: "Reference" },
  ],
  audio: [
    { type: "xiaoneng_VoiceClone", zh: "音色克隆", en: "Voice Clone" },
    { type: "xiaoneng_VoiceGen", zh: "自定义音色", en: "Voice Gen" },
  ],
  enhance: [
    { type: "xiaoneng_FrameInterpUpscale", zh: "插帧 & 放大", en: "Interp & Upscale" },
  ],
};

const ALL_NODE_TYPES = Object.values(TOOLS).flat().map((tool) => tool.type);
// v0.44.27：视频生成（导演台）侧会产出成片的节点类型；其产物只进插帧放大的「素材视频」栏。
const DIRECTOR_FINAL_NODE_TYPES = ["MiniMaxH3TimelinePlanner", "MiniMaxH3TimelineDirector", "MiniMaxH3DirectorSaveVideo"];
const AUDIO_RE = /\.(mp3|wav|flac|ogg|m4a|aac|opus)$/i;
const VIDEO_RE = /\.(mp4|webm|mov|mkv)$/i;
const MEDIA_RE = /\.(png|jpe?g|webp|gif|bmp|mp3|wav|flac|ogg|m4a|aac|opus|mp4|webm|mov|mkv)$/i;
const isZh = () => {
  try { return (navigator.language || "zh").toLowerCase().startsWith("zh"); } catch (_) { return true; }
};
const t = (zh, en) => (isZh() ? zh : en);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function readJSON(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (_) { return fallback; }
}

function writeJSON(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {}
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function viewUrl(entry) {
  const params = new URLSearchParams({
    filename: String(entry.filename),
    type: entry.type || "output",
    // 缓存戳固定在条目创建时，避免每次重绘 gallery 都强制重新下载全部缩略图
    _: String(entry._v || 1),
  });
  if (entry.subfolder) params.set("subfolder", String(entry.subfolder));
  return "/view?" + params.toString();
}

function fileKey(entry) {
  return `${entry.type || "output"}|${entry.subfolder || ""}|${entry.filename}`;
}

// v0.44.27：从 /history 建立「视频 fileKey → 产出节点类型集合」。
// 同名文件被重新执行覆盖时，以最新的那次执行为准。
function collectHistoryVideoOrigins(history) {
  const origins = new Map();
  const startedAt = (item) => Number(
    item?.status?.execution_start ||
    (item?.status?.messages || []).find((m) => m?.[0] === "execution_start")?.[1]?.timestamp ||
    0
  );
  const items = Object.values(history && typeof history === "object" ? history : {})
    .sort((a, b) => startedAt(b) - startedAt(a));
  for (const item of items) {
    const promptRaw = item?.prompt;
    const prompt = Array.isArray(promptRaw) ? (promptRaw[2] || {}) : (promptRaw || {});
    const promptTypes = Object.values(prompt || {}).map((n) => n?.class_type).filter(Boolean);
    if (!promptTypes.length) continue;
    for (const [nodeId, outputs] of Object.entries(item?.outputs || {})) {
      const nodeType = prompt?.[nodeId]?.class_type || "";
      for (const field of ["gifs", "images", "video", "videos"]) {
        const list = outputs?.[field];
        if (!Array.isArray(list)) continue;
        for (const entry of list) {
          const filename = String(entry?.filename || "");
          if (!VIDEO_RE.test(filename)) continue;
          // ComfyUI /history 的 filename 常带 subfolder 前缀（"video/S01-S02.mp4"，
          // subfolder="video"），而 /project/files 返回纯文件名；两种键都登记以便对齐。
          const subfolder = String(entry?.subfolder || "");
          const bareName = subfolder && filename.startsWith(subfolder + "/")
            ? filename.slice(subfolder.length + 1)
            : filename;
          const key = fileKey({ ...entry, subfolder, filename: bareName });
          if (origins.has(key)) continue;
          // 输出节点本身能在 prompt 里找到就用它的类型；子图/隐藏节点找不到时退回整条 prompt 的类型集合
          const types = new Set(nodeType ? [nodeType] : promptTypes);
          origins.set(key, types);
          const rawKey = fileKey({ ...entry, subfolder, filename });
          if (rawKey !== key) origins.set(rawKey, types);
        }
      }
    }
  }
  return origins;
}

function videoOriginKind(origin) {
  if (!origin || !origin.size) return "";
  if ([...origin].some((type) => DIRECTOR_FINAL_NODE_TYPES.includes(type))) return "final";
  if (origin.has("xiaoneng_FrameInterpUpscale")) return "enhance";
  return "";
}

function kindOf(filename) {
  if (AUDIO_RE.test(filename)) return "audio";
  if (VIDEO_RE.test(filename)) return "video";
  return "image";
}

function genCss() {
  return `
    #xnd-shell .xnd-mode-tabs { display:flex; align-items:center; gap:3px; flex:none; min-width:0; overflow-x:auto; padding:3px;
      border-radius:9px; background:var(--xb3); border:1px solid var(--xl); }
    #xnd-shell .xnd-mode-tab { height:24px; flex:none; padding:0 8px; border:0; border-radius:6px;
      background:transparent; color:var(--xm); font:600 12px/1 "Segoe UI","Microsoft YaHei",Arial,sans-serif;
      cursor:pointer; white-space:nowrap; transition:background .12s,color .12s; }
    #xnd-shell .xnd-mode-tab:hover { color:var(--xt); background:var(--xbtn); }
    #xnd-shell .xnd-mode-tab.active { color:#071416;
      background:linear-gradient(135deg,#5fe3da 0%,#5b8cff 100%); box-shadow:0 2px 10px rgba(79,224,216,.28); }
    #xnd-shell[data-theme="light"] .xnd-mode-tab.active { color:#ffffff; }
    #xnd-shell:not([data-mode="video"]) .xnd-main > .m3td,
    #xnd-shell:not([data-mode="video"]) .xnd-wait { display:none !important; }
    #xnd-shell[data-mode="video"] .xnd-gen,
    #xnd-shell[data-mode="storyboard"] .xnd-gen { display:none !important; }
    #xnd-shell:not([data-mode="storyboard"]) .xnd-story { display:none !important; }

    /* 生成面板作为外壳浮层，不进入 .xnd-main，避免影响原版「只显示首个 .m3td」单实例规则 */
    #xnd-shell .xnd-gen { position:absolute; left:0; right:0; top:46px; bottom:0; z-index:12;
      min-height:0; width:100%; display:flex; flex-direction:column;
      gap:10px; padding:10px 12px; color:var(--xt); }
    #xnd-shell .xnd-gen-head { flex:none; display:flex; align-items:center; gap:10px; flex-wrap:wrap;
      padding:7px 11px; border:1px solid var(--xl); border-radius:10px; background:var(--xb2); box-shadow:var(--xshadow); }
    #xnd-shell .xnd-gen-subtabs { display:flex; align-items:center; gap:5px; flex-wrap:wrap; }
    #xnd-shell .xnd-gen-subtab { height:27px; padding:0 12px; border:1px solid var(--xl2); border-radius:7px;
      background:var(--xbtn); color:var(--xm); font:inherit; cursor:pointer; white-space:nowrap; }
    #xnd-shell .xnd-gen-subtab:hover { background:var(--xbtn-h); color:var(--xt); }
    #xnd-shell .xnd-gen-subtab.active { border-color:var(--xnd-cyan); color:var(--xnd-cyan);
      background:rgba(79,224,216,.12); font-weight:600; }
    #xnd-shell .xnd-gen-spacer { flex:1 1 0; min-width:8px; }
    #xnd-shell .xnd-gen-status { font-size:11px; color:var(--xm); max-width:46vw;
      overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-gen-status.err { color:#ff7c8a; }
    #xnd-shell .xnd-gen-status.ok { color:#54d69c; }
    #xnd-shell .xnd-gen-lock { flex:none; display:inline-flex; align-items:center; gap:5px; height:22px;
      padding:0 9px; border-radius:11px; font-size:11px; white-space:nowrap;
      border:1px solid #6b4a1c; background:#2c2213; color:#f3af4e; }
    #xnd-shell .xnd-gen-lock[hidden] { display:none; }
    #xnd-shell[data-theme="light"] .xnd-gen-lock { background:#fdf1dc; border-color:#e8c887; color:#8a5a12; }

    #xnd-shell .xnd-gen-body { flex:1 1 0; min-height:0; display:grid;
      grid-template-columns:minmax(340px,450px) minmax(0,1fr); gap:10px; }
    #xnd-shell .xnd-gen-left { display:flex; flex-direction:column; min-width:0; min-height:0; overflow:hidden; }
    #xnd-shell .xnd-gen-form { flex:1 1 0; min-height:0; }
    #xnd-shell .xnd-gen-foot { flex:none; display:flex; gap:10px; align-items:stretch; margin-top:10px; }
    #xnd-shell .xnd-gen-foot > .m3td-gen-stage { flex:0 0 250px; width:250px; align-self:stretch;
      height:var(--xnd-img-log-h,168px);
      background:var(--xb3); border-color:var(--xl); }
    #xnd-shell .xnd-gen-foot .m3td-gen-stage-head { font-size:11px; }
    #xnd-shell .xnd-gen-log-wrap { flex:1 1 0; min-width:0; display:flex; flex-direction:column; }
    #xnd-shell .xnd-gen-log-wrap .xnd-run-log { height:var(--xnd-img-log-h,168px); }
    /* 插帧放大：上传文件 → 阶段进度 → 生成日志（左列纵向），右列上下分「素材视频 / 生成结果」 */
    #xnd-shell[data-mode="enhance"] .xnd-gen-form { flex:0 0 auto; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-foot { flex:1 1 0; min-height:0; flex-direction:column; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-foot > .m3td-gen-stage { flex:0 0 auto; width:100%; height:auto; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-log-wrap { flex:1 1 0; min-height:110px; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-log-wrap .xnd-run-log { height:100%; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-log-wrap .xnd-run-log-resizer { display:none; }
    #xnd-shell .xnd-gen-form, #xnd-shell .xnd-gen-results {
      background:var(--xb); border:1px solid var(--xl); border-radius:10px;
      box-shadow:var(--xshadow); min-width:0; min-height:0; }
    #xnd-shell .xnd-gen-form { overflow:auto; padding:12px 14px;
      scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .xnd-gen-form-title { display:flex; align-items:baseline; gap:8px; margin-bottom:10px;
      padding-bottom:8px; border-bottom:1px solid var(--xl); }
    #xnd-shell .xnd-gen-form-title b { font-size:13px; color:var(--xnd-cyan); }
    #xnd-shell .xnd-gen-form-title span { font-size:10px; color:var(--xm); }
    #xnd-shell .xnd-gen-field { display:flex; flex-direction:column; gap:4px; margin:0 0 10px; }
    #xnd-shell .xnd-gen-label { display:flex; align-items:center; gap:6px; font-size:11px; color:var(--xm); }
    #xnd-shell .xnd-gen-label b { font-weight:600; color:var(--xt); }
    #xnd-shell .xnd-gen-label code { font:10px/1 ui-monospace,Consolas,monospace; color:var(--xm); opacity:.7; }
    #xnd-shell .xnd-gen-row { display:flex; align-items:center; gap:6px; }
    #xnd-shell .xnd-gen-form input[type="text"],
    #xnd-shell .xnd-gen-form input[type="number"],
    #xnd-shell .xnd-gen-form select,
    #xnd-shell .xnd-gen-form textarea { flex:1 1 auto; min-width:0; width:100%; padding:6px 8px;
      border:1px solid var(--xl2); border-radius:6px; background:var(--xb3); color:var(--xt);
      font:inherit; outline:none; }
    #xnd-shell .xnd-gen-form textarea { min-height:72px; resize:vertical; line-height:1.5; }
    #xnd-shell .xnd-gen-form input:focus, #xnd-shell .xnd-gen-form select:focus,
    #xnd-shell .xnd-gen-form textarea:focus { border-color:var(--xnd-cyan); }
    #xnd-shell .xnd-gen-mini { flex:none; height:29px; padding:0 9px; border-radius:6px;
      border:1px solid var(--xl2); background:var(--xbtn); color:var(--xm); font:inherit; cursor:pointer; }
    #xnd-shell .xnd-gen-mini:hover { background:var(--xbtn-h); color:var(--xt); border-color:var(--xnd-cyan); }
    #xnd-shell .xnd-gen-check { display:flex; align-items:center; gap:7px; min-height:29px; font-size:11px; color:var(--xt); }
    #xnd-shell .xnd-gen-check input { width:15px; height:15px; accent-color:var(--xnd-cyan); }
    #xnd-shell .xnd-gen-advanced { margin-top:12px; border:1px solid var(--xl); border-radius:8px; background:var(--xb2); }
    #xnd-shell .xnd-gen-advanced summary { padding:7px 10px; cursor:pointer; font-size:11px;
      font-weight:600; color:var(--xm); }
    #xnd-shell .xnd-gen-advanced summary:hover { color:var(--xnd-cyan); }
    #xnd-shell .xnd-gen-advanced-body { padding:4px 10px 2px; }

    #xnd-shell .xnd-gen-results { display:flex; flex-direction:column; overflow:hidden; }
    #xnd-shell .xnd-gen-source { display:none; flex:1 1 0; min-height:0; flex-direction:column; overflow:hidden; }
    #xnd-shell .xnd-gen-output { flex:1 1 0; min-height:0; display:flex; flex-direction:column; overflow:hidden; }
    #xnd-shell[data-mode="enhance"] .xnd-gen-source,
    #xnd-shell[data-mode="image"] .xnd-gen-source,
    #xnd-shell[data-mode="audio"] .xnd-gen-source { display:flex; border-bottom:1px solid var(--xl); }
    #xnd-shell[data-mode="enhance"] .xnd-gen-source { flex:1 1 0; }
    #xnd-shell[data-mode="image"] .xnd-gen-source,
    #xnd-shell[data-mode="audio"] .xnd-gen-source { flex:0 0 44%; }
    #xnd-shell .xnd-gen-presets { flex:1 1 0; min-height:0; overflow:auto; padding:11px;
      display:flex; flex-direction:column; gap:9px; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .xnd-gen-presets[hidden] { display:none; }
    #xnd-shell .xnd-preset-card { position:relative; border:1px solid var(--xl2); border-radius:9px;
      background:var(--xb2); padding:8px 10px 38px; transition:border-color .12s; }
    #xnd-shell .xnd-preset-card:hover { border-color:var(--xnd-cyan); }
    #xnd-shell .xnd-preset-card.applied { border-color:#2f9c6a; }
    #xnd-shell .xnd-preset-name { font-size:11px; font-weight:600; color:var(--xnd-cyan); margin-bottom:5px;
      overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-preset-text { font:12px/1.55 Consolas,"Microsoft YaHei",monospace; color:var(--xt);
      white-space:pre-wrap; word-break:break-word; max-height:110px; overflow:auto;
      padding:7px 8px; border:1px solid var(--xl); border-radius:6px; background:var(--xb3); }
    #xnd-shell .xnd-preset-add { position:absolute; right:9px; bottom:8px; width:26px; height:24px;
      display:inline-flex; align-items:center; justify-content:center; border-radius:6px;
      border:1px solid var(--xnd-cyan); background:rgba(79,224,216,.12); color:var(--xnd-cyan);
      font:700 16px/1 "Segoe UI",Arial,sans-serif; cursor:pointer; }
    #xnd-shell .xnd-preset-add:hover { background:rgba(79,224,216,.26); }
    #xnd-shell .xnd-preset-card.applied .xnd-preset-add { border-color:#2f9c6a; color:#54d69c; background:rgba(84,214,156,.12); }
    #xnd-shell .xnd-gen-source-gallery { flex:1 1 0; min-height:0; overflow:auto; padding:11px;
      display:grid; grid-template-columns:repeat(auto-fill,minmax(168px,1fr));
      align-content:start; gap:10px; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .xnd-source-card { display:flex; flex-direction:column; overflow:hidden;
      border:1px solid var(--xl2); border-radius:9px; background:var(--xb2); cursor:pointer;
      transition:border-color .12s,transform .12s; }
    #xnd-shell .xnd-source-card:hover { border-color:var(--xnd-cyan); transform:translateY(-1px); }
    #xnd-shell .xnd-source-thumb { position:relative; height:118px; display:flex; align-items:center; justify-content:center;
      background:var(--xb3); overflow:hidden; }
    #xnd-shell .xnd-source-thumb video { width:100%; height:100%; object-fit:contain; display:block; pointer-events:none; }
    #xnd-shell .xnd-source-foot { display:flex; align-items:center; gap:6px; padding:6px 8px; }
    #xnd-shell .xnd-source-name { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis;
      white-space:nowrap; font-size:10px; color:var(--xm); }
    #xnd-shell .xnd-source-add { flex:none; width:24px; height:22px; border-radius:5px;
      border:1px solid var(--xnd-cyan); background:rgba(79,224,216,.12); color:var(--xnd-cyan);
      font:inherit; font-size:14px; line-height:1; cursor:pointer; }
    #xnd-shell .xnd-source-add:hover { background:rgba(79,224,216,.24); }
    /* v0.44.11：素材视频 / 生成结果 选中与删除 */
    #xnd-shell .xnd-sel-bar { grid-column:1 / -1; display:flex; align-items:center; gap:8px;
      padding:6px 10px; border:1px solid var(--xnd-cyan); border-radius:8px;
      background:rgba(79,224,216,.10); color:var(--xt); font-size:11px; }
    #xnd-shell .xnd-sel-bar button { height:22px; padding:0 9px; border-radius:5px; cursor:pointer;
      border:1px solid var(--xl2); background:var(--xbtn); color:var(--xt); font:inherit; font-size:10px; }
    #xnd-shell .xnd-sel-bar button.danger { border-color:#b0906a; background:rgba(214,120,84,.16); color:#f0b498; }
    #xnd-shell .xnd-sel-box { position:absolute; left:6px; top:6px; z-index:3; width:16px; height:16px;
      margin:0; cursor:pointer; accent-color:var(--xnd-cyan); }
    #xnd-shell .xnd-del-btn { flex:none; width:24px; height:22px; border-radius:5px; cursor:pointer;
      border:1px solid var(--xl2); background:var(--xbtn); color:var(--xm); font:inherit; font-size:12px; line-height:1; }
    #xnd-shell .xnd-del-btn:hover { border-color:#b0906a; color:#f0b498; background:rgba(214,120,84,.16); }
    #xnd-shell .xnd-source-card.selected, #xnd-shell .xnd-gen-card.selected { border-color:var(--xnd-cyan);
      box-shadow:0 0 0 1px var(--xnd-cyan); }
    #xnd-shell .xnd-video-zoom { position:fixed; inset:0; z-index:4000; display:flex; align-items:center; justify-content:center;
      background:rgba(4,7,12,.86); padding:24px; }
    #xnd-shell .xnd-video-zoom[hidden] { display:none; }
    #xnd-shell .xnd-video-zoom-box { display:flex; flex-direction:column; width:min(1080px,94vw); max-height:92vh;
      background:var(--xb); border:1px solid var(--xl2); border-radius:12px; overflow:hidden; box-shadow:0 24px 70px rgba(0,0,0,.7); }
    #xnd-shell .xnd-video-zoom-head { flex:none; display:flex; align-items:center; justify-content:space-between;
      padding:8px 12px; background:var(--xb2); border-bottom:1px solid var(--xl); color:var(--xt); font-size:12px; }
    #xnd-shell .xnd-video-zoom-head button { width:26px; height:24px; border:1px solid var(--xl2); border-radius:5px;
      background:var(--xbtn); color:var(--xt); cursor:pointer; font-size:15px; }
    #xnd-shell .xnd-video-zoom-box video { flex:1 1 0; min-height:0; width:100%; max-height:82vh; background:#000; object-fit:contain; }
    /* v0.44.12：素材视频双击全屏——全屏态下预览盒铺满整屏 */
    #xnd-shell .xnd-video-zoom-box:fullscreen { width:100vw; max-width:none; height:100vh; max-height:none; border-radius:0; border:none; }
    #xnd-shell .xnd-video-zoom-box:fullscreen video { max-height:calc(100vh - 41px); }
    #xnd-shell .xnd-gen-results-head { flex:none; display:flex; align-items:center; gap:8px;
      padding:8px 12px; border-bottom:1px solid var(--xl); background:var(--xb2); }
    #xnd-shell .xnd-gen-results-head b { font-size:12px; color:var(--xt); }
    #xnd-shell .xnd-gen-results-head span { flex:1 1 auto; min-width:0; font-size:10px; color:var(--xm);
      overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    #xnd-shell .xnd-gen-gallery { flex:1 1 0; min-height:0; overflow:auto; padding:11px;
      display:grid; grid-template-columns:repeat(auto-fill,minmax(168px,1fr));
      align-content:start; gap:10px; scrollbar-color:#3a4560 transparent; scrollbar-width:thin; }
    #xnd-shell .xnd-gen-empty { grid-column:1 / -1; padding:60px 20px; text-align:center;
      font-size:12px; color:var(--xm); }
    #xnd-shell .xnd-gen-card { display:flex; flex-direction:column; overflow:hidden;
      border:1px solid var(--xl2); border-radius:9px; background:var(--xb2); cursor:pointer;
      transition:border-color .12s,transform .12s; }
    #xnd-shell .xnd-gen-card:hover { border-color:var(--xnd-cyan); transform:translateY(-1px); }
    #xnd-shell .xnd-gen-card.imported { border-color:#2f9c6a; }
    #xnd-shell .xnd-gen-thumb { position:relative; height:136px; display:flex; align-items:center; justify-content:center;
      background:var(--xb3); overflow:hidden; }
    #xnd-shell .xnd-gen-thumb img, #xnd-shell .xnd-gen-thumb video { width:100%; height:100%; object-fit:contain; display:block; }
    #xnd-shell .xnd-gen-thumb audio { width:92%; }
    #xnd-shell .xnd-gen-overlay { position:absolute; left:0; right:0; bottom:0; padding:4px 8px;
      background:rgba(8,14,22,.78); color:#8bf0e8; font-size:10px; text-align:center;
      opacity:0; transition:opacity .15s; pointer-events:none; }
    #xnd-shell .xnd-gen-card:hover .xnd-gen-overlay { opacity:1; }
    #xnd-shell .xnd-gen-badge { position:absolute; left:6px; top:6px; padding:2px 6px; border-radius:4px;
      background:#1d5c40; color:#b8f5d6; font-size:10px; font-weight:600; }
    #xnd-shell .xnd-gen-kind { position:absolute; right:6px; top:6px; padding:1px 5px; border-radius:4px;
      background:rgba(8,14,22,.72); color:#cbd6e7; font-size:10px; }
    #xnd-shell .xnd-gen-card-foot { display:flex; align-items:center; gap:6px; padding:6px 8px; }
    #xnd-shell .xnd-gen-name { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis;
      white-space:nowrap; font-size:10px; color:var(--xm); }
    #xnd-shell .xnd-gen-import { flex:none; height:22px; padding:0 8px; border-radius:5px;
      border:1px solid var(--xnd-cyan); background:rgba(79,224,216,.12); color:var(--xnd-cyan);
      font:inherit; font-size:10px; cursor:pointer; }
    #xnd-shell .xnd-gen-import:hover { background:rgba(79,224,216,.24); }
    #xnd-shell .xnd-gen-card.imported .xnd-gen-import { border-color:#2f9c6a; color:#54d69c; background:rgba(84,214,156,.1); }
    @media (max-width:1100px) {
      #xnd-shell .xnd-gen-body { grid-template-columns:minmax(0,1fr); grid-template-rows:minmax(280px,1fr) minmax(220px,1fr); }
      #xnd-shell .xnd-top [data-role="conn"] { display:none; }
    }
  `;
}

function installStyle() {
  let style = document.getElementById(STYLE_ID);
  if (!style) {
    style = document.createElement("style");
    style.id = STYLE_ID;
    document.head.appendChild(style);
  }
  style.textContent = genCss();
}

/** 把 /object_info 的字段定义规范成 { type, options, default, ... }。 */
function normalizeFields(info) {
  const required = info?.input?.required || {};
  return Object.entries(required).map(([name, spec]) => {
    const type = Array.isArray(spec) ? String(spec[0] || "STRING") : String(spec?.type || "STRING");
    const opts = (Array.isArray(spec) ? spec[1] : spec) || {};
    let options = [];
    if (type === "COMBO") {
      if (Array.isArray(opts.options)) options = opts.options.map(String);
      else if (Array.isArray(spec?.[0])) options = spec[0].map(String);
    }
    return {
      name,
      type,
      options,
      default: opts.default !== undefined ? opts.default : (options[0] ?? (type === "BOOLEAN" ? false : "")),
      label: opts.display_name || name,
      tooltip: opts.tooltip || "",
      advanced: opts.advanced === true,
      multiline: opts.multiline === true,
      min: opts.min,
      max: opts.max,
      step: opts.step,
      upload: opts.upload === true || opts.image_upload === true || opts.audio_upload === true || opts.video_upload === true,
      uploadKind: opts.audio_upload ? "audio/*" : opts.video_upload ? "video/*" : opts.image_upload ? "image/*" : "*/*",
      randomize: opts.control_after_generate === true || name === "seed",
      labelOn: opts.label_on,
      labelOff: opts.label_off,
    };
  });
}

export function installGenerationModes({ shell, getDirectorUI }) {
  if (!shell || shell.dataset.xndGen === "1") return null;
  shell.dataset.xndGen = "1";
  installStyle();

  const tabs = readJSON(STATE_KEYS.tools, {});
  let allParams = readJSON(STATE_KEYS.params, {});
  let importedMap = readJSON(STATE_KEYS.imported, {});
  let importedIdMap = readJSON(STATE_KEYS.importedIds, {}) || {};
  let sourceVideos = readJSON(STATE_KEYS.sourceVideos, []);
  let presetsByType = readJSON(STATE_KEYS.presets, {}) || {};
  const schemas = Object.create(null);
  const results = [];
  // v0.44.14：生成结果「删除即生效」——被删过的 fileKey 记入隐藏集合，
  // 防止 /history 或项目目录扫描把已删卡片重新捞回来（素材视频栏不受影响）。
  let hiddenResultKeys = new Set(readJSON(STATE_KEYS.hiddenResults, []) || []);
  const saveHiddenResults = () => {
    try { writeJSON(STATE_KEYS.hiddenResults, [...hiddenResultKeys].slice(-500)); } catch (_) {}
  };
  // v0.44.27：视频产物来源登记（持久化）——刷新项目文件/history 时据此把成片与插帧放大产物分开。
  let finalVideoKeys = new Set(readJSON(STATE_KEYS.finalVideos, []) || []);
  const saveFinalVideoKeys = () => { try { writeJSON(STATE_KEYS.finalVideos, [...finalVideoKeys].slice(-500)); } catch (_) {} };
  let enhanceOutputKeys = new Set(readJSON(STATE_KEYS.enhanceOutputs, []) || []);
  const saveEnhanceOutputKeys = () => { try { writeJSON(STATE_KEYS.enhanceOutputs, [...enhanceOutputKeys].slice(-500)); } catch (_) {} };
  function markFinalVideos(entries) {
    let changed = false;
    for (const entry of entries || []) {
      if (!entry?.filename) continue;
      const key = fileKey(entry);
      if (!finalVideoKeys.has(key)) { finalVideoKeys.add(key); changed = true; }
    }
    if (changed) saveFinalVideoKeys();
  }
  function markEnhanceOutputs(entries) {
    let changed = false;
    for (const entry of entries || []) {
      if (!entry?.filename) continue;
      const key = fileKey(entry);
      if (!enhanceOutputKeys.has(key)) { enhanceOutputKeys.add(key); changed = true; }
    }
    if (changed) saveEnhanceOutputKeys();
  }

  // 启动后首先进入故事看板（顶部标签顺序：故事看板 → 图像 → 音频 → 视频 → 插帧放大）
  let activeMode = "storyboard";

  let activeTool = Object.assign(Object.create(null), tabs || {});
  // v0.44.17：当前表单渲染所对应的工具 type —— 一键生成期间用户切换模块时，
  // 据此判断 formEl 里的字段是否仍属于批次目标工具，避免用错工具的字段采集参数。
  let renderedFormType = null;
  let running = false;
  let runError = null;
  let runStopped = false; // false | "manual"（本面板点的停止）| "external"（其它模块/顶栏中断）
  let currentPromptId = null;
  let statusTimer = null;

  /** 当前是否打开了全局项目（由 director_project.js 写入） */
  function projectActive() {
    try {
      const info = JSON.parse(localStorage.getItem("xnd.project.active.v1") || "null");
      return !!(info && info.dir);
    } catch (_) { return false; }
  }

  // ── 顶端模式切换 ──
  const tabsEl = document.createElement("nav");
  tabsEl.className = "xnd-mode-tabs";
  tabsEl.setAttribute("data-role", "modes");
  tabsEl.innerHTML = MODES.map((m) => (
    `<button type="button" class="xnd-mode-tab" data-mode="${m.id}" title="${esc(t("切换到" + m.zh, "Switch to " + m.en))}">${esc(t(m.zh, m.en))}</button>`
  )).join("");
  const brand = shell.querySelector(".xnd-brand");
  const projectBar = shell.querySelector('[data-role="project-bar"]');
  if (projectBar) projectBar.insertAdjacentElement("afterend", tabsEl);
  else if (brand) brand.insertAdjacentElement("afterend", tabsEl);
  else shell.querySelector(".xnd-top")?.prepend(tabsEl);

  // ── 生成面板 ──
  const panel = document.createElement("section");
  panel.id = PANEL_ID;
  panel.className = "xnd-gen";
  panel.innerHTML = `
    <div class="xnd-gen-head">
      <div class="xnd-gen-subtabs" data-role="gen-subtabs"></div>
      <div class="xnd-gen-spacer"></div>
      <span class="xnd-gen-lock" data-role="gen-lock" hidden></span>
      <span class="xnd-gen-status" data-role="gen-status"></span>
    </div>
    <div class="xnd-gen-body">
      <div class="xnd-gen-left">
        <div class="xnd-gen-form" data-role="gen-form"></div>
        <div class="xnd-gen-foot" data-role="gen-foot">
        <div class="m3td-gen-stage" data-role="gen-stage">
          <div class="m3td-gen-stage-head"><span>${esc(t("生成阶段进度", "Generation stages"))}</span><span data-role="stage-label">${esc(t("等待任务…", "Waiting…"))}</span></div>
          <div data-role="stage-rows"></div>
        </div>
          <div class="xnd-gen-log-wrap" data-role="gen-log-wrap">
            <section class="xnd-run-log xnd-log-resizable" data-role="gen-run-log">
              <div class="xnd-run-log-head">
                <span>${esc(t("生成日志", "Generation log"))}</span>
                <span class="xnd-log-summary" data-role="img-log-summary">${esc(t("等待任务…", "Waiting…"))}</span>
                <button type="button" data-action="img-log-clear" title="${esc(t("清空日志", "Clear log"))}">${esc(t("清空", "Clear"))}</button>
              </div>
              <div class="xnd-run-log-body" data-role="img-log-body"></div>
              <div class="xnd-run-log-foot">
                <span>${esc(t("总耗时", "Total"))}：<b data-role="img-log-total">—</b></span>
              </div>
            </section>
            <div class="xnd-run-log-resizer" data-role="img-log-resizer" title="${esc(t("上下拖动调整日志高度", "Drag to resize log height"))}"></div>
          </div>
        </div>
      </div>
      <div class="xnd-gen-results">
        <div class="xnd-gen-source" data-role="source-panel">
          <div class="xnd-gen-results-head">
            <b data-role="source-title">${esc(t("素材视频", "Source videos"))}</b>
            <span data-role="source-hint">${esc(t("视频生成模块的成片自动传入 · 双击放大 · 点「+」载入上传视频文件", "Finished videos arrive automatically · double-click to enlarge · click + to load into the upload field"))}</span>
            <button class="xnd-gen-mini" type="button" data-action="batch-run" title="${esc(t("按看板导出顺序逐条生成，直到全部完成", "Generate every preset in board order, one by one"))}">${esc(t("一键生成", "Batch generate"))}</button>
            <button class="xnd-gen-mini" type="button" data-action="batch-import" title="${esc(t("把一键生成的结果按看板顺序导入导演台并填入空段槽位", "Import batch results into the director in board order"))}">${esc(t("一键导入", "Batch import"))}</button>
            <button class="xnd-gen-mini" type="button" data-action="src-select-all" title="${esc(t("全选/取消全选素材视频（配合勾选批量删除）", "Select all / clear source videos (for batch delete)"))}">${esc(t("全选", "Select all"))}</button>
          </div>
          <div class="xnd-gen-gallery xnd-gen-source-gallery" data-role="source-gallery"></div>
          <div class="xnd-gen-presets" data-role="preset-gallery" hidden></div>
        </div>
        <div class="xnd-gen-output" data-role="output-panel">
          <div class="xnd-gen-results-head">
            <b>${esc(t("生成结果", "Generated outputs"))}</b>
            <span>${esc(t("点击图片/音频卡片或「导入素材」，直接加入导演台左侧素材库", "Click a result or Import to add it to the director asset bins"))}</span>
            <button class="xnd-gen-mini" type="button" data-action="gen-select-all" title="${esc(t("全选/取消全选当前生成结果（配合批量删除）", "Select all / clear current outputs (for batch delete)"))}">${esc(t("全选", "Select all"))}</button>
            <button class="xnd-gen-mini" type="button" data-action="gen-refresh">${esc(t("刷新", "Refresh"))}</button>
          </div>
          <div class="xnd-gen-gallery" data-role="gen-gallery"></div>
        </div>
      </div>
    </div>
    <div class="xnd-video-zoom" data-role="video-zoom" hidden>
      <div class="xnd-video-zoom-box">
        <div class="xnd-video-zoom-head"><b>${esc(t("素材视频预览", "Source video preview"))}</b><button type="button" data-action="video-zoom-close">×</button></div>
        <video controls playsinline preload="metadata" data-role="video-zoom-player"></video>
      </div>
    </div>`;
  shell.appendChild(panel);

  const subTabsEl = panel.querySelector('[data-role="gen-subtabs"]');
  const formEl = panel.querySelector('[data-role="gen-form"]');
  const galleryEl = panel.querySelector('[data-role="gen-gallery"]');
  const sourceGalleryEl = panel.querySelector('[data-role="source-gallery"]');
  const sourceTitleEl = panel.querySelector('[data-role="source-title"]');
  const sourceHintEl = panel.querySelector('[data-role="source-hint"]');
  const presetGalleryEl = panel.querySelector('[data-role="preset-gallery"]');

  // 故事看板模块面板（与生成面板同在外壳内，由 data-mode 控制显隐）
  const storyCtl = installStoryboardPanel({
    shell,
    onExport: (kind, items, boardResolution) => generationController?.exportPrompts?.(kind, items, boardResolution) ?? false,
  });
  const videoZoom = panel.querySelector('[data-role="video-zoom"]');
  const zoomPlayer = panel.querySelector('[data-role="video-zoom-player"]');
  const statusEl = panel.querySelector('[data-role="gen-status"]');
  const lockEl = panel.querySelector('[data-role="gen-lock"]');
  const stageBox = panel.querySelector('[data-role="gen-stage"]');
  const stageRowsEl = panel.querySelector('[data-role="stage-rows"]');
  const logBody = panel.querySelector('[data-role="img-log-body"]');
  const logSummary = panel.querySelector('[data-role="img-log-summary"]');
  const logFinish = panel.querySelector('[data-role="img-log-finish"]');
  const logTotal = panel.querySelector('[data-role="img-log-total"]');
  const logStages = panel.querySelector('[data-role="img-log-stages"]');
  const stageLabel = panel.querySelector('[data-role="stage-label"]');

  // ── 生成阶段进度 + 生成日志（尺寸与行为参考视频生成） ──────────────────
  function renderStageRows() {
    if (!stageRowsEl) return;
    stageRowsEl.innerHTML = stageDefsFor(activeMode).map((s) => (
      `<div class="m3td-gen-stage-row" data-stage="${esc(s.key)}"><span class="m3td-gen-stage-dot"></span>` +
      `<span class="m3td-gen-stage-name">${esc(t(s.label, s.en))}</span>` +
      `<span class="m3td-gen-stage-state">${esc(t("待机", "Pending"))}</span></div>`
    )).join("");
  }
  const imgLog = {
    lines: [], stageTotals: Object.create(null),
    startedAt: 0, lastStageKey: "", lastStageAt: 0, lastStageLabel: "",
    finishTime: "", totalText: "", lastPhase: "",
  };
  const imgClock = () => new Date().toLocaleTimeString("zh-CN", { hour12: false });
  const imgDur = (ms) => {
    const s = Math.max(0, Math.round(ms / 1000));
    if (s < 60) return `${s}s`;
    return `${Math.floor(s / 60)}m ${s % 60}s`;
  };
  function imgLogSave() {
    try {
      localStorage.setItem(IMG_LOG_KEY, JSON.stringify({
        lines: imgLog.lines.slice(-400), stageTotals: imgLog.stageTotals,
        finish: imgLog.finishTime, total: imgLog.totalText,
      }));
    } catch (_) {}
  }
  function imgLogRenderLine(item) {
    if (!logBody) return;
    const line = document.createElement("div");
    line.className = "xnd-log-line" + (item.cls ? " " + item.cls : "");
    line.innerHTML = `<span class="t">${esc(item.t)}</span><span class="tag">${esc(item.tag)}</span><span class="msg">${esc(item.msg)}</span>${item.dur ? `<span class="dur">${esc(item.dur)}</span>` : ""}`;
    logBody.appendChild(line);
    logBody.scrollTop = logBody.scrollHeight;
    while (logBody.children.length > 400) logBody.firstElementChild.remove();
    if (logSummary) logSummary.textContent = item.msg;
  }
  function imgLogAppend(tag, msg, cls = "", dur = "") {
    const item = { t: imgClock(), tag, msg, cls, dur };
    imgLog.lines.push(item);
    if (imgLog.lines.length > 400) imgLog.lines.shift();
    imgLogRenderLine(item);
    imgLogSave();
  }
  function imgLogRenderTotals(finishTime, totalMs) {
    if (logFinish) logFinish.textContent = finishTime || "—";
    if (logTotal) logTotal.textContent = totalMs == null ? "—" : (typeof totalMs === "string" ? totalMs : imgDur(totalMs));
    if (logStages) logStages.textContent = Object.entries(imgLog.stageTotals)
      .map(([k, v]) => `${k} ${imgDur(v)}`).join(" · ");
    imgLog.finishTime = finishTime || "";
    imgLog.totalText = logTotal && logTotal.textContent !== "—" ? logTotal.textContent : "";
    imgLogSave();
  }
  function imgLogRestore() {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(IMG_LOG_KEY) || "null"); } catch (_) {}
    if (!saved || !Array.isArray(saved.lines)) return;
    imgLog.lines = saved.lines.slice(-400);
    imgLog.stageTotals = saved.stageTotals && typeof saved.stageTotals === "object" ? saved.stageTotals : Object.create(null);
    for (const item of imgLog.lines) imgLogRenderLine(item);
    imgLogRenderTotals(saved.finish || "", saved.total || null);
  }
  function imgSetStage(key, state) {
    const row = stageBox?.querySelector(`[data-stage="${key}"]`);
    if (!row) return;
    row.classList.remove("is-running", "is-done");
    if (state === "running") row.classList.add("is-running");
    else if (state === "done" || state === "skip") row.classList.add("is-done");
    const label = row.querySelector(".m3td-gen-stage-state");
    if (label) label.textContent = {
      pending: t("待机", "Pending"), running: t("进行中", "Running"),
      done: t("完成", "Done"), skip: t("跳过", "Skipped"),
    }[state] || state;
  }
  function imgResetStages(label) {
    for (const s of stageDefsFor(activeMode)) imgSetStage(s.key, "pending");
    if (stageLabel) stageLabel.textContent = label || t("等待任务…", "Waiting…");
  }
  function imgFinishStage() {
    if (imgLog.lastStageKey && imgLog.lastStageAt) {
      const elapsed = Date.now() - imgLog.lastStageAt;
      const label = imgLog.lastStageLabel || imgLog.lastStageKey;
      imgLog.stageTotals[label] = (imgLog.stageTotals[label] || 0) + elapsed;
      imgLogAppend("阶段耗时", label, "done", imgDur(elapsed));
      imgSetStage(imgLog.lastStageKey, "done");
      imgLog.lastStageKey = "";
      imgLog.lastStageAt = 0;
    }
  }
  function imgIsRelevant() {
    return running || shell.dataset.mode !== "video";
  }
  panel.querySelector('[data-action="img-log-clear"]')?.addEventListener("click", () => {
    if (logBody) logBody.innerHTML = "";
    imgLog.lines = [];
    imgLog.stageTotals = Object.create(null);
    imgResetStages();
    if (logSummary) logSummary.textContent = t("等待任务…", "Waiting…");
    imgLogRenderTotals(null, null);
  });
  panel.querySelector('[data-role="img-log-resizer"]')?.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const startY = e.clientY;
    const log = panel.querySelector('[data-role="gen-run-log"]');
    const startH = log.getBoundingClientRect().height;
    const onMove = (ev) => {
      const next = Math.max(110, Math.min(520, startH + startY - ev.clientY));
      panel.querySelector(".xnd-gen-foot").style.setProperty("--xnd-img-log-h", Math.round(next) + "px");
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  });
  imgLogRestore();
  renderStageRows();
  imgResetStages();

  // v0.44.16：阶段事件有两个来源 —— WebSocket 主路径，以及 /xiaoneng-director/
  // stage-state 轮询兜底（嵌入代理环境里 WS 可能收不到任何事件，阶段面板与日志
  // 会静止）。两条路径都走这里，用后端单调 seq 去重，同一事件只应用一次。
  let lastStageSeq = -1;
  function applyStageEvent(d) {
    if (!imgIsRelevant()) return;
    const seq = Number(d?.seq);
    if (Number.isFinite(seq) && seq >= 0) {
      if (seq <= lastStageSeq) return;
      lastStageSeq = seq;
    }
    const key = String(d.stage || "");
    const label = String(d.stage_label || key);
    if (d.phase === "done") {
      imgFinishStage();
      for (const s of stageDefsFor(activeMode)) {
        const row = stageBox?.querySelector(`[data-stage="${s.key}"]`);
        if (row && !row.classList.contains("is-done")) imgSetStage(s.key, "done");
      }
      imgLogAppend("完成", label + (d.msg ? ` · ${d.msg}` : ""), "done");
      if (stageLabel) stageLabel.textContent = t("生成完成", "Done");
      return;
    }
    if (!stageDefsFor(activeMode).some((s) => s.key === key)) {
      // 2026-12-29: informational events (phase="info": reference-image encoding
      // progress / skip warnings / selection-run summaries) light up no stage
      // row, but they must still land in the run log — otherwise the log stays
      // silent through the whole pre-sampling phase and the run looks dead.
      if (d.phase === "info" && d.msg) imgLogAppend("信息", `${label} · ${d.msg}`);
      return;
    }
    imgFinishStage();
    imgLog.lastStageKey = key;
    imgLog.lastStageAt = Date.now();
    imgLog.lastStageLabel = label;
    imgSetStage(key, "running");
    if (stageLabel) stageLabel.textContent = label;
    imgLogAppend("阶段", label + (d.msg ? ` · ${d.msg}` : ""));
  }
  api.addEventListener("xiaoneng_image_progress", (event) => applyStageEvent(event?.detail || {}));
  // 2026-12-29：WS 补漏轮询（与时间轴面板同源）：按单调 seq 从后端事件环拉差量，
  // 喂给与 WS 相同的 applyStageEvent 入口；嵌入代理环境里 WS 丢事件时图像侧的
  // 阶段面板与运行日志也能收敛到同一份事实源。
  (function () {
    let lastSeq = -1;
    async function pollStageEvents() {
      try {
        const r = await fetch("/xiaoneng-director/stage-events?after=" + lastSeq, { cache: "no-store" });
        if (!r.ok) return;
        const j = await r.json();
        const evs = Array.isArray(j && j.events) ? j.events : [];
        for (const ev of evs) {
          const s = Number(ev && ev.seq);
          if (Number.isFinite(s) && s >= 0) lastSeq = Math.max(lastSeq, s);
          applyStageEvent(ev);
        }
      } catch (_) { /* 端点缺失时退回纯 WS 路径 */ }
    }
    setInterval(pollStageEvents, 2000);
  })();
  api.addEventListener("execution_start", () => {
    if (!imgIsRelevant()) return;
    imgFinishStage();
    imgLog.startedAt = Date.now();
    imgLog.lastStageKey = "";
    imgLog.lastStageAt = 0;
    imgLog.stageTotals = Object.create(null);
    imgLog.lines = [];
    imgLogRenderTotals(null, null);
    if (logBody) logBody.innerHTML = "";
    imgResetStages(currentToolLabel());
    imgLogAppend("开始", t("图像生成任务开始", "Image generation started"), "done");
  });
  api.addEventListener("execution_error", (event) => {
    if (!imgIsRelevant()) return;
    imgFinishStage();
    const msg = String(event?.detail?.exception_message || event?.detail?.message || "执行出错");
    imgLogAppend("错误", msg, "err");
    imgLogRenderTotals(imgClock(), imgLog.startedAt ? Date.now() - imgLog.startedAt : null);
    if (stageLabel) stageLabel.textContent = t("生成失败", "Failed");
  });
  api.addEventListener("execution_interrupted", () => {
    if (!imgIsRelevant()) return;
    imgFinishStage();
    imgLogAppend("中断", t("任务已被停止", "Task was stopped"), "err");
    imgLogRenderTotals(imgClock(), imgLog.startedAt ? Date.now() - imgLog.startedAt : null);
    if (stageLabel) stageLabel.textContent = t("已中断", "Stopped");
  });
  api.addEventListener("execution_success", () => {
    if (!imgIsRelevant()) return;
    imgFinishStage();
    if (activeMode !== "enhance" && currentToolType() === "xiaoneng_ReferenceImageGen") imgSetStage("second_pass", "skip");
    imgLogRenderTotals(imgClock(), imgLog.startedAt ? Date.now() - imgLog.startedAt : null);
  });

  function setStatus(message, kind = "") {
    statusEl.textContent = message || "";
    statusEl.className = "xnd-gen-status" + (kind ? " " + kind : "");
    if (statusTimer) clearTimeout(statusTimer);
    if (message && kind !== "err" && !running) {
      statusTimer = setTimeout(() => { statusEl.textContent = ""; statusEl.className = "xnd-gen-status"; }, 6000);
    }
  }

  /**
   * 全局运行态同步（模块内不再有生成按钮，运行/停止统一由顶栏负责）：
   *   · 别的模块在跑 → 本模块头部显示「运行中（其它模块）」提示，切换页面也不会解锁；
   *   · 本模块在跑 → 提示隐藏，由状态栏显示生成进度。
   */
  function paintRunState() {
    if (!lockEl) return;
    const locked = isGlobalBusy() && !running;
    lockEl.hidden = !locked;
    if (locked) {
      lockEl.textContent = t("运行中（其它模块）· 请用顶栏停止", "Running (another module) — stop from the top bar");
      lockEl.title = t("全局只有一个任务在跑；切换模块不会解锁，需在顶栏点「停止」", "Only one task runs at a time; switch modules won't unlock it — use the top-bar Stop");
    }
  }

  // 订阅全局运行态：别的模块开跑时，本模块立即显示锁定提示
  onGlobalChange(() => paintRunState());

  function currentToolType() {
    const list = TOOLS[activeMode] || [];
    if (!list.length) return null;
    const chosen = activeTool[activeMode];
    return list.some((x) => x.type === chosen) ? chosen : list[0].type;
  }

  function toolLabelFor(type) {
    for (const list of Object.values(TOOLS)) {
      const match = list.find((x) => x.type === type);
      if (match) return t(match.zh, match.en);
    }
    return type || "";
  }

  function currentToolLabel() {
    return toolLabelFor(currentToolType());
  }

  async function loadSchema(type) {
    if (schemas[type]) return schemas[type];
    const resp = await fetch("/object_info/" + encodeURIComponent(type), { cache: "no-store" });
    if (!resp.ok) throw new Error(`无法获取节点定义 ${type}（${resp.status}）`);
    const data = await resp.json();
    const info = data[type];
    if (!info) throw new Error(`节点 ${type} 未注册`);
    schemas[type] = { info, fields: normalizeFields(info) };
    return schemas[type];
  }

  function fieldValue(field, saved) {
    const val = saved !== undefined ? saved : field.default;
    if (field.type === "COMBO" && field.options.length && !field.options.includes(String(val))) {
      return field.default !== undefined ? field.default : field.options[0];
    }
    return val;
  }

  function makeField(field, saved) {
    const wrap = document.createElement("div");
    wrap.className = "xnd-gen-field";
    const label = document.createElement("label");
    label.className = "xnd-gen-label";
    label.title = field.tooltip;
    label.innerHTML = `<b>${esc(field.label)}</b>${field.__hideCode ? "" : `<code>${esc(field.name)}</code>`}`;
    wrap.appendChild(label);

    if (field.type === "BOOLEAN") {
      const row = document.createElement("label");
      row.className = "xnd-gen-check";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.dataset.genField = field.name;
      cb.checked = fieldValue(field, saved) === true;
      cb.addEventListener("change", () => saveParams());
      row.appendChild(cb);
      const text = field.labelOn || field.labelOff || t("启用", "Enabled");
      row.appendChild(document.createTextNode(text));
      wrap.appendChild(row);
      return wrap;
    }

    const row = document.createElement("div");
    row.className = "xnd-gen-row";
    let control;
    if (field.type === "COMBO") {
      control = document.createElement("select");
      for (const opt of field.options) {
        const option = document.createElement("option");
        option.value = opt;
        option.textContent = opt;
        control.appendChild(option);
      }
      control.value = String(fieldValue(field, saved));
    } else if (field.type === "STRING") {
      if (field.multiline) {
        control = document.createElement("textarea");
      } else {
        control = document.createElement("input");
        control.type = "text";
      }
      control.value = String(fieldValue(field, saved) ?? "");
    } else {
      control = document.createElement("input");
      control.type = "number";
      control.value = String(fieldValue(field, saved) ?? field.default ?? 0);
      if (field.min !== undefined) control.min = String(field.min);
      if (field.max !== undefined) control.max = String(field.max);
      if (field.step !== undefined) control.step = String(field.step);
    }
    control.dataset.genField = field.name;
    // v0.44.22：标记可随机字段（seed 等），供提交前自动滚动种子使用
    if (field.randomize) control.dataset.genRandomize = "1";
    control.title = field.tooltip;
    control.addEventListener("change", () => saveParams());
    if (field.type === "STRING" && field.multiline) control.addEventListener("input", () => saveParams());
    row.appendChild(control);

    if (field.upload) {
      const upBtn = document.createElement("button");
      upBtn.type = "button";
      upBtn.className = "xnd-gen-mini";
      upBtn.textContent = t("上传", "Upload");
      const fileInput = document.createElement("input");
      fileInput.type = "file";
      fileInput.accept = field.uploadKind;
      fileInput.hidden = true;
      upBtn.addEventListener("click", () => fileInput.click());
      fileInput.addEventListener("change", async () => {
        const file = fileInput.files?.[0];
        fileInput.value = "";
        if (!file) return;
        try {
          const fd = new FormData();
          fd.append("image", file, file.name);
          fd.append("type", "input");
          fd.append("subfolder", "");
          const resp = await api.fetchApi("/upload/image", { method: "POST", body: fd });
          const payload = await resp.json();
          if (!resp.ok) throw new Error(payload.error || `HTTP ${resp.status}`);
          const uploaded = String(payload.name || file.name);
          // 刷新下拉选项（后端按 input 目录实时枚举）
          delete schemas[field.__nodeType];
          const fresh = await loadSchema(field.__nodeType);
          const freshField = fresh.fields.find((f) => f.name === field.name);
          if (freshField && !freshField.options.includes(uploaded)) freshField.options.push(uploaded);
          if (freshField && control.tagName === "SELECT") {
            control.innerHTML = "";
            for (const opt of freshField.options) {
              const option = document.createElement("option");
              option.value = opt;
              option.textContent = opt;
              control.appendChild(option);
            }
          }
          control.value = uploaded;
          saveParams();
          setStatus(t("已上传：", "Uploaded: ") + uploaded, "ok");
        } catch (err) {
          setStatus(t("上传失败：", "Upload failed: ") + err.message, "err");
        }
      });
      row.appendChild(upBtn);
      row.appendChild(fileInput);
    }

    if (field.randomize) {
      const randBtn = document.createElement("button");
      randBtn.type = "button";
      randBtn.className = "xnd-gen-mini";
      randBtn.textContent = t("随机", "Random");
      randBtn.addEventListener("click", () => {
        control.value = String(Math.floor(Math.random() * 4294967295));
        saveParams();
      });
      row.appendChild(randBtn);
    }
    wrap.appendChild(row);
    return wrap;
  }

  function collectParams() {
    // v0.44.22：以表单实际渲染的工具为存储键。一键生成期间用户切换子标签时，
    // currentToolType() 指向新标签而 formEl 里仍是批次工具的字段，旧提示词/种子/
    // save_prefix 会被写进错误模块的键（跨模块污染——实测 Qwen 的提示词静默
    // 出现在 Moss 表单里）。renderedFormType 由 loadAndRenderForm 在渲染后写入。
    const type = renderedFormType || currentToolType();
    if (!type) return {};
    const values = {};
    for (const el of formEl.querySelectorAll("[data-gen-field]")) {
      const name = el.dataset.genField;
      if (el.type === "checkbox") values[name] = el.checked === true;
      else if (el.type === "number") {
        const num = Number(el.value);
        values[name] = Number.isFinite(num) ? num : 0;
      } else values[name] = el.value;
    }
    allParams[type] = values;
    writeJSON(STATE_KEYS.params, allParams);
    return values;
  }

  function saveParams() { collectParams(); }

  function renderForm(type, schema) {
    formEl.innerHTML = "";
    const saved = allParams[type] || {};
    // v0.31.1 迁移：merged_prefix 旧值存在「设置」模块缓存里；首次以新位置
    // 渲染时一次性搬进表单参数，避免用户自定义的保存路径被默认值顶掉。
    if (type === "xiaoneng_FrameInterpUpscale" && saved.merged_prefix === undefined) {
      const oldVal = (getImageModelModule(type).values || {}).merged_prefix;
      if (oldVal !== undefined && oldVal !== null && oldVal !== "") {
        saved.merged_prefix = oldVal;
        allParams[type] = saved;
        writeJSON(STATE_KEYS.params, allParams);
      }
    }
    const modelNames = new Set([
      ...(IMAGE_MODEL_FIELDS[type] || []).map((f) => f.name),
      ...extraSettingNames(type),
    ]);
    // 图像三个模块：所有高级参数也归入对应设置，表单只显示指定常用项
    let visibleFields = schema.fields.filter((f) => !modelNames.has(f.name) && !(FORM_LAYOUTS[type] && f.advanced));
    if (FORM_LAYOUTS[type]) {
      const layout = FORM_LAYOUTS[type];
      const order = layout.map((x) => x.name);
      visibleFields = visibleFields
        .slice()
        .sort((a, b) => {
          const ia = order.indexOf(a.name), ib = order.indexOf(b.name);
          return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib);
        })
        .map((f) => {
          const meta = layout.find((x) => x.name === f.name);
          return meta ? Object.assign({}, f, { label: meta.label, __hideCode: true }) : f;
        });
    }
    const title = document.createElement("div");
    title.className = "xnd-gen-form-title";
    title.innerHTML = `<b>${esc(currentToolLabel())}</b><span>${esc(type)} · ${visibleFields.length} ${esc(t("项参数", "inputs"))} · ${esc(t("其余参数在「设置」中", "other settings in Settings"))}</span>`;
    formEl.appendChild(title);
    const basic = visibleFields.filter((f) => !f.advanced);
    const advanced = visibleFields.filter((f) => f.advanced);
    for (const field of basic) {
      field.__nodeType = type;
      formEl.appendChild(makeField(field, saved[field.name]));
    }
    if (advanced.length) {
      const details = document.createElement("details");
      details.className = "xnd-gen-advanced";
      const summary = document.createElement("summary");
      summary.textContent = `${t("高级参数", "Advanced")}（${advanced.length}）`;
      const body = document.createElement("div");
      body.className = "xnd-gen-advanced-body";
      for (const field of advanced) {
        field.__nodeType = type;
        body.appendChild(makeField(field, saved[field.name]));
      }
      details.appendChild(summary);
      details.appendChild(body);
      formEl.appendChild(details);
    }
  }

  function renderSubTabs() {
    const list = TOOLS[activeMode] || [];
    const chosen = currentToolType();
    subTabsEl.innerHTML = "";
    for (const tool of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "xnd-gen-subtab" + (tool.type === chosen ? " active" : "");
      btn.textContent = t(tool.zh, tool.en);
      btn.addEventListener("click", () => {
        activeTool[activeMode] = tool.type;
        writeJSON(STATE_KEYS.tools, activeTool);
        renderSubTabs();
        loadAndRenderForm();
      });
      subTabsEl.appendChild(btn);
    }
  }

  // forcedType：一键生成期间用户可能切到别的模块，此时仍按批次工具把表单渲染进
  // 隐藏的 formEl（供 collectParams 采集），并记录 renderedFormType。
  async function loadAndRenderForm(forcedType) {
    const type = forcedType || currentToolType();
    if (!type) return;
    try {
      const schema = await loadSchema(type);
      if ((forcedType || currentToolType()) === type) {
        renderForm(type, schema);
        renderedFormType = type;
      }
    } catch (err) {
      formEl.innerHTML = `<div class="xnd-gen-empty">${esc(err.message)}</div>`;
      setStatus(err.message, "err");
    }
  }

  function renderGallery() {
    const kinds = { image: "image", audio: "audio", enhance: "video" };
    const wanted = kinds[activeMode];
    const items = results.filter((r) => !hiddenResultKeys.has(fileKey(r))
      // v0.44.27：视频生成成片只属于「素材视频」，绝不出现在插帧放大的生成结果栏
      && (wanted !== "enhance" || !finalVideoKeys.has(fileKey(r)))
      && (r.kind === wanted || (wanted === "image" && r.kind !== "audio" && r.kind !== "video")));
    galleryEl.innerHTML = "";
    if (!items.length) {
      galleryEl.innerHTML = `<div class="xnd-gen-empty">${esc(t("暂无生成结果。点上方「生成」开始，或点「刷新」载入最近输出。", "No outputs yet. Click Generate or Refresh."))}</div>`;
      return;
    }
    for (const entry of items) {
      const key = fileKey(entry);
      const isImported = importedMap[key] === true;
      const card = document.createElement("div");
      card.className = "xnd-gen-card" + (isImported ? " imported" : "");
      const rsel = selectedResults.has(key);
      if (rsel) card.classList.add("selected");
      card.dataset.fileKey = key;
      const url = viewUrl(entry);
      let thumb = "";
      if (entry.kind === "image") thumb = `<img src="${esc(url)}" alt="${esc(entry.filename)}">`;
      else if (entry.kind === "audio") thumb = `<audio controls preload="none" src="${esc(url)}"></audio>`;
      else thumb = `<video controls preload="metadata" src="${esc(url)}"></video>`;
      const kindText = entry.kind === "audio" ? t("音频", "Audio") : entry.kind === "video" ? t("视频", "Video") : t("图片", "Image");
      card.innerHTML = `
        <div class="xnd-gen-thumb">${thumb}
          <span class="xnd-gen-kind">${esc(kindText)}</span>
          ${isImported ? `<span class="xnd-gen-badge">${esc(t("已导入", "Imported"))}</span>` : ""}
          <input type="checkbox" class="xnd-sel-box" ${rsel ? "checked" : ""} title="${esc(t("选中后可批量删除", "Select for batch delete"))}">
          <span class="xnd-gen-overlay">${esc(t("点右下角「导入素材」导入导演台", "Use Import at bottom right"))}</span>
        </div>
        <div class="xnd-gen-card-foot">
          <span class="xnd-gen-name" title="${esc(entry.filename)}">${esc(entry.filename)}</span>
          <button type="button" class="xnd-gen-import">${esc(isImported ? t("已导入", "Imported") : t("导入素材", "Import"))}</button>
          <button type="button" class="xnd-del-btn" title="${esc(t("从硬盘永久删除此生成结果", "Permanently delete this result from disk"))}">×</button>
        </div>`;
      card.querySelector(".xnd-sel-box").addEventListener("click", (e) => {
        e.stopPropagation();
        if (e.target.checked) selectedResults.add(key); else selectedResults.delete(key);
        renderGallery();
      });
      card.querySelector(".xnd-del-btn").addEventListener("click", (e) => {
        e.stopPropagation();
        deleteEntries("results", [entry]);
      });
      const doImport = async (e) => {
        e.stopPropagation();
        if (importedMap[key] === true) {
          setStatus(t("该素材已导入导演台。", "Already imported."), "ok");
          return;
        }
        if (running) return;
        await importToDirector(entry);
      };
      card.querySelector(".xnd-gen-import").addEventListener("click", doImport);
      galleryEl.appendChild(card);
    }
    if (selectedResults.size) {
      galleryEl.insertAdjacentHTML("afterbegin", selBarHTML("results", selectedResults.size));
      bindSelBar(galleryEl, "results", () => items.filter((r) => selectedResults.has(fileKey(r))));
    }
  }

  /** 图像/音频模块上半部分「预设提示词」：来自故事看板导出的按序提示词。 */
  function renderPresets() {
    if (!presetGalleryEl) return;
    const type = currentToolType();
    const list = type && Array.isArray(presetsByType[type]) ? presetsByType[type] : [];
    presetGalleryEl.innerHTML = "";
    if (!list.length) {
      const hint = activeMode === "audio"
        ? t("在故事看板「音色参考提示词」页点击导出，音色提示词会出现在这里（对应「自定义音色」模块）。",
            "Export from the storyboard voice tab and prompts will appear here (Voice Gen).")
        : t("在故事看板 Moss / Qwen 资产图页点击「导出提示词」，提示词会按顺序出现在这里。",
            "Export prompts from the storyboard Moss / Qwen tabs and they will appear here in order.");
      presetGalleryEl.innerHTML = `<div class="xnd-gen-empty">${esc(hint)}</div>`;
      return;
    }
    for (const item of list) {
      const card = document.createElement("div");
      card.className = "xnd-preset-card";
      card.dataset.presetName = item.name;
      const nameEl = document.createElement("div");
      nameEl.className = "xnd-preset-name";
      nameEl.textContent = item.name;
      nameEl.title = item.name;
      const textEl = document.createElement("div");
      textEl.className = "xnd-preset-text";
      textEl.textContent = item.prompt;
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "xnd-preset-add";
      addBtn.textContent = "+";
      addBtn.title = t("填入正向提示词，并把保存名称改为该提示词名称", "Fill the prompt and set the save name to this prompt name");
      addBtn.addEventListener("click", () => applyPresetEntry(item, card));
      card.append(nameEl, textEl, addBtn);
      presetGalleryEl.appendChild(card);
    }
  }

  async function applyPresetEntry(item, card, opts = {}) {
    // v0.44.17：opts.type/opts.mode 由一键生成传入（批次启动时捕获），
    // 用户中途切换模块不再影响预置提示词的填入目标。
    const type = opts.type || currentToolType();
    if (!type) return;
    const mode = opts.mode || activeMode;
    const promptField = mode === "audio" ? "instruct" : "prompt";
    if (renderedFormType !== type) await loadAndRenderForm(type);
    const setField = (name, value) => {
      const el = formEl.querySelector(`[data-gen-field="${name}"]`);
      if (!el) return false;
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    };
    if (!setField(promptField, item.prompt)) {
      setStatus(t("当前模块缺少提示词输入框：", "Missing prompt field: ") + promptField, "err");
      return;
    }
    // 导入图片/音色提示词时同时导入名称：保存名称改为提示词名称
    setField("save_prefix", item.name);
    saveParams();
    for (const other of presetGalleryEl.querySelectorAll(".xnd-preset-card.applied")) other.classList.remove("applied");
    card?.classList.add("applied");
    setStatus(t("已填入提示词并设置保存名称：", "Prompt filled, save name set: ") + item.name, "ok");
  }

  /** 从故事看板导出提示词到对应生成模块（moss/qwen → 图像生成；voice → 音频生成）。 */
  function exportPrompts(kind, items, boardResolution) {
    // v0.32.1：故事看板「H3 投喂原文」标签直接导出到视频生成分段提示词
    if (kind === "h3") return exportH3Prompts(items, boardResolution);
    const target = PRESET_TARGETS[kind];
    if (!target || !Array.isArray(items) || !items.length) return false;
    const cleaned = items
      .map((x) => ({ name: String(x?.name || ""), prompt: String(x?.prompt || "") }))
      .filter((x) => x.name && x.prompt);
    if (!cleaned.length) return false;
    presetsByType[target.type] = cleaned;
    writeJSON(STATE_KEYS.presets, presetsByType);
    activeTool[target.mode] = target.type;
    writeJSON(STATE_KEYS.tools, activeTool);
    // 故事看板选中的画幅 / 百万像素预算同步到图像生成表单（此前只同步给视频 H3 导出）
    if (boardResolution && (boardResolution.aspectRatio || boardResolution.megapixels)) {
      const saved = allParams[target.type] || (allParams[target.type] = {});
      if (boardResolution.aspectRatio) {
        saved.aspect_ratio = boardResolution.aspectRatio;
        const el = formEl.querySelector('[data-gen-field="aspect_ratio"]');
        if (el) el.value = boardResolution.aspectRatio;
      }
      if (boardResolution.megapixels) {
        saved.megapixels = boardResolution.megapixels;
        const el = formEl.querySelector('[data-gen-field="megapixels"]');
        if (el) el.value = String(boardResolution.megapixels);
      }
      writeJSON(STATE_KEYS.params, allParams);
    }
    setMode(target.mode);
    const label = target.mode === "audio" ? t("自定义音色", "Voice Gen")
      : (target.type === "xiaoneng_Moss" ? t("moss 图像", "Moss") : t("Qwen2.1 图像", "Qwen2.1"));
    setStatus(t("已导出 ", "Exported ") + cleaned.length + t(" 条提示词到 ", " prompts to ") + label, "ok");
    return true;
  }

  /** 故事看板 H3 投喂原文 → 视频生成分段提示词（含每段时长＋资产槽），免去导演包导入往返。 */
  async function exportH3Prompts(items, boardResolution) {
    const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
    if (!ui || !ui.state) return false;
    // 故事板选中的画幅 / MP 同步到视频生成时间线，确保两侧 W×H 完全一致
    if (boardResolution && (boardResolution.aspectRatio || boardResolution.megapixels)) {
      try {
        if (typeof ui.applyResolutionSelector === "function") {
          ui.applyResolutionSelector(boardResolution.aspectRatio || null, boardResolution.megapixels || null);
          ui.sync?.(false);
        } else if (ui.state.resolution) {
          if (boardResolution.aspectRatio) ui.state.resolution.aspectRatio = boardResolution.aspectRatio;
          if (boardResolution.megapixels) ui.state.resolution.megapixels = boardResolution.megapixels;
        }
      } catch (_) { /* 分辨率同步失败不阻断提示词导出 */ }
    }
    const cleaned = (Array.isArray(items) ? items : [])
      .map((x) => ({
        name: String(x?.name || ""),
        prompt: String(x?.prompt || ""),
        seconds: Number(x?.seconds),
        guideOn: x?.guideOn === true ? true : (x?.guideOn === false ? false : null),
        guideFrames: Number.isFinite(Number(x?.guideFrames)) ? Number(x.guideFrames) : null,
      }))
      .filter((x) => x.name && x.prompt);
    if (!cleaned.length) return false;
    const fps = Number(ui.state.fps) || 24;
    const existing = Array.isArray(ui.state.segmentConfig?.segments) ? ui.state.segmentConfig.segments : [];
    // v0.44.2：按看板每段时长排成连续链（start=上一段 end）。此前每段 startFrame 一律写 0，
    // createWindows 的 legacy 分支会把「start=0」误读成与前面所有段重叠，每个缝都吃到最大重叠档，
    // 时间线整体压缩错位。段级引导开关（continuityFromPrev/guideFrames）仍由旧字段保留、UI 可调。
    let cursor = 0;
    const next = cleaned.map((item, i) => {
      const old = existing[i] || {};
      // v0.45.0：绝不沿用上一版/手工导入留下的段槽——它们曾把整段参考清单
      // 换成残缺子集（例如只剩一张宿舍图），下面按提示词全局号重建。
      const seg = { ...old, prompt: item.prompt, images: [], audios: [] };
      const secs = Number.isFinite(item.seconds) && item.seconds > 0 ? item.seconds : null;
      if (secs) {
        // v0.45.1：按 H3 合法长度 5 + 17*n 对齐（与后端 _aligned_h3_length 一致），
        // 避免中文板导入帧数与引擎重对齐后错位、段缝引导帧失配。
        const len = Math.max(5, 5 + 17 * Math.max(0, Math.round((secs * fps - 5) / 17)));
        seg.startFrame = cursor;
        seg.endFrame = cursor + len;
        cursor += len;
        // 看板缝上引导裁定（xiaoneng-duanju shot_guide 规则）：开→写帧档，关→显式关，
        // 不再沿用旧状态里的固定档位；旧看板无「段间引导」标记时回退按帧数判定。
        if (i > 0) {
          if (item.guideOn === false) {
            seg.continuityFromPrev = false;
            seg.guideFrames = 0;
          } else if (item.guideFrames !== null && item.guideFrames >= 0) {
            seg.guideFrames = item.guideFrames;
            seg.continuityFromPrev = item.guideFrames > 0;
          }
        }
      } else {
        const len = Number.isInteger(old.endFrame) && Number.isInteger(old.startFrame)
          ? old.endFrame - old.startFrame : 0;
        cursor += len;
      }
      return seg;
    });
    // v0.44.4：按提示词里的全局资产号把项目素材挂到各段参考槽——
    // 此前导出只带提示词，段上 images/audios 全空，H3 无资产图/音色可参考，
    // 人物脸与台词声音逐段漂移（人物混乱、台词混乱的根因）。
    const refs = next.map((seg) => {
      const p = String(seg.prompt || "");
      const pics = [...new Set([...p.matchAll(/<Picture\s+(\d+)\s*>/gi)].map((m) => Number(m[1])))].sort((a, b) => a - b);
      const auds = [...new Set([...p.matchAll(/<audio\s+(\d+)\s*>/gi)].map((m) => Number(m[1])))].sort((a, b) => a - b);
      return { pics, auds };
    });
    const globalIndexOf = (asset, kind) => {
      if (!asset) return 0;
      const explicit = Number(asset.globalIndex);
      if (Number.isInteger(explicit) && explicit > 0) return explicit;
      const name = String(asset.name || asset.file || "");
      const m = kind === "audios"
        ? /(?:^|[\\/])音频(\d+)/.exec(name)
        : /(?:^|[\\/])(?:图|Picture|picture|asset_)(\d+)/i.exec(name);
      // H3 <audio N> 为 1 基插入序，项目「音频K」对应 <audio K+1>
      const idx = m ? Number(m[1]) + (kind === "audios" ? 1 : 0) : 0;
      return idx > 0 && idx <= (kind === "audios" ? 3 : 9) ? idx : 0;
    };
    const backfillIndex = (pool, kind) => {
      for (const a of pool || []) {
        const idx = globalIndexOf(a, kind);
        if (idx > 0) a.globalIndex = idx;
      }
    };
    backfillIndex(ui.state.images, "images");
    backfillIndex(ui.state.audios, "audios");
    let slotsOk = false;
    try {
      const resp = await fetch("/xiaoneng-director/project/asset-slots", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refs }),
      });
      if (resp.ok === false) throw new Error(`asset-slots HTTP ${resp.status}`);
      const payload = await resp.json();
      if (!payload?.ok || !Array.isArray(payload.seg)) throw new Error(payload?.error || "invalid asset-slots response");
      const mergePool = (pool, incoming, kind) => {
        const remap = new Map();
        for (const asset of incoming || []) {
          const idx = globalIndexOf(asset, kind);
          if (idx > 0) asset.globalIndex = idx;
          const hit = pool.find((a) => a.file === asset.file);
          if (!hit) { pool.push(asset); continue; }
          // v0.44.21：提示词保留全局号后，运行时靠 globalIndex 对回局部槽位——
          // 旧池里同文件条目（此前导出/导入留下的）补记一次资产号；段槽引用改指向池里保留的 id。
          if (Number(asset.globalIndex) > 0 && !(Number(hit.globalIndex) > 0)) hit.globalIndex = asset.globalIndex;
          if (String(hit.id) !== String(asset.id)) remap.set(String(asset.id), hit.id);
        }
        return remap;
      };
      const imgRemap = mergePool(ui.state.images, payload.images, "images");
      const audRemap = mergePool(ui.state.audios, payload.audios, "audios");
      const keptId = (remap, id) => (remap.has(String(id)) ? remap.get(String(id)) : id);
      (payload.seg || []).forEach((pair, i) => {
        if (!next[i]) return;
        next[i].images = (pair[0] || []).map((id) => keptId(imgRemap, id)).slice(0, 9);
        next[i].audios = (pair[1] || []).map((id) => keptId(audRemap, id)).slice(0, 3);
      });
      slotsOk = true;
    } catch (err) {
      // v0.45.0：端点失败不再静默留下旧槽/空槽——用本地素材池按全局号重建，
      // 并如实提示用户补齐缺失资产，绝不让错槽进入 H3 编码。
      console.warn("[XiaonengDirector] asset-slots failed, rebuilding from local pool", err);
      setStatus(t("素材槽服务不可用，已按本地素材池重建参考槽；如有缺失请补齐资产。", "Asset-slot service unavailable; rebuilt from local pool."), "err");
    }
    if (!slotsOk) {
      const byGlobal = (pool, kind) => {
        const map = new Map();
        for (const a of pool || []) {
          const idx = globalIndexOf(a, kind);
          if (idx > 0 && !map.has(idx)) map.set(idx, a.id);
        }
        return map;
      };
      const imgMap = byGlobal(ui.state.images, "images");
      const audMap = byGlobal(ui.state.audios, "audios");
      next.forEach((seg, i) => {
        seg.images = refs[i].pics.map((n) => imgMap.get(n)).filter(Boolean).slice(0, 9);
        seg.audios = refs[i].auds.map((n) => audMap.get(n)).filter(Boolean).slice(0, 3);
      });
    }
    // v0.45.0：换人/换音色段切断画面与音频延续（上一段的母亲尾帧/声线不得带入林远段）。
    const audioSignature = (seg) => (seg.audios || []).map((id) => String(id)).join(",");
    for (let i = 1; i < next.length; i++) {
      if (audioSignature(next[i]) !== audioSignature(next[i - 1])) {
        next[i].continuityFromPrev = false;
        next[i].guideFrames = 0;
      }
    }
    // 提交前自检：提示词里的全局号必须在合并后的池里有对应资产（悬空标签会被
    // 后端剥除，但这里先明确告知用户，避免静默少图/少音色）。
    const missing = [];
    const imgGlobals = new Set((ui.state.images || []).map((a) => globalIndexOf(a, "images")));
    const audGlobals = new Set((ui.state.audios || []).map((a) => globalIndexOf(a, "audios")));
    refs.forEach((r, i) => {
      for (const n of r.pics) if (!imgGlobals.has(n)) missing.push(`S${i + 1}:<Picture ${n}>`);
      for (const n of r.auds) if (!audGlobals.has(n)) missing.push(`S${i + 1}:<audio ${n}>`);
    });
    if (missing.length) {
      console.warn("[XiaonengDirector] unresolved H3 asset labels", missing);
      setStatus(t("提示词占位符缺少对应资产，将由后端忽略：", "Unresolved H3 asset labels: ") + missing.join(", "), "err");
    }
    // v0.44.21：不再把提示词里的全局号（<Picture 3>/<audio 2>）改写成段内 1,2,3…——
    // 投喂原文、视频生成提示词与最终编码必须同号。H3 按编码引用项的插入序解析占位符，
    // 由后端 _localize_prompt_references 在编码前按素材条目的 globalIndex 映射成段内局部号；
    // 这里只把素材池按全局号去重排序（同一资产只留一个池条目，避免同脸双槽）。
    try {
      // v0.44.8：提示词卫生清洗——三类导致 H3 误读的残留写法：
      // ① 主体标签后的裸名括注（<Subject 1>（陈默）、<Subject 2>(S2)）：H3 把括注名字
      //    当成无参考图的独立人物/声音锚点，从上下文再实例化一个「陈默」→ 同框两个陈默；
      // ② 单人镜头标「双人」：镜块内人物主体 ≤1 个而机位写双人时 H3 硬补第二个人
      //    （又抄陈默的脸）→ 降为单人；
      // ③ 台词前缺说话人锚点：<d> 前最后提到的主体常是「保持闭口」的倾听者或道具，
      //    H3 把台词派给错的人 → 在 <d> 前插「<Subject N> 开口说话，对口型：」。
      const personsOf = (p) => {
        const s = new Set();
        for (const m of String(p || "").matchAll(/^<Subject (\d+)>=[^\n]*参考音频/gm)) s.add(Number(m[1]));
        return s;
      };
      const cleanShotBlock = (block, persons) => {
        let b = block;
        const tags = [...new Set([...b.matchAll(/<Subject (\d+)>/g)].map((m) => Number(m[1])))].filter((n) => persons.has(n));
        // 仅当镜块确无第二人线索（她/各自/同时/一起/相碰/对坐/并肩）时才降单人，
        // 避免把「两人并肩各端一碗」这类漏标第二主体的双人镜误降成单人。
        if (tags.length <= 1 && /两人|双人/.test(b) && !/她|各自|同时|一起|相碰|对坐|并肩/.test(b)) {
          b = b.replace(/双人/g, "单人").replace(/两人/g, "一人");
        }
        // 同一镜内结构锁去重：build.py 多道门可能叠加同句闭口/静默锁，重述会放大
        // H3 语音分支对闭口/开口的语义冲突（纯规则，无 LLM）。
        for (const lock of [
          "All visible characters keep their lips completely closed throughout this shot.",
          "Only ambient sound in this segment; all visible characters keep their lips completely closed.",
          "The final 0.5 seconds hold a steady closing frame; the image stays a clean photographic frame.",
        ]) {
          const first = b.indexOf(lock);
          if (first >= 0) {
            let from = first + lock.length;
            for (let pos = b.indexOf(lock, from); pos >= 0; pos = b.indexOf(lock, from)) {
              b = b.slice(0, pos) + b.slice(pos + lock.length);
              from = pos;
            }
          }
        }
        return b;
      };
      next.forEach((seg) => {
        let p = String(seg.prompt || "");
        // v0.45.1 中文链路对齐英文直出规则（D.H3_EN / h3-prompt-writing）：
        // <d> 外把结构锁规范化为官方英文句式（发声时间窗、说话人+音色绑定、
        // 口型跟随、闭口/静默、末镜定格纯摄影画面），中文叙事描述与 <d> 台词保留原文。
        // 不再整段删除 build.py:799-849 / validate.py:494-505 建立的防串话锁：
        // v0.45.0 全删导致「<d> 前最后提到的主体」被 H3 误派台词（乱说话）、
        // 静音段无闭口锁、无段尾定格句（分镜衔接差/一帧混乱）。
        // 烧字幕真正诱因是亮屏手机与说话同框 + 否定词根，故同时剥离否定词根并补正面定格句。
        p = p.replace(/<Subject (\d+)>(（(?!人声 |S\d+）)[^）]{1,16}）)/g, "<Subject $1>");
        p = p.replace(/<Subject (\d+)>\s*[（(](S\d+)[）)]/g, "<Subject $1> ($2)");
        p = p.replace(/人声时段\s*([\d:.]+)\s*至\s*([\d:.]+)\s*[，,]?\s*其余时间画面安静[。.]?/g,
          "Vocal window $1 to $2, the rest of the shot quiet.");
        p = p.replace(/台词时段\s*([\d:.]+)\s*至\s*([\d:.]+)\s*[，,]?\s*其余时间画面安静[。.]?/g,
          "Vocal window $1 to $2, the rest of the shot quiet.");
        p = p.replace(/人声静默\s*([\d:.]+)\s*至\s*([\d:.]+)\s*[，,]?\s*画面安静[。.]?/g,
          "From $1 to $2, only ambient sound; all visible characters keep their lips completely closed.");
        p = p.replace(/<Subject (\d+)>\s*严格对口型（lip-sync）[；;]?/g,
          "<Subject $1> speaks with mouth movement precisely matched to this voice;");
        p = p.replace(/<Subject (\d+)>\s*严格对口型[；;]?/g,
          "<Subject $1> speaks with mouth movement precisely matched to this voice;");
        p = p.replace(/画面中的([^，,；;。]+)保持闭口[，,]只做(?:倾听与表情反应|倾听反应)[；;]?/g,
          "while $1 keeps lips completely closed and only listens and reacts;");
        p = p.replace(/口型锁定[：:]画面中人物保持闭口[，,]不做说话或口型动作[。.]?/g,
          "All visible characters keep their lips completely closed throughout this shot.");
        p = p.replace(/本段没有台词[，,]画面中没有人开口[，,]只保留环境声[。.]?/g,
          "Only ambient sound in this segment; all visible characters keep their lips completely closed.");
        p = p.replace(/画外旁白不出镜[、,]不做口型[；;]?/g,
          "Off-screen voiceover, not visible on camera, lips remain completely closed;");
        p = p.replace(/<Subject (\d+)>\s*（人声\s*(<audio \d+>)）\s*开口说话[，,]对口型[：:]/g,
          "<Subject $1> (voice $2) speaks with mouth movement precisely matched to this voice:");
        p = p.replace(/<Subject (\d+)>\s*\((<audio \d+>)\)\s*开口说话[，,]对口型[：:]/g,
          "<Subject $1> (voice $2) speaks with mouth movement precisely matched to this voice:");
        p = p.replace(/<Subject (\d+)>\s*开口说话[，,]对口型[：:]/g,
          "<Subject $1> speaks with mouth movement precisely matched to this voice:");
        p = p.replace(/旁白（人声\s*(<audio \d+>)）\s*开口说话[，,]对口型[：:]/g,
          "says in an off-screen voiceover (voice $1):");
        p = p.replace(/声音仅驱动口型[，,]画面保持纯摄影影像[。.]?/g, "");
        p = p.replace(/台词仅驱动口型[，,]画面(?:不显示任何文字|保持纯摄影影像)[。.]?/g, "");
        p = p.replace(/末\s*0\.5\s*秒画面定格收势[。.]?/g,
          "The final 0.5 seconds hold a steady closing frame; the image stays a clean photographic frame.");
        // 否定词根会被 H3 当成画面元素渲染（「不卡通、不游戏CG」→ 画出卡通/CG），剥除否定分句
        p = p.replace(/[；;]\s*不[^，,。;；]{1,20}(?:[、,][^，,。;；]{1,20})?(?=[。.]|$)/g, "");
        p = p.replace(/（仅作为声音参考）/g, "");
        p = p.replace(/参考音频仅取声音特征[。.]?/g, "");
        p = p.replace(/，仅作为声音参考，不复制原声音内容/g, "");
        p = p.replace(/：reference\s*-\s*仅作为声音参考[，,]?不复制原声音内容[。.]?/g, "");
        const persons = personsOf(p);
        p = p.split(/\n(?=\[Shot \d+\])/).map((b) => cleanShotBlock(b, persons)).join("\n");
        // v0.45.2 静默开场兜底（纯规则，无 LLM）：旧中文稿缺「人声静默」声明时，
        // 按首个 Vocal window 起点在 [Shot 1] 后插入显式无声锚，阻止 H3 从 t=0 驱动口型。
        if (/<d>/.test(p) && !/From \d{2}:\d{2}\.\d{3} to \d{2}:\d{2}\.\d{3}, only ambient sound/.test(p)) {
          const firstWin = /Vocal window\s+([\d:.]+)\s+to\s+/.exec(p);
          const start = firstWin ? firstWin[1] : "00:05.000";
          p = p.replace(/(\[Shot 1\][^\n]*)/,
            `$1 From 00:00.000 to ${start}, only ambient sound; all visible characters keep their lips completely closed.`);
          p = p.replace("All visible characters keep their lips completely closed throughout this shot.  From", "From");
        }
        seg.prompt = p;
      });
      const numKey = (name) => {
        const m = /(?:图|Picture|picture|asset_)(\d+)/.exec(String(name || ""));
        return m ? Number(m[1]) : 9999;
      };
      const aKey = (name) => {
        const m = /音频(\d+)/.exec(String(name || ""));
        return m ? Number(m[1]) : 9999;
      };
      const usedIds = new Set();
      for (const s of next) {
        for (const id of s.images || []) usedIds.add(String(id));
        for (const id of s.audios || []) usedIds.add(String(id));
      }
      const canon = (pool, keyFn) => {
        const groups = new Map();
        for (const a of pool || []) {
          const k = keyFn(a);
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(a);
        }
        const out = [];
        for (const k of [...groups.keys()].sort((a, b) => a - b)) {
          const list = groups.get(k);
          out.push(list.find((a) => usedIds.has(String(a.id))) || list[list.length - 1]);
        }
        return out;
      };
      ui.state.images = canon(ui.state.images, (a) => (Number(a.globalIndex) > 0 ? Number(a.globalIndex) : numKey(a.name)));
      ui.state.audios = canon(ui.state.audios, (a) => (Number(a.globalIndex) > 0 ? Number(a.globalIndex) : aKey(a.name)));
    } catch (_) { /* 排序失败时保持旧素材池 */ }
    if (typeof ui._reflowSegments === "function") {
      ui._reflowSegments(next, 0);
    } else {
      ui.state.segmentConfig = { count: next.length, activeIndex: 0, mode: "timeline", segments: next };
      try { ui.sync?.(); ui.render?.(); } catch (_) {}
    }
    setMode("video");
    const rw = Math.round(Number(ui.widthWidget?.value) || 0);
    const rh = Math.round(Number(ui.heightWidget?.value) || 0);
    setStatus(t("已导出 ", "Exported ") + cleaned.length + t(" 条 H3 提示词到视频生成分段提示词", " H3 prompts into video segment prompts")
      + (rw && rh ? t(`（分辨率已同步 ${rw}×${rh}）`, ` (resolution synced to ${rw}×${rh})`) : ""), "ok");
    return true;
  }

  // 调试钩子：导出/重排后核对各段帧窗与引导字段（CDP 或控制台用）
  window.__xndSegDump = () => {
    try {
      const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
      const segs = ui?.state?.segmentConfig?.segments || [];
      const nameOf = (pool, id) => {
        const a = (pool || []).find((x) => String(x.id) === String(id));
        return a ? String(a.name || a.file || "") : String(id);
      };
      return segs.map((s) => {
        const p = String(s.prompt || "");
        return {
          prompt: p.slice(0, 10),
          refs: [...new Set([...p.matchAll(/<Picture (\d+)>/g)].map((m) => Number(m[1])))].sort((a, b) => a - b),
          arefs: [...new Set([...p.matchAll(/<audio (\d+)>/g)].map((m) => Number(m[1])))].sort((a, b) => a - b),
          start: s.startFrame, end: s.endFrame,
          guide: s.guideFrames ?? null, cont: s.continuityFromPrev ?? null,
          imgs: (s.images || []).map((id) => nameOf(ui?.state?.images, id)),
          auds: (s.audios || []).map((id) => nameOf(ui?.state?.audios, id)),
        };
      });
    } catch (_) { return []; }
  };

  /** 上半部分「素材视频」（插帧放大）/「预设提示词」（图像、音频）：随模式切换内容。 */
  function renderSourceGallery() {
    if (!sourceGalleryEl) return;
    const presetMode = activeMode === "image" || activeMode === "audio";
    if (presetGalleryEl) presetGalleryEl.hidden = !presetMode;
    sourceGalleryEl.hidden = presetMode;
    if (sourceTitleEl) sourceTitleEl.textContent = presetMode ? t("预设提示词", "Preset prompts") : t("素材视频", "Source videos");
    if (sourceHintEl) sourceHintEl.textContent = presetMode
      ? t("由故事看板按顺序导出 · 点每个提示词框右下角「+」填入正向提示词并设置保存名称",
          "Exported from the storyboard in order · click + to fill the prompt and save name")
      : t("视频生成模块的成片自动传入 · 双击放大 · 点「+」载入上传视频文件",
          "Finished videos arrive automatically · double-click to enlarge · click + to load into the upload field");
    if (presetMode) {
      renderPresets();
      return;
    }
    sourceGalleryEl.innerHTML = "";
    if (!sourceVideos.length) {
      sourceGalleryEl.innerHTML = `<div class="xnd-gen-empty">${esc(t("视频生成模块生成的成片会自动出现在这里", "Finished videos from the video module appear here automatically"))}</div>`;
      return;
    }
    for (const entry of sourceVideos) {
      const card = document.createElement("div");
      card.className = "xnd-source-card";
      const skey = fileKey(entry);
      const ssel = selectedSource.has(skey);
      if (ssel) card.classList.add("selected");
      card.innerHTML = `
        <div class="xnd-source-thumb"><video muted preload="metadata" src="${esc(viewUrl(entry))}"></video>
          <input type="checkbox" class="xnd-sel-box" ${ssel ? "checked" : ""} title="${esc(t("选中后可批量删除", "Select for batch delete"))}">
          <span class="xnd-gen-overlay">${esc(t("双击放大", "Double-click to enlarge"))}</span></div>
        <div class="xnd-source-foot">
          <span class="xnd-source-name" title="${esc(entry.filename)}">${esc(entry.filename)}</span>
          <button type="button" class="xnd-source-add" title="${esc(t("载入到上传视频文件", "Load into the video upload field"))}">+</button>
          <button type="button" class="xnd-del-btn" title="${esc(t("从硬盘永久删除此素材视频", "Permanently delete this source video from disk"))}">×</button>
        </div>`;
      card.querySelector(".xnd-sel-box").addEventListener("click", (e) => {
        e.stopPropagation();
        if (e.target.checked) selectedSource.add(skey); else selectedSource.delete(skey);
        renderSourceGallery();
      });
      card.querySelector(".xnd-del-btn").addEventListener("click", (e) => {
        e.stopPropagation();
        deleteEntries("source", [entry]);
      });
      card.querySelector(".xnd-source-add").addEventListener("click", (e) => {
        e.stopPropagation();
        loadSourceIntoUpload(entry);
      });
      card.addEventListener("dblclick", (e) => {
        if (e.target.closest("button")) return;
        if (!videoZoom || !zoomPlayer) return;
        zoomPlayer.src = viewUrl(entry);
        videoZoom.hidden = false;
        zoomPlayer.play?.().catch(() => {});
        // v0.44.12：双击直接进全屏（用户指令：素材视频要能全屏播放）。
        const box = videoZoom.querySelector(".xnd-video-zoom-box");
        box?.requestFullscreen?.().catch(() => {});
      });
      sourceGalleryEl.appendChild(card);
    }
    if (selectedSource.size) {
      sourceGalleryEl.insertAdjacentHTML("afterbegin", selBarHTML("source", selectedSource.size));
      bindSelBar(sourceGalleryEl, "source", () => sourceVideos.filter((v) => selectedSource.has(fileKey(v))));
    }
  }

  function pushSourceVideo(entry, opts = {}) {
    if (!entry?.filename) return false;
    const key = fileKey(entry);
    // 物理删除后 hiddenResultKeys 防止磁盘刷新把已删素材重新带回；
    // 只有新一次生成实时推入（opts.revive !== false）才解除隐藏。
    if (hiddenResultKeys.has(key)) {
      if (opts.revive === false) return false;
      hiddenResultKeys.delete(key);
      saveHiddenResults();
    }
    // v0.44.27：视频生成成片只进「素材视频」——登记来源，并从生成结果/选中态摘除。
    markFinalVideos([entry]);
    let dropped = false;
    for (let i = results.length - 1; i >= 0; i--) {
      if (fileKey(results[i]) === key) { results.splice(i, 1); dropped = true; }
    }
    if (selectedResults.delete(key)) dropped = true;
    if (sourceVideos.some((v) => fileKey(v) === key)) {
      if (!opts.silent) renderSourceGallery();
      if (dropped && !opts.silent) renderGallery();
      return false;
    }
    sourceVideos.unshift({
      filename: entry.filename,
      subfolder: String(entry.subfolder || ""),
      type: String(entry.type || "output"),
      kind: "video",
    });
    if (sourceVideos.length > 40) sourceVideos.length = 40;
    writeJSON(STATE_KEYS.sourceVideos, sourceVideos);
    if (!opts.silent) {
      renderSourceGallery();
      if (dropped) renderGallery();
    }
    return true;
  }

  // v0.44.11：素材视频 / 生成结果 的选中集合与删除（服务端删项目文件＋本地列表同步）。
  const selectedSource = new Set();
  const selectedResults = new Set();

  function selBarHTML(which, count) {
    return `<div class="xnd-sel-bar"><span>${esc(t("已选", "Selected"))} ${count}</span>` +
      `<button type="button" class="danger" data-sel-del="${which}">${esc(t("删除选中", "Delete selected"))}</button>` +
      `<button type="button" data-sel-clear="${which}">${esc(t("取消选择", "Clear"))}</button></div>`;
  }

  function bindSelBar(el, which, pick) {
    const bar = el.querySelector(".xnd-sel-bar");
    if (!bar) return;
    bar.querySelector("[data-sel-del]").addEventListener("click", () => {
      const entries = pick();
      if (entries.length) deleteEntries(which, entries);
    });
    bar.querySelector("[data-sel-clear]").addEventListener("click", () => {
      if (which === "source") selectedSource.clear(); else selectedResults.clear();
      if (which === "source") renderSourceGallery(); else renderGallery();
    });
  }

  async function deleteEntries(which, entries) {
    if (!entries.length) return;
    if (!window.confirm(t(
      `将从硬盘永久删除 ${entries.length} 个文件？此操作不可撤销。`,
      `Permanently delete ${entries.length} file(s) from disk? This cannot be undone.`))) return false;
    // 删除即物理删除：即使同一文件同时出现在「素材视频」和「生成结果」栏，
    // 也调用后端真实 unlink；成功后两个栏位与批次/已导入映射同步清理。
    const deleteFile = async (entry) => {
      const kind = entry.kind === "audio" ? "audio" : entry.kind === "image" ? "image" : "video";
      try {
        const resp = await api.fetchApi("/xiaoneng-director/project/file-delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind, filename: entry.filename, subfolder: entry.subfolder || "" }),
        });
        const payload = await resp.json().catch(() => ({}));
        if (resp.ok && payload?.ok !== false) return { ok: true };
        if (resp.status === 404 && payload?.error === "not found") return { ok: true, alreadyGone: true };
        return { ok: false, error: payload?.error || `HTTP ${resp.status}` };
      } catch (err) { return { ok: false, error: err?.message || String(err) }; }
    };
    const succeeded = new Set();
    let alreadyGone = 0;
    const pending = [...entries];
    let lastError = "";
    // Windows：预览中的 <img>/<video> 可能短暂占着文件句柄（WinError 32），
    // 退避重试；仍失败的保留 UI 条目并如实报错，绝不假装已经删除。
    for (let attempt = 0; attempt < 4 && pending.length; attempt++) {
      if (attempt) await new Promise((resolve) => setTimeout(resolve, 300));
      for (let i = pending.length - 1; i >= 0; i--) {
        const entry = pending[i];
        const res = await deleteFile(entry);
        if (res.ok) {
          succeeded.add(fileKey(entry));
          if (res.alreadyGone) alreadyGone++;
          pending.splice(i, 1);
        } else {
          lastError = res.error || lastError;
        }
      }
    }
    if (succeeded.size) {
      for (let i = sourceVideos.length - 1; i >= 0; i--) if (succeeded.has(fileKey(sourceVideos[i]))) sourceVideos.splice(i, 1);
      for (let i = results.length - 1; i >= 0; i--) if (succeeded.has(fileKey(results[i]))) results.splice(i, 1);
      for (const k of [...selectedSource]) if (succeeded.has(k)) selectedSource.delete(k);
      for (const k of [...selectedResults]) if (succeeded.has(k)) selectedResults.delete(k);
      // 删除整条链路：一键生成的批次记录里同步移除这些结果，一键导入不会再
      // 把已删除的图片带进视频生成素材；同时清掉「已导入」映射与隐藏集合，
      // 防止磁盘扫描/项目切换把旧文件复活（同名新文件生成时再解除隐藏）。
      for (const batch of batchResults) {
        if (Array.isArray(batch.entries)) batch.entries = batch.entries.filter((e) => !succeeded.has(fileKey(e)));
      }
      for (const k of succeeded) {
        hiddenResultKeys.add(k);
        finalVideoKeys.delete(k);
        enhanceOutputKeys.delete(k);
        delete importedMap[k];
        delete importedIdMap[k];
      }
      saveHiddenResults();
      saveFinalVideoKeys();
      saveEnhanceOutputKeys();
      writeJSON(STATE_KEYS.sourceVideos, sourceVideos);
      writeJSON(STATE_KEYS.imported, importedMap);
      writeJSON(STATE_KEYS.importedIds, importedIdMap);
      renderSourceGallery();
      renderGallery();
    }
    if (pending.length) {
      setStatus(t("删除失败（文件仍留在硬盘）：", "Delete failed (files remain on disk): ")
        + pending.length + (lastError ? ` · ${lastError}` : ""), "err");
      return false;
    }
    setStatus(alreadyGone && alreadyGone === succeeded.size
      ? t("文件已不存在于硬盘：", "Already absent from disk: ") + succeeded.size
      : t("已从硬盘永久删除：", "Permanently deleted from disk: ") + succeeded.size, "ok");
    return true;
  }

  /** 把素材视频上传到 input 目录并自动填入插帧放大的「上传视频文件」控件。 */
  async function loadSourceIntoUpload(entry) {
    try {
      setStatus(t("正在载入素材视频…", "Loading source video…"));
      const srcResp = await fetch(viewUrl(entry), { cache: "no-store" });
      if (!srcResp.ok) throw new Error(`读取视频失败（${srcResp.status}）`);
      const blob = await srcResp.blob();
      const safeName = entry.filename.replace(/[\\/]+/g, "_").replace(/[^\w.()\-\u4e00-\u9fff]+/gu, "_");
      const serverName = `xnd_src_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}_${safeName}`;
      const fd = new FormData();
      fd.append("image", new File([blob], serverName, { type: blob.type || "video/mp4" }), serverName);
      fd.append("type", "input");
      fd.append("subfolder", "");
      const upResp = await api.fetchApi("/upload/image", { method: "POST", body: fd });
      const upPayload = await upResp.json();
      if (!upResp.ok) throw new Error(upPayload.error || `上传失败（${upResp.status}）`);
      const uploaded = String(upPayload.name || serverName);
      const type = "xiaoneng_FrameInterpUpscale";
      delete schemas[type];
      const fresh = await loadSchema(type);
      const field = fresh.fields.find((f) => f.name === "video_file");
      if (field && !field.options.includes(uploaded)) field.options.push(uploaded);
      let control = formEl.querySelector('[data-gen-field="video_file"]');
      if (!control) {
        activeTool.enhance = type;
        writeJSON(STATE_KEYS.tools, activeTool);
        renderSubTabs();
        await loadAndRenderForm();
        control = formEl.querySelector('[data-gen-field="video_file"]');
      }
      if (control) {
        if (control.tagName === "SELECT" && !Array.from(control.options).some((o) => o.value === uploaded)) {
          const opt = document.createElement("option");
          opt.value = uploaded;
          opt.textContent = uploaded;
          control.appendChild(opt);
        }
        control.value = uploaded;
        control.dispatchEvent(new Event("change", { bubbles: true }));
      }
      setStatus(t("已载入上传视频文件：", "Loaded into video upload: ") + uploaded, "ok");
    } catch (err) {
      setStatus(t("载入素材视频失败：", "Failed to load source video: ") + (err?.message || err), "err");
    }
  }

  function extractOutputs(outputs, nodeType) {
    const src = outputs && typeof outputs === "object" && !Array.isArray(outputs) ? outputs : {};
    const nodeOut = src[NODE_ID] || Object.values(src)[0] || {};
    const found = [];
    const seen = new Set();
    for (const field of ["images", "audio", "gifs", "videos", "video"]) {
      const list = nodeOut[field];
      if (!Array.isArray(list)) continue;
      for (const item of list) {
        const filename = String(item?.filename || "");
        if (!MEDIA_RE.test(filename)) continue;
        const key = `${item.type || "output"}|${item.subfolder || ""}|${filename}`;
        if (seen.has(key)) continue;
        seen.add(key);
        found.push({
          filename,
          subfolder: String(item.subfolder || ""),
          type: String(item.type || "output"),
          kind: kindOf(filename),
          nodeType,
        });
      }
    }
    return found;
  }

  function pushResults(entries, opts = {}) {
    let added = 0;
    // refreshResults 回读磁盘/历史时不得把已删除（隐藏）的结果重新带回列表；
    // 只有新一次生成实时推送的产物才解除同名文件的隐藏标记。
    const revive = opts.revive !== false;
    for (const entry of entries) {
      const key = fileKey(entry);
      // 新产出的文件必须可见：即使此前删过同名文件（save_prefix 固定时文件名
      // 会复用，如「图5 · 旧智能手机_00001_.png」），新一次生成也要解除隐藏。
      if (hiddenResultKeys.has(key) && revive) {
        hiddenResultKeys.delete(key);
        saveHiddenResults();
      }
      if (hiddenResultKeys.has(key)) continue;
      if (results.some((r) => fileKey(r) === key)) continue;
      if (!entry._v) entry._v = Date.now();
      results.unshift(entry);
      added++;
    }
    if (results.length > 60) results.length = 60;
    if (added) renderGallery();
    return added;
  }

  /** 载入最近历史中由六个整合节点产生的输出；打开项目后改为读取项目目录里的生成结果。 */
  async function refreshResults() {
    // v0.44.1：活动项目以服务端为准（localStorage 标志可能丢失或滞后），
    // 否则 Qwen 等外部工作流的产物落在项目目录里也进不了生成结果列表。
    let activeDir = "";
    try { activeDir = String(JSON.parse(localStorage.getItem("xnd.project.active.v1") || "null")?.dir || ""); } catch (_) {}
    if (!activeDir) {
      try {
        const r = await fetch("/xiaoneng-director/project/active", { cache: "no-store" });
        const j = await r.json();
        activeDir = String(j?.active?.dir || "");
      } catch (_) {}
    }
    if (activeDir) {
      const collected = [];
      for (const [kind, subdir] of [["image", "images"], ["audio", "audio"], ["video", "video"]]) {
        try {
          const resp = await fetch(`/xiaoneng-director/project/files?kind=${kind}`, { cache: "no-store" });
          if (!resp.ok) continue;
          const payload = await resp.json();
          for (const file of payload?.files || []) {
            if (!file?.filename) continue;
            collected.push({
              filename: String(file.filename),
              subfolder: String(file.subfolder || subdir),
              type: "output",
              kind: String(file.kind || kind),
              mtime: Number(file.mtime || 0),
            });
          }
        } catch (_) {}
      }
      collected.sort((a, b) => (b.mtime || 0) - (a.mtime || 0));
      // v0.44.27：项目 video/ 目录里既有视频生成成片也有插帧放大产物——按 /history 的
      // 产出节点来源区分：导演台节点成片只归「素材视频」；插帧放大产物只归「生成结果」。
      let origins = new Map();
      if (collected.some((f) => f.kind === "video")) {
        try {
          const hResp = await fetch("/history?max_items=64", { cache: "no-store" });
          if (hResp.ok) origins = collectHistoryVideoOrigins(await hResp.json());
        } catch (_) {}
      }
      const kept = [];
      let sourceChanged = false;
      for (const file of collected) {
        if (file.kind !== "video") { kept.push(file); continue; }
        const key = fileKey(file);
        const origin = videoOriginKind(origins.get(key));
        if (origin === "final") {
          markFinalVideos([file]);
          pushSourceVideo(file, { silent: true, revive: false });
          sourceChanged = true;
          continue;
        }
        if (origin === "enhance" || enhanceOutputKeys.has(key)) {
          if (origin === "enhance") markEnhanceOutputs([file]);
          // 旧版成片轮询曾把插帧放大自己的输出也推入素材视频栏；来源明确时纠正回生成结果栏
          if (sourceVideos.some((v) => fileKey(v) === key)) {
            sourceVideos = sourceVideos.filter((v) => fileKey(v) !== key);
            selectedSource.delete(key);
            sourceChanged = true;
          }
        }
        // history 已轮转但仍在成片登记里的文件同样不出现在生成结果栏
        if (finalVideoKeys.has(key)) {
          pushSourceVideo(file, { silent: true, revive: false });
          sourceChanged = true;
          continue;
        }
        kept.push(file);
      }
      results.length = 0;
      pushResults(kept, { revive: false });
      if (sourceChanged) writeJSON(STATE_KEYS.sourceVideos, sourceVideos);
      renderSourceGallery();
      renderGallery();
      return;
    }
    try {
      const resp = await fetch("/history?max_items=50", { cache: "no-store" });
      if (!resp.ok) return;
      const history = await resp.json();
      const startedAt = (item) => Number(
        item?.status?.execution_start ||
        (item?.status?.messages || []).find((m) => m?.[0] === "execution_start")?.[1]?.timestamp ||
        0
      );
      const items = Object.entries(history || {}).sort((a, b) => startedAt(b[1]) - startedAt(a[1]));
      for (const [, item] of items) {
        // ComfyUI /history 的 prompt 字段为 [batch_number, prompt_id, prompt_dict, extra]
        const promptRaw = item?.prompt;
        const prompt = Array.isArray(promptRaw) ? (promptRaw[2] || {}) : (promptRaw || {});
        const matchedType = Object.values(prompt).find((n) => ALL_NODE_TYPES.includes(n?.class_type))?.class_type;
        if (!matchedType) continue;
        const entries = extractOutputs(item.outputs, matchedType);
        if (matchedType === "xiaoneng_FrameInterpUpscale") markEnhanceOutputs(entries);
        pushResults(entries, { revive: false });
      }
    } catch (_) {}
  }

  /** 把一条生成结果导入导演台素材库（图片/音频/参考视频）。 */
  async function importToDirector(entry, opts = {}) {
    const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
    if (!ui?.state) {
      setStatus(t("导演台尚未载入，请切回「视频生成」等待界面就绪后再导入。", "Director is not loaded yet."), "err");
      return null;
    }
    const key = fileKey(entry);
    // 已删除/已不在结果列表里的产物不再进入导演台（防止批次记录或旧映射复活）。
    if (hiddenResultKeys.has(key) || !results.some((r) => fileKey(r) === key)) {
      setStatus(t("该生成结果已删除，已跳过导入：", "Deleted output skipped: ") + entry.filename, "err");
      return null;
    }
    // 已导入过的素材直接复用原素材 id，避免重复上传/重复进入素材库
    // （素材已在导演台里被移除时旧 id 不再有效，重新上传一份）。
    if (importedMap[key] === true && importedIdMap[key] && directorHasAsset(ui, entry.kind, importedIdMap[key])) {
      return importedIdMap[key];
    }
    const autoAssignSegment = opts.autoAssignSegment !== false;
    setStatus(t("正在导入：", "Importing: ") + entry.filename);
    try {
      const srcResp = await fetch(viewUrl(entry), { cache: "no-store" });
      if (!srcResp.ok) throw new Error(`读取生成文件失败（${srcResp.status}）`);
      const blob = await srcResp.blob();
      const safeName = entry.filename.replace(/[\\/]+/g, "_").replace(/[^\w.()\-\u4e00-\u9fff]+/gu, "_");
      const serverName = `xnd_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}_${safeName}`;
      const fd = new FormData();
      fd.append("image", new File([blob], serverName, { type: blob.type || "application/octet-stream" }), serverName);
      fd.append("type", "input");
      fd.append("subfolder", UPLOAD_SUBFOLDER);
      const upResp = await api.fetchApi("/upload/image", { method: "POST", body: fd });
      const upPayload = await upResp.json();
      if (!upResp.ok) throw new Error(upPayload.error || `上传失败（${upResp.status}）`);
      const rel = upPayload.subfolder ? `${upPayload.subfolder}/${upPayload.name}` : upPayload.name;
      const infoResp = await api.fetchApi("/minimax_h3_timeline/media_info", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: rel, kind: entry.kind }),
      });
      const info = await infoResp.json();
      if (!infoResp.ok || info.error) throw new Error(info.error || "素材校验失败");
      const assetId = `xnd_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
      const state = ui.state;
      if (entry.kind === "image") {
        state.images.push({
          id: assetId, file: info.filename, name: entry.filename,
          width: info.width || 0, height: info.height || 0,
        });
        const segs = state.segmentConfig?.segments || [];
        if (autoAssignSegment && state.segmentConfig?.count === 1 && segs[0] && segs[0].images.length < 30) segs[0].images.push(assetId);
      } else if (entry.kind === "audio") {
        if (!info.hasAudio) throw new Error(t("文件不含音频轨道", "No audio track in file"));
        // 导入音频继承已有音频模式（如用户已切到「对白·原音锁定」，批量导入保持同一模式），
        // 无已有音频时默认 reference。
        const prevAudioMode = state.audios[state.audios.length - 1]?.audioMode;
        const audioMode = opts.audioMode === "locked" || opts.audioMode === "reference"
          ? opts.audioMode
          : (prevAudioMode === "locked" ? "locked" : "reference");
        state.audios.push({
          id: assetId, file: info.filename, name: entry.filename,
          duration: info.duration || 0, trimStart: 0, audioMode,
        });
        const segs = state.segmentConfig?.segments || [];
        if (autoAssignSegment && state.segmentConfig?.count === 1 && segs[0] && segs[0].audios.length < 20) segs[0].audios.push(assetId);
      } else {
        if (!info.hasVideo) throw new Error(t("文件不含视频轨道", "No video track in file"));
        const clips = state.videoClips || (state.videoClips = []);
        const start = clips.reduce((m, c) => Math.max(m, Number(c.start || 0) + Number(c.duration || 0)), 0);
        const duration = Math.max(5 / 24, Number(info.duration) || 5);
        clips.push({
          id: assetId, file: info.filename, name: entry.filename,
          start, duration, trimStart: 0, sourceDuration: duration,
          hasAudio: !!info.hasAudio, referenceMode: "edit",
          referenceWidth: info.width || 832, referenceHeight: info.height || 480,
          peaks: info.peaks || [], proxy: "",
        });
      }
      ui.sync();
      ui.render();
      try { ui.setStatus?.(t("已导入素材：", "Asset imported: ") + entry.filename); } catch (_) {}
      importedMap[key] = true;
      importedIdMap[key] = assetId;
      writeJSON(STATE_KEYS.imported, importedMap);
      writeJSON(STATE_KEYS.importedIds, importedIdMap);
      renderGallery();
      setStatus(t("已导入导演台素材：", "Imported to director: ") + entry.filename, "ok");
      return assetId;
    } catch (err) {
      console.warn("[XiaonengDirector] import asset failed", err);
      setStatus(t("导入失败：", "Import failed: ") + err.message, "err");
      return null;
    }
  }

  /** 该素材 id 是否仍真实存在于导演台当前素材库里。 */
  function directorHasAsset(ui, kind, id) {
    if (!id) return false;
    const st = ui?.state || {};
    const list = kind === "image" ? st.images : kind === "audio" ? st.audios : st.videoClips;
    return Array.isArray(list) && list.some((a) => a && String(a.id) === String(id));
  }

  // v0.44.13：一键生成 / 一键导入（图像、音频模块）。
  let batchRunning = false;
  // v0.44.17：顶栏「■ 停止」在批次进行中按下时中止整批（而不是只停当前一条）。
  let batchAbort = false;
  const batchResults = []; // { name, entries: [结果…] }，按看板导出顺序

  /** 一键生成：按看板导出顺序逐条填入提示词并串行生成，记录每条产物。 */
  async function runBatch() {
    if (running || batchRunning) return;
    const type = currentToolType();
    const mode = activeMode; // v0.44.17：批次锁定启动时的模块与工具，切模块不打断
    const list = type && Array.isArray(presetsByType[type]) ? presetsByType[type] : [];
    if (!list.length) {
      setStatus(t("没有可一键生成的提示词：请先在故事看板点「导出」。", "No prompts for batch: export from the storyboard first."), "err");
      return;
    }
    batchRunning = true;
    batchAbort = false;
    batchResults.length = 0;
    // v0.44.16（用户指令）：顶栏队列显示总任务数与完成进度 —— 5 张图时
    // 生成第一张显示 1/5、第二张 2/5……全部完成回到「队列空闲」。
    setBatch(true, 0, list.length);
    paintRunState();
    try {
      for (let i = 0; i < list.length; i++) {
        const item = list[i];
        setStatus(t("一键生成 ", "Batch ") + (i + 1) + "/" + list.length + "：" + item.name);
        await applyPresetEntry(item, null, { type, mode });
        const beforeKeys = new Set(results.map(fileKey));
        const got = await runGeneration({ type, mode });
        if (batchAbort) break; // 顶栏停止 → 整批中止，剩余条目不再提交
        setBatch(true, i + 1, list.length);
        // v0.44.30：视频生成成片完成时实时进了「素材视频」并从生成结果摘除
        // （pushSourceVideo），批次记录改用 runGeneration 返回的新产物，
        // 否则成片会被误记成 0 个结果、一键导入对不上看板顺序。
        const added = (Array.isArray(got) && got.length ? got : results)
          .filter((r) => !beforeKeys.has(fileKey(r)));
        batchResults.push({ name: item.name, mode, type, entries: added });
      }
      const okCount = batchResults.filter((b) => b.entries.length > 0).length;
      setStatus(t("一键生成完成：", "Batch done: ") + okCount + "/" + list.length + t(" 成功。点「一键导入」按看板顺序送入视频生成。", " ok — click Batch Import to send to video generation in board order."), okCount === list.length ? "ok" : "err");
    } finally {
      batchRunning = false;
      setBatch(false, 0, 0);
      paintRunState();
    }
  }

  /**
   * 一键导入：把一键生成的全部结果按看板顺序导入导演台素材库，并按顺序挂入对应分段的素材槽。
   * v0.44.21：段槽已有素材（例如先导入了导演包）时不再整条拒收——改为追加挂入，
   * 同 id 已在槽里不重复，超出槽位上限/没有对应分段的如实计入状态。
   */
  async function importBatch() {
    // 只消费当前模块的一键生成批次；图像/音频批次互不串用
    const batches = batchResults.filter((b) => b.mode === activeMode);
    if (!batches.length) {
      setStatus(t("当前模块还没有一键生成记录：请先在本模块点「一键生成」。", "No batch records in this module — run Batch Generate here first."), "err");
      return;
    }
    const ui = typeof getDirectorUI === "function" ? getDirectorUI() : null;
    if (!ui?.state) {
      setStatus(t("导演台尚未载入，请切回「视频生成」等待界面就绪后再导入。", "Director is not loaded yet."), "err");
      return;
    }
    // { id, slotKey } | null（null 为失败占位，保持看板顺序不错位）
    const pending = [];
    let failed = 0;
    let skipped = 0;
    for (const batch of batches) {
      for (const entry of batch.entries) {
        const key = fileKey(entry);
        // 双保险：删除时已清理批次记录，这里再挡一次已删除/已不在结果栏的产物。
        // 占一个 null 位保持看板顺序不错位：删掉镜 2 的图，镜 3 的图仍进段 3 而不是顶到段 2。
        if (hiddenResultKeys.has(key) || !results.some((r) => fileKey(r) === key)) { skipped++; pending.push(null); continue; }
        const slotKey = entry.kind === "audio" || batch.mode === "audio" ? "audios"
          : entry.kind === "image" || batch.mode === "image" ? "images" : "";
        // 批量导入统一由下方按看板顺序分配段槽位，关闭单条自动挂首段
        const id = await importToDirector(entry, { autoAssignSegment: false });
        if (id) pending.push({ id, slotKey });
        else { pending.push(null); failed++; }
      }
    }
    const segs = ui.state.segmentConfig?.segments || [];
    let cursor = 0;
    let assigned = 0;
    let already = 0;
    let full = 0;
    for (const seg of segs) {
      if (cursor >= pending.length) break;
      const item = pending[cursor];
      if (!item || !item.slotKey) { cursor++; continue; }
      const limit = item.slotKey === "images" ? 30 : 20;
      if (!Array.isArray(seg[item.slotKey])) seg[item.slotKey] = [];
      const slot = seg[item.slotKey];
      if (slot.some((id) => String(id) === String(item.id))) {
        already++;
      } else if (slot.length < limit) {
        slot.push(item.id);
        assigned++;
      } else {
        full++;
      }
      cursor++;
    }
    const unpaired = pending.slice(cursor).filter(Boolean).length;
    ui.sync();
    ui.render();
    setStatus(t("一键导入完成：", "Batch imported: ") + pending.length + t(" 个素材（挂入分段 ", " assets (") + assigned + t(" 个", " assigned")
      + (already ? t("，已在槽内 ", ", already linked ") + already : "")
      + (full ? t("，槽位已满 ", ", slots full ") + full : "")
      + (unpaired ? t("，无对应分段 ", ", no matching segment ") + unpaired : "")
      + t("）", ")")
      + (skipped ? t("，已跳过已删除 ", ", skipped deleted ") + skipped : "")
      + (failed ? t("，失败 ", ", failed ") + failed : ""), failed || full ? "err" : "ok");
  }

  /**
   * 停止本次生成（模块级）：
   *   · 任务还在等待队列里 → POST /queue {delete:[prompt_id]} 精确删除，
   *     不影响其它模块和其它排队任务（这是唯一能做到"只停自己"的方式）；
   *   · 任务已经在执行 → ComfyUI 服务端只提供全局 /interrupt，
   *     此时会一并中断服务端当前执行的任务（并如实提示用户）。
   */
  async function stopGeneration() {
    if (!running) return;
    const promptId = currentPromptId;
    runStopped = "manual";
    batchAbort = true; // v0.44.17：一键生成进行中按停止 → 整批中止
    setStatus(t("停止中…", "Stopping…"));
    let precise = false;
    let wasRunning = false;
    let unknown = false;
    let interrupted = false;
    try {
      if (promptId) {
        // 先看这个任务是否还在等待队列里
        const qResp = await fetch("/queue", { cache: "no-store" });
        if (qResp.ok) {
          const q = await qResp.json();
          const pending = Array.isArray(q?.queue_pending) ? q.queue_pending : [];
          const runningIds = Array.isArray(q?.queue_running) ? q.queue_running : [];
          const inPending = pending.some((it) => String(it?.[1]) === String(promptId));
          const inRunning = runningIds.some((it) => String(it?.[1]) === String(promptId));
          if (inPending) {
            await fetch("/queue", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ delete: [promptId] }),
            });
            precise = true;
           } else if (inRunning) {
             // 服务端无法只中断某一个正在执行的任务，只能全局 interrupt
             wasRunning = true;
             await fetch("/interrupt", { method: "POST" });
             // 不提前报「已停止」：轮询 history 直到服务端真正发出
             // execution_interrupted（或超时），否则 UI 会撒谎而 GPU 仍卡在首步。
             for (let i = 0; i < 27; i++) {
               try {
                 const hr = await fetch("/history/" + encodeURIComponent(String(promptId)), { cache: "no-store" });
                 if (hr.ok) {
                   const hj = await hr.json();
                   const msgs = hj?.[String(promptId)]?.status?.messages;
                   if (Array.isArray(msgs) && msgs.some((m) => Array.isArray(m) && m[0] === "execution_interrupted")) {
                     interrupted = true;
                     break;
                   }
                 }
               } catch (_) { /* ignore */ }
               await new Promise((r) => setTimeout(r, 300));
             }
             if (!interrupted) {
               setStatus(t("已发送停止请求，引擎仍在收尾（模型加载/首步不可中断），请稍候…",
                           "Stop requested; the engine is still finishing an uninterruptible model load / first step…"), "err");
             }
           } else {
             unknown = true;
           }
        } else {
          unknown = true;
        }
      } else {
        unknown = true;
      }
      if (precise) {
        setStatus(t("已停止本次生成（已从队列移除，其它任务不受影响）", "Stopped this generation (removed from the queue; other tasks unaffected)"), "err");
      } else if (wasRunning && interrupted) {
         setStatus(t("已停止本次生成（该任务正在执行，已被中断）", "Stopped this generation (the task was running and got interrupted)"), "err");
       } else if (wasRunning) {
         // 上面已给出「仍在收尾」提示，不再覆盖为已停止
       } else {
        setStatus(t("已停止本次生成（任务可能已经结束）", "Stopped this generation (the task may have already finished)"), "err");
      }
    } catch (err) {
      setStatus(t("停止失败：", "Stop failed: ") + (err?.message || err), "err");
    }
  }

  /**
   * 任务是否还在服务端队列里（等待中或执行中）。
   * 查不到时保守返回 true —— 宁可多等一轮，也不要误判成"已被取消"。
   */
  async function taskStillQueued(promptId) {
    try {
      const qResp = await fetch("/queue", { cache: "no-store" });
      if (!qResp.ok) return true;
      const q = await qResp.json();
      const all = [
        ...(Array.isArray(q?.queue_pending) ? q.queue_pending : []),
        ...(Array.isArray(q?.queue_running) ? q.queue_running : []),
      ];
      return all.some((it) => String(it?.[1]) === String(promptId));
    } catch (_) {
      return true;
    }
  }

  // v0.44.23 · 出图前给 Basalt 让位显存（best-effort）。
  // 8GB 卡上 Basalt-Ada 驻留约 6.8GB，与 ComfyUI Qwen↔MOSS 切换峰值叠加即
  // dxgmms2.sys 蓝屏（四份 minidump 全指向显存管理器）。卸载后下一次 LLM
  // 请求会自动懒加载回来，无需手动恢复。批次内 30 秒至多触发一次。
  // 浏览器直连 :18510 会被 Basalt 的 Origin 白名单拒（403），故走插件后端
  // 同源中转 /xiaoneng/image_yield_basalt（见 xiaoneng_image_nodes.py）。
  // 等待语义：await 到后端返回"已卸载"确认为止（上限 8s），再额外等 1.5s
  // 让驱动层显存释放落定，然后才提交 prompt——确保完全让出后才开始出图。
  let basaltYieldAt = 0;
  async function yieldBasaltForImage() {
    const now = Date.now();
    if (now - basaltYieldAt < 30000) return;
    basaltYieldAt = now;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const resp = await fetch("/xiaoneng/image_yield_basalt", { method: "POST", signal: ctrl.signal });
      const data = await resp.json().catch(() => null);
      if (data && data.status === "ok") {
        setStatus(t("已为出图让位 Basalt 显存，1.5 秒稳定期后开始生成。", "Yielded Basalt VRAM for image generation; starting in 1.5s."), "ok");
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
      return data;
    } catch (_) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  /** 提交单节点 prompt 到 ComfyUI，并等待 /history 出现输出。 */
  // opts.type/opts.mode：一键生成传入批次锁定的工具与模块（v0.44.17），
  // 用户中途切换模块时批次仍按原工具提交，不再静默跳过。
  async function runGeneration(opts = {}) {
    if (running) return;
    const type = opts.type || currentToolType();
    if (!type) return;
    const mode = opts.mode || activeMode;
    // 切模式/切工具后表单是异步渲染的，确保目标工具的控件就位后再采集参数
    if (renderedFormType !== type) await loadAndRenderForm(type);
    if (!formEl.querySelector("[data-gen-field]")) {
      setStatus(t("参数表单尚未就绪，请稍后再试。", "Parameter form is not ready yet."), "err");
      return;
    }
    await yieldBasaltForImage(); // v0.44.23：提交前给 Basalt 让位显存并等待确认
    // v0.44.22：control_after_generate 只在 ComfyUI 原生前端生效；导演台直接
    // POST /prompt，固定种子会让连续生成产出逐字节相同的重复图（实测
    // Qwen_image_2.1_00028==00029）。提交前为 schema 标记 randomize 的字段
    // （seed/seed2 等）滚动新值，collectParams 随即将新值写回参数缓存与表单。
    for (const el of formEl.querySelectorAll("[data-gen-field][data-gen-randomize]")) {
      if (el.type === "number") el.value = String(Math.floor(Math.random() * 4294967295));
    }
    const inputs = collectParams();
    const modelInputs = await getImageModelInputs(type);
    Object.assign(inputs, modelInputs);
    // 打开项目后，各模块产物写入项目目录下对应子目录（images/ audio/ video/）
    if (projectActive()) {
      const sub = PROJECT_SUBDIRS[mode];
      if (sub) {
        const addSubdir = (value) => {
          const normalized = String(value || "").replace(/\\/g, "/").replace(/^\/+/, "");
          if (!normalized) return value;
          return normalized.startsWith(sub + "/") ? normalized : `${sub}/${normalized}`;
        };
        if (typeof inputs.save_prefix === "string" && inputs.save_prefix.trim()) {
          inputs.save_prefix = addSubdir(inputs.save_prefix.trim());
        }
        if (mode === "enhance") {
          for (const key of ["segment_prefix", "merged_prefix"]) {
            if (typeof inputs[key] === "string" && inputs[key].trim()) inputs[key] = addSubdir(inputs[key].trim());
          }
        }
      }
    }
    const prompt = {
      [NODE_ID]: { class_type: type, inputs, _meta: { title: toolLabelFor(type) } },
    };
    running = true;
    runError = null;
    runStopped = false;
    // v0.44.16：单条任务也占用批次计数（顶栏队列显示 1/1）；一键生成时
    // 批次已由 runBatch 置为 active，这里不覆盖它的总数。
    const ownsBatch = !(XND_GLOBAL.batch && XND_GLOBAL.batch.active);
    if (ownsBatch) setBatch(true, 0, 1);
    paintRunState(); // 运行/停止由顶栏统一管理，这里只同步锁定提示
    const modeMeta = MODES.find((m) => m.id === mode);
    setGlobalBusy(true, mode, modeMeta ? t(modeMeta.zh, modeMeta.en) : toolLabelFor(type));
    setStatus(t("正在提交生成任务：", "Submitting: ") + toolLabelFor(type));
    let submittedAt = Date.now();
    try {
      const resp = await api.fetchApi("/prompt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, client_id: api.clientId || api.client_id || "" }),
      });
      const payload = await resp.json();
      if (!resp.ok) {
        const nodeErrors = Object.values(payload?.node_errors || {})
          .flatMap((e) => (e?.errors || []).map((x) => x?.message || String(x)))
          .join("；");
        throw new Error([payload?.error?.message || `HTTP ${resp.status}`, nodeErrors].filter(Boolean).join("："));
      }
      currentPromptId = payload.prompt_id;
      submittedAt = Date.now();
      setStatus(t("生成中…（首次运行需加载模型，请耐心等待）", "Generating… (first run loads models)"));
      // ── 轮询兜底 ────────────────────────────────────────────────
      // 嵌入代理环境下 WebSocket 事件可能收不到（execution_start / progress 等），
      // 这里用已有的 /history 轮询镜像一份开始/进度/完成日志，保证面板有状态。
      let lastPollLog = 0;
      if (!imgLog.startedAt || Date.now() - imgLog.startedAt > 60000) {
        imgLog.startedAt = submittedAt;
        imgLog.lines = [];
        if (logBody) logBody.innerHTML = "";
        imgResetStages(currentToolLabel());
        imgLogAppend("开始", t("图像生成任务开始", "Image generation started"), "done");
      }
      const deadline = Date.now() + 45 * 60 * 1000;
      while (Date.now() < deadline) {
        if (runStopped) throw new Error(t("已手动停止", "Stopped by user"));
        if (runError) throw new Error(runError);
        // v0.44.16：WS 兜底 —— 轮询内存阶段状态，只应用本次任务提交之后发出的
        // 事件（ts 过滤掉上一轮残留），让阶段进度与日志在 WS 缺失时仍同步。
        try {
          const sResp = await fetch("/xiaoneng-director/stage-state", { cache: "no-store" });
          if (sResp.ok) {
            const st = await sResp.json();
            if (st && Number(st.ts) * 1000 >= submittedAt - 2000) applyStageEvent(st);
          }
        } catch (_) { /* 端点不存在时退回纯 WS 路径 */ }
        const elapsedSec = Math.round((Date.now() - submittedAt) / 1000);
        if (Date.now() - lastPollLog > 5000) {
          lastPollLog = Date.now();
          // 阶段事件正常流动时不再刷「生成中 Ns」占位行（用户裁定日志内容）；
          // 只有超过 20 秒没有任何阶段事件时才补一行，避免日志长时间空白。
          const quiet = Date.now() - (imgLog.lastStageAt || imgLog.startedAt || submittedAt) > 20000;
          if (quiet) imgLogAppend("进度", t("生成中 ", "Generating ") + elapsedSec + "s", "");
          setStatus(t("生成中… ", "Generating… ") + elapsedSec + "s");
        }
        try {
          const hResp = await fetch(`/history/${encodeURIComponent(currentPromptId)}`, { cache: "no-store" });
          let hasHistory = false;
          if (hResp.ok) {
            // /history/<prompt_id> 返回 { "<prompt_id>": { status, outputs, prompt } }
            const history = await hResp.json();
            hasHistory = Object.prototype.hasOwnProperty.call(history, currentPromptId);
            const item = history[currentPromptId] || history;
            const statusStr = String(item?.status?.status_str || "");
            if (statusStr === "error") {
              const msg = (item?.status?.messages || []).find((m) => m?.[0] === "execution_error")?.[1]?.exception_message;
              throw new Error(msg || "生成执行失败");
            }
            const outputs = extractOutputs(item?.outputs, type);
            if (outputs.length) {
              if (mode === "enhance") markEnhanceOutputs(outputs);
              const added = pushResults(outputs);
              // v0.44.30：视频生成成片实时进「素材视频」（插帧放大素材加载区）。
              // 此前只在切模块/手动刷新/开项目时由 refreshResults 按 /history 来源
              // 补挂归类，生成完成当场不进栏，用户以为断链。
              if (mode === "video") {
                for (const entry of outputs) {
                  if (entry.kind === "video") pushSourceVideo(entry);
                }
              }
              // 轮询兜底：镜像完成态到日志面板（WS 事件缺失时也不留空白）。
              imgFinishStage();
              imgLogAppend("完成", t("生成完成，新增 ", "Done, added ") + added + t(" 个结果", " outputs"), "done");
              imgLogRenderTotals(imgClock(), Date.now() - (imgLog.startedAt || submittedAt));
              setStatus(added
                ? t("生成完成，新增 ", "Done, added ") + added + t(" 个结果，点击即可导入素材", " outputs — click to import")
                : t("生成完成，结果已在列表中，点击即可导入素材", "Done — output already listed, click to import"), "ok");
              return outputs;
            }
          }
          // 任务消失检测：history 里没有、队列里也没有 → 已被"停止"从队列删除
          // （排队中被 clear 掉不会触发 execution_interrupted，不检测就会干等到超时）
          if (!hasHistory && Date.now() - submittedAt > 5000) {
            const still = await taskStillQueued(currentPromptId);
            if (!still) throw new Error(t("任务已被取消（已从队列移除）", "Task was cancelled (removed from the queue)"));
          }
        } catch (err) {
          if (err && err.__genPoll) throw err;
          throw err;
        }
        await sleep(1500);
      }
      throw new Error(t("等待生成结果超时", "Timed out waiting for outputs"));
    } catch (err) {
      // 轮询兜底：把失败/停止也写进日志面板。
      try {
        imgFinishStage();
        imgLogAppend(runStopped ? "中断" : "错误", String(err?.message || err), "err");
        imgLogRenderTotals(imgClock(), Date.now() - (imgLog.startedAt || submittedAt || Date.now()));
      } catch (_) { /* 日志面板未就绪时忽略 */ }
      if (runStopped === "manual") {
        console.warn("[XiaonengDirector] generation stopped by user", err);
      } else if (runStopped === "external") {
        console.warn("[XiaonengDirector] generation interrupted externally", err);
        setStatus(t("任务已被中断（顶栏「停止」或关闭弹窗里的停止操作）", "Task was interrupted (top-bar Stop or the close dialog's stop action)"), "err");
      } else if (/取消|cancelled/.test(String(err?.message || ""))) {
        console.warn("[XiaonengDirector] generation cancelled", err);
        setStatus(t("任务已被取消（已从队列移除）", "Task was cancelled (removed from the queue)"), "err");
      } else {
        console.warn("[XiaonengDirector] generation failed", err);
        setStatus(t("生成失败：", "Generation failed: ") + err.message, "err");
      }
    } finally {
      running = false;
      currentPromptId = null;
      paintRunState();
      if (ownsBatch) setBatch(false, 0, 0);
      setGlobalBusy(false);
    }
  }

  // 实时捕获执行错误，缩短失败等待
  api.addEventListener("execution_error", (event) => {
    if (!running || !currentPromptId) return;
    const detail = event?.detail || {};
    if (!detail.prompt_id || detail.prompt_id !== currentPromptId) return;
    runError = String(detail.exception_message || detail.message || "执行出错");
  });

  // 任务被服务端中断（顶栏「停止」/ 关闭弹窗「停止任务并关闭」/ 执行期 interrupt）：
  // 立刻结束等待循环，不让前端傻等到 45 分钟超时。
  api.addEventListener("execution_interrupted", (event) => {
    if (!running || !currentPromptId) return;
    const detail = event?.detail || {};
    if (detail.prompt_id && String(detail.prompt_id) !== String(currentPromptId)) return;
    runStopped = "external";
  });

  tabsEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mode]");
    if (!btn) return;
    setMode(btn.dataset.mode);
  });
  // 模块内不再有「生成 / 停止」按钮：统一由顶栏的「▶ 运行 / ■ 停止」驱动
  panel.querySelector('[data-action="gen-refresh"]').addEventListener("click", () => {
    refreshResults().then(renderGallery).then(() => setStatus(t("已刷新生成结果", "Outputs refreshed"), "ok"));
  });
  // v0.44.13：一键生成 / 一键导入 / 生成结果全选。
  panel.querySelector('[data-action="batch-run"]').addEventListener("click", () => { runBatch(); });
  panel.querySelector('[data-action="batch-import"]').addEventListener("click", () => { importBatch(); });
  panel.querySelector('[data-action="gen-select-all"]').addEventListener("click", () => {
    const kinds = { image: "image", audio: "audio", enhance: "video" };
    const wanted = kinds[activeMode];
    const items = results.filter((r) => r.kind === wanted || (wanted === "image" && r.kind !== "audio" && r.kind !== "video"));
    if (!items.length) { setStatus(t("没有可选中的生成结果。", "No outputs to select."), "err"); return; }
    const allSel = items.every((r) => selectedResults.has(fileKey(r)));
    for (const r of items) { if (allSel) selectedResults.delete(fileKey(r)); else selectedResults.add(fileKey(r)); }
    renderGallery();
  });
  // v0.44.14：素材视频栏「全选/取消全选」（配合勾选框批量删除）。
  panel.querySelector('[data-action="src-select-all"]').addEventListener("click", () => {
    if (!sourceVideos.length) { setStatus(t("素材视频栏为空。", "No source videos."), "err"); return; }
    const allSel = sourceVideos.every((v) => selectedSource.has(fileKey(v)));
    for (const v of sourceVideos) { if (allSel) selectedSource.delete(fileKey(v)); else selectedSource.add(fileKey(v)); }
    renderSourceGallery();
  });
  videoZoom?.addEventListener("click", (e) => {
    if (e.target === videoZoom || e.target.closest('[data-action="video-zoom-close"]')) {
      videoZoom.hidden = true;
      if (zoomPlayer) { zoomPlayer.pause?.(); zoomPlayer.removeAttribute("src"); }
    }
  });
  // v0.44.12：预览窗内双击画面切换全屏/退出全屏。
  zoomPlayer?.addEventListener("dblclick", () => {
    const box = videoZoom?.querySelector(".xnd-video-zoom-box");
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
    else box?.requestFullscreen?.().catch(() => {});
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && videoZoom && !videoZoom.hidden) {
      videoZoom.hidden = true;
      zoomPlayer?.pause?.();
      zoomPlayer?.removeAttribute("src");
    }
  });
  for (const event of ["pointerdown", "keydown", "keyup", "wheel"]) {
    panel.addEventListener(event, (e) => e.stopPropagation());
  }

  /** 从 localStorage 重新读取各模块状态并重绘（打开项目/恢复快照后调用）。 */
  function reloadFromStorage() {
    allParams = readJSON(STATE_KEYS.params, {}) || {};
    importedMap = readJSON(STATE_KEYS.imported, {}) || {};
    importedIdMap = readJSON(STATE_KEYS.importedIds, {}) || {};
    sourceVideos = readJSON(STATE_KEYS.sourceVideos, []) || [];
    presetsByType = readJSON(STATE_KEYS.presets, {}) || {};
    activeTool = Object.assign(Object.create(null), readJSON(STATE_KEYS.tools, {}) || {});
    hiddenResultKeys = new Set(readJSON(STATE_KEYS.hiddenResults, []) || []);
    finalVideoKeys = new Set(readJSON(STATE_KEYS.finalVideos, []) || []);
    enhanceOutputKeys = new Set(readJSON(STATE_KEYS.enhanceOutputs, []) || []);
    results.length = 0;
    if (activeMode === "storyboard" || activeMode === "edit") return;
    renderSubTabs();
    loadAndRenderForm();
    renderGallery();
    renderSourceGallery();
    refreshResults().then(renderGallery);
  }

  /** 清空所有生成模块的页面资源（新建/打开项目前调用）。 */
  function resetAllState() {
    for (const key of [STATE_KEYS.params, STATE_KEYS.tools, STATE_KEYS.imported,
      STATE_KEYS.importedIds, STATE_KEYS.sourceVideos, STATE_KEYS.presets,
      STATE_KEYS.hiddenResults, STATE_KEYS.finalVideos, STATE_KEYS.enhanceOutputs, IMG_LOG_KEY]) {
      try { localStorage.removeItem(key); } catch (_) {}
    }
    allParams = {};
    importedMap = {};
    importedIdMap = {};
    sourceVideos = [];
    presetsByType = {};
    activeTool = Object.create(null);
    results.length = 0;
    hiddenResultKeys.clear();
    finalVideoKeys.clear();
    enhanceOutputKeys.clear();
    batchResults.length = 0;
    try {
      imgLog.lines.length = 0;
      imgLog.stageTotals = Object.create(null);
      imgLog.finishTime = "";
      imgLog.totalText = "";
    } catch (_) {}
    if (activeMode === "storyboard" || activeMode === "edit") return;
    renderSubTabs();
    loadAndRenderForm();
    renderGallery();
    renderSourceGallery();
    refreshResults().then(renderGallery);
  }

  function setMode(mode) {
    if (!MODES.some((m) => m.id === mode)) mode = "storyboard";
    activeMode = mode;
    shell.dataset.mode = mode;
    // v0.44.17：有任务在跑（本模块或一键生成批次）时不清空阶段进度与状态文字，
    // 避免「切换模块后看起来像停了」的观感；跨模块锁定提示由 paintRunState 负责。
    if (!running && !batchRunning) {
      renderStageRows();
      imgResetStages();
      statusEl.textContent = "";
      statusEl.className = "xnd-gen-status";
    }
    try { localStorage.setItem(STATE_KEYS.mode, mode); } catch (_) {}
    for (const btn of tabsEl.querySelectorAll("[data-mode]")) {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    }
    if (mode === "storyboard") {
      try { storyCtl?.show?.(); } catch (_) {}
    } else if (mode === "edit") {
      // 视频剪辑面板显隐由 data-mode CSS 控制（v0.33.0）
    } else if (mode !== "video") {
      renderSubTabs();
      loadAndRenderForm();
      renderGallery();
      renderSourceGallery();
      refreshResults().then(renderGallery);
    }
    // 切换页面后立即反映全局运行态（别的模块在跑 → 本模块显示锁定提示）
    paintRunState();
  }

  // 首次启动后台静默拉一次历史结果，切到故事看板（默认首页）
  refreshResults();
  setMode(activeMode);

  // v0.44.30：独立工作台（iframe 覆盖层）生成成片时，它的成片轮询会把成片写进
  // localStorage（xnd.gen.sourceVideos.v1）；本页只在打开/切模块时读一次，
  // 内存列表不会更新 → 用户以为「生成的视频没进插帧放大素材加载区」。
  // 补 storage 事件同步：别的上下文写入时，把新增素材视频并入本页列表并重绘。
  window.addEventListener("storage", (e) => {
    if (e.key && e.key !== STATE_KEYS.sourceVideos && e.key !== STATE_KEYS.finalVideos) return;
    try {
      const incoming = readJSON(STATE_KEYS.sourceVideos, []) || [];
      let changed = false;
      for (const entry of incoming) {
        if (!entry?.filename) continue;
        if (sourceVideos.some((v) => fileKey(v) === fileKey(entry))) continue;
        sourceVideos.unshift({
          filename: String(entry.filename),
          subfolder: String(entry.subfolder || ""),
          type: String(entry.type || "output"),
          kind: "video",
        });
        changed = true;
      }
      if (sourceVideos.length > 40) sourceVideos.length = 40;
      finalVideoKeys = new Set(readJSON(STATE_KEYS.finalVideos, []) || []);
      if (changed) renderSourceGallery();
    } catch (_) { /* 同步失败不阻塞本页 */ }
  });

  /** 顶栏「▶ 运行」委派入口：本模块可运行 / 可停止 / 是否在跑 */
  generationController = {
    setMode,
    getMode: () => activeMode,
    refreshResults,
    pushSourceVideo,
    run: () => runGeneration(),
    stop: () => stopGeneration(),
    isRunning: () => running,
    exportPrompts,
    reloadFromStorage,
    resetAllState,
    storyboard: storyCtl,
  };
  return generationController;
}

// 模块级入口：供视频生成模块把新成片自动传入插帧放大页面的「素材视频」。
let generationController = null;
export function pushSourceVideo(entry) {
  return generationController?.pushSourceVideo(entry) || false;
}
