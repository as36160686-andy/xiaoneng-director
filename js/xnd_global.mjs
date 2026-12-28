// ============================================================
// 导演台 · 全局运行状态中枢（视频 / 图像 / 声音 / 插帧 共用）
// ------------------------------------------------------------
// 四个模块的任务都提交到同一个 ComfyUI 队列，所以"有没有任务在跑"
// 必须是跨模块共享的一份状态：任一模块点运行后，切换到其它模块时
// 按钮依然锁定；任一页面点停止，都能停掉当前正在跑的任务。
//
// 本模块是纯状态 + 广播，不碰 DOM，便于单测。
// ============================================================

export const XND_GLOBAL = {
  busy: false,        // 本地是否认为"有任务在跑"
  source: "",         // 正在运行的模块 id：video / image / audio / enhance
  label: "",          // 人类可读的任务描述（模块中文名 / 工具名）
  sawQueue: false,    // 服务端队列是否"先忙过"（用于安全解锁，见 releaseIfQueueIdle）
  // v0.44.16：本轮任务的「当前第几个 / 共几个」计数（顶栏队列药丸显示 i/N）。
  // active=true 表示一批任务进行中（一键生成或单条任务），done 为已完成条数。
  batch: { active: false, done: 0, total: 0 },
  listeners: [],
};

/** 设置批次进度并广播；active=false 时清零计数。 */
export function setBatch(active, done = 0, total = 0) {
  const on = !!active;
  XND_GLOBAL.batch = on
    ? { active: true, done: Math.max(0, Number(done) || 0), total: Math.max(0, Number(total) || 0) }
    : { active: false, done: 0, total: 0 };
  for (const fn of XND_GLOBAL.listeners.slice()) {
    try { fn(XND_GLOBAL); } catch (_) { /* 单个订阅者出错不影响其它 */ }
  }
  return XND_GLOBAL;
}

/** 订阅全局运行态变化，返回取消订阅函数 */
export function onGlobalChange(fn) {
  if (typeof fn !== "function") return () => {};
  XND_GLOBAL.listeners.push(fn);
  return () => {
    const i = XND_GLOBAL.listeners.indexOf(fn);
    if (i >= 0) XND_GLOBAL.listeners.splice(i, 1);
  };
}

/** 设置全局运行态并广播（无变化时不广播） */
export function setGlobalBusy(busy, source = "", label = "") {
  const next = !!busy;
  const changed = XND_GLOBAL.busy !== next || XND_GLOBAL.source !== (next ? source : "") ||
    XND_GLOBAL.label !== (next ? label : "");
  XND_GLOBAL.busy = next;
  XND_GLOBAL.source = next ? source : "";
  XND_GLOBAL.label = next ? label : "";
  if (!next) XND_GLOBAL.sawQueue = false;
  if (changed) {
    for (const fn of XND_GLOBAL.listeners.slice()) {
      try { fn(XND_GLOBAL); } catch (_) { /* 单个订阅者出错不影响其它 */ }
    }
  }
  return XND_GLOBAL;
}

/** 全局是否"忙"：本地标志 或 服务端队列非空 */
export function isGlobalBusy(queueBusy = false, queueCount = 0) {
  return XND_GLOBAL.busy || !!queueBusy || Number(queueCount) > 0;
}

/**
 * 服务端队列"先忙后空"时说明任务确实结束 → 释放本地锁。
 * 必须先见过忙，否则提交瞬间队列还没反映就会误解锁。
 */
export function releaseIfQueueIdle(queueBusy) {
  if (queueBusy) {
    XND_GLOBAL.sawQueue = true;
  } else if (XND_GLOBAL.busy && XND_GLOBAL.sawQueue) {
    setGlobalBusy(false);
    return true;
  }
  return false;
}
