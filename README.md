# ETF Premium Alert Bot

以 TWSE MIS `all_etf.txt` 監控台灣 ETF 盤中預估折溢價，符合門檻時透過 Discord Webhook 通知。

## v1.0 預設規格

- 掃描：全市場 ETF (`mode: all`)
- 排程：本機 Mac launchd 每 5 分鐘（GitHub cron 實測一天只跑約 1 次，已停用）
- 交易時段：台北時間週一至週五 08:50–13:35；以資料日期/時間再驗證，非交易日或舊資料不告警
- 觸發：溢價 >= +2%；折價 <= -2%（`config/settings.yaml`）
- 再通知：同 ETF、同方向，較上次成功通知再擴大 0.5 個百分點
- 狀態：`~/Library/Application Support/etf-alert-bot/`（本機，不進 git）
- 通知：Discord Incoming Webhook

> GitHub Actions 排程可能延遲，不是即時報價服務。此工具只做監控，不會下單。TWSE MIS 預估折溢價可能受海外市場時差、成分股報價與匯率影響。

## 專案結構

```text
config/settings.yaml
config/watchlist.yaml
src/etf_alert/{config,twse_client,parser,event_engine,state_manager,notifier,market_hours,main}.py
tests/
scripts/run_scheduled.sh        # launchd 入口：Keychain 取 webhook → uv run
scripts/launchd/install.sh      # 安裝/移除/查看 5 分鐘排程
.github/workflows/ci.yml        # 只跑測試，不發 Discord
```

## 安裝與本機執行（uv）

```bash
uv sync --frozen
uv run pytest -q                                   # 單元 + 端到端測試
uv run python -m etf_alert --dry-run               # 真實時鐘、真實 TWSE，不發送
```

### 模擬時間（盤後/假日也能測）

```bash
uv run python -m etf_alert --dry-run \
  --config tests/fixtures/settings.allday.yaml \
  --now 2026-12-11T17:10:00+08:00 \
  --source-file tests/fixtures/twse_live_20261211.json \
  --state-dir /tmp/etf-state
```

- `--now`：假裝現在是某個時間（ISO 8601）
- `--source-file`：讀本地 TWSE 快照，不連網；拿掉就抓即時資料
- `--state-dir`：狀態檔資料夾，測試時指到暫存目錄

## 本機排程（launchd）

```bash
# 1. webhook 存進 Keychain（不進 git、不進 .env）
security add-generic-password -a etf-alert-bot -s discord-webhook -w
# 2. 安裝每 5 分鐘排程（先 --dry-run 觀察一天，再拿掉）
scripts/launchd/install.sh install --dry-run
scripts/launchd/install.sh status       # 狀態 + log 最後 5 行
scripts/launchd/install.sh uninstall
```

- `install` 會把目前 commit 的程式複製到 `~/Library/Application Support/etf-alert-bot/app` 再跑（launchd 讀不到 `~/Documents`）；改了程式要重跑 `install` 才會生效
- log：`~/Library/Logs/local.etf-alert-bot.log`
- Mac 要醒著（闔蓋請搭配 Amphetamine）；睡眠中錯過的輪次，醒來後只補跑一次
- 程式自己判斷交易時段，時段外的輪次只記一行 skip

## GitHub workflow（雲端或 Mac，同一份）

`.github/workflows/monitor.yml` 就是 bot 本體，步驟在任何 runner 上都一樣；**只用一個 repo 變數切換 runner**：

| `MONITOR_RUNNER`（Settings → Secrets and variables → Actions → Variables） | 跑在哪 |
|---|---|
| 不設，或 `ubuntu-latest` | GitHub 雲端 |
| `etf-mac` | 你的 Mac（self-hosted runner，標籤 `etf-mac`） |

- 觸發：外部 cron 服務每 5 分鐘呼叫 `workflow_dispatch`；GitHub 內建 cron 只當備援，要把變數 `MONITOR_SCHEDULE_BACKUP` 設成 `on` 才會跑
- 狀態：存在 Actions cache，換 runner 也不會重發；同一時間只跑一輪
- 手動執行（Actions → Monitor → Run workflow）的 `mode`：
  - `monitor`：正式
  - `dry-run`：不發送、不存狀態
  - `scenarios`：pytest + 10 情境，報告在 run summary 與 artifact
