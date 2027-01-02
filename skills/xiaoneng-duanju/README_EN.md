# xiaoneng-duanju (XiaoNeng Short Drama)

[简体中文](README.md) · English

Adapts a novel / screenplay into a production-ready prompt pack for **MiniMax H3 V8 Ref2VA**, delivered as a single-file **offline HTML workbench** you can double-click to open, with one-click export of a `.mmxpack.zip` director pack that imports directly into the ComfyUI timeline director.

> **Companion director: xiaoneng-director v0.44.29** — https://github.com/as36160686-andy/xiaoneng-director
>
> The director pack produced by this skill is aligned with xiaoneng-director 0.44.29 (V9 base) semantics: shared material pool, inter-segment guidance, resolution presets and per-segment material slots are all generated to match. After import, asset images and reference audio are attached by the pack — no per-shot manual upload.

**Current version v1.7.1** (2027-01-02): the pipeline is the **V9 rule base + seven products** — the rule base inherits manju-laoli-skill V9.0.0 (three rule groups, D seam nine locks, nine money-burning P0 hard red lines, dual pre-director thinking gates; H3 adaptation boundary in `references/v9-inheritance.md`); products are seven (00 story synopsis → ① screenplay → ② storyboard → ③ asset-image prompts (single Qwen Image 2.1 set) → ④ voice reference prompts → ⑤ H3 Chinese comparison (QC only) → ⑥ H3 English feed), and **⑥ the English feed is the only prompt exported to video generation**. It is written directly by the skill when authoring the story/storyboard into `data.py::H3_EN` and exported verbatim with no post-compilation by the director console (`<d>` dialogue stays verbatim Chinese, body text is all-English with no Chinese engineering word roots, global placeholder numbers match the Chinese comparison exactly). The offline workbench has six tabs `t0..t5`; `t5` shows English on the left and Chinese on the right for each segment on one page, and **only the English side is exported**. This release also fixes H3 stray speech and burned-in subtitles: the engine disables automatic music replacement on MP3-based H3 outputs (ambient-only, no automatic BGM match) and hardens prompt word-root rules against text-carrier co-framing. Full highlights at the bottom.

---

## Pipeline Flow

```mermaid
flowchart TD
    A[Input: screenplay / novel] --> B[Project locks — nine-item checklist<br/>src=user + checkbox evidence + timestamps]
    B --> C[Director style gate<br/>pick one / three candidates / photoreal default]
    C --> D[Opening hook gate<br/>voice-over / in-scene / no hook]
    D --> E["Single source of truth: _build/data.py<br/>SYNOPSIS 7 elements + shot table + asset table + LOOK_PHASE"]
    E --> F[perf_data.py per-shot performance]
    E --> G[build.py generates 7 artifacts]
    F --> G
    G --> H["Single-file offline HTML workbench<br/>t0..t5 six tabs (t5 English left / Chinese right) / light+dark theme / one-click copy"]
    G --> I[director_pack.py exports .mmxpack.zip]
    H --> J[validate.py deterministic quality gates<br/>EXIT=0 required before delivery]
    I --> J
    J --> K[Import into ComfyUI director 0.44.29]
    K --> L[Shared pool auto-attaches asset images and reference audio -> generate video]
```

---

## What Problems It Solves

| Pain point | How this skill handles it |
| --- | --- |
| Story drifts during adaptation, original intent forgotten | `00 Synopsis` fixes the seven `SYNOPSIS` elements as the anchor of the whole show; no later artifact may deviate |
| Opening fails to retain viewers | Opening hook is a three-way choice driven by the script: voice-over / in-scene character / no hook; voice-over is not mandatory |
| Storyboard images after asset images cost time and add nothing | **Storyboard-image stage removed** — asset images are used directly as H3 references |
| Pasting prompts shot-by-shot into H3, setting durations one by one | One-click director-pack export from the workbench; prompts / durations / frame counts / material slots for the whole show are formed at once |
| Inter-segment guidance causes tail-frame overlap and audio mess | First-frame-anchored guidance only on consecutive same-scene segments that cannot be merged; guidance off on cast change / scene change / first shot |
| Same scene + same character split into many stiff cuts | Consecutive same-scene shots merged into multi-shot segments up to the resolution-tier cap (0.9→8s / 0.8→9s / 0.7→10s / 0.6→12s / 0.5→14s); 39-frame guidance between unmerged consecutive segments with the same characters |
| Wound/injury or outfit-change continuity broken | `LOOK_PHASE` switches the reference image per shot-number phase; no textual re-description of appearance |
| Lip-sync chaos in multi-person shots | `<Subject N>(SN)` names the speaker, the other person is locked to closed mouth in two-shots, dialogue enters `<d>` blocks verbatim |

