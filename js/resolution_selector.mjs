// Resolution / aspect-ratio selector math for the MiniMax H3 director node.
// Ported from AIMixer/ComfyUI_MiniMaxH3_Director (web/js/minimax_gen_timeline.js):
// the user picks an aspect preset + a megapixel budget instead of typing raw
// width/height; width/height are derived by scaling the ratio to the pixel
// budget and snapping each dimension to the H3 canvas multiple (32).

/** MiniMax H3 canvas snap (official nodes use 32). */
export const MINIMAX_CANVAS_MULTIPLE = 32;

/** Aspect presets (UI labels in Chinese; ratios match the official node). */
export const RESOLUTION_ASPECTS = [
    ["1:1 (方形)", 1, 1],
    ["2:3 (竖版照片)", 2, 3],
    ["3:2 (横版照片)", 3, 2],
    ["3:4 (竖版标准)", 3, 4],
    ["4:3 (标准)", 4, 3],
    ["9:16 (竖屏)", 9, 16],
    ["16:9 (宽屏)", 16, 9],
    ["21:9 (超宽)", 21, 9],
];

export const DEFAULT_ASPECT_RATIO = "16:9 (宽屏)";
/** Manual width x height (not a preset ratio). */
export const CUSTOM_ASPECT_RATIO = "自定义";
/** Official MiniMax template default: 0.4 MP -> 864x480 at 16:9 (multiple=32). */
export const DEFAULT_MEGAPIXELS = 0.4;
export const MIN_MEGAPIXELS = 0.1;
export const MAX_MEGAPIXELS = 16;

/** Clamp a finished megapixel value into the allowed range. */
export function clampMegapixels(value, fallback = DEFAULT_MEGAPIXELS) {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return fallback;
    return Math.min(MAX_MEGAPIXELS, Math.max(MIN_MEGAPIXELS, n));
}

/**
 * Parse megapixels from a number input while the user may still be typing.
 * Returns null for incomplete drafts ("" / "0" / "0." / ".") so the UI must not
 * coerce them back to the default mid-typing.
 */
export function parseMegapixelsInput(raw) {
    const s = String(raw ?? "").trim();
    if (!s || s === "." || s === "-" || s === "-.") return null;
    if (/^-?\d+\.$/.test(s)) return null; // trailing decimal = still typing
    if (/^-?0$/.test(s)) return null;     // bare 0 is the start of "0.x"
    const n = Number(s);
    if (!Number.isFinite(n) || n <= 0) return null;
    if (n < MIN_MEGAPIXELS) return null; // wait until blur/change to clamp fractions
    return Math.min(MAX_MEGAPIXELS, n);
}

/** Map legacy English labels -> current Chinese labels. */
const ASPECT_RATIO_ALIASES = {
    "1:1 (Square)": "1:1 (方形)",
    "2:3 (Portrait Photo)": "2:3 (竖版照片)",
    "3:2 (Photo)": "3:2 (横版照片)",
    "3:4 (Portrait Standard)": "3:4 (竖版标准)",
    "4:3 (Standard)": "4:3 (标准)",
    "9:16 (Portrait Widescreen)": "9:16 (竖屏)",
    "16:9 (Widescreen)": "16:9 (宽屏)",
    "21:9 (Ultrawide)": "21:9 (超宽)",
    "自定义 (Custom)": CUSTOM_ASPECT_RATIO,
    Custom: CUSTOM_ASPECT_RATIO,
};

export function normalizeAspectRatioLabel(aspectRatio) {
    const v = String(aspectRatio || "").trim();
    if (!v) return DEFAULT_ASPECT_RATIO;
    if (ASPECT_RATIO_ALIASES[v]) return ASPECT_RATIO_ALIASES[v];
    if (RESOLUTION_ASPECTS.some(([label]) => label === v)) return v;
    if (isCustomAspectRatio(v)) return CUSTOM_ASPECT_RATIO;
    // Fallback: match by ratio prefix e.g. "16:9"
    const prefix = v.split(" ")[0];
    const byPrefix = RESOLUTION_ASPECTS.find(([label]) => label.startsWith(`${prefix} `) || label === prefix);
    return byPrefix ? byPrefix[0] : DEFAULT_ASPECT_RATIO;
}

export function isCustomAspectRatio(aspectRatio) {
    const v = String(aspectRatio || "").trim();
    return v === CUSTOM_ASPECT_RATIO || v === "Custom" || v === "自定义 (Custom)" || v.startsWith("自定义");
}

/**
 * Infer the preset label closest to a width/height pair.
 *
 * Snap-to-32 shifts the realised ratio away from the nominal one (e.g. the
 * 16:9 preset at 0.4 MP is stored as 864x480 = 1.80, not 1.778), so a tight
 * absolute tolerance on the ratio would misclassify legit presets. Compare
 * with a relative tolerance that tolerates the 32-snap of the shorter edge:
 * a dimension snapped by up to one 32-unit step keeps w/h within ~ (32/min +
 * 5%) of nominal. Anything genuinely off-ratio (free custom sizes) falls
 * through to CUSTOM_ASPECT_RATIO.
 */
export function inferAspectRatioLabel(width, height) {
    const w = Number(width);
    const h = Number(height);
    if (!Number.isFinite(w) || !Number.isFinite(h) || w <= 0 || h <= 0) return null;
    const minEdge = Math.min(w, h);
    const snapTolerance = 32 / Math.max(minEdge, 32); // one snap step on the short edge
    let best = null;
    let bestDiff = Infinity;
    for (const [label, aw, ah] of RESOLUTION_ASPECTS) {
        const nominal = aw / ah;
        const diff = Math.abs(w / h - nominal) / nominal; // relative deviation
        const tolerance = 0.02 + snapTolerance;
        if (diff <= tolerance && diff < bestDiff) { best = label; bestDiff = diff; }
    }
    return best || CUSTOM_ASPECT_RATIO;
}

/** Snap width/height to the MiniMax canvas multiple (default 32). */
export function snapResolutionDim(v, multiple = MINIMAX_CANVAS_MULTIPLE) {
    const mult = Math.max(8, parseInt(multiple, 10) || MINIMAX_CANVAS_MULTIPLE);
    const n = Math.max(mult, Math.round(Number(v) || mult));
    return Math.round(n / mult) * mult;
}

/** ResolutionSelector math: aspect_ratio + megapixels + multiple -> width/height. */
export function resolutionFromSelector(aspectRatio, megapixels, multiple = MINIMAX_CANVAS_MULTIPLE) {
    if (isCustomAspectRatio(aspectRatio)) return null;
    const label = normalizeAspectRatioLabel(aspectRatio);
    const row = RESOLUTION_ASPECTS.find(([l]) => l === label)
        || RESOLUTION_ASPECTS.find(([l]) => l === DEFAULT_ASPECT_RATIO);
    const [, wRatio, hRatio] = row;
    const mp = clampMegapixels(megapixels);
    const mult = Math.max(8, parseInt(multiple, 10) || MINIMAX_CANVAS_MULTIPLE);
    const totalPixels = mp * 1024 * 1024;
    const scale = Math.sqrt(totalPixels / (wRatio * hRatio));
    const width = Math.round((wRatio * scale) / mult) * mult;
    const height = Math.round((hRatio * scale) / mult) * mult;
    return { width, height, megapixels: mp, aspectRatio: row[0], multiple: mult };
}