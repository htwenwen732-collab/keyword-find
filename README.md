# KeywordFind

多來源關鍵字情報平台 MVP。輸入關鍵字後，並行查詢技術社群、專業媒體與職缺來源，並分析內容熱度與技能關鍵字。

## 支援來源

- Google 搜尋（後端透過 Google News RSS 關鍵字搜尋；靜態版提供官方 Google 搜尋快速卡片與連結）
- GitHub repositories
- Dev.to
- Stack Overflow
- 維基百科（繁中）（MediaWiki API，`variant=zh-tw`；靜態版亦支援直接搜尋）
- 聯合新聞網（Google News RSS 關鍵字搜尋，限定 udn.com）
- 科技報橘公開搜尋頁
- iT 邦幫忙 公開搜尋頁
- Dcard（Google News RSS 搜尋並限定 dcard.tw）
- 1111人力銀行 公開搜尋頁
- 104 人力銀行公開搜尋頁
- Cake 公開搜尋頁
- Medium 公開搜尋頁

快速搜尋連結（無需 API Key）：

- Google 搜尋（`https://www.google.com/search?q=<關鍵字>`）
- YouTube（`https://www.youtube.com/results?search_query=<關鍵字>`）
- 聯合新聞網（Google News RSS 搜尋並限定 udn.com）、科技報橘與 Dcard 快速搜尋

來源可能受網站反爬蟲、登入或存取規則限制；API 回應會明確列出來源狀態與錯誤。GitHub Pages 靜態版會直接搜尋 GitHub、Dev.to、Stack Overflow 與維基百科（繁中），YouTube 與台灣繁體中文／外部網站則提供官方搜尋快速連結。

## 啟動

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

瀏覽器開啟 `http://127.0.0.1:8000`。

目前所有來源皆無需 API 金鑰；YouTube 以官方快速搜尋連結開啟，不會呼叫 YouTube Data API。

## 後端登入保護（選用）

若希望未登入無法存取網站與 API，且下載 `CODE.ZIP` / 公開原始碼不會暴露帳號密碼，請透過環境變數啟用 FastAPI 後端登入驗證（`.env` 已列入 `.gitignore`）：

1. 產生密碼雜湊（`scrypt`）與 Session 簽章金鑰：

```powershell
python -m app.auth
```

2. 將輸出的環境變數填入本機 `.env` 或部署平台（Render / Railway / Fly.io 等）的 Environment Variables：

- `AUTH_ENABLED=true`
- `AUTH_USERNAME=<你的帳號>`
- `AUTH_PASSWORD_HASH=<由 python -m app.auth 產生>`
- `AUTH_SESSION_SECRET=<由 python -m app.auth 產生>`
- `AUTH_COOKIE_SECURE=true`（HTTPS 環境建議設定；留空會自動判斷）

啟用後，`/`、`/api/sources` 與 `/api/search` 都會受到 `HttpOnly` 簽章 Session Cookie 保護；`/api/health` 維持公開以供健康檢查。

## 測試

```powershell
python -m pytest
```

## API

- `GET /api/search?q=vibe%20coding&sources=github,devto&limit=10`
- `GET /api/sources`
- `GET /api/health`

「內容熱度」是由可取得的發布日期統計，不是 Google Trends 或真實搜尋量。
