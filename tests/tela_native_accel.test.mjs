// Front-end contract for the Tela native-acceleration profile.
//
// The panel was deliberately REMOVED: the user asked for the switches to be
// hidden so acceleration follows the engine selector automatically —
//   * engine = tela (or auto)  -> the 8 native switches apply automatically,
//   * engine = comfyui         -> the switches are skipped and the three
//     ComfyUI accelerator plugins (TeaCache / SageAttention /
//     BlockSparseAttention) are injected instead.
// The front end therefore only needs to:
//   * show a single status badge next to the engine selector (planner view),
//   * default the stored profile to "everything on" so a fresh project already
//     gets the accelerated profile,
//   * keep the sampler untouched (no sampler control anywhere),
//   * serialise into the widget as `timeline.telaAccel` so the backend can
//     read it back,
//   * survive a malformed stored state without throwing.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const js = fs.readFileSync(
  path.join(here, "..", "js", "minimax_h3_timeline_director.js"),
  "utf-8",
);

// --- 1. the panel is gone; a single status badge replaces it --------------
assert.ok(
  !js.includes('data-role="accel-panel"'),
  "the acceleration panel markup is removed",
);
assert.ok(
  js.includes('data-role="accel-status"'),
  "a single status badge replaces the panel",
);
assert.ok(
  !js.includes('data-field="telaAccelSpark"'),
  "the per-switch controls are gone",
);

// --- 2. the badge is planner-only and engine-driven ----------------------
const badgeIndex = js.indexOf('data-role="accel-status"');
const badgeExpr = js.slice(Math.max(0, badgeIndex - 400), badgeIndex);
assert.ok(
  badgeExpr.includes("this.isPlanner?"),
  "the status badge is only rendered in the planner view",
);
assert.ok(
  js.includes('this.state.engineForce==="comfyui"?tr("accelAutoComfy"):tr("accelAutoTela")'),
  "the badge text follows the engine selector",
);

// --- 3. no sampler control anywhere --------------------------------------
assert.ok(
  !js.includes('data-field="sampler"'),
  "there is no sampler control in the head area",
);

// --- 4. the mode lists still match Tela's documented values ---------------
assert.ok(
  js.includes('const TELA_STEP_CACHE_MODES = ["off","tea","taylor","reuse","reuse+tea","reuse+taylor"]'),
  "the step-cache mode list matches the Tela parser",
);
assert.ok(
  js.includes('const TELA_REF_CACHE_MODES = ["off","auto","dna"]'),
  "the ref-cache mode list matches the Tela parser",
);

// --- 5. state defaults and normalisation ---------------------------------
assert.ok(
  js.includes("telaAccel:{enabled:true,spark:true,sparkTopk:0.2,stepCache:\"tea\""),
  "a fresh project starts with the acceleration enabled",
);
assert.ok(
  js.includes("function normalizeTelaAccel(raw)"),
  "the stored acceleration state is normalised on load",
);
assert.ok(
  js.includes("base.telaAccel = normalizeTelaAccel(raw.telaAccel);"),
  "the normalised acceleration state is written back into the state",
);

// --- 6. the badge is re-rendered whenever the engine changes --------------
assert.ok(
  js.includes("renderTelaAccel()"),
  "the status badge is re-rendered from the state",
);
assert.ok(
  js.includes('badge.textContent = tr(key)'),
  "the badge updates its text from the engine choice",
);

// --- 7. the engine selector drives the profile automatically --------------
assert.ok(
  js.includes("accelEngineHint"),
  "the engine change confirms the automatic acceleration switch",
);

console.log("tela_native_accel.test.mjs: all assertions passed");