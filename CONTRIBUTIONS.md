# ReturnDesk 個人專案分工

**姓名**　【ahsheng】

本專案由一人完成。本人選定電商退貨客服情境，負責試用模型、操作系統及驗收結果。

| 工作項目 | 本人負責的內容 | 可核對的紀錄 |
|---|---|---|
| 客服情境與模型選擇 | 測試 Qwen3 4B 的客服短答，回報反覆生成問題，改用 Qwen2.5 3B 測試短答與查單工具選擇。 | [模型試用說明](docs/AI_USAGE.md) |
| 查單與權限驗證 | 測試逾期訂單 A1002、無權存取的 A1003 和一般退貨政策問答，核對客服回覆。 | [逾期案例](docs/evidence/agent-A1002.json) · [權限案例](docs/evidence/agent-A1003.json) |
| 政策檢索與改進 | 使用相同 10 題執行兩版 Chroma 評估，核對 Q05 從未命中到引用 PAY-01 的差異。 | [前後比較](docs/EVAL.md) |
| 系統驗收 | 操作客服網頁、執行 Docker 建置及驗收程式，核對工具呼叫與人工確認的測試結果。 | [容器驗收](docs/evidence/docker-check.json) · [確認流程](docs/evidence/return-flow.json) |

## AI 工具協助範圍

使用 ChatGPT 與 Codex 協助規劃、產生程式碼、設計測試、排查問題及整理文件與截圖。詳細分工與驗證方式見 [AI 使用說明](docs/AI_USAGE.md)。
