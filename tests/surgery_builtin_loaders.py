"""One-shot surgery: absorb UNETLoader/CLIPLoader/VAELoader into the sampler
subgraph, so the canvas only needs the director plugin + XB_SaveVideo.

Steps per workflow file:
  1. Read the 4 model filenames from node 69 (the "模型" subgraph instance).
  2. Sampler subgraph: insert 4 COMBO external inputs (unet_name/clip_name/
     video_vae_name/audio_vae_name) after finite_plan; add 4 new -10->68 links;
     shift origin_slot/target_slot of the existing widget links (105/118/119/120)
     by +4; insert 4 widget inputs into node 68; extend node 68 widgets_values /
     widgets_values_named.
  3. Node 72 (sampler instance): insert 4 widget inputs, set model/clip/vae/
     audio_vae links to null, extend widgets_values / widgets_values_named.
  4. Delete node 69, delete top-level links 85/99/100/101, delete the "模型"
     subgraph definition.
"""
import json
import sys
import uuid
from pathlib import Path

MODEL_SUBGRAPH_ID = "61f46ce8-22bd-4d06-a8cc-fe7721c42bad"
SAMPLER_SUBGRAPH_ID = "2ab34d65-fcca-4e05-be68-83b11b446b5b"
NODE_MODEL_INSTANCE = 69
NODE_SAMPLER_INSTANCE = 72
NODE_SAMPLER_INTERNAL = 68

# Fallback filenames (used only if node 69 is already gone).
FALLBACK = {
    "unet_name": "Minimax H3\\Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors",
    "clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "video_vae_name": "minimax_h3_video_vae_int8_convrot.safetensors",
    "audio_vae_name": "minimax_h3_audio_vae_fp32.safetensors",
}

# New external-input keys, in schema order (inserted after finite_plan).
NEW_KEYS = ["unet_name", "clip_name", "video_vae_name", "audio_vae_name"]
NEW_LABELS = {
    "unet_name": "模型文件",
    "clip_name": "文本编码器",
    "video_vae_name": "视频 VAE",
    "audio_vae_name": "音频 VAE",
}


def _max_link_id(d):
    ids = [l[0] for l in d.get("links", [])]
    for sg in d["definitions"]["subgraphs"]:
        ids += [l["id"] for l in sg.get("links", [])]
    return max(ids) if ids else 0


