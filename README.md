# KeywordFind

多來源關鍵字情報平台 MVP。輸入關鍵字後，並行查詢技術社群、專業媒體與職缺來源，並分析內容熱度與技能關鍵字。

## 支援來源

- GitHub repositories
- Dev.to
- Stack Overflow
- YouTube（需 `YOUTUBE_API_KEY`）
- iThome 公開搜尋頁
- 104 人力銀行公開搜尋頁
- Medium 公開搜尋頁

來源可能受網站反爬蟲、登入或存取規則限制；API 回應會明確列出來源狀態與錯誤。

## 啟動

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

瀏覽器開啟 `http://127.0.0.1:8000`。

YouTube API 金鑰可寫入環境變數：

```powershell
$env:YOUTUBE_API_KEY = "..."
```

FastAPI 後端從 `YOUTUBE_API_KEY` 環境變數讀取金鑰。GitHub Pages 是純前端靜態網站，使用 YouTube 搜尋時金鑰會由瀏覽器直接送至 Google；請在 Google Cloud 將金鑰限制為 YouTube Data API v3，並設定網站 HTTP referrer 限制。不要把金鑰提交到 Git。

## 測試

```powershell
python -m pytest
```

## API

- `GET /api/search?q=vibe%20coding&sources=github,devto&limit=10`
- `GET /api/sources`
- `GET /api/health`

「內容熱度」是由可取得的發布日期統計，不是 Google Trends 或真實搜尋量。
