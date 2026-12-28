import { app } from "/scripts/app.js";

// ============================================================
// 小能·音色克隆 / 小能·自定义音色 — 节点下方音频播放控件
//
// 本扩展是 audioUI 播放控件的主通道（0.20.4 实测修正）：
// __init__.py 曾把整合节点 comfyClass 设为 "SaveAudioAdvanced" 试图命中
// 核心前端 Comfy.AudioWidget 的 6 节点名单，但 CDP 实测该名单永不命中——
// registerNodeDef 里 `i.prototype.comfyClass = n.name` 先于
// invokeExtensionsAsync("beforeRegisterNodeDef") 执行，核心扩展读到的
// 是节点 id 而非伪装名。实际控件由本扩展注入：
//   1. beforeRegisterNodeDef：声明 required.audioUI = ["AUDIO_UI", {}]，
//      走标准声明链（transformNodeDefV1ToV2 → getOrderedInputSpecs →
//      addInputWidget → getCustomWidgets.AUDIO_UI）。
//   2. nodeCreated：控件缺失则手动补挂；并修正 seed 附加控件
//      control_after_generate 的顶层 serialize（见下）。
//   3. onNodeOutputsUpdated：恢复历史输出时同步播放地址。
//
// 控件值错位修复（0.20.4，实测定位）：
// seed 控件的附加控件 control_after_generate 由 addValueControlWidget 创建，
// 只设了 options.serialize=false，顶层 serialize 为 undefined。而前端
// loadGraphData 的 widgets 值恢复循环与 captureWidgetRestorationSlots 的
// 跳过判据都是 `w.serialize === false`（顶层），undefined 逃过判据 →
// control_after_generate 占用一个恢复槽位 → 其后的 save_prefix /
// clean_ram / clean_vram / sound_mode / sound_volume / sound_file 值全部
// 后移一位，提交时被后端校验拒绝（sound_mode:1 / sound_volume:"notify.mp3"）。
// 对照：核心 Comfy.AudioWidget 的 audioUI 控件顶层 serialize=false，正确。
// 修复：nodeCreated 里给该控件补顶层 serialize=false，与核心写法对齐。
//
// 输出数据结构（后端 _finalise 产出）：
//   { audio: [{filename, subfolder, type}], images: [...同 audio...], text, sound }
// ============================================================

const AUDIO_NODES = new Set(["xiaoneng_VoiceClone", "xiaoneng_VoiceGen"]);

/** 拼接 /view 资源地址（与前端 getResourceURL 同构：随机参数防缓存）。 */
function resourceUrl(subfolder, filename, type) {
  const params = new URLSearchParams({
    filename: filename,
    type: type || "output",
    subfolder: subfolder || "",
    _: String(Date.now()),
  });
  return "/view?" + params.toString();
}

/** 从输出对象取第一条音频记录。 */
function firstAudio(output) {
  const list = output?.audio;
  return Array.isArray(list) && list.length > 0 ? list[0] : null;
}

/** 把音频 URL 写入 audioUI 控件；空串表示无音频（显示空态样式）。 */
function setAudioWidget(node, url) {
  const widget = node.widgets?.find((w) => w.name === "audioUI");
  if (!widget) return;
  widget.element.src = url;
  widget.value = url;
  if (url) widget.element.classList.remove("empty-audio-widget");
  else widget.element.classList.add("empty-audio-widget");
}

/** AUDIO_UI 控件工厂：创建 <audio controls> 并挂 onExecuted（与核心同构）。 */
function createAudioWidget(node, name) {
  const audio = document.createElement("audio");
  audio.controls = true;
  audio.classList.add("comfy-audio");
  audio.setAttribute("name", "media");
  const widget = node.addDOMWidget(name, "audioUI", audio, {
    vueNodeRenderer: "native",
  });
  widget.serialize = false;
  widget.options.serialize = false;
  // 复刻 Comfy.AudioWidget：挂 empty-audio-widget 空态，
  // 并在工厂内部包装 onExecuted，执行完成后把 /view URL 写入控件。
  audio.classList.add("empty-audio-widget");
  const previousOnExecuted = node.onExecuted;
  node.onExecuted = function (output) {
    previousOnExecuted?.apply(this, arguments);
    const item = firstAudio(output);
    if (!item) return;
    setAudioWidget(this, resourceUrl(item.subfolder, item.filename, item.type));
  };
  return widget;
}

app.registerExtension({
  name: "Xiaoneng.Director.AudioWidget",

  async beforeRegisterNodeDef(nodeType, nodeData) {
    const name = nodeData?.name;
    if (!AUDIO_NODES.has(name)) return;

    // 兜底通道①：若核心 Comfy.AudioWidget 名单未命中（comfyClass 伪装
    // 失效等情形），自行声明 audioUI 自定义控件，走标准声明链
    // （input.required.audioUI → transformNodeDefV1ToV2 →
    // ComfyNodeDefImpl.inputs → getOrderedInputSpecs → addInputWidget）。
    // 核心名单命中时核心扩展会注入同名控件，此处重复声明无副作用。
    const input = nodeData.input ?? {};
    const required = input.required ?? {};
    if (!required.audioUI) required.audioUI = ["AUDIO_UI", {}];
  },

  getCustomWidgets() {
    return { AUDIO_UI: createAudioWidget };
  },

  nodeCreated(node) {
    // 兜底通道②：节点构造完成后（addInputs 已执行），若声明链未能创建
    // audioUI 控件，则手动补挂。保证任何情况下播放控件都存在。
    try {
      const cls = node.constructor?.comfyClass;
      if (!AUDIO_NODES.has(cls)) return;
      const has = (node.widgets ?? []).some((w) => w.name === "audioUI");
      if (!has) createAudioWidget(node, "audioUI");
      // 控件值错位修复：seed 附加控件 control_after_generate 只有
      // options.serialize=false，顶层 serialize 为 undefined，会逃过
      // loadGraphData 恢复循环的 `w.serialize === false` 跳过判据，
      // 占用一个恢复槽位导致后续控件值整体后移。补顶层 serialize=false
      // 与核心 audioUI 控件写法对齐（见文件头注释）。
      const cag = (node.widgets ?? []).find(
        (w) => w.name === "control_after_generate" && w.serialize === undefined
      );
      if (cag) cag.serialize = false;
    } catch (_e) {
      /* 兜底失败不影响主流程 */
    }
  },

  onNodeOutputsUpdated(outputs) {
    // 恢复历史输出 / 切换任务时，为含 audioUI 控件的节点同步播放地址。
    const graph = app?.graph;
    if (!graph) return;
    for (const [nodeId, output] of Object.entries(outputs)) {
      const item = firstAudio(output);
      if (!item) continue;
      const node = graph.getNodeById(nodeId);
      if (!node) continue;
      const widget = node.widgets?.find((w) => w.name === "audioUI");
      if (!widget) continue;
      setAudioWidget(node, resourceUrl(item.subfolder, item.filename, item.type));
    }
  },
});
