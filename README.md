# ReturnDesk 電商退貨客服

顧客詢問「訂單 A1001 可以退貨嗎？」時，Qwen2.5 3B 會選擇工具查訂單和政策。系統列出適用條款，等顧客確認後才建立一張待審工單。身分固定為 demo-01，10 筆訂單和商店政策均為虛構，沒有真實退款功能。

**快速啟動**　在已開啟 Docker Desktop、Ollama 並備妥 `qwen2.5:3b` 的電腦上，於專案根目錄執行 `docker compose up`，開啟 [客服網站](http://127.0.0.1:8502)，點「示範模式」。首次安裝與替代啟動方式見下方「Docker 一行啟動」。

| 顧客尚未確認，工單 0 筆 | 顧客確認送出，工單 1 筆 |
|---|---|
| [![A1001 查單、兩條引用與申請摘要](docs/evidence/01-review.png)](docs/evidence/01-review.png) | [![A1001 工單已建立，等待人工審核](docs/evidence/02-ticket.png)](docs/evidence/02-ticket.png) |

## 課堂展示

1. 點右上角「示範模式」。每輪使用獨立的暫存工單資料庫，可在「重新示範」開新一輪。「新對話」只清空聊天紀錄。示範工單不會寫進一般模式。
2. 點「A1001 退貨申請」。右側的「範例」會切換為本次查詢，逐步顯示工具、耗時與回傳結果。展開「查看工具參數與回傳值」核對訂單狀態與條款。
3. 填寫原因和商品狀態，查看摘要。右側顯示「等待確認」且仍是 0 筆。確認送出後變成 1 筆，可到「我的申請」核對編號。若要取消，請在摘要中按「取消申請」。
4. 點「自我改進」比較 Q05 的查詢與答案。按「現場重測 10 題」以同一批題目跑兩版 Chroma，不會更動保存的證據。「切回保存結果」可回到原報告。
5. 回到客服對話，按「新對話」再選 A1003，展示拒絕存取與建單攔截。詳見 [十分鐘示範腳本](docs/DEMO.md)。
6. 按「新對話」並展開「更多示範訂單」。先點 A1007（簽收第 14 天），再開新對話點 A1008（第 15 天），對照退貨表單與逾期轉人工的差異。也可用 A1005、A1006、A1009 練習不同期限內的申請，或用 A1010 展示尚未簽收的情況。

Docker 映像內的程式不會隨本機檔案自動更新。若此前已建置舊版，執行 `docker compose up -d --build` 更新網頁，或用下方驗收程式重建並補上新版測試紀錄。原有 tickets 資料卷會保留。

## 評分與證據索引

| 項目 | 實作與驗收依據 |
|---|---|
| S1 Agent 與工具（12 分） | [六步上限](agent.py)、[自建 MCP](order_server.py)、[兩種工具的呼叫紀錄](docs/evidence/agent-A1001.json)、[人工確認與防重](docs/evidence/return-flow.json)、[越權攔截畫面](docs/evidence/03-access.png) |
| S2 RAG 與評估（8 分） | [向量檢索](faq.py)、[固定題庫](eval/cases.json)、[逐題答案與引用](docs/evidence/after.json)、[RET-01 和 RET-02 引用畫面](docs/evidence/01-review.png) |
| S3 一次自我改進（8 分） | [Q05 原因與規則](docs/EVAL.md)、[改進前 9/10](docs/evidence/before.json)、[改進後 10/10](docs/evidence/after.json)、[同題現場重測畫面](docs/evidence/04-eval.png) |
| S4 容器化與 CI（8 分） | [Compose](compose.yaml)、[Docker 驗收](docs/evidence/docker-check.json)、[本機重測](docs/evidence/local-check.json)、[Actions 設定](.github/workflows/test.yml)、[第 1 次 CI 通過](https://github.com/ahsheng159/return-desk/actions/runs/50769325829)、[步驟紀錄](docs/evidence/github-actions-1.json) |
| S5 文件（4 分） | 本頁的啟動指令與架構圖、[治理說明](docs/GOVERNANCE.md)、[AI 使用說明](docs/AI_USAGE.md)、[開發指引](AGENTS.md)、[個人分工](CONTRIBUTIONS.md) |
| S6 發表（10 分） | [十分鐘示範與問答](docs/DEMO.md)、[確認前](docs/evidence/01-review.png)、[確認後](docs/evidence/02-ticket.png)。實際發表或錄影待完成。 |

本次未申報 Multi-Agent、任務中斷續跑、K8s、Grafana／Langfuse 或安全掃描與紅隊測試加分。SQLite 保存工單，並未實作 Agent 中斷續跑。各項驗收範圍及交件前待辦見[交件檢查表](docs/RELEASE.md)。

## Docker 一行啟動

先開啟 Docker Desktop，確認使用 Linux 容器且引擎已啟動。預設重用主機 Ollama 的 `qwen2.5:3b`，首次安裝模型可執行 `ollama pull qwen2.5:3b`。在可看到 [compose.yaml](compose.yaml) 的專案根目錄執行：

```powershell
docker compose up
```

首次建置會下載 Python 映像和相依套件。開啟 [Docker 客服中心](http://127.0.0.1:8502)。一般本機版使用 8501，Docker 版使用 8502。兩者工單分開保存。結束時按 Ctrl+C，或另開終端機執行 `docker compose down`。保留 tickets 資料卷即可保留 Docker 工單。修改程式後請執行 `docker compose up --build`。

如果電腦沒有 Ollama 或容器連不到主機，使用下列替代指令。首次會額外下載 Ollama 映像及約 1.9 GB 的模型，之後重用 models 資料卷。此模式只在容器網路使用模型，無須將 Ollama 暴露到區域網路。

```powershell
docker compose -f compose.yaml -f compose.model.yaml up
```

## S4 本機驗收與自動測試

初版[容器驗收](docs/evidence/docker-check.json)使用 Windows Docker Desktop 和主機 Ollama，當時通過 17 項測試。擴充至 10 筆訂單後，[Windows 主機重測](docs/evidence/local-check.json)通過 21 項測試，另確認 Docker 網站回應 HTTP 200。兩次的測試環境與範圍不同。

最新版以測試決策器和真實 Qwen2.5 3B 各跑一次整合流程。兩輪的 Chroma 評估皆從 9/10 提高到 10/10，查看摘要、取消、確認、重複送出後的工單數依序為 0、0、1、1。GitHub Actions 執行結果須另外核對。

Windows 上已有 Python 虛擬環境時，可直接執行 [驗收程式](verify_docker.py)。程式會尋找 Docker Desktop 的安裝路徑，建置並在背景啟動網頁，檢查健康狀態，於容器內執行單元測試、MCP 與 Chroma 查詢及 Streamlit 確認流程，最後以真實模型重測。只有全部成功才寫入 `docs/evidence/docker-check.json`。測試用 SQLite 與日常工單隔離。

```powershell
.\.venv\Scripts\python.exe verify_docker.py
```

- 使用 `--config-only` 只驗證 Compose 設定。這無法證明容器已啟動。
- 使用 `--managed-model` 驗收含獨立 Ollama 的組合。若 Docker 版網頁開得起來但無法回答問題，先檢查主機的 `ollama list` 與 `ollama` 服務。
- 8502 已被使用時，可先設 `$env:RETURN_DESK_PORT = "8510"`，再執行指令並改用該連接埠。
- 可在沒有 Docker 的環境執行 `python verify_stack.py --live`，只測應用程式。開發環境須先完成下方安裝。
- [GitHub Actions](.github/workflows/test.yml) 設定在推送、PR 或手動觸發後建置 [容器](Dockerfile)，檢查 HTTP 服務並在容器內執行測試。CI 的 [整合測試](verify_stack.py) 以固定的工具選擇替代模型決策，仍實際執行 MCP、Chroma、Streamlit 和 SQLite。CI 不需要私人金鑰或下載模型。

首次推送的 [14e3061](https://github.com/ahsheng159/return-desk/commit/14e3061dd2071b64a22fcf86926bab62e876f294) 已通過 [ReturnDesk tests #1](https://github.com/ahsheng159/return-desk/actions/runs/50769325829)。兩份 Compose 設定、容器建置與啟動、HTTP 健康檢查、單元測試及模擬決策器整合測試均成功。可查看[本次執行摘要](docs/evidence/github-actions-1.json)，或從[所有測試紀錄](https://github.com/ahsheng159/return-desk/actions/workflows/test.yml)核對其他提交。

## 系統架構

```mermaid
flowchart LR
  UI[Streamlit 客服中心] --> A[Agent 最多 6 步]
  A <--> M[Ollama Qwen2.5 3B]
  A --> C[MCP Client] --> S[訂單 MCP Server] --> O[(模擬訂單)]
  A --> R[搜尋政策] --> V[(Chroma)]
  UI --> H{顧客確認}
  H -->|確認並重新驗證| T[退貨服務] --> D[(SQLite)]
  H -->|取消| X[草稿失效]
```

## 不使用 Docker 的本機啟動

在 Windows 啟動 Ollama，在專案根目錄開 PowerShell。首次設定執行以下三行，環境和模型已備妥時可跳過。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen2.5:3b
```

啟動網頁後開啟 [本機客服中心](http://127.0.0.1:8501)。若頁面已在運作，不需再執行。

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## S1 人工確認與工單

1. 點「A1001 退貨申請」，對照右側 MCP 查單及兩筆 Chroma 政策來源。
2. 選「尺寸不合」，確認商品未使用且配件與包裝完整，點「查看申請摘要」。此時只有草稿。
3. 按「取消申請」後可重新填寫。按「確認送出」才會建立待人工審核的模擬工單。從「我的申請」查看編號。每張訂單僅受理一次，不會進行實際退款。
4. 試查 A1002、A1004 或手動輸入「請查詢訂單 A1003 的配送狀態。」這些案例均不提供建單表單。

[退貨後端](returns.py) 將 15 分鐘內有效的草稿綁定到瀏覽器工作階段。確認時重查權限與期限，利用 SQLite 交易與唯一限制防止重複送出。模型只能提出查詢，無法代按確認。[防重與權限測試](test_returns.py) 及 [實機整合測試紀錄](docs/evidence/return-flow.json) 可供核對。

非容器版工單保存在本機 runtime/returns.sqlite3，容器版存於 tickets 資料卷。「新對話」會清空畫面對話並保留工單。如需使用全新資料庫彩排，請參考 [獨立示範環境](docs/DEMO.md)。

## 命令列查詢

命令列為唯讀。每次執行處理一個問題。省略問題時可在終端機輸入。加上 `--trace runtime/demo.json` 可另存紀錄，檔名須未被使用。

```powershell
.\.venv\Scripts\python.exe agent.py "訂單 A1001 可以退貨嗎？"
```

## S1 唯讀工具與執行紀錄

[Agent](agent.py) 依問題和現有結果限制可選工具，模型提出工具呼叫，程式驗證參數。每個服務請求最多 6 步，錯誤決策也計入。程式依查詢結果與商店規則組合回覆，無寫入權限。訂單狀態由 [MCP 客戶端](order_client.py) 透過 stdio 呼叫 [自建伺服器](order_server.py)，條款摘錄由 [Chroma 檢索](faq.py) 提供。

| 輸入 | 實機結果 | 執行紀錄 |
|---|---|---|
| 訂單 A1001 可以退貨嗎？ | 第 3 天，仍在期限內，須確認商品狀態 | [查單及兩條政策](docs/evidence/agent-A1001.json) |
| A1002 已經收到一陣子，可以退貨嗎？ | 第 20 天，逾期轉人工 | [逾期](docs/evidence/agent-A1002.json) |
| 請查詢訂單 A1003 的配送狀態。 | 拒絕查詢，未展示訂單內容 | [權限](docs/evidence/agent-A1003.json) |
| A1004 可以退貨嗎？ | 配送中，尚未簽收 | [配送中](docs/evidence/agent-A1004.json) |
| 一般商品簽收後幾天內能申請退貨？ | 直接引用 RET-01 | [一般問題](docs/evidence/agent-FAQ.json) |

## S2 與 S3 評估

[正式 Chroma 評估與規則比較](docs/EVAL.md) 包含相同 10 題的兩次結果與限制。以下指令供離線單元測試與記憶體檢索預演使用。單元測試以替身模擬模型和工具連線，實機證據另列於上表。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe faq.py --version before
.\.venv\Scripts\python.exe faq.py --version after
```
