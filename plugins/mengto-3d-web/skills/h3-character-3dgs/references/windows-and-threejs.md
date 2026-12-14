# Windows `gsplat` Fixes & Three.js Spark.js 2.x Integration

## 1. Windows CUDA 13.x + MSVC 18+ `gsplat` Compilation & Direct `.pyd` Fast-Load

### Problem 1: CCCL Traditional Preprocessor Error (`C1189`)
CUDA 13.2 headers reject MSVC's default traditional preprocessor when compiling `ComfyUI-H3-Splat/lib/gsplat/cuda/_backend.py`.

Patch `extra_cflags` and `extra_cuda_cflags` in `ComfyUI-H3-Splat/lib/gsplat/cuda/_backend.py`:

```python
if os.name == "nt":
    extra_cflags = ["/O2" if not FAST_COMPILE else "/Od", "/Zc:preprocessor", "/DCCCL_IGNORE_MSVC_TRADITIONAL_PREPROCESSOR_WARNING"]
    extra_cuda_cflags = [opt_level, "-Xcompiler", "/Zc:preprocessor", "-DCCCL_IGNORE_MSVC_TRADITIONAL_PREPROCESSOR_WARNING"]
```

### Problem 2: ComfyUI Subprocess Missing `cl.exe` / `ninja`
`ComfyUI-H3-Splat` sets `TORCH_EXTENSIONS_DIR = <node_dir>/torch_ext`. Pre-compile once inside `vcvars64.bat`, copy the resulting `gsplat_cuda.pyd` into `<node_dir>/torch_ext/gsplat_cuda/`, and add a direct `.pyd` fast-path in `_backend.py` before calling `load_extension`:

```python
pyd_path = os.path.join(build_dir, f"{name}.pyd")
if os.name == "nt" and os.path.exists(pyd_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, pyd_path)
    _C = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(_C)
```

After this one-time setup, `gsplat_cuda.pyd` loads in `< 0.02s` with zero compiler or `ninja` dependency.

---

## 2. Exact Bounding-Box Scale Calibration

Before guessing `scale` or `position.y` in Three.js, measure the opaque core (`opacity logit > 0`) of `splat_upright.ply`:

```python
import numpy as np

with open(ply_path, "rb") as f:
    props, n_verts = [], 0
    while True:
        line = f.readline().decode("ascii").strip()
        if line.startswith("element vertex"): n_verts = int(line.split()[-1])
        elif line.startswith("property float"): props.append(line.split()[-1])
        elif line == "end_header": break
    data = np.frombuffer(f.read(n_verts * len(props) * 4), dtype=np.float32).reshape(n_verts, len(props))

core = data[data[:, props.index("opacity")] > 0.0, :3]
p1, p99 = np.percentile(core, 1, axis=0), np.percentile(core, 99, axis=0)
height_raw = p99[1] - p1[1]
scale = 1.62 / height_raw  # target 1.62 m standing height
```

---

## 3. Three.js + `@sparkjsdev/spark` 2.4+ Integration Pattern

> **CRITICAL:** `@sparkjsdev/spark@2.4.0` requires `three >= 0.180.0`. When rendering through Three.js `EffectComposer` (e.g., with `UnrealBloomPass`), you **MUST** instantiate `new SparkRenderer({ renderer })` and add it to `scene` — otherwise `SplatMesh` loads cleanly in memory but renders invisible!

```js
const { SplatMesh, SparkRenderer } = await import('@sparkjsdev/spark');
// Tighter blurAmount (0.12 vs default 0.30) keeps close-up eyes/hair crisp
const sparkRenderer = new SparkRenderer({ renderer, blurAmount: 0.12, maxStdDev: Math.sqrt(5) });
scene.add(sparkRenderer);

const splatAnchor = new THREE.Group();
splatAnchor.position.set(-0.38, 1.18, -0.15);
scene.add(splatAnchor);

const mesh = new SplatMesh({ url: 'assets/kyoto_kimono.ply' });
splatAnchor.add(mesh);
await mesh.initialized;

mesh.scale.setScalar(2.93);
mesh.rotation.set(Math.PI, THREE.MathUtils.degToRad(-16), 0); // Flip Y for OpenCV PLY
```

### Close-Up Sharpness & `EffectComposer` Guardrails
- **Do NOT pass an MSAA `WebGLRenderTarget({ samples: 4 })` into `EffectComposer`** when using `SparkRenderer` — multisampled composer targets can conflict with Spark.js rendering on Windows/ANGLE; use standard `new EffectComposer(renderer)` with `renderer.setPixelRatio(Math.min(devicePixelRatio, 2.0))`.
- **Raise `UnrealBloomPass` threshold to `>= 0.96–0.98`** so bright skin highlights on the character's face never trigger soft bloom haloing.
- **Place any CAS sharpening `ShaderPass` strictly AFTER `OutputPass`** (in clamped `[0, 1]` sRGB LDR space — running CAS before `OutputPass` on HDR values `> 1.0` causes `1.0 - max` to go negative and corrupt bright pixels).

### Diurnal Mood Lighting Fusion (`recolor`)
Because 3DGS colors are baked from studio lighting, sync `mesh.recolor` inside `applyMoodBlend(moodA, moodB, u)`:
- **Afternoon:** `#fffaf0`
- **Sunset:** `#ffd2ad`
- **Night (near warm interior lantern):** `#b8b0c0`
- **Storm:** `#91a2b0`
- **Sunrise:** `#ffe2d1`

### Ground Contact Shadow
Attach a radial-gradient dark-umber `PlaneGeometry` (`depthWrite: false`, `rotation.x = -Math.PI / 2`) at `y = -(feetOffset * scale)` inside `splatAnchor` so the character feels physically grounded on tatami, wood, or stone.
