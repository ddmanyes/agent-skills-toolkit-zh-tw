#!/usr/bin/env python3
"""
ComfyUI V3 autogrow-safe workflow runner for H3-Image-to-Splat (Stage 1 & Stage 2).

Preserves dot-separated ComfyUI V3 dynamic links (images.image_1..4,
ref_images.ref_image_0..3, ref_videos.ref_video_0) and VHS_VideoCombine dict
widget values so MiniMax-H3 never drops reference images or 3D camera guides.
"""
import argparse
import json
import os
import urllib.request

DEFAULT_COMFY = "http://127.0.0.1:8188"
DEFAULT_WF_DIR = r"I:\ComfyUI\user\default\workflows\H3-Image-to-Splat"


def get_json(base_url: str, path: str):
    with urllib.request.urlopen(f"{base_url}{path}", timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def post_json(base_url: str, path: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {body}") from e


def convert_ui_to_api(wf: dict, object_info: dict, load_image_override: str | None = None) -> dict:
    links = {lk[0]: [str(lk[1]), int(lk[2])] for lk in wf.get("links", [])}
    prompt = {}

    for node in wf.get("nodes", []):
        nid = str(node["id"])
        ctype = node.get("type", "")
        if ctype in ("Note", "Reroute", "MarkdownNote") or node.get("mode", 0) in (2, 4):
            continue
        if ctype not in object_info:
            raise RuntimeError(f"Unknown ComfyUI node type: {ctype} (id={nid})")

        linked_names = {
            inp["name"]: links[inp["link"]]
            for inp in node.get("inputs", [])
            if inp.get("link") is not None and inp["link"] in links
        }

        raw_wv = node.get("widgets_values", [])
        inputs = {}
        if isinstance(raw_wv, dict):
            for k, v in raw_wv.items():
                if k not in linked_names and k != "videopreview":
                    inputs[k] = v
            inputs.update(linked_names)
            prompt[nid] = {"class_type": ctype, "inputs": inputs}
            continue

        widget_vals = list(raw_wv)
        if ctype == "LoadImage" and load_image_override and widget_vals:
            widget_vals[0] = load_image_override

        input_spec = object_info[ctype].get("input", {})
        ordered_inputs = []
        for section in ("required", "optional"):
            for k, v in input_spec.get(section, {}).items():
                ordered_inputs.append((k, v))

        w_idx = 0
        for name, meta in ordered_inputs:
            if name in linked_names:
                inputs[name] = linked_names[name]
                ui_inp = next((x for x in node.get("inputs", []) if x.get("name") == name), None)
                if ui_inp and ui_inp.get("widget") is not None:
                    w_idx += 1
                    if isinstance(meta, list) and len(meta) > 1 and isinstance(meta[1], dict) and meta[1].get("control_after_generate"):
                        w_idx += 1
                continue

            is_widget, has_control = False, False
            if isinstance(meta, list) and meta:
                first = meta[0]
                opts = meta[1] if len(meta) > 1 and isinstance(meta[1], dict) else {}
                if isinstance(first, list) or first in ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"):
                    is_widget = True
                if (first == "INT" and name in ("seed", "noise_seed")) or opts.get("control_after_generate"):
                    has_control = True

            if is_widget and w_idx < len(widget_vals):
                val = widget_vals[w_idx]
                w_idx += 1
                if has_control and w_idx < len(widget_vals) and widget_vals[w_idx] in ("fixed", "randomize", "increment", "decrement"):
                    w_idx += 1
                inputs[name] = val

        # Preserve ComfyUI V3 autogrow dot-separated dynamic inputs
        for dyn_name, dyn_link in linked_names.items():
            if dyn_name not in inputs:
                inputs[dyn_name] = dyn_link

        prompt[nid] = {"class_type": ctype, "inputs": inputs}

    return prompt


def main():
    p = argparse.ArgumentParser(description="Queue H3-Image-to-Splat Stage 1 or Stage 2 safely via ComfyUI API.")
    p.add_argument("stage", choices=["stage1", "stage2"], help="Workflow stage to queue")
    p.add_argument("--comfy-url", default=DEFAULT_COMFY)
    p.add_argument("--wf-dir", default=DEFAULT_WF_DIR)
    p.add_argument("--image", help="Stage 1 input filename inside ComfyUI/input/")
    p.add_argument("--run-dir", help="Stage 2 fullsphere_* directory path from Stage 1")
    p.add_argument("--clean-void", help="Stage 2 clean_void_*.png filename inside ComfyUI/input/")
    args = p.parse_args()

    wf_name = "1_image_to_fullsphere_splat.json" if args.stage == "stage1" else "2_polish_splat_max_quality.json"
    with open(os.path.join(args.wf_dir, wf_name), encoding="utf-8") as f:
        wf = json.load(f)

    img_override = None
    if args.stage == "stage1":
        if not args.image:
            p.error("stage1 requires --image")
        img_override = args.image
    else:
        if not args.run_dir or not args.clean_void:
            p.error("stage2 requires --run-dir and --clean-void")
        img_override = args.clean_void
        for n in wf.get("nodes", []):
            if n.get("id") == 2 and n.get("type") == "PrimitiveString":
                n["widgets_values"] = [args.run_dir]

    oi = get_json(args.comfy_url, "/object_info")
    prompt = convert_ui_to_api(wf, oi, load_image_override=img_override)
    res = post_json(args.comfy_url, "/prompt", {"prompt": prompt, "client_id": f"h3-{args.stage}"})
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
