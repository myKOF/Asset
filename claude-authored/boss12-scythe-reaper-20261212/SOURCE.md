# 鐮刀死神 BOSS12（三套材質）

- 來源：`sources/BOSS12.glb` 是使用者提供的角色模型（沒有骨架與動作，2026-12-12 由桌面交付）。一個網格、17,443 個頂點、三張 2048 貼圖；長柄鐮刀與身體焊在同一個網格裡。
- 自製：骨架綁定，以及 Walk、Attack1、Attack2、Attack3、Die 五段動作，都由 Claude 在 Blender 5.2 中以腳本製作，沒有使用第三方素材。動作依 keyframe-coach 規範製作：匯出目標為本專案 three.js（GLB），寫實風格。
- 第 2 套：`sources/BOSS12_2.glb`（使用者 2026-12-12 交付）網格與首套逐頂點相同，只換三張貼圖（橄欖綠長袍、綠色刀刃）。
- 第 3 套：`sources/BOSS12_3.glb`（使用者 2026-12-12 交付）同樣只換貼圖（紅色長袍、紫色刀刃與柄）。
- `tools/build.py` 一次完成：鐮刀分割、骨架、蒙皮、五段動作、可編輯的 `exports/boss12.blend`、成品 `exports/boss12.glb` 及動作參數 `exports/params.json`。第三個參數指定輸出檔名，第 2、3 套以 `boss12_lv2`、`boss12_lv3` 產生 `exports/boss12_lv2.glb`、`exports/boss12_lv3.glb` 等（含 `.blend` 與 `_params.json`）。從原檔重建的 GLB 逐位元相同。
- 骨架、權重與動作只由幾何決定（貼圖顏色只用於除錯統計），三套 GLB 除了貼圖以外的 252 個資料區塊（網格、權重、骨架、五段動畫）逐位元相同。
- 頭像 `exports/boss12_reaper.png`、`_lv2.png`、`_lv3.png` 由 `tools/portrait.py` 從成品的 Walk 第 0 格算繪，1080×1080 透明底，半身、3/4 側（鐮刀刃超出畫面上緣）。

## 模型與骨架

- 網格平移，讓身體軸心落在原點。長袍下擺離地 0.18 米懸浮，全高約 2.2 米，面向 −Y（glTF 為 +Z）。
- 21 根骨骼：Hips、Spine～Spine2、Neck、Head，左右 Shoulder／Arm／ForeArm／Hand／Fingers，長袍下擺鏈 Robe1～Robe4（取代腿），以及 Weapon。
- 鐮刀分割：在兩隻手處切開網格，刀刃連同上段柄會自成一塊；下段柄則用最小平方法擬合柄的軸線，取半徑 4.5 公分內的部分（握把內只取柄芯 2.2 公分）。鐮刀的面另外複製共用頂點與身體分開，揮動或掉落時才不會拉出長條面。鐮刀全部綁在 Weapon 骨上（剛性）。
- 握點：原模型雙手捏在柄的上段。成品改成右手握在柄的中點、左手握在從柄尾算起 1/4 處（柄長 1.55 米，從柄尾到刀刃根部）：雙手沿柄往下滑（右手 0.39 米、左手 0.52 米），站立時整把鐮刀相對舉高。原本被手遮住的兩段柄（各約 13 公分）刪掉，換成正下方乾淨柄段的複本。
- 身體權重：刪去鐮刀後做體素重網格代理（0.018），只保留最大的連通殼，再用 Blender 的熱擴散自動權重，轉移回原網格。接著移除距離過遠的影響（例如手骨分到長袍），並在 3.5 公分內做空間平滑，每個頂點最多 4 根骨骼。

## 動作

左右以角色自己為準。雙手全程剛性握在新握點上，以兩骨 IK 求解手臂；手搆不到時微調鐮刀位置（最多 19 公分）。長袍下擺用四節串接的阻尼彈簧，依身體移動與傾斜延遲擺動，所以會自然跟隨與回穩；下擺的水平轉向則直接跟著臀部，不延遲，旋轉收招時上下半身同時回正。

