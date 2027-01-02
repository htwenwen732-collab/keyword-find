# GitHub Pages 密碼鎖設定

此功能會在目前瀏覽器分頁中驗證密碼，並在該分頁的 session 期間保持解鎖。它是前端便利鎖，不是伺服器端存取控制；網站原始碼和資料仍可被檢視，也可以繞過頁面鎖。請勿用它保護敏感資料。

## 設定步驟

1. 在本機執行 `python scripts/make_pages_password_hash.py`，依提示輸入至少 12 個字元的密碼。把輸出的雜湊值複製起來；不要把原始密碼或雜湊貼到程式碼、Issue 或聊天訊息。
2. 到 GitHub repository 的 **Settings → Secrets and variables → Actions → New repository secret**，建立名稱為 `PAGES_PASSWORD_HASH` 的 secret，值填入剛才產生的雜湊。
3. 到 **Settings → Pages → Build and deployment → Source**，選擇 **GitHub Actions**。
4. 將變更推送到 `main`，或在 **Actions** 手動執行 `Deploy password-locked GitHub Pages`。

部署工作流程會把雜湊注入 Pages 建置版本，原始密碼不會存進 repository。更換密碼時重新產生雜湊、更新 secret，再重新執行部署。
