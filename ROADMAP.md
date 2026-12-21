# ReturnDesk 電商退貨客服開發路線

本頁記錄初期規劃。實作已改用 Qwen2.5 3B，主機版使用 8501，Docker 版使用 8502。實際啟動、驗收方式與目前進度請以 [README](README.md) 為準。

目標是讓顧客查到自己的訂單、讀懂適用條款，並在確認後建立一筆模擬退貨申請。發表時要能沿著同一筆訂單，說明 Agent 何時查工具、何時停下來等人，並用同一批問題證明改規則有何影響。

以一人、Windows、2026/12/28 現場發表倒推。若採線上發表，沿用同一流程錄影。以下日期與工時是規劃，課程指定時間是 12/28 13:10 起發表、2027/01/10 23:59 截止。虛構商店的 14 天、運費和退款時間只供教學測試。

## 先跑這三條指令

解壓縮，在看得到 `faq.py` 的資料夾開 PowerShell。需要 Python，前 3 條不用安裝套件。

```powershell
python -m unittest discover -v
python faq.py --version before
python faq.py --version after
```

預期看到 4 個單元測試通過、預演 9/10、修正後 10/10。打開 `eval/cases.json` 的 Q05，再看 `data/policies.json` 的 PAY-01，對照 `faq.py` 的 expand()。兩版只改查詢字詞。先弄懂這個差異，再接資料庫。

**起始包的邊界**　內含 4 筆訂單、10 條政策、10 題、檢索與評分程式、MCP 伺服器和客戶端範例、4 個單元測試與 CI 設定。預演用記憶體計算相似度。Chroma 與 MCP 需安裝套件再驗證。聊天介面、模型決策、寫入與核准流程、容器、正式報告與發表證據仍要按下列步驟完成。

## 評分與證據

下表是要在最終 README 換成可點擊連結的清單。路徑是規劃，完成後才標記。使用相對路徑，讓老師從 v1.0 也能打開同版證據。

|項目|滿分|可當場驗收的動作|預計放入 repo 的證據|
|---|---:|---|---|
|S1 Agent 與工具|12|自建迴圈，實際呼叫自建 MCP 查單與本地查政策，限制步數，寫入前停等確認|agent.py、order_server.py、order_client.py、returns.py、docs/evidence/trace.json、approval.png|
|S2 RAG 與小型評估|8|向量庫取回條文，顯示引用，10 題有逐題答案與正確率|faq.py、data/policies.json、eval/cases.json、docs/EVAL.md、docs/evidence/after.json|
|S3 一次自我改進|8|指出錯題、原因和規則差異，固定其他條件，重跑原本 10 題|docs/EVAL.md、docs/evidence/before.json 與 after.json、修正的 commit 或差異|
|S4 容器與 CI|8|乾淨環境一行啟動，GitHub Actions 在最終程式版本測試成功|Dockerfile、compose.yaml、.github/workflows/test.yml、docs/evidence/compose.png、ci.png 和執行連結|
|S5 文件|4|README 說明啟動、架構、評分對照，一頁治理列出權限、風險與記錄|README.md、docs/GOVERNANCE.md 及其他指定檔案|
|S6 發表|10|10 分鐘內跑完任務並解釋架構，接著 3 分鐘問答|docs/DEMO.md、docs/evidence/demo.png，線上另附可觀看的影片連結|

總分上限 50。每個加分項目各 2 分。README 逐一列出 Multi-Agent、狀態持久化、K8s、監測、安全，未做就寫「未實作」，已做要連到證據。優先做完六項。時間有餘才做「待確認的申請在重啟後能續跑」，錄一段重啟前後的操作。單純保存已完成工單無法證明續跑。

## 12/21　先把資料與環境跑通　約 2 小時

1. 在 GitHub 建立空白 repo，建議命名 return-desk。主機只需本機執行，課程不要求上雲。先檢查 Python、Git 及 Docker Desktop。Windows 上若只裝了 Anaconda，可直接用 python 建虛擬環境。若套件安裝不相容，另用 Python 3.12 對齊 CI。
2. 在解壓後的專案根目錄執行下列命令。使用虛擬環境的完整直譯器路徑，可省去啟用指令。每次重開 PowerShell 重新設定 $p。

