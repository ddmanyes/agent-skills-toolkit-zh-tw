---
name: project-architect
description: 當使用者要求開新專案、初始化專案或替既有專案補骨架時使用。用 agent-project-skeleton 建立 AGENTS.md 正本、歸檔規則與 SHA-256 執行血緣；Python 專案再以 uv 配置環境與 Ruff。適用程式、資料分析、寫作類專案。
allowed-tools: Terminal, Read, Write, Edit, Glob, Grep
---
# Project Architect

從需求推定專案類型：一般程式、資料分析／生資、寫作（小說、報告）。沿用使用者已指定的 Python 版本與依賴。只有資訊會改變初始化結果、而且無法推定時才詢問。

## 骨架來源

骨架正本是 `agent-project-skeleton` repo。依序找：環境變數 `AGENT_SKELETON_DIR`，再來是 `~/git-repos/agent-project-skeleton`。兩處都沒有時，經使用者同意後執行 `git clone https://github.com/ddmanyes/agent-project-skeleton.git ~/git-repos/agent-project-skeleton`；不可憑記憶自己重寫一份骨架。

骨架提供：

- `AGENTS.md` 是規則正本；`CLAUDE.md` 只有一行 `@AGENTS.md`。
- `.agents/skills/` 放專案 skill；Claude Code 經由 `.claude/skills` 連結讀取。
- `scripts/` 登記表與 `scripts/experiments/`。
- `tools/prov.py`：每次執行寫入 `outputs/<日期時間>_<task>/manifest.json`，提供 SHA-256 血緣、verify、trace、check。
- `docs/plans/`、`docs/decisions/`、`docs/worklog.md`、`docs/lessons.md`。
- `tests/test_layout.py` 歸檔護欄，以及 Claude Code 的 Stop hook。

Codex 與 Antigravity 直接讀 `AGENTS.md` 和 `.agents/skills/`。

## 流程

1. 確認目標目錄與既有檔案。既有專案只補這次要求的缺項；初始化前先保留會被替換的內容。
2. 程式與分析專案：執行 `python <骨架>/new_project.py <目標> --name <名稱>`；既有專案加 `--merge`，它只補缺的檔、不覆寫既有檔案。既有的 AGENTS.md／CLAUDE.md 由你對照 `template/AGENTS.md` 手動合併：規則併進 AGENTS.md，CLAUDE.md 最後只剩 `@AGENTS.md`。同一套規則不可複製成兩份。
3. 寫作專案：不用產生器。只建 `AGENTS.md`、`CLAUDE.md`（`@AGENTS.md`）、`docs/worklog.md`、`docs/lessons.md`、`docs/plans/`。AGENTS.md 章節為：適用順序、按任務讀取、文風與視角、成人與安全規則、章節格式、審稿流程、驗收。
4. Python 專案：依指定版本執行 `uv init --bare`（只建 `pyproject.toml`，不在根目錄產生 `main.py`）。沒有指定版本時，用環境相容的可用版本並記錄下來；不可把 3.12 和 latest 當成同一個承諾。先用 `uv add --dry-run` 檢查依賴；有衝突時先定位，並嘗試符合原需求的解法，必須改變版本承諾或範圍時回報。預檢成功後執行 `uv add` 寫入依賴與鎖檔，再 `uv sync`。Ruff 依專案慣例列為開發依賴，並配置適合專案的規則。
5. 目錄依實際需要建立：程式碼確實存在才建 `src/`，有設定檔才建 `config/`。分析專案加 `notebooks/`，原始資料放骨架的 `inputs/`，結果一律走 `outputs/` 加 prov.py，不另建 `results/`、`data/processed/`。scanpy、anndata、pandas、polars、seaborn、matplotlib 是分析用途候選，不是固定安裝清單。新增頂層項目時，同步加進 `tools/layout.json`。
6. 填 AGENTS.md：專案概要、實際可執行的安裝／測試／執行指令、專案特有的硬約束（附原因）。只寫從程式碼看不出來的事；不寫空泛原則，也不重複 README。
7. 多階段實作才建 `docs/plans/PLAN_<主題>.md`。初始化的選擇、依賴變更與驗證結果記在 `docs/worklog.md`，不加普遍的逐步日誌義務。

## 完成條件

- 環境與必要依賴可解析；Python 專案的 Ruff 與最小啟動檢查有結果。
- `python -m unittest discover -s tests` 通過，`python tools/prov.py check` 沒有警告（寫作專案略過）。
- AGENTS.md 已無未填的 `{{…}}`，或在回報中列出還沒填的項目。
- 未完成的條件明確說明。

用繁體中文交付目錄與指令。使用者已授權後續實作時直接接續，不強制轉進另一個 Skill。