---

## The 7-Artifact Pipeline (order is fixed)

| Step | Artifact | Description |
| --- | --- | --- |
| 00 | `00_story_synopsis.md` | Seven `SYNOPSIS` elements: logline / creative intent / theme / episode structure / character arc / opening hook / adaptation rules |
| 01 | `01_screenplay.md` | Original dialogue kept verbatim; `HOOK_MODE` three-way choice |
| 02 | `02_storyboard.md` | 4s to resolution-tier cap per segment (shots designed first; pick 0.5–0.9MP before generation, see SKILL.md 1a); ≤26 chars single shot / ≤60 chars merged segment; per-shot director notes |
| 03 | `03_asset_prompts.md` | Qwen Image 2.1 only (renamed Asset Image Prompts): medium declaration + five-part structure + style-tag line |
| 04 | `04_voice_prompts.md` | Qwen3-TTS VoiceDesign format |
| 05 | `05_H3中文对照.md` + `逐镜投喂/*.txt` | MiniMax H3 V8 Ref2VA Chinese reference for reading and QC only |
| 06 | `06_H3英文投喂.md` | The only English feed exported to video generation: <d> dialogue verbatim Chinese, English elsewhere, identical global placeholder numbers |

Only the Qwen Image 2.1 asset-image prompt set remains (Moss/H3Image removed), generated from a single `OBS_CHAR / OBS_SCENE / OBS_PROP` fact; the Chinese H3 version (05) is for reading and QC only, and the English feed (06) is the sole feed exported to video generation (<d> dialogue verbatim Chinese).

---

## Offline HTML Workbench

`00_新管线工作台.html`: six tabs in fixed order `t0 Synopsis → t1 Screenplay → t2 Storyboard → t3 Asset Image Prompts (Qwen 2.1) → t4 Voice Reference → t5 H3 Bilingual (English Left · Chinese Right)`, opening on `t0`. In `t5`, each segment pairs the English feed on the left with the Chinese reference on the right in one row; the left English card is the only copy/export source (export H3, export director pack, copy English), and the right Chinese card is reference only and is never exported. Title and tab bar are fixed while only the content area scrolls; every prompt has one-click copy; light/dark theme persists via `localStorage` with no flash on first paint. No external CSS/JS — works directly over `file://`. Format is locked and enforced by validator gates.

---

## One-Click Director-Pack Export

The workbench header has three dropdowns: **aspect ratio** (8 presets), **resolution** (all 14 official H3 16:9 presets, default 0.5MP = 960×544), and **inter-segment guidance frames** (1 / 22 / 39 frames, default 39). Clicking "Export director pack" produces:

```text
{TITLE}_director_pack.mmxpack.zip
├── pack.json
├── shared_params/shared_params.json
├── shared_params/PictureN.<ext>     # asset images themselves (auto-attached after import)
├── shared_params/AudioN.<ext>       # reference audio itself (N = voice asset no. + 1)
├── asset_groups/NN/group.json       # prompts, duration, frame count, this shot's slots, per-segment guidance flag
└── timeline.json                    # full timeline + global guidance parameters
```

Shared parameters use `commonEnabled=true` with 30 image / 30 audio slots carried in the pack; each shot only references the global IDs it uses (≤9 images, ≤3 audio), and the director compresses them to H3 positional numbers before execution. Missing slots stay empty.

**Attaching materials with the pack**: put asset images as `pic1.png … picN.png` in the project-root `assets/`, reference audio as `audio0_narrator.wav … audioN_character.wav` in `audio/`; or point `ASSET_IMAGE_DIR / VOICE_AUDIO_DIR` in `data.py`. Rebuilding writes them into `shared_params/`.

