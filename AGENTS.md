# ReturnDesk 開發指引

## 入口與測試

- 使用 Python 3.12 或 3.13，安裝 requirements.txt。從專案根目錄執行命令。Windows 可用 `.\.venv\Scripts\python.exe` 替代 `python`。
- `python -m streamlit run app.py` 啟動介面。`python agent.py "訂單 A1001 可以退貨嗎？"` 執行唯讀查詢。
- `python -m unittest discover -v` 驗證權限與交易邏輯。`python verify_stack.py` 使用替代決策器跑實際 MCP、Chroma、Streamlit 和 SQLite。需要本機模型時加 `--live`。
- 修改容器設定後使用 `python verify_docker.py --config-only`，再在可連線 Docker 的環境執行 `python verify_docker.py`。啟動方法與證據索引見 [README](README.md)。

## 變更時須保持的行為

1. 保留 agent.py 的工具白名單及六步上限。訂單查詢須經 order_client.py、order_server.py 及 orders.py 的身分檢查。
2. 僅允許網頁確認事件透過 returns.py 建單。不可將確認權限交給模型。測試須隔離日常工單資料庫。
3. 比較檢索版本時固定 data/policies.json、eval/cases.json 及判分標準，原始證據另存，不可更改預期答案以提高分數。
4. 不將 .env、金鑰、.venv、.chroma、runtime 或真實顧客資料納入版本庫。文件須區分實測、模擬與尚未執行的項目。
