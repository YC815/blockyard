---
name: game-rebuild
description: 從掃描錄影重建「遊戲版」模型、或照使用者插旗的回報修正。使用者說「做遊戲版」「重建成遊戲模型」「還原物件／家具」「遊戲版的牆不對」「處理回報」「我插旗了」時使用。
---

# 遊戲版重建

流程與說明不綁 Claude，全部在 `agent/`（先讀 `agent/README.md`）。

- 平常讓使用者在 Blockyard 按「AI 重建」「讓 AI 修旗子」：app 會切任務、平行叫 agent、建模驗收。
- 在對話裡直接做時，照同一套：
  1. 依 `agent/規劃.md` 寫主清單與 `tasks.json`。
  2. 每份任務派一個 subagent，brief 是「讀 `agent/<家具|牆線>.md`，任務：<該份 JSON＋repo、seg、sp、props、prefix、report 路徑>」。
  3. 交回後 `scan/.venv/bin/scan game build <段或場景> --instances $SP/instances.json --out $SP/模型`，再跑 `compare.py` 看對照圖，傳給使用者。
- 只 `git add` 確認過的 `props/<檔>.py`；commit 不 push。