**Guidance only affects segments that need it**: the frames dropdown rewrites the global `output.continuityOverlapFrames` only; per-segment `continuityFromPrev` booleans are never touched. The director applies the frame count only to segments marked `true`; cast change / scene change / first shot remain 0-frame standalone shots. The authoring-time `GUIDE_FRAMES` in `data.py` is decoupled from the delivery preset.

---

## Core Rules at a Glance

- **Global ascending IDs**: the N in `<Subject N>` / `<Picture N>` / `(SN)` is the asset image's global number (consistent across the whole show, never renumbered per shot); `<audio N>` uses N = voice asset no. + 1. ≤9 images / ≤3 audio per shot.
- **Zero re-description of assets / zero voice description / zero re-description of set dressing**: the video body only states which image is referenced, relies on `<audio N>` for voice, and writes only spatial relations and dynamic light changes; static appearance and set dressing are carried by the reference images.
- **Story-driven merging**: same episode / consecutive same-scene shots with total ≤ resolution-tier cap (0.9→8s…0.5→14s) and ≤60 characters of dialogue → merged into one multi-shot segment (`[Shot k]` cut points by cumulative seconds, each line in its own `<d>`).
- **Inter-segment guidance**: 39 frames by default between consecutive same-scene segments with continuous characters (same rule as before: only same-scene consecutive shots with continuous characters); off on cast change / scene change / first shot; audio pin disabled at source.
- **Smooth handoffs**: fixed camera on same scene with dolly/zoom banned (scene-change push ≤15%); adjacent same-character same-scene segments interleave at source (merge when possible / interleave with cast or scene change / dialogue-bound pairs registered in `INTERLEAVE_EXEMPT`).
- **Cross-shot continuity**: `LOOK_PHASE` switches the character's wound / outfit / prop / position reference image by shot-number phase.
- **Director styles**: 21 director style lenses plus emotion / action / genre technique libraries; only their parameters are translated into executable descriptions injected into prompts — style names never appear in the body.
- **Deterministic quality gates**: `validate.py` opens with the nine-item project-lock evidence gate; the rest cover verbatim dialogue, lip locks, five-views, slot alignment, merge / interleave / dolly-ban / guidance decisions, per-asset-prompt hard gates, and HTML + director-pack gates. Any failure exits non-zero.

Full rules in `SKILL.md`; hard-gate details in `scripts/validate.py`; H3 writing in `references/h3-prompt-guide.md`.

---

## Quick Start (agent-agnostic)

```bash
# 1. Install: place the whole xiaoneng-duanju/ directory into the skills folder of
#    whichever agent you use (examples: ~/.workbuddy/skills/xiaoneng-duanju/,
#    ~/.dsh/skills/xiaoneng-duanju/), or point any agent at this SKILL.md directory

# 2. Copy the template into the project build dir, edit data.py / perf_data.py (single source of truth)
cp <skill-dir>/assets/project_template/*.py <project>/_构建/
cd <project>/_build

# 3. Director style selection (optional)
python <skill-dir>/scripts/select_director.py --script "<story synopsis>"

# 4. Generate all artifacts + workbench with embedded director pack
python build.py && python build_board.py

# 5. Full validation before delivery (exit code 0 required)
python validate.py
```

In any agent supporting the SKILL.md convention, say "make a short drama with xiaoneng-duanju" and paste the script (or give it the skill directory path) to run the full pipeline. All scripts are pure Python 3 standard-library code with no agent-private API or API keys. **Never hand-edit artifacts in Markdown / txt** — change `data.py` / `perf_data.py` and rebuild everything.

With the director pack: click "Export director pack" in the workbench to download the zip → import into ComfyUI director 0.44.29 → shared-pool assets attach automatically → generate using the pack's guidance settings.

---

## Directory Layout

```text
xiaoneng-duanju/
├── SKILL.md                       # execution rules, project locks, 7-artifact pipeline, workbench format, rules
├── scripts/
│   ├── select_director.py         # 21 director style selection gate
│   ├── build.py                   # 7 artifacts + per-shot txt generator
│   ├── build_board.py             # 6-tab offline workbench generator (t5 English/Chinese side by side, English only exported)
│   ├── director_pack.py           # .mmxpack.zip generator (preset single source of truth)
│   ├── shot_merge.py              # strict merging + same-scene dolly removal
│   ├── check_locks.py             # nine-item project-lock evidence check
│   └── validate.py                # full deterministic validator
├── assets/project_template/       # data template for new projects
├── dist/                          # versioned distribution packs (with md5 manifests)
└── references/                    # format specs / style library / H3 guide / pitfalls
```

