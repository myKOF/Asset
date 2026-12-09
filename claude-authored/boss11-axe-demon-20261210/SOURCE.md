# 炎斧魔王 BOSS11 首套材質

- 來源：`sources/BOSS11.glb` 是使用者提供的角色模型（沒有骨架與動作，2026-12-09 由桌面交付）。
- 自製：雙刃長斧、骨架綁定，以及 Walk、Attack1、Attack2、Attack3、Die 五段動作，都由 Claude 在 Blender 5.2 中以腳本製作，沒有使用第三方素材。
- 雙刃長斧以 `tools/axe.py` 程序化建模，貼圖由腳本產生，輸出到 `exports/axe/`。
- 五段動作與綁定用 `tools/build.py` 製作，輸出 `exports/boss11.glb`、可編輯的 `exports/boss11.blend` 及動作參數 `exports/params.json`。
- 頭像 `exports/boss11_axe_demon.png` 由 `tools/portrait.py` 從成品的 Walk 第 0 格算繪，1080×1080 透明底，半身、3/4 側。

## 重建

```
blender -b --factory-startup --python-exit-code 1 -P tools/axe.py -- exports/axe
blender -b --factory-startup --python-exit-code 1 -P tools/build.py -- sources/BOSS11.glb <輸出資料夾> exports/axe/BOSS11_Axe.glb
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss11.glb exports/boss11_axe_demon.png
```

`BOSS11_ONLY=<動作名>` 只重烤該段動作（加上 Walk）。`render.py`、`gif.py` 產生檢查用畫面與半速 GIF；`search_axe.py` 是死亡動作中斧頭掉落軌跡的搜尋工具。

## 遊戲中的位置

封魔塔第 11 隻 BOSS，NPC 表 `tower_boss_11`（第 11／61／111 層），模型 `images/models/npc3d/boss11.glb`，頭像 `images/sprites/boss/boss11_axe_demon.png`。

遊戲端用 `node tools/boss11/export.cjs --apply` 匯出，用 `--check` 驗證兩邊雜湊一致。
