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

## 測試

```powershell
python -m pytest
```

## API

- `GET /api/search?q=vibe%20coding&sources=github,devto&limit=10`
- `GET /api/sources`
- `GET /api/health`

「內容熱度」是由可取得的發布日期統計，不是 Google Trends 或真實搜尋量。