- 安全：monitor.yml 只能手動或排程觸發（PR/push 觸發不了，由測試守著）；ci.yml 固定在 GitHub 雲端跑

## CI

`.github/workflows/ci.yml`：push main / PR / 手動觸發時跑 `uv sync --frozen`、`pytest`、離線端到端 dry-run。CI 不碰 Discord webhook。

## 設定

`config/settings.yaml`：

- `premium_threshold`: 正溢價門檻（百分點）
- `discount_threshold`: 負折價門檻（負數）
- `realert_step`: 相較上次通知再擴大的百分點
- `max_data_age_minutes`: 資料最大允許年齡
- `market_open` / `market_close`: 台北時間掃描時段
- `dry_run`: 預設是否只列印、不送通知
- 每日狀態報告（今日無訊號）：收盤前 10 分鐘內的那一輪才發，且當天沒發過任何警示

`config/watchlist.yaml`：

```yaml
mode: all       # all 或 custom
symbols:
  - "009828"
```

切換 `mode: custom` 後只監控 `symbols`。

## 事件去重規則

每個 ETF 分開保存 `premium` 與 `discount` 狀態：

- 第一次達到 +2.00%：通知；下次門檻為「上次成功通知值 + 0.5%」。
- 第一次達到 -2.00%：通知；下次門檻為「上次成功通知值 - 0.5%」。
- 盤中回到 ±2% 以內，不會清除當日通知紀錄。
- 每個台北日首次執行時重置當日狀態。
- 若一次跳過多個門檻，只發一則，內容採當下最新值。

TWSE 抓取與 Discord 發送各最多重試 3 次（指數退避）。通知成功後立即更新並保存 `last_notified`，不是等所有 ETF 處理完才保存。若 Discord 發送失敗，該事件不會被標記為已通知，下一輪可重試。狀態存在本機檔案，每發一則就落盤；若 Discord 已收件但程式在寫檔前被中斷，仍有極小重複通知風險（無 exactly-once 保證）。

## 資料品質

- 優先使用 TWSE 回傳的 `g` 欄（預估折溢價百分比）。
- 同時用 `e`（市價）與 `f`（預估淨值）自行計算，差異超過 `0.05` 個百分點時標記異常並略過通知。
- 欄位缺失、價格/NAV 非正數、日期不是台北當日、資料過期都不通知。
- TWSE `all_etf.txt` 欄位依官方介接格式：`a` 代號、`b` 名稱、`e` 市價、`f` 預估淨值、`g` 預估折溢價、`i` 日期、`j` 時間。若官方端點格式變更，parser 需更新。

## 重要限制

- 目前以週一至週五與即時資料日期判斷，不內建台灣交易所休市日曆。休市日即使 workflow 啟動，也會因資料日期/時間過期而不通知。
- 本機排程依賴 Mac 醒著；不適合秒級監控。
- TWSE `all_etf.txt` 新格式把 ETF 依投信分成多組（`a1` 陣列，2026-12-11 為 25 組 366 檔），程式會全部讀取。
- 第一次部署建議先用 `--dry-run` 跑 1–2 個交易日，檢查資料欄位與時間戳，再啟用正式通知。

## 每日驗收按鈕（Discord → TickTick）

`worker/` 是一個 Cloudflare Worker（etf-ack）：

- 平日 13:40（台北）讀 #etf-premium 當天訊息，算出警示幾則、有沒有收盤前日報，貼一則「ETF 監控每日驗收」，附兩顆按鈕。
- **✅ 正確，打勾**：自動勾掉 TickTick「🤖 Agent 任務」裡當天的「ETF 監控正常執行」（只勾當天那一次，不會勾錯天）。
- **⚠️ 有問題**：只標記，不打勾。
- 只有設定的 Discord 使用者按了才有效；請求一律驗 Discord Ed25519 簽章。

```bash
cd worker && node --test                 # 單元測試（不連網）
worker/deploy.sh <app_id> <public_key> <owner_user_id>   # 部署＋設 secrets＋接 Discord（金鑰從 Keychain 讀）
```