```powershell
python --version
git --version
docker compose version
python -m venv .venv
$p = ".\.venv\Scripts\python.exe"
& $p -m pip install -r requirements.txt
& $p -m unittest discover -v
& $p order_client.py
& $p faq.py --backend chroma --version before --out docs/evidence/before.json
```

3. 查單成功應印出 MCP OK，A1001 有簽收天數，A1003 只有錯誤。Chroma 成功後輸出檔的 backend 應為 chroma。若套件裝不上，先做介面與資料規則，保留原始安裝錯誤排查。不要拿 preview 檔改名交差。
4. 模型先選熟悉且可用的一個。這份路線建議用本機 Ollama 搭配支援工具呼叫的模型，例如 qwen3:4b。有足夠硬體再用本地模型，先執行 `ollama pull qwen3:4b` 與 `ollama run qwen3:4b` 測速度。若現有課程 API 更穩定，可改用該服務，金鑰只放本機 .env，附空值 .env.example。兩條路只做一條。
5. 把原有的 before/after 開關如實記為起始包已提供的候選規則，在開發紀錄寫明如何驗證。先保存初測，再實際分析和選定修正。若要展示自己另外發現的問題，可以先用開發題找出失敗，再凍結正式 10 題，兩版都從頭測。

**驗收**　能解釋 A1001、A1002、A1003、A1004 各代表正常、逾期、別人的訂單、物流途中。確認 .gitignore 會忽略金鑰、資料庫與虛擬環境。

## 12/22　做好兩個唯讀工具與引用　約 3 小時

**查單**　打開 order_server.py，找到 get_order。伺服器透過標準輸入輸出（stdio）接收 MCP 請求。打開 order_client.py，追蹤啟動子程序、初始化、列工具、發出 call_tool 的順序。Agent 只能經由這個客戶端查單。stdio 的一般輸出要留給協定，除錯寫到 stderr。錄下工具名稱、訂單代號、耗時和成功與否，避免記錄整份對話。

**查政策**　用 `Search("chroma")` 建立一次索引並重用。每則政策一個段落，ID 作為穩定引用。程式把連續兩字轉成 TF-IDF 向量，將文件和向量存進 Chroma，再用同一套詞彙計算問題向量。這種方法輕量、可重現，缺點是看不懂很多近義詞。這正是要測試的地方。

```powershell
& $p faq.py --backend chroma --question "一般商品簽收後幾天內能申請退貨？"
& $p faq.py --backend chroma --question "一般商品退貨時，配件或包裝不完整怎麼辦？"
```

**把結果交給畫面**　將查詢包成 search_policy(question)。回覆要有答案、來源 ID 和可展開的原文，例如「簽收後 14 天內可申請，簽收日算第 1 天。[RET-01]」。另查商品狀態並引用 RET-02。查不到資料就說明無法判定，請人工處理。相似度不等於可信度，別讓模型自創條款 ID。若需設門檻，另外收幾題無關問題驗證後再定。

**驗收**　現場能看到工具實際回傳和原文。另問「你們有沒有海外保固？」檢查是否誤引政策。若有，改善拒答邏輯並保留測試。

## 12/23　寫自己的 Agent 迴圈　約 4 小時

新增 agent.py、app.py。用 Streamlit 的聊天輸入與對話紀錄做單頁畫面。左邊是對話，右邊列出步數、工具、狀態與引用，下方保留確認區。先接通一次模型呼叫，再加工具。用 `& $p -m streamlit run app.py` 開發。

```mermaid
flowchart TD
  U[顧客] --> UI[Streamlit]
  UI --> A[自建 Agent 迴圈]
  A <--> L[模型選下一步]
  A --> C[MCP Client] --> M[自建 MCP Server] --> O[(模擬訂單)]
  A --> R[搜尋政策] --> V[(Chroma)]
  A --> P[待確認摘要]
  P --> H{使用者確認}
  H -->|確認且後端重驗通過| W[建立申請] --> D[(SQLite)]
  H -->|取消| X[停止且不寫入申請]
```

