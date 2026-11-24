# ETF Premium Alert Bot

以 TWSE MIS `all_etf.txt` 監控台灣 ETF 盤中預估折溢價，符合門檻時透過 Discord Webhook 通知。

## v1.0 預設規格

- 掃描：全市場 ETF (`mode: all`)
- 排程：GitHub Actions 每 5 分鐘（UTC cron）
- 交易時段：台北時間週一至週五 08:50–13:35；以資料日期/時間再驗證，非交易日或舊資料不告警
- 觸發：折溢價 >= +5%；折價 <= -5%
- 再通知：同 ETF、同方向，較上次成功通知再擴大 1.00 個百分點
- 狀態：`data/alert_state.json`，提交回 GitHub
- 通知：Discord Incoming Webhook

> GitHub Actions 排程可能延遲，不是即時報價服務。此工具只做監控，不會下單。TWSE MIS 預估折溢價可能受海外市場時差、成分股報價與匯率影響。

## 專案結構

```text
config/settings.yaml
config/watchlist.yaml
src/etf_alert/{config,twse_client,parser,event_engine,state_manager,notifier,market_hours,main}.py
tests/
data/alert_state.json
.github/workflows/etf-monitor.yml
```

## 安裝與本機執行

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
# 將 Discord Webhook URL 設為環境變數，不要提交真實 URL
export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
python -m etf_alert --dry-run
python -m etf_alert
pytest -q
```

## GitHub 部署

1. 建立 GitHub repository，將此專案內容推上預設分支（建議 `main`）。
2. Repository → Settings → Secrets and variables → Actions → Secrets，新增：
   - `DISCORD_WEBHOOK_URL`：Discord Channel 的 Incoming Webhook URL
3. 確認 Actions 已啟用。
4. 手動執行 `ETF Premium Monitor` workflow（`workflow_dispatch`）做 dry-run 或測試通知。
5. workflow 會在台灣時間週一至週五的監控時段內，每 5 分鐘啟動；程式另做交易時段與資料日期檢查。

### GitHub Actions 權限

Workflow 使用 `contents: write`，用於將 `data/alert_state.json` 寫回 repository。若組織政策禁止 workflow 寫入，需在 Repository Settings → Actions → General → Workflow permissions 開啟 Read and write permissions。

## 設定

`config/settings.yaml`：

- `premium_threshold`: 正溢價門檻（百分點）
- `discount_threshold`: 負折價門檻（負數）
- `realert_step`: 相較上次通知再擴大的百分點
- `max_data_age_minutes`: 資料最大允許年齡
- `market_open` / `market_close`: 台北時間掃描時段
- `dry_run`: 預設是否只列印、不送通知

`config/watchlist.yaml`：

```yaml
mode: all       # all 或 custom
symbols:
  - "009828"
```

切換 `mode: custom` 後只監控 `symbols`。

## 事件去重規則

每個 ETF 分開保存 `premium` 與 `discount` 狀態：

- 第一次達到 +5.00%：通知；下次門檻為「上次成功通知值 + 1.00%」。
- 第一次達到 -5.00%：通知；下次門檻為「上次成功通知值 - 1.00%」。
- 盤中回到 ±5% 以內，不會清除當日通知紀錄。
- 每個台北日首次執行時重置當日狀態。
- 若一次跳過多個門檻，只發一則，內容採當下最新值。

TWSE 抓取與 Discord 發送各最多重試 3 次（指數退避）。通知成功後立即更新並保存 `last_notified`，不是等所有 ETF 處理完才保存。若 Discord 發送失敗，該事件不會被標記為已通知，下一輪可重試。若 Discord 已收件但 workflow 在 GitHub commit 前中斷，仍存在極小重複通知風險；Webhook 與 Git commit 並非同一個交易，v1.0 無法提供 exactly-once 保證。

## 資料品質

- 優先使用 TWSE 回傳的 `g` 欄（預估折溢價百分比）。
- 同時用 `e`（市價）與 `f`（預估淨值）自行計算，差異超過 `0.05` 個百分點時標記異常並略過通知。
- 欄位缺失、價格/NAV 非正數、日期不是台北當日、資料過期都不通知。
- TWSE `all_etf.txt` 欄位依官方介接格式：`a` 代號、`b` 名稱、`e` 市價、`f` 預估淨值、`g` 預估折溢價、`i` 日期、`j` 時間。若官方端點格式變更，parser 需更新。

## 重要限制

- 目前以週一至週五與即時資料日期判斷，不內建台灣交易所休市日曆。休市日即使 workflow 啟動，也會因資料日期/時間過期而不通知。
- GitHub Actions 的 5 分鐘排程可能延遲或漏跑；不適合秒級監控。
- 第一次部署建議先用 `--dry-run` 跑 1–2 個交易日，檢查資料欄位與時間戳，再啟用正式通知。