---

## Dependencies & Companions

| Stage | Dependency |
| --- | --- |
| Pipeline orchestration | Any agent supporting SKILL.md + this skill (pure Python 3 stdlib scripts, no API keys) |
| Export before video generation | ComfyUI + **xiaoneng-director** plugin (drop into `ComfyUI/custom_nodes/` and restart ComfyUI; portable across machines) |
| Asset images | ComfyUI + Qwen Image 2.1 |
| Reference audio | ComfyUI + Qwen3-TTS VoiceDesign |
| Video generation | **xiaoneng-director v0.44.29** (MiniMax H3 V8 Ref2VA) |
| Frame grid | 24 FPS, 4s to resolution-tier cap (0.5–0.9MP) story-driven, frame counts aligned to `17k+5` |

---

## Recent Version Highlights

- **v1.7.1** (2027-01-02): H3 feed is **English-only for export** (`D.H3_EN` written directly by this skill, no post-compilation in the director console; Chinese reference is for reading/QC only); the workbench is now six tabs, with `t5 H3 Bilingual (English Left · Chinese Right)` showing each segment side by side and exporting only the left English column; rules and example docs aligned; companion plugin fixes H3 stray speech on non-dialogue spans and burned-in subtitles (see director CHANGELOG).
- **v1.7.0** (2027-01-02): V9 rule base + seven-product pipeline (see "Current version" above); six-pass word-root cleaning (pass 6 removes text carriers) and diagnosis codes D26a/D26b.
- **v1.6.63** (2026-12-20): three capabilities adopted from the open-source forest-laoli-h3 project, all adapted to Chinese body text with no regression to existing rules:
  - `references/director-prethinking.md` — director pre-thinking before scripting/storyboarding (physical container check, shootability translation, framing-driven blocking, five-step director decisions, stage state card, self-check three questions).
  - `references/word-root-cleaning.md` — word-root cleaning discipline (H3 renders by word roots; nine forbidden-root classes + nine rewrite formulas + six-pass cleaning; suppression sentences such as lip-lock / closed-mouth / voiceover / headcount anchor / subtitle / time-window are exempt).
  - `references/diagnose.md` — bad-frame reverse diagnosis (D01–D50 codes + four-dimension stuck-generation tree + script-fault vs render-side responsibility split).
  - All three are authoring/diagnosis discipline, not validate hard gates; no change to the seven-artifact format or the locked workbench structure (six tabs, t5 English/Chinese side by side, English-only export).
- **v1.6.62**: fixed two latent bugs exposed by the 0.9MP re-edit (single-shot tail-cue placement; director-pack resolution hard-coded to 0.5).
- **v1.6.61**: resolution-linked segment duration (0.9→8s … 0.5→14s) + shots-before-storyboarding,剧情-driven multi-shot merging.
- **v1.6.60**: workboard default inter-segment guidance set to 39 frames (legal 1/5/22/39/56).
- **v1.6.59** (2026-12-19): workbench gains an "inter-segment guidance frames" dropdown (1 / 22 / 39 frames, default 39); it only rewrites the global `continuityOverlapFrames` while per-segment `continuityFromPrev` stays untouched; decoupled from the authoring-time `GUIDE_FRAMES`. Companion director upgraded to V9.0.
- **v1.6.58**: H3 workbench card headers carry "effective new content / Guide start" metadata, reconciled verbatim with the 6i segment-continuation timeline.
- **v1.6.57**: added the segment-continuation prompt spec (`references/segment-continuation.md`): four parameters first, item-by-item Guide tail-shot reproduction, story-density and retention audio-enumeration hard gates.
- **v1.6.56**: seven hard rules for spatial staging and empty-shot plausibility + seven machine-check gates (empty-shot material / single focus / shot-size face lock / eyeline / lip lock / position handoff / entry-exit direction anchor).
- **v1.6.55**: character↔empty-shot transitions within the same scene also get inter-segment guidance, preventing spatial drift.
- Earlier history: see `SKILL.md` and historical distribution packs; this file keeps only recent highlights.

MIT License.
