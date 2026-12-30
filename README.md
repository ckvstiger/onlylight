# 一盞照明公司官網與線上報修管理系統（商業行銷版・支援 GitHub Pages）

專為 **一盞照明公司**（經銷 **艾迪森光電股份有限公司** 節能平板燈）打造的商業行銷風格官方網站、合作客戶線上報修系統與內部管理後台。

本專案採用 **雙模式架構**，同時支援：
1. **GitHub Pages（`https://<username>.github.io/<repo>/`）純靜態發佈**：零後端依賴、全面相對路徑、完整客戶報修隔離與管理系統（含 JSON 備份/還原）。
2. **本機 Python + SQLite 伺服器模式**：執行 `python server.py` 或雙擊 `start.bat` 即自動切換至 SQLite 資料庫模式。

---

## 發佈至 GitHub Pages 步驟

本專案根目錄已直接放置 `index.html`、`client.html`、`admin.html`、`404.html`、`.nojekyll` 與 `assets/`，並附帶 GitHub Actions 工作流程 [deploy-pages.yml](.github/workflows/deploy-pages.yml)。

將專案推送到 GitHub 儲存庫的 `main` 分支後，擇一啟用即可：

### 方式 A：使用內建 GitHub Actions（推薦，只發佈純靜態前端檔案，不會暴露 `.xlsx` 或後端程式）
1. 進入 GitHub Repository → **Settings** → **Pages**
2. **Build and deployment** → **Source** 選擇 **GitHub Actions**
3. 推送到 `main` 分支（或至 **Actions** 手動觸發 `Deploy OneLight Website to GitHub Pages`）即可上線。

### 方式 B：從分支根目錄直接發佈
1. 進入 GitHub Repository → **Settings** → **Pages**
2. **Source** 選擇 **Deploy from a branch** → Branch 選 `main`、資料夾選 `/ (root)` → 點擊 **Save**。

---

## 本機啟動方式（選用）

```powershell
python server.py
```
或雙擊 `start.bat`，開啟：
- **公司官網**：`http://127.0.0.1:8000/`
- **客戶報修系統**：`http://127.0.0.1:8000/client.html`
- **管理後台**：`http://127.0.0.1:8000/admin.html`

> 亦可直接雙擊根目錄的 `index.html` 在瀏覽器中離線預覽。

---

## 帳號資訊

- **管理系統（`./admin.html`）**：帳號 `kmtiger` ／ 密碼 `km@iger`（靜態版使用 SHA-256 雜湊比對，不於前端明碼儲存密碼）。
- **客戶報修系統（`./client.html`）**：帳號與密碼皆為 `客戶名冊(台北).xlsx` 內各客戶的 **客戶編號**（例如 `C1381`、`C0032`、`C1438`），登入後嚴格隔離僅顯示該公司自己的報修狀態。
- **更新客戶名冊**：修改並關閉 `客戶名冊(台北).xlsx` 後執行 `python scripts/import_excel.py`，會同步更新 `data/clients_seed.json`、`assets/clients-data.js` 與 SQLite 資料庫，再推送至 GitHub 即可更新線上名冊。

## 業務聯絡窗口

- **業務負責人**：翁戰虎
- **LINE ID**：`kmtiger`
- **聯絡手機**：`0971-711-278`