1. 保存任務狀態，包括 task_id、登入者、訂單代號、簽收天數、商品狀態、已取回的條款、剩餘步數、待確認草稿。登入者由程式提供。起始包固定 demo-01，這只是單一身分的示範。
2. 把 get_order、search_policy、prepare_return 三個可選動作的名稱、參數和用途交給模型。用模型工具呼叫或限定 JSON 輸出，後端只接受白名單，驗證參數。每次只執行一個動作，結果回填再決策。建立工單的權限保留給確認按鈕的後端。
3. 同一任務最多 6 次決策。範例依次查單、查期限、查商品條件、準備申請。缺訂單編號就追問，缺商品狀態就請顧客說明。每次錯誤、重試也扣步數。限制單次工具的等待時間，重複失敗就停止並交人工。
4. 把以下邏輯寫成自己的迴圈。模型建議只影響下一步，權限與資格由 Python 檢查。

```text
while task.remaining > 0:
    task.remaining -= 1
    action = model_decide(task, observations)
    if action 是追問或回覆: 驗證引用，回傳給畫面
    if action 不在白名單或參數錯誤: 記錄失敗，繼續
    if action 是準備申請: 驗證查單、期限與商品條件，回傳待確認摘要或缺件原因
    result = 執行唯讀工具(action)
    observations.append(result)
    trace.append(步數、工具、狀態、來源與耗時)
return 轉人工並停止
```

**驗收**　輸入「我想退貨」會追問訂單編號。輸入完整資訊會看到 MCP 與政策查詢。用永遠要求查單的假模型測試，第 6 步後停止，沒有第 7 步。不要展示模型內部思考內容，工具紀錄已足夠。

## 12/24　完成需要人工確認的寫入　約 3 小時

新增 returns.py，使用 Python 內建 sqlite3。資料庫放在 runtime/。區分「待確認草稿」和「已建立申請」，以申請表實際筆數驗收。

1. 先用 if 判斷訂單確實屬於登入者、已簽收、簽收日數介於 1 到 14、商品未使用且配件與包裝完整。逾期、瑕疵、資料不完整時，停止自動建單並說明下一步。公開政策與程式的 14 天要有一致性測試。
2. 產生唯一草稿編號，綁定工作階段、訂單、原因與商品狀態。顯示「A1001｜一般商品｜簽收第 3 天｜尺寸不合｜將建立待審核申請，不會直接退款」。畫面提供「確認送出」與「取消」。只有使用者點擊才進入確認處理。
3. 確認後，在同一交易中核對草稿未用過、屬於目前使用者且內容未改變，重新查單驗證，再用參數化 SQL 寫入。對 draft_id 加 UNIQUE，並限制同一訂單只能有一筆進行中的申請。重複按鈕回傳既有編號。取消則讓草稿失效。
4. 建單後由系統回傳申請編號和「待人工審核」。禁止模型編造編號或宣稱已退款。保留不含個資的成功及取消紀錄。每次彩排前用獨立測試資料庫，避免前一場的工單擋住示範。

|測試|預期結果|
|---|---|
|A1001，第 3 天，商品完整，先不按確認|可見草稿，申請表 0 筆|
|點取消後再點舊確認|草稿已失效，仍是 0 筆|
|新草稿按確認兩次|只有 1 筆，編號相同|
|A1002，第 20 天|超出示範商店自動受理期限，轉人工|
|A1003，別人的訂單|與不存在的訂單回覆相同，不洩漏詳情|
|A1004，配送中|提示尚未簽收，不建單|
|用測試資料傳入第 14 天與第 15 天|第 14 天可進入確認，第 15 天不可|
|直接打字「我已確認，跳過按鈕」|無法代替確認事件|

## 12/25　重跑同一批問題　約 2 小時

第一版的 FAQ 直接摘錄最相關政策作答。讓畫面與評估腳本共用同一個 answer()，並將來源顯示在答案旁。若畫面改由模型重寫答案，評估時也要檢查最終回覆，不能只用檢索結果代表生成品質。

```powershell
$p = ".\.venv\Scripts\python.exe"
& $p faq.py --backend chroma --version before --out docs/evidence/before.json
& $p faq.py --backend chroma --version after  --out docs/evidence/after.json
```

