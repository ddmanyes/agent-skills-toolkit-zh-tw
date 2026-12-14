---
name: h3-character-3dgs
description: >-
  Generate full-sphere (-45° to +83°), close-up-sharp 3D Gaussian Splatting (.ply) characters from a single photo using ComfyUI H3-Image-to-Splat (Stage 1 + Stage 2 2MP face polish) and integrate them into Three.js scenes with Spark.js (SparkRenderer, millimeter scale calibration, diurnal recolor lighting fusion, and contact shadows). Use when the user asks to turn a character image into a 3DGS splat, run H3-Image-to-Splat in ComfyUI, fix Windows gsplat compilation, or embed a 3DGS character into a Three.js scene.
---

# H3 Character 3DGS (Image → Full-Sphere Splat → Three.js)

Turn one character portrait into a 360° 3D Gaussian Splat (`.ply`) in ComfyUI (`H3-Image-to-Splat`), then integrate it into Three.js with Spark.js.

## Reference Modules & Scripts

| Need | Resource |
| :--- | :--- |
| Windows CUDA 13.x / MSVC `/Zc:preprocessor` `gsplat` build fix, direct `.pyd` fast-load, and Three.js + Spark.js 2.x integration code | [windows-and-threejs.md](references/windows-and-threejs.md) |
| Executable ComfyUI V3 `autogrow`-safe workflow runner for Stage 1 and Stage 2 | [queue_h3_splat.py](scripts/queue_h3_splat.py) |

## End-to-End Workflow

1. **Prepare a clean full-body reference image**
   - Frame the subject head-to-toe with comfortable margins against a **uniform neutral mid-grey backdrop (`#969696`)** under soft, even, shadowless studio lighting.
   - Avoid props blocking the body, strong directional floor shadows, borders, or watermarks.
   - Copy the reference image into `<ComfyUI>/input/`.

2. **Preflight ComfyUI & Windows `gsplat` cache**
   - Verify ComfyUI is running with Dynamic VRAM enabled (on 24 GB GPUs like RTX 4090, keep `--lowvram` and **never** pass `--disable-dynamic-vram`).
   - Confirm required custom nodes are installed: `ComfyUI-H3-Splat`, `ComfyUI-H3-RelayHires`, `ComfyUI-H3-FastDerope`, `ComfyUI-VideoHelperSuite`.
   - On Windows with CUDA 13.x + MSVC 18+, follow [windows-and-threejs.md](references/windows-and-threejs.md) to pre-compile `gsplat_cuda.pyd` once into `ComfyUI-H3-Splat/torch_ext/gsplat_cuda/` and enable direct `importlib` loading so ComfyUI never stalls looking for `cl.exe` or `ninja`.

3. **Run Stage 1 (`1_image_to_fullsphere_splat.json`) via V3-safe API queue**
   - **CRITICAL:** `H3-Image-to-Splat` v2 workflows use ComfyUI V3 `autogrow` dot-separated dynamic inputs (`images.image_1..4`, `ref_images.ref_image_0..3`, `ref_videos.ref_video_0`). Standard UI-to-API converters drop these links, causing MiniMax-H3 to ignore the reference photo!
   - Always queue through [queue_h3_splat.py](scripts/queue_h3_splat.py):
     ```bash
     python scripts/queue_h3_splat.py stage1 --image my_char.jpg
     ```
   - Stage 1 outputs `coarse_proxy_*` (6k steps, ~17 MB) and `fullsphere_*` (4 rings, 30k steps, ~33 MB, ~32 dB train PSNR).

4. **Mandatory Stage A Quality Review (Before Stage 2 or Web Integration)**
   - Visually inspect `<run_dir>/v_pose/views_grid.png` and `<run_dir>/v_pose/crops.png`.
   - Verify: (a) the subject matches the reference image across all 360° + overhead + low angles, (b) zero fragmented soup or duplicate limbs, (c) held-out PSNR >= 20 dB (typical good fullsphere: 23–25 dB).
   - **Never proceed to Stage 2 or Three.js if `views_grid.png` fails review.**

5. **Run Stage 2 (`2_polish_splat_max_quality.json`) for Close-Up Face Sharpness**
   - Stage 1 `coarse_proxy` or base `fullsphere` is soft when viewed close-up on the face. Stage 2 renders 5 rings (including `ring5: close-up head+hands orbit`), runs 2 MP `H3RelayHires` consistency redraw, re-mattes with BiRefNet, and fine-tunes to **650k MCMC Gaussians** (`v_polished/splat_upright.ply`).
   - **Requirement:** `run_dir` MUST be a 4-ring `fullsphere_*` directory (not single-ring `coarse_proxy_*`), and `--clean-void` must be the matching `clean_void_*.png` copied into `<ComfyUI>/input/`.
     ```bash
     python scripts/queue_h3_splat.py stage2 \
       --run-dir "I:\ComfyUI\output\h3splat\fullsphere_..." \
       --clean-void clean_void_00004_.png
     ```
   - Visually inspect `v_polished/crops.png` to confirm sharp facial features, hair strands, and clean silhouette.

6. **Integrate into Three.js with Spark.js 2.x**
   - Follow [windows-and-threejs.md](references/windows-and-threejs.md):
     - Register `new SparkRenderer({ renderer })` on `scene` (**mandatory when using `EffectComposer`**; otherwise `SplatMesh` renders blank!).
     - Measure exact opaque-core bounding box (`p1..p99`) of `splat_upright.ply` to compute millimeter-accurate `scale = targetHeightMeters / extentY` and feet-to-floor offset.
     - Set `rotation.x = Math.PI` (`Flip Y`) for OpenCV-convention `.ply` exports.
     - Sync `splatMesh.recolor` inside `applyMoodBlend()` so the baked 3DGS colors match Afternoon, Sunset, Night, Storm, and Sunrise lighting.
     - Anchor a soft radial contact shadow disc directly beneath the character's feet.
   - Visually verify in headless Chrome across bright daylight, dark night, and close-up face views.
