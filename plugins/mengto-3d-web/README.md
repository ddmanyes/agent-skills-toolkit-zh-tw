# MengTo 3D Web Showcase (`mengto-3d-web`)

可一鍵開關的 Antigravity Plugin，收錄來自 [MengTo/Skills](https://github.com/MengTo/Skills) 的三個電影級 Three.js 互動網站 Skills：

- `3d-floorplan-intro` — 1:1 建築平面圖濕墨顯影 → 摺紙黏土立體化 → PBR 掃描波 → 植物有機生長四幕進場
- `ink-brush-heading` — 乾筆書法母圖 + 光學 Alpha 零白邊去背（附 `scripts/extract_ink_alpha.py`）+ 三層字體配對
- `scroll-3d-scene-tour` — 原生滾動驅動多章節 3D 運鏡、日夜光影連續過渡、毛玻璃卡片與自由環視切換

> 放在 `plugins/` 而非 `skills/`，避免同步腳本將這三個領域專用 Skill 灌進所有客戶端的全域清單；平常可在 Antigravity Customizations 頁面一鍵 **Disable**，需要時再 **Enable**（免重啟即時生效）。

## 跨機部署方式

### macOS / Linux
```bash
git pull --ff-only
mkdir -p ~/.gemini/config/plugins
cp -R plugins/mengto-3d-web ~/.gemini/config/plugins/mengto-3d-web
```

### Windows (PowerShell)
```powershell
git pull --ff-only
New-Item -ItemType Directory -Force -Path "$HOME\.gemini\config\plugins" | Out-Null
Copy-Item -Path "plugins\mengto-3d-web" -Destination "$HOME\.gemini\config\plugins\mengto-3d-web" -Recurse -Force
```