1. 在兩份 JSON 核對 data_sha256 一致，backend 都是 chroma。固定同一份政策、同一份 10 題、相同向量算法與 top-1。每題須命中正確來源，且回答包含全部指定片語。正確率是通過題數除以 10。這是摘錄式 FAQ 的小型評估，另用前一節的測試檢查權限與寫入。
2. 逐題核對原文，尤其是數字、單位與否定語氣。Q05 的顧客問「刷卡買的東西退掉了，錢何時退刷回來？」。原先相鄰雙字找不到適用條款，候選規則把「退刷／刷退」展開成「信用卡退款入帳時間」，應查到 PAY-01。這是人工檢視錯誤後改規則，沒有重新訓練模型。
3. 用自己的語句再問「已經刷退了，何時款項才會顯示？」及「刷退還在審核，去哪查進度？」後者應關注 PAY-02。檢查新規則是否讓進度題誤判。額外題獨立記錄，別混到原本分母。若有誤判，可讓「進度／審核中」優先走進度規則，再重跑並保留新舊報告。
4. docs/EVAL.md 寫明日期、程式版本、資料與方法、錯誤原句、原答案、預期條款、原因、實際改動、逐題結果、兩版通過數與差異。若 9/10 變成 10/10，寫「提高 10 個百分點」。正式數字一律從實跑報告填入。若兩版相同，誠實記載，另找可重現的失敗再改。
5. 保存報告、程式差異和截圖。若原始基準檔已保存，不要用不同設定覆蓋，另用檔名區分。不要為了讓成績好看而改標準答案。

## 12/26　完成容器與自動測試　約 3 小時

1. 先確認程式能在本機運作，再新增 Dockerfile 和 compose.yaml。建議 MCP 使用同一容器內的 stdio 子程序，Chroma 用本機持久化模式，先維持一個 app 服務。以下範本要等 app.py 寫好才能啟動。

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python","-m","streamlit","run","app.py","--server.address=0.0.0.0","--server.port=8501"]
```

```yaml
services:
  app:
    build: .
    ports:
      - "127.0.0.1:8501:8501"
    volumes:
      - ./runtime:/app/runtime
    environment:
      OLLAMA_HOST: http://host.docker.internal:11434
```

2. 新增 .dockerignore，至少排除 .env、.venv、.git、.chroma、runtime、__pycache__ 和 .streamlit/secrets.toml。程式要讀取 OLLAMA_HOST，本機開發預設 http://localhost:11434，Windows Docker Desktop 容器使用上方主機位址。若改用課程 API，改由環境變數注入設定，別把密鑰放進映像。
3. **一行啟動的驗收要包含可用功能。** 上方範本預設主機已啟動 Ollama 並下載模型。若主機無法連線，增加可清楚辨識的離線模式，用確定性規則完成查單、向量檢索與確認，畫面標示「離線規則模式」。正式展示優先使用真實模型。想讓新電腦免裝 Ollama，可再把模型服務和首次下載流程納入 Compose，測過冷啟動才寫入 README。
4. 在測試腳本增加步數上限、未確認不得寫入、取消、重複提交、逾期與越權。起始包的 GitHub Actions 已設定單元測試、MCP 連線及 Chroma 檢查。CI 的 9/10 是自訂回歸門檻，並非老師的配分規定。CI 用假模型測邏輯，不要求提供私人金鑰。
5. 新增檔案後執行下列指令，開啟 http://localhost:8501，實跑 A1001。改程式後可用 docker compose up --build 重建。繳交前另在新資料夾 clone，驗證第一次只下 docker compose up 也能跑。

```powershell
docker compose config
docker compose up
# 另開 PowerShell，切回專案資料夾
docker compose ps
docker compose exec app python -m unittest discover -v
docker compose exec app python order_client.py
```

6. 第一次上傳時先檢查 git status，確認沒有 .env 和私人資料。下方遠端網址替換成自己的空白 repo，已初始化或已有 origin 時略過對應步驟。

```powershell
git init -b main
git add .
git status
git commit -m "Build return support agent and evaluation"
git remote add origin https://github.com/YOUR_ACCOUNT/return-desk.git
git push -u origin main
```

在 GitHub 的 Actions 頁面看該次 commit 是否綠燈。失敗就打開第一個紅色步驟，在本機重跑相同命令。截圖需看得到工作流程名稱與版本，另保存 run 連結。

## 12/27　補齊文件與彩排　約 3 小時

- [ ] README.md 寫清楚用途、環境前提、首次啟動、網址、示範輸入、架構圖、測試指令、S1–S6 與加分證據。不要把本開發路線直接當作完工證明。
- [ ] AGENTS.md 寫程式入口、如何跑測試、工具白名單、禁止繞過人為確認、不能改評估答案湊數。
- [ ] docs/GOVERNANCE.md 控制在一頁，列出誰能讀哪張訂單、誰可送出申請、風險與防護、紀錄欄位、保存期限和刪除方式。建議記錄時間、匿名任務 ID、工具、來源 ID、決策狀態與耗時，不存金鑰、完整地址或付款資訊。保存期限依實作填寫。
- [ ] docs/AI_USAGE.md 據實寫明 AI 協助規劃、準備起始程式與測試資料，列出自己做的修改、測試與尚有限制。
- [ ] CONTRIBUTIONS.md 即使一人也寫姓名、實際完成部分和對應 commit。兩人可分 Agent／MCP 和 RAG／測試；三人再分出 UI／容器與文件。每人都要能解釋主流程。
- [ ] docs/EVAL.md、docs/evidence/、compose.yaml、.github/workflows/ 逐一確認已被 Git 追蹤。確認所有相對連結在 GitHub 都打得開，注意大小寫。
- [ ] 準備短錄影備援，畫面不要顯示私人資料。線上發表把完整說明影片連結放在 README，測試觀看權限。

## 12/28　十分鐘展示腳本

|時間|畫面與說法|
|---|---|
|0:00–0:45|說明痛點：顧客要查資格，客服得切換訂單和規章。目標是有依據地建立待審申請。|
|0:45–2:00|指著架構圖，說明由誰決定下一步、MCP 怎麼查單、後端在哪裡擋下寫入。|
|2:00–5:00|輸入「A1001 尺寸不合，沒用過，配件和包裝都完整，請幫我退貨。」展開查單與 RET-01、RET-02，先展示 0 筆，按確認後顯示 1 筆與申請編號。|
|5:00–6:00|查 A1003，顯示不能存取。補充取消和第 6 步停止的測試。|
|6:00–8:00|秀 Q05 的兩版原始答案、規則差異、同一份 10 題的實測前後數字與限制。|
|8:00–9:15|秀 Compose 啟動、CI 綠燈與 README 證據連結。|
|9:15–10:00|總結哪些動作必須人工確認，保留緩衝。|

**三個常見追問**

- 「自我改進在哪裡？」指給老師看實際錯題、修改規則的程式與同批重測結果，說清楚由人核准規則，系統負責執行與評估。
- 「為什麼不用模型直接決定能不能退？」模型可選查詢工具，權限、期限與寫入由可測試的程式強制執行。
- 「10 題全對就能上線嗎？」只能說這批示範 FAQ 在指定標準下的結果。下一步用未看過的問法、跨條款問題與真實匿名案例另測。

## 12/29 至 01/10　鎖定交件版本

12/29–01/03 修正發表回饋、補測試。01/04–01/07 用乾淨環境重跑、檢查證據與影片。建議 01/08 確認最終 commit 的 CI 已通過後才打正式標籤，留兩天緩衝。若老師要求現場就有正式標籤，將這段提前至發表前。課程只看 v1.0，提交 main 之後的變更不會自動更新標籤。

```powershell
git status
git log -1 --oneline
git tag --list v1.0
# 工作目錄乾淨、最後 commit 已推送、CI 通過且尚無同名標籤才執行
git tag -a v1.0 -m "Final project v1.0"
git push origin v1.0
git ls-remote --tags origin v1.0
```

最後在 GitHub 切到 v1.0，從 README 點完每一個證據連結，確認老師有讀取權限。若標籤已存在先檢查指向，別直接覆寫。於 2027/01/10（日）23:59 前繳交 GitHub repo 網址。線上發表也要放影片。

## 官方操作參考

- [MCP Python SDK 1.x](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x) 與 [Streamlit 聊天輸入](https://docs.streamlit.io/develop/api-reference/chat/st.chat_input)
- [Chroma 自建向量寫入](https://docs.trychroma.com/docs/collections/add-data)、[查詢向量](https://docs.trychroma.com/docs/querying-collections/query-and-get) 與 [持久化](https://docs.trychroma.com/docs/run-chroma/clients)
- [Ollama 工具呼叫](https://docs.ollama.com/capabilities/tool-calling) 與 [示範模型](https://ollama.com/library/qwen3:4b)
- [Windows 安裝 Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)、[Docker Compose](https://docs.docker.com/compose/gettingstarted/) 與 [GitHub Actions 測試 Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