def _surgery_one(path):
    path = Path(path)
    d = json.loads(path.read_text(encoding="utf-8"))

    # --- 1. collect model filenames from node 69 -------------------------
    n69 = next((n for n in d["nodes"] if n["id"] == NODE_MODEL_INSTANCE), None)
    if n69 is not None:
        wvn = n69.get("widgets_values_named") or {}
        wv = n69.get("widgets_values") or []
        models = {
            "unet_name": wvn.get("unet_name", wv[0] if len(wv) > 0 else FALLBACK["unet_name"]),
            "clip_name": wvn.get("clip_name", wv[1] if len(wv) > 1 else FALLBACK["clip_name"]),
            "video_vae_name": wvn.get("vae_name", wv[2] if len(wv) > 2 else FALLBACK["video_vae_name"]),
            "audio_vae_name": wvn.get("vae_name_1", wv[3] if len(wv) > 3 else FALLBACK["audio_vae_name"]),
        }
    else:
        models = dict(FALLBACK)

    # --- 2. locate sampler subgraph -------------------------------------
    sgs = d["definitions"]["subgraphs"]
    sg = next(s for s in sgs if s["id"] == SAMPLER_SUBGRAPH_ID)
    n68 = next(n for n in sg["nodes"] if n["id"] == NODE_SAMPLER_INTERNAL)
    ext_inputs = sg["inputs"]
    sg_links = sg["links"]

    # Index of finite_plan in external inputs (insertion anchor).
    fp_idx = next(i for i, e in enumerate(ext_inputs) if e["name"] == "finite_plan")

    # --- allocate 4 fresh link ids --------------------------------------
    base = _max_link_id(d)
    new_link_ids = [base + 1 + i for i in range(4)]

    # --- 3. build the 4 new external inputs + their -10->68 links --------
    # Positions: reuse existing x, spread new ys between finite_plan and the
    # next external input.  We simply append after finite_plan's y with 20px steps.
    fp_pos = ext_inputs[fp_idx].get("pos") or [0, 0]
    new_ext = []
    new_links = []
    for k, (key, lid) in enumerate(zip(NEW_KEYS, new_link_ids)):
        new_ext.append({
            "id": str(uuid.uuid4()),
            "name": key,
            "type": "COMBO",
            "linkIds": [lid],
            "localized_name": NEW_LABELS[key],
            "pos": [fp_pos[0], fp_pos[1] + 20 * (k + 1)],
        })
        # -10 -> node68 link.  target_slot will be fixed after we insert into
        # node 68 (we know it equals fp_idx+1+k == 5+k in the new schema).
        new_links.append({
            "id": lid,
            "origin_id": -10,
            "origin_slot": fp_idx + 1 + k,   # external-input index after insert
            "target_id": NODE_SAMPLER_INTERNAL,
            "target_slot": fp_idx + 1 + k,   # node68 input index after insert
            "type": "COMBO",
        })

    # --- 4. insert new external inputs after finite_plan -----------------
    ext_inputs[fp_idx + 1:fp_idx + 1] = new_ext

    # --- 5. shift origin_slot of the old widget links (105/118/119/120) --
    # They targeted node68 slots that all move +4.  origin_slot (external index)
    # also moves +4 because we inserted 4 external inputs before them.
    SHIFT = len(NEW_KEYS)
    widget_link_names = {"seed", "live_preview", "live_preview_every", "segment_cleanup"}
    for l in sg_links:
        # identify by current target_slot -> node68 input name (pre-shift)
        pass
    # Easier: map by the external input name that owns each link.
    # Build link_id -> external input name from linkIds BEFORE mutation is gone;
    # instead recompute from the ORIGINAL ext_inputs captured above is messy.
    # Use a direct approach: the 4 widget links are the ones with origin_id -10
    # and target_id 68 whose target_slot is in the old widget band.  We instead
    # locate them by origin_slot matching the OLD external indices.
    # Old external indices (pre-insert): seed=5, live_preview=6, live_preview_every=7,
    # segment_cleanup=8.  After inserting 4 at positions 5..8, they become 9..12.
    for l in sg_links:
        if l["origin_id"] == -10 and l["target_id"] == NODE_SAMPLER_INTERNAL:
            old_origin = l["origin_slot"]
            old_target = l["target_slot"]
            # The 5 connected inputs (model/clip/vae/audio_vae/finite_plan) occupy
            # old origins 0..4 and old targets 0..4 -> unchanged.
            # Everything at old origin >= 5 shifts by +SHIFT.
            if old_origin >= fp_idx + 1:
                l["origin_slot"] = old_origin + SHIFT
            if old_target >= fp_idx + 1:
                l["target_slot"] = old_target + SHIFT

    # --- 6. append the 4 new links ---------------------------------------
    sg_links.extend(new_links)

    # --- 7. insert 4 widget inputs into node 68 after finite_plan --------
    n68_inputs = n68["inputs"]
    fp68_idx = next(i for i, inp in enumerate(n68_inputs) if inp["name"] == "finite_plan")
    new_n68_inputs = []
    for k, key in enumerate(NEW_KEYS):
        new_n68_inputs.append({
            "localized_name": NEW_LABELS[key],
            "name": key,
            "type": "COMBO",
            "widget": {"name": key},
            "link": new_link_ids[k],
        })
    n68_inputs[fp68_idx + 1:fp68_idx + 1] = new_n68_inputs

    # --- 8. extend node 68 widgets_values / named ------------------------
    # New controls sit BEFORE sampler_name in widget order, so they go first.
    old_wv = n68.get("widgets_values") or []
    n68["widgets_values"] = [models[k] for k in NEW_KEYS] + old_wv
    old_wvn = n68.get("widgets_values_named") or {}
    new_wvn = {k: models[k] for k in NEW_KEYS}
    new_wvn.update(old_wvn)
    n68["widgets_values_named"] = new_wvn

    # --- 9. node 72 instance: inputs + widgets ---------------------------
    n72 = next(n for n in d["nodes"] if n["id"] == NODE_SAMPLER_INSTANCE)
    n72_inputs = n72["inputs"]
    fp72_idx = next(i for i, inp in enumerate(n72_inputs) if inp["name"] == "finite_plan")
    # disconnect model/clip/vae/audio_vae (node 69 is being deleted)
    for inp in n72_inputs:
        if inp["name"] in ("model", "clip", "vae", "audio_vae"):
            inp["link"] = None
    new_n72_inputs = []
    for k, key in enumerate(NEW_KEYS):
        new_n72_inputs.append({
            "name": key,
            "type": "COMBO",
            "widget": {"name": key},
            "link": None,
        })
    n72_inputs[fp72_idx + 1:fp72_idx + 1] = new_n72_inputs

    old72_wv = n72.get("widgets_values") or []
    n72["widgets_values"] = [models[k] for k in NEW_KEYS] + old72_wv
    old72_wvn = n72.get("widgets_values_named") or {}
    new72_wvn = {k: models[k] for k in NEW_KEYS}
    new72_wvn.update(old72_wvn)
    n72["widgets_values_named"] = new72_wvn

    # --- 10. delete node 69, top-level links 85/99/100/101, model subgraph
    d["nodes"] = [n for n in d["nodes"] if n["id"] != NODE_MODEL_INSTANCE]
    deleted_top_links = {85, 99, 100, 101}
    d["links"] = [l for l in d["links"] if l[0] not in deleted_top_links]
    d["definitions"]["subgraphs"] = [s for s in sgs if s["id"] != MODEL_SUBGRAPH_ID]

    # --- write back -------------------------------------------------------
    out = json.dumps(d, ensure_ascii=False, indent=2) + "\n"
    path.write_text(out, encoding="utf-8")
    return {
        "path": str(path),
        "models": models,
        "new_link_ids": new_link_ids,
        "node72_wv": n72["widgets_values"],
    }


def main():
    # tests/surgery_builtin_loaders.py -> parents[0]=tests, parents[1]=plugin root
    plugin_root = Path(__file__).resolve().parents[1]  # custom_nodes/xiaoneng-director
    comfy_root = plugin_root.parents[1]                 # <ComfyUI root>
    targets = [
        plugin_root / "example_workflows" / "0.MiniMax H3导演台.json",
        comfy_root / "user" / "default" / "workflows" / "0.MiniMax H3导演台.json",
    ]
    for t in targets:
        info = _surgery_one(t)
        print(f"[OK] {info['path']}")
        print(f"     new link ids: {info['new_link_ids']}")
        print(f"     node72 widgets_values: {json.dumps(info['node72_wv'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()