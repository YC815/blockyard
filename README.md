<div align="center">

# Blockyard 方塊校園

**拿相機走一圈，把真實的校園變成可以走進去的遊戲場景。**

macOS · Orbbec Gemini 336L · 任何 AI agent（Claude Code、Codex、OpenCode、Gemini CLI、Cursor…）

![Blockyard 主畫面](docs/img/home.jpg)

</div>

## 它做什麼

```mermaid
flowchart LR
  A["① 錄影<br/>拿相機走一圈"] --> B["② 量尺寸<br/>自動算出格局"]
  B --> C["③ AI 重建<br/>方塊牆＋家具"]
  C --> D["④ 走一圈<br/>看到不對就插旗"]
  D -->|AI 照旗子修| C
  D --> E["⑤ 輸出<br/>導覽影片、Roblox"]
```

- **掃描只當量尺**：錄影算出牆在哪、家具多大，再重建成乾淨的方塊模型，不是糊糊的掃描網格。
- **AI 不綁廠商**：重建的任務寫成一般的 markdown，換哪個 agent 都能接，在設定裡選就好。
- **不會寫程式也能用**：每個空間只亮一顆該按的按鈕。

![走進去看](docs/img/walk.jpg)

## 三步開始

1. 下載這個資料夾，雙擊 **`開始.command`**。第一次會裝好需要的東西，做出 `Blockyard.app`。
2. 打開後按右上角 **⋮ → 設定**，照「環境檢查」把紅色的補齊，選一個你有的 AI。
3. 接上相機，按左下 **錄新空間**。剩下的會自動排。

沒有相機？按 **手畫空間**，畫牆、門、桌椅也能建成場景。

## 說明文件

| 想做的事 | 看這份 |
| --- | --- |
| 一步步怎麼用 | [使用說明](docs/使用說明.md) |
| 怎麼拍才拍得好 | [拍攝訣竅](docs/拍攝訣竅.md) |
| 換別的 AI、自己寫 agent | [agent/README.md](agent/README.md) |
| 資料夾裡每個檔案是什麼 | [資料結構](docs/資料結構.md) |
| 為什麼這樣做、指令列、限制 | [技術細節](docs/技術細節.md) |

## 需要什麼

- Apple Silicon 的 Mac，剩 50 GB 以上空間
- Orbbec Gemini 336L（錄影用；手畫不用）
- 一個 AI agent 的命令列工具（AI 重建用）
- [uv](https://docs.astral.sh/uv/) 和 [pnpm](https://pnpm.io/)：`開始.command` 用它們裝其餘套件
- 其他（RTAB-Map、Blender、ffmpeg）在設定的「環境檢查」都有一行補法

## 隱私

沒有自動打碼。挑沒有人的時候拍，公開前先取得學校同意。
