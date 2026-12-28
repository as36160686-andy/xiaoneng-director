# ComfyUI Xiaoneng Director (V9.0)

[中文](README.md) · English

A ComfyUI custom node pack that concentrates reference videos, paired source audio, fixed guides and standalone images / audio onto one editable timeline, driving MiniMax H3 to generate segmented videos from a single shot to any length — with **selective run + cache composition**, A/V sync, per-segment progress and low-resolution preview.

- Current version: **0.10.4 (V9.0)**, released 2026-12-21. Full history in [CHANGELOG.md](CHANGELOG.md).
- Companion skill: [xiaoneng-duanju v1.6.59](https://github.com/as36160686-andy/xiaoneng-duanju) — turns a script into eight prompt sets plus a `.mmxpack.zip` director pack that imports into this director.
- Project positioning: xiaoneng_Director is an independent ComfyUI custom node pack focused on selective-run semantics, A/V sync, timeline segment management, by-slot material merge, drag-reorder and run observability.

---

## Quick Start

**Prerequisites — three things, none bundled with this repo:**

1. A recent ComfyUI with native MiniMax H3 nodes (Python 3.10+) — [ComfyUI download page](https://www.comfy.org/download)
2. Model weights: H3 Ref2VA base model + Qwen3-VL text encoder + video VAE + audio VAE — follow the [official ComfyUI H3 tutorial](https://docs.comfy.org/tutorials/video/minimax/minimax-h3); place them under `models/diffusion_models/`, `models/text_encoders/`, and `models/vae/` respectively
3. An NVIDIA GPU — add `--lowvram` to the ComfyUI launch command if VRAM is tight

**Get started in three steps:**

1. Clone into custom_nodes and restart ComfyUI:

   ```bash
   cd ComfyUI/custom_nodes
   git clone https://github.com/as36160686-andy/xiaoneng-director.git
   ```

2. Drag the bundled workflow `example_workflows/0.MiniMax H3导演台.json` into ComfyUI (or search for `MiniMax H3` and build one yourself).
3. Drag reference images / videos / audio onto the timeline → set the GEN range → run. See [Basic Usage](#basic-usage) below.

**One-click launch (optional)**: double-click `launcher/启动小能导演台.vbs`. Inside the ComfyUI tree it auto-detects `.venv` / `python_embeded` with zero config; elsewhere copy `config.example.json` → `config.json` and fill in `comfy_root` / `python_exe` (see [launcher/README.md](launcher/README.md)).

**Optional enhancements (all degrade gracefully when missing):** `taeh3.safetensors` → `models/vae_approx/` (hi-res live preview); H3 latent upscaler → `models/latent_upscale_models/` (two-stage second pass); Tela runtime → acceleration; copy `skills/xiaoneng-duanju/` to `~/.dsh/skills/` for DSH agent-driven generation.

---

## Recent Changes (v0.9.4 → v0.10.0, 2026-12-21)

- **Refresh Page** (formerly New Project): the `⟳ Refresh Page` button clears the current video page's timeline, assets, prompts and segment cache (saved global projects are not affected; confirmation guard included).
- **Global project management**: New / Save / Open project buttons right after the director title. Once a project folder is chosen, every module saves into the project folder (`images/` `audio/` `video/`); save/open snapshots all module states and media, and opening clears existing resources before restoring.
- **Storyboard module**: first module in the director, auto-mounts storyboards produced by xiaoneng-duanju (even if the director was closed); hides the H3Image tab with renumbered tabs, and exports Moss/Qwen/voice prompts into the image/audio preset prompt pane.
- **Node cleanup and rename**: `MiniMax H3 Material Planner` is now **MiniMax H3 Director**. Removed the unused `Prompt Index` input and `Material Plan` output; the node now exposes a single **Segment Plan** output (slot 0) wired to the Finite Segment Sampler. Stale `Import Preset` slots in old workflows were also cleaned up.
- **Generation stage progress**: a stage panel in the low-res monitor shows ① model load ② low-res sampling (N/6 steps) ③ high-res sampling (N/2 steps) ④ VAE decode, with the active stage pulsing and completed stages checked. Steps are broadcast from the sampler in real time; WebSocket failures never affect output. The panel is left-aligned with the text, and the "No video is available for preview" hint plus the Play preview button were removed.
- **Timeline interaction**: segment labels shortened to `Segment N · drag body to reorder`; the matching lower segment tab pulses during generation; export mode and select-all sit together on the left; a top-toolbar button inserts a segment before the selected one.
- **Segment guidance**: per-segment guide frames support `1/5/22/39/56`, with Chinese labels "引导帧数 / 开启·关闭全局引导", aligned with the `xiaoneng-duanju` skill pack contract.
- **Companion skill**: `xiaoneng-duanju` updated to v1.6.67 with the five guide-frame tiers and four-field director pack contract.
- Workflow: renamed to `0.MiniMax H3导演台.json` (the repo's single workflow, with complete segment prompts), synced to the new node definition; the old `导演台V9.0.json` and `3.导演台V9.0.json` have been removed from the repo.
- **Unified project description**: the body text and repository About now use xiaoneng_Director throughout; external origin-project references were removed from the description, while the Acknowledgements section is kept as-is.

> Backend node-definition and sampler changes require a **ComfyUI restart**; frontend-only changes take effect after a hard refresh. See [CHANGELOG.md](CHANGELOG.md) for the full itemized history.

---

## What It Does

- **One timeline covers many tasks**: text-to-video, image-to-video, audio-reference generation, reference-video editing, character replacement, motion transfer, digital-human lip sync and multi-segment long video — all through the same "all-in-one director" workflow, without rewiring sampling chains.
- **Finite segments continue directly**: the target duration is split into consecutive segments, sampled one after another inside a single ComfyUI execution, then composed. Segments continue directly from the previous segment's AV-latent tail frame, with a Drift-Control dynamic prefix mask and Soft AV audio transition; the overlap region is removed before composition, avoiding the blur and seams of repeated RGB decode/encode round trips.
- **Long-video digital humans**: standalone audio can be locked to its original source. The waveform is sliced along the timeline and injected through the native AV mask/sigma path, so lip sync stays audio-driven while the final audio track keeps the uploaded recording unchanged.
- **Two-stage progressive resolution**: 75% low-resolution + 25% high-resolution; later segments carry both the low-res tail frame and high-res context, avoiding repeated resize quality loss. The runtime is bundled — no separate `comfyui-SelfLift` install.
- **Tela acceleration**: the sampling chain natively supports the Tela engine; single-stage and two-stage sampling accelerate with zero workflow changes on the V2 workflow, falling back to native ComfyUI automatically when the runtime is missing or an option is unsupported.
- **Engine-linked accelerator stack (v0.10.2)**: TeaCache / SageAttention / BlockSparseAttention are orchestrated inside the plugin. They are injected only when Engine = ComfyUI; Tela / Auto runs keep the model clean so `model_function_wrapper` / `patches_replace` cannot disable Tela. Tela and two-stage SelfLift can be enabled together.
- **Tela accelerator-patch whitelist (v0.10.3)**: even if the browser still submits a cached old workflow (accelerator subgraph not bypassed), the Tela eligibility gate now allows the three known patches (TeaCache / BlockSparse / SageAttention) through instead of falling back to ComfyUI — these patches are dead code under the C++ DLL renderer. Unknown patches are still rejected; set `TIMELINE_DIRECTOR_TELA_STRICT_ACCEL=1` to restore strict mode.
- **Startup self-check and engine-decision log (v0.10.4)**: on startup the console prints a `[xiaoneng_director] ===== 启动自检 =====` report (plugin version, Tela runtime availability, accelerator-patch whitelist state, installed accelerator nodes, active environment switches). Every engine decision also logs one line — `[xiaoneng_director] 引擎决策（段 x/y）: 选择=auto → 实际=tela | 加速节点齐备 | 原因: ...` — which shares the exact decision with the director's engine indicator light, so "why didn't it use Tela" is answerable at a glance.

---

## V9.0 Key Changes

This release defines the `segments` decision semantics of xiaoneng_Director and completes A/V sync and run observability.

### 1. Selective Run = xiaoneng_Director `segments` Decision Architecture

Checked segments are re-sampled; unchecked segments are filled by the following priority, and **unchecked segments are never force re-sampled**:

1. Exact segment cache matching the current resolution;
2. Stale cache (usable as long as the source video has not changed);
3. Source-video passthrough (v2v / r2v only; gen-type does not pass through);
4. Otherwise **skip the segment without failing the run** (this is a graph-building plugin: no nodes are built for that segment during graph construction, and the remaining segments are joined end-to-end by participation order `compose_index`).

A **Clear cache** button is added to the toolbar: clicking it first counts segment cache files and size, then asks for confirmation; after confirmation it clears top-level `*.pt` (keeping `_polluted_backup_*` backup directories) and resets the in-memory index. A "select all" checkbox is also available: checked = re-sample everything, unchecked = fill everything from cache, partial selection shows the half-selected state.

### 2. Audio No Longer Disappears; No A/V Drift on Long Videos

- Cached segments' audio actually lives inside the AV latent (the video+audio NestedTensor). The new `MiniMaxH3SegmentAudioRestore` decodes real audio from each segment's AV latent, resamples to a unified 44.1 kHz, converts mono to stereo, then pads/trims by the segment's contributed video frames `round(out_frames/24*sr)`, aligned with the same overlap-head trimming used for video. A silent fallback is used only when there is no audio track.
- Every segment in the main loop (fresh sampling + cache fill) goes through this node; finalize no longer trims the audio head a second time, and the per-segment `AudioTrimTail` join has been removed. Without skipped segments, the whole-clip `OutputTrim` still provides the final alignment.

### 3. Per-Segment Progress and Low-Res Generation Preview

- New `MiniMaxH3SegmentProgress` (a pass-through node inside the execution chain): reports before sampling / after cache fill, prints `[H3 generation progress] generating segment N/M` in the console, and broadcasts over WebSocket `minimax_h3_timeline_progress`. The `GEN N` badge of the currently generating segment lights up and blinks on the timeline, the progress bar advances, and it automatically turns off when the run ends.
- New `MiniMaxH3SegmentPreviewPush`: after each segment's VAEDecode it samples ≤16 frames, scales to ≤480px, encodes a looping animated WebP and broadcasts `minimax_h3_timeline_preview`, reusing the "low-res video monitor" panel to display the freshly generated footage segment by segment; after the run ends it switches back to the source-video preview. Preview failures never affect the final output.

> Implementation note: this plugin is graph-building (`GraphBuilder` + `enable_expand`); progress and preview must be wired into the **node chain of the execution phase**. Reporting from the graph-construction function would fire all events instantly when the prompt is queued.

### 4. Per-Segment Materials Merged by Slot

The per-segment image / audio bins are now real generation inputs, merged with xiaoneng_Director's by-slot merge semantics (`director.plan.merge_indexed_refs`): a segment bin overrides the standalone material pool at the same slot in drag order, other slots keep their standalone material, and `<Picture N>` / `<Audio N>` stay stable for non-overridden items; an empty bin changes nothing (old workflows stay compatible). Invalid ids are skipped; `audioMode=locked` locked-source-audio slots do not participate in overriding, preventing per-segment audio from pushing out the locked track and breaking audio across segments. The frontend tag counts mirror the same by-slot merge logic.

### 5. Director-Pack Import

Importing a `.mmxpack.zip` sets the inter-segment guidance overlap from the pack's `output.continuityOverlapFrames` (default 39 frames, aligned to the H3 legal frame window) and honours each segment's `continuityFromPrev` boolean — only segments marked `true` receive guidance, fixing the "every segment gets guidance" problem. Resolution (width / height) is synced to the timeline from the pack. The guidance frame count can be chosen as 1 / 22 / 39 frames in the companion skill's workbench.

---

## Main Nodes

| Node | Purpose |
| --- | --- |
| **Xiaoneng Director** | Editable reference-media timeline (main UI). |
| **MiniMax H3 Director** | Edit materials and segment time windows; output one `Segment Plan` wired to the Finite Segment Sampler. |
| **MiniMax H3 Plan Encoder** | Encode the plan into the structure sampling needs (can be placed explicitly inside a native Loop workflow body). |
| **MiniMax H3 Finite Segment Sampler** | Main finite-segment sampling: graph expansion, segment continuation, masks, cache fill, composition. |
| **MiniMax H3 Low-Memory Segment Video Sampler** | Low-memory variant: decode → encode each segment to a temp video → release, then compose into a `VIDEO` feeding `SaveVideo` directly. |
| **MiniMax H3 native-loop node group** | Initialize / Select / Prepare / Accumulate / Finish for free composition with ComfyUI `Start Loop / End Loop`. |
| **MiniMax H3 Load LoRA** | Load H3 LoRAs in `auto`/`branch`/`fold`/`ref` modes; chainable, with automatic Tela pass-through and ComfyUI fallback. |
| **MiniMax H3 Two-Stage Sampler** | Bundled SelfLift two-stage progressive-resolution sampling. |
| **Director Pack import / export** | Toolbar buttons that pack/restore the timeline, per-segment prompts, guide frames and referenced media. |

Internal nodes (cache read/write, audio restore / fill, VRAM cleanup, progress, preview, output trim, etc.) are wired automatically by the main node — no manual connections needed.

---

## Example Workflows

One workflow under `example_workflows/`:

- **0.MiniMax H3 Director** (`0.MiniMax H3导演台.json`) — the single director workflow of this repository: a MiniMax H3 Timeline Planner entry chained with H3 sampling subgraphs and XB_VRAM_Cleanup, output via XB_SaveVideo. Import into ComfyUI and run.

---

## Installation

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/as36160686-andy/xiaoneng-director.git
```

After restarting ComfyUI, search for `MiniMax H3`.

- The two-stage runtime is bundled; **do not** install `comfyui-SelfLift` separately. Two-stage sampling still requires a compatible H3 latent upscaler weight in `ComfyUI/models/latent_upscale_models/`.
- Tela acceleration needs a runtime library: Windows x64 prebuilt package and Linux source-build instructions are on the official [tela](https://github.com/sfumato-ai/tela) releases page; large binaries are not committed to the repo — place them at `tela_runtime/director/tela.dll` and restart. Use `TELA_VRAM_BUDGET` to cap VRAM; `TIMELINE_DIRECTOR_DISABLE_TELA=1` forces native sampling for comparison.
- The source-code UI is English; Simplified Chinese is provided through ComfyUI's official localization system — restart or refresh the frontend after switching language.

**Requirements**: a recent ComfyUI with native MiniMax H3 nodes (`MiniMaxH3AddGuide` also needed when using Guide); MiniMax H3 Ref2VA model + CLIP + video VAE + audio VAE; Python 3.10+; `imageio-ffmpeg` for low-res preview proxies. No extra pip dependencies (PyAV / Pillow / NumPy / PyTorch / torchaudio / aiohttp / imageio-ffmpeg come from a compatible ComfyUI).

---

## Basic Usage

1. Set `width`, `height`, `generation_seconds`.
2. Add videos / images / audio via the toolbar or by dragging them in.
3. Move, trim or split video clips; place the cyan GEN intervals where you want generation.
4. Assign each video segment a role: `Fixed Guide` (locks the overlap at generated-frame positions), `Editable Reference` (used as `<Video N>` without hard-locking the source subject), `Boundary Only` (locks only the first/last overlap frames).
5. Toggle paired source audio as needed; use "selective run" to re-sample only checked segments, the rest served from cache.
6. Verify the bottom reference tags, then run.

Videos are numbered left-to-right by their intersection with GEN intervals; standalone images / audio are numbered by visible bin order — dragging to reorder updates the H3 order immediately.

**Selective-run note**: this plugin composes toward the full timeline. If an unchecked segment has no cache at the current resolution, that segment is skipped (the output may be shorter than the full timeline) without interrupting the run. For a complete timeline, run everything once with select-all to establish all segment caches, then selective runs compose quickly afterwards. The generation log prints the current segment number and the timeline's `GEN N` highlights in sync.

---

## Segmented Continuation and Infinite-Length Video

Generate long videos over overlapping segments: use the previous segment's closing shot as the next segment's opening Guide, write the overlap region as the next segment's `Shot 1` before unfolding new content, and remove the duplicated Guide region of the later segment when composing. For the full process see the [Chinese Agent guide](docs/AGENT_LONG_VIDEO_GUIDE_CN.md) (Chinese only for now).

Finite-segment direct continuation carries the previous segment's sampled AV-latent tail frames straight into the next segment's opening, avoiding RGB decode / re-encode round trips; Drift-Control is always on with no user-facing selector. Requested overlap frames are aligned down to the H3 legal time grid (e.g. 24→22, 48→39), and the same effective value drives latent continuation, decode trimming and composition. The mask adapts both to the video-token count of the aligned overlap region and to the sampler's sigma schedule (including 4-step / 8-step acceleration); during audio continuation, the last 8 audio-latent ticks are released into newly generated audio with a half-cosine Soft AV mask. All segments use the same seed shown on the sampling node.

Drift-Control AV is adapted from [ComfyUI-MiniMaxH3-Contex-Loop](https://github.com/ethanfel/ComfyUI-MiniMaxH3-Contex-Loop) (GPL-3.0); it remains experimental and suits same-shot long-chain comparisons.

---

## Tests

`tests/` contains 8 Node guard tests plus several smoke scripts, covering selective-run decisions, cache fill, audio frame alignment, progress / preview reporting, per-segment by-slot material merge, and material slot / window logic:

```bash
cd tests && for f in *.test.mjs; do node "$f" || break; done
```

---

## Acknowledgements

- [@Songssx](https://github.com/Songssx) — xiaoneng-director (啦啦啦的小黄瓜)
- [@AIMixer](https://github.com/AIMixer) — ComfyUI_MiniMaxH3_Director (AI 搅拌手 / AI Mixer)
- [@wjluoxiao](https://github.com/wjluoxiao) — XB_ToolBox (机智罗_LX)

## License

[GPL-3.0](LICENSE)