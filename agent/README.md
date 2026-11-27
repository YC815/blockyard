# AI 重建：可以接任何 agent

Blockyard 的「AI 重建」「讓 AI 修旗子」不綁特定廠牌。只要你的 agent 會跑 shell 指令、會改檔、看得懂圖片，就能用。

## 一輪怎麼跑

```
app 準備 ref/  →  規劃（1 個 agent）  →  家具／牆線（好幾個 agent 同時跑）  →  app 建模、出對照圖
                   寫主清單＋tasks.json        各寫自己的 parts/、props/           失敗就標紅
```

agent 交回後，app 不會直接相信「做完了」：它會自己跑 `scan game build`，算件數、出對照圖。

## 這裡的說明檔

| 檔 | 給誰 |
| --- | --- |
| `規劃.md` | 第一步：寫主清單、切任務 |
| `家具.md` | 還原一組家具 |
| `牆線.md` | 畫牆線 |
| `共用.md` | 每個人都要先讀：任務檔、路徑、座標、工具 |
| `清單欄位.md` | instances.json 每個欄位、常見問題 |

## 設定你的 agent

在 app 的「設定 → AI」選一個，或填自訂指令。`{prompt}` 會換成一句「讀 agent/<角色>.md，任務檔在 <路徑>」：

| agent | 指令 |
| --- | --- |
| Claude Code | `claude -p {prompt} --permission-mode acceptEdits` |
| Codex | `codex exec --full-auto {prompt}` |
| OpenCode | `opencode run {prompt}` |
| Gemini CLI | `gemini -y -p {prompt}` |
| Cursor | `cursor-agent -p --force {prompt}` |

**沒有命令列 agent？** 按「複製任務」，貼進任何聊天型 AI。app 會盯著空間資料夾，檔案一變就自動重建。