| 遊戲動作 | 內容 | 格數（30fps） |
| --- | --- | ---: |
| Walk | 原地前傾滑行：上下浮動、左右輕擺，下擺往後拖並帶波動（循環，站立共用第 0 格） | 40（1.33 秒） |
| Attack1 | 把鐮刀舉到腦後蓄力，從右後上方甩過，往左前下方斜劈，刀刃在前；刀尖掃到前方約 0.9 米、高約 0.7～0.9 米（命中約第 24 格） | 54（1.80 秒） |
| Attack2 | 向右扭身蓄力，接著整圈旋轉，鐮刀水平前伸、刀刃領先橫掃，刀尖畫出半徑約 0.95 米、高約 1.3 米的圓；轉完後上下半身一起回正（命中約第 25 格） | 60（2.00 秒） |
| Attack3 | 上升後仰，鐮刀高舉過頭，再俯衝直劈，刀刃往下勾在前方約 1.1 米、高約 0.7 米處，停住後拔回。鐮刀在豎直面內揮動（略轉 15° 讓刀尖落在身體正前方），刀刃全程朝向前方的敵人（命中約第 31 格） | 64（2.13 秒） |
| Die | 被擊退，第 11 格鬆手，鐮刀落到右側平躺；身體失去懸浮下沉成一團，再向前撲倒平躺 | 90（3.00 秒） |

- 敵方攻擊依規範給可讀的預備動作（蓄力 14～16 格），揮擊最快的一刻沒有緩入。
- 三段攻擊與死亡的第 0 格、攻擊的最後一格都等於 Walk 第 0 格（逐骨誤差 < 1e-6）。Walk 循環接縫為 0。
- 檢查：keyframe-coach `audit.py` 五段都沒有回報問題（無腳，所以沒做腳部檢查）。製作過程每格檢查柄是否穿進軀幹／頭部、手臂 IK 是否失準，以及鐮刀與身體是否低於地面，最後結果全部通過。

## 重建與檢查

```
blender -b --factory-startup --python-exit-code 1 -P tools/build.py -- sources/BOSS12.glb exports
blender -b --factory-startup --python-exit-code 1 -P tools/build.py -- sources/BOSS12_2.glb exports boss12_lv2
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss12.glb exports/boss12_reaper.png
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss12_lv2.glb exports/boss12_reaper_lv2.png
blender -b --factory-startup --python-exit-code 1 -P tools/build.py -- sources/BOSS12_3.glb exports boss12_lv3
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss12_lv3.glb exports/boss12_reaper_lv3.png
blender -b --factory-startup -P tools/render.py -- exports/boss12.glb <輸出資料夾> <動作名> 0,1,2,... side,q34 360
python tools/gif.py <輸出資料夾> qa/BOSS12_<動作名>.gif <動作名> <最後一格>
```

`BOSS12_ONLY=<動作名>` 只重烤該段（加上 Walk）；`BOSS12_STAGE=seg` 或 `weights` 只輸出分割或權重的上色檢查圖，`profile` 印出柄沿軸的半徑剖面。`design.py` 不需要 Blender，可以快速檢查鐮刀姿勢的刀尖、柄尾、穿身與手臂可及距離；`overlay.py` 把骨架疊在半透明模型上檢查。`qa/` 的五個 GIF 都是半速（側面與 3/4 視角並排）。

## 遊戲中的位置

封魔塔第 12 隻 BOSS（18 隻 × 3 套材質排法），三套都已接入；遊戲端的匯出與驗證用專案的 `tools/boss12/export.cjs`、`tools/boss12/verify-runtime.cjs`，說明見專案 `docs/assets/BOSS12_SOURCE.md`。`qa/runtime/`、`qa/runtime_lv2/`、`qa/runtime_lv3/` 是實機驗證結果（逐動作 180 個姿勢取樣、封魔塔實戰截圖與 `runtime.json`）。

| 材質 | NPC 表識別碼 | 封魔塔樓層 | 模型 | 頭像 |
| --- | --- | --- | --- | --- |
| 第 1 套 | `tower_boss_12` 冥府死神 | 12／62／112 | `images/models/npc3d/boss12.glb` | `sprites/boss/boss12_reaper.png` |
| 第 2 套 | `tower_boss_30` 腐朽死神 | 30／80／130 | `images/models/npc3d/boss12_lv2.glb` | `sprites/boss/boss12_reaper_lv2.png` |
| 第 3 套 | `tower_boss_48` 血袍死神 | 48／98／148 | `images/models/npc3d/boss12_lv3.glb` | `sprites/boss/boss12_reaper_lv3.png` |
