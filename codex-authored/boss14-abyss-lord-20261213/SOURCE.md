# BOSS14 深淵領主 3D 材質

使用者提供含骨架、跑步和三張 PBR 貼圖的 BOSS14.glb，並於 2026-12-13 確認第三版攻擊。依使用者指示用於本遊戲。模型與貼圖取自該原檔，刀刃蒙皮、肩刃縮放、攻擊、倒地和頭像在 Blender 5.2 製作。

- sources/BOSS14.glb 為附件原檔。
- sources/BOSS14_v3.blend 為打包三張貼圖及五段動作的可編輯來源。
- sources/BOSS14_v3.glb 為使用者確認的匯出。
- exports/boss14.glb 依遊戲命名將 Run_02 改名為 Walk。其餘 GLB 資料與確認版一致。
- exports/boss14_abyss_lord.png 為首套材質算繪的透明頭像。

以 Node 執行 tools/normalize.cjs 可從確認版重建遊戲 GLB。頭像可由 Blender 背景模式執行 tools/render_portrait.py 並傳入模型與輸出路徑重建。

## 第二套材質

使用者提供 sources/BOSS14_2.glb。三張 PBR 貼圖逐位元保留，沿用首套已驗收的幾何、半尺寸肩刃、權重、骨架及五段動畫。

可編輯檔為 sources/BOSS14_lv2.blend。以 Blender 背景模式執行 tools/prepare_variant.py，依序傳入首套 Blender 來源、第二套 GLB 原檔及輸出目錄，即可重建 GLB 和可編輯檔。頭像使用同一份 render_portrait.py 算繪。

## 第三套材質

使用者提供 sources/BOSS14_3.glb。三張 PBR 貼圖保留原始編碼，套用首套的 50% 肩刃、剛性蒙皮、骨架與五段動作。以 tools/prepare_variant.py 傳入首套 Blender 來源、第三套 GLB 原檔、輸出目錄與材質編號 3，即可重建 GLB 和 sources/BOSS14_lv3.blend。專屬頭像沿用 render_portrait.py 算繪。
