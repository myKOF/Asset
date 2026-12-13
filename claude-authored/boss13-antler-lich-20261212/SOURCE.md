# 骸骨巫妖 BOSS13（法師）

- 來源：`sources/BOSS13.glb` 是使用者提供的角色模型（沒有骨架與動作，2026-12-12 由桌面交付）。一個網格、15,690 個頂點、三張 2048 貼圖；法杖、左手的法球與身體焊在同一個網格裡。
- 自製：骨架綁定，以及 Walk、Attack1、Attack2、Attack3、Die 五段動作，都由 Claude 在 Blender 5.2 中以腳本製作，沒有使用第三方素材。動作依 keyframe-coach 規範製作：匯出目標為本專案 three.js（GLB），寫實風格。使用者指定這隻是法師：三段攻擊都是遠程施法，不拿法杖近戰打人。
- 第 2 套：`sources/BOSS13_2.glb`（使用者 2026-12-12 交付，白袍青綠）與首套的三角面、頂點位置與 UV 相同（差異 1e-6 以內，只是匯出時頂點切分不同：9,281 對 15,690 個頂點），所以不重新綁定，而是用 `tools/skin_swap.cjs` 依材質用途（底色、金屬粗糙、法線）把它的三張貼圖套回首套成品，產生 `exports/boss13_lv2.glb`；除貼圖外的網格、權重、骨架、掛點與五段動畫和首套逐位元相同。首套動作若再修改，重跑這支工具即可同步。頭像 `exports/boss13_lich_lv2.png` 同樣用 `tools/portrait.py` 算繪。
- 第 3 套：`sources/BOSS13_3.glb`（使用者 2026-12-13 交付，血紅長袍）頂點位置與首套相同，但 UV 排法不同，所以 `skin_swap.cjs` 加 `--uv sources/BOSS13.glb`：依成品每個三角面的首套 UV 找到原檔的同一面，換成第 3 套同位置那一面的 UV，新接縫兩側的頂點複製（15,750→15,954），位置、法線、權重照抄 → `exports/boss13_lv3.glb`、頭像 `exports/boss13_lich_lv3.png`；骨架、掛點與五段動畫逐位元相同。
- 專屬法術子彈特效（Preset `boss-lich-*`；第 2 套用冰青色的 `boss-lich-*-frost`、第 3 套用血紅色的 `boss-lich-*-blood`）在專案裡製作與播放：`tools/vfx/authoring/author/boss-lich.cjs`、`js/boss-lich-fx.js`。
- `tools/build.py`（接著執行 `build_rig.py`、`build_anim.py`）一次完成：法杖與法球分割、骨架、蒙皮、五段動作、可編輯的 `exports/boss13.blend`、成品 `exports/boss13.glb` 及動作參數 `exports/params.json`。
- 頭像 `exports/boss13_lich.png` 由 `tools/portrait.py` 從成品的 Walk 第 0 格算繪，1080×1080 透明底，半身、略偏左前方（杖頭骷髏與法球都在畫面內）。

## 模型與骨架

- 網格平移，讓身體軸心落在原點。長袍拖地、沒有腿；成品讓下擺離地 0.07 米懸浮，全高約 1.9 米，面向 −Y（glTF 為 +Z）。
- 27 根骨骼：Hips、Spine～Spine2、Neck、Head，左右 Shoulder／Arm／ForeArm／Hand／Fingers，左右寬袖垂片 Sleeve1～Sleeve2（從前臂中段垂下），長袍鏈 Robe1～Robe4（取代腿），法杖 Staff、杖頭骷髏掛點 Fx_Staff（不帶權重），以及法球 Fx_Orb。遊戲的法術特效以 Fx_Orb（法球中心）與 Fx_Staff（杖頭骷髏中心）兩個具名節點當發射點。
- 法杖分割：在右手處切開網格，杖頭骷髏與上方吊飾會自成一塊；手下方的杖身用最小平方法擬合軸線，取半徑 4 公分內的部分（握把內只取杖芯 2.1 公分）。法球以球面擬合（球心、半徑 8.5 公分）選出。法杖與法球的面另外複製共用頂點與身體分開，各自剛性綁在 Staff、Fx_Orb 骨上。
- 身體權重：刪去法杖與法球後做體素重網格代理（0.018），只保留最大的連通殼，再用 Blender 的熱擴散自動權重，轉移回原網格；移除距離過遠的影響，3.5 公分內空間平滑，每個頂點最多 4 根骨骼。
- 寬袖垂片（`tools/sleeve_seg.py`）：前臂以下，長袍是繞著身體軸的一圈，袖子垂片則伸出這圈之外。依高度與角度分格，取該格及左右相鄰格的最小半徑當長袍半徑，比它更外側的就是垂片，再沿網格平滑標記，避免相鄰頂點一個判成袖子、一個判成長袍。垂片從根部往下改綁 Sleeve1／Sleeve2（根部附近仍跟前臂），原本熱擴散把垂片下緣分給臀部與長袍的權重拿掉。垂片內側上緣在腋下與長袍縫在一起，這段接縫的權重沿網格漸層，手臂舉起時拉伸分散在幾排三角形上。

## 動作

左右以角色自己為準。右手全程剛性握住法杖（兩骨 IK）；左手以兩骨 IK 擺位，法球浮在掌上並可往上飄。手臂 IK 以原模型的手肘方向當極向量（手舉過肩才轉向外側），並保留原本的手臂扭轉，所以站立時袖子跟原模型一樣垂掛。手肘平面由極向量決定、極向量逐格平滑跟隨，手掌扭轉分給前臂的角度沿用上一格的分支，手臂伸直或轉手時不會單格翻轉。死亡鬆手後沿用同一套 IK，在 12 格內從鬆手姿勢漸變到垂手。長袍用四節串接的阻尼彈簧跟隨身體，拖地長袍只輕微擺動，水平轉向直接跟著臀部。寬袖垂片隨重力往下垂（跟著胸口轉向，Sleeve1 另外帶一點前臂的轉動），並依掛點的加速度做兩節阻尼擺盪（增益 0.9、阻尼比 0.42），所以抬手、推掌時會甩動後回穩；尖端不會穿過地面。

| 遊戲動作 | 內容 | 格數（30fps） |
| --- | --- | ---: |
| Walk | 原地懸浮滑行：上下浮動、左右輕擺，法球在掌上輕輕起伏（循環，站立共用第 0 格） | 40（1.33 秒） |
| Attack1 | 左手把法球收到頭側蓄力（上身向左扭），再朝目標推掌，法術子彈從法球射出（出手第 24 格） | 52（1.73 秒） |
| Attack2 | 雙手把法杖高舉過頭（杖頭骷髏在鹿角上方），再往右前方砸地，杖身略往前傾，子彈從杖頭骷髏射出（出手第 30 格） | 58（1.93 秒） |
| Attack3 | 先下沉，接著浮空升起約 0.2 米、雙手高舉，法球離掌上飄蓄力；停在頂點後左掌往前推出大法球，法杖仍高舉（出手第 38 格） | 66（2.20 秒） |
| Die | 被擊退，第 11 格鬆手：法杖倒向右側平躺、法球落地彈兩下滾到左前方；身體沉進長袍，長袍縮成一堆，上身前傾癱在上面 | 90（3.00 秒） |

- 敵方攻擊依規範給可讀的預備動作（蓄力 14～22 格）。`params.json` 記錄每段攻擊的蓄力起點、出手格（`release`）與發射掛點（`from`）。
- 三段攻擊的第 0 格與最後一格、死亡的第 0 格都等於 Walk 第 0 格。Walk 循環接縫為 0。
- 檢查：keyframe-coach `audit.py` 五段都沒有回報問題（無腳，所以沒做腳部檢查）；`tools/audit_run.py` 另外確認各段與站立姿勢銜接。製作過程每格檢查法杖是否穿進軀幹／頭部、手臂 IK 是否失準、法杖與長袍是否低於地面（`tools/floor_check.py`：Walk 最低 −1 公分，三段攻擊都在地面之上）。`tools/stretch.py` 依邊長變化幫網格上色，用來檢查布料拉伸；`tools/jumps.py` 列出手臂與袖子骨頭每格的世界旋轉變化，用來找單格跳動。
- 修正（2026-12-12）：使用者回報手臂下方的布料與腰部黏在一起，應該向下自然飄動。原因是垂片下緣被熱擴散分給臀部，且舊的手臂 IK 沒保留扭轉，站立時袖子就被扭向外側並拉向腰部。改為上述袖子骨與 IK 後，站立姿勢的嚴重拉伸頂點從 155 個降到 4 個，三段攻擊關鍵格也都比修正前少。
- 修正二（2026-12-12）：使用者回報攻擊3 收手時袖子仍異常擺動、死亡舉手後放下的瞬間手部像瞬移般變形。`tools/jumps.py` 逐格量骨頭世界旋轉，找到三個原因：手掌扭轉分給前臂時在 ±180° 附近正負翻面（攻擊3 前臂單格 180°）；手肘平面法線取自上臂×前臂，手臂接近伸直時不穩；死亡鬆手那格換成另一套垂手解法（單格 60～100°）。修正後四段動作手臂、前臂、手掌、袖子每格最大旋轉都在 50° 以內，死亡鬆手最大 34°。袖子擺盪同時調小，收手時不再被甩到水平。

## 重建與檢查

```
blender -b --factory-startup --python-exit-code 1 -P tools/build.py -- sources/BOSS13.glb exports
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss13.glb exports/boss13_lich.png
blender -b exports/boss13.blend --python-exit-code 1 -P tools/audit_run.py
blender -b exports/boss13.blend --python-exit-code 1 -P tools/floor_check.py
blender -b --factory-startup -P tools/render.py -- exports/boss13.glb <輸出資料夾> <動作名> 0,1,2,... side,q34 360 2.6 1.15
python tools/gif.py <輸出資料夾> qa/boss13_<動作名>.gif <動作名> <最後一格>
node tools/skin_swap.cjs exports/boss13.glb sources/BOSS13_2.glb exports/boss13_lv2.glb
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss13_lv2.glb exports/boss13_lich_lv2.png
node tools/skin_swap.cjs exports/boss13.glb sources/BOSS13_3.glb exports/boss13_lv3.glb --uv sources/BOSS13.glb
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss13_lv3.glb exports/boss13_lich_lv3.png
```

`tools/sleeve_seg.py` 是袖子分割，`build_rig.py` 會載入。`BOSS13_ONLY=<動作名>` 只重烤該段（加上 Walk）；`BOSS13_STAGE=seg` 或 `weights` 只輸出分割或權重的上色檢查圖。`qa/` 的五個 GIF 都是半速（側面與 3/4 視角並排），`qa/keyposes/` 是各段關鍵格的三視角接觸表。

## 遊戲中的位置

封魔塔第 13 隻 BOSS（18 隻 × 3 套材質排法）的三套都已接入；遊戲端的匯出與驗證用專案的 `tools/boss13/export.cjs`、`tools/boss13/verify-runtime.cjs`，說明見專案 `docs/assets/BOSS13_SOURCE.md`。`qa/runtime/`、`qa/runtime_lv2/`、`qa/runtime_lv3/` 是三套的實機驗證結果，`qa/boss13_lv2_Attack3.gif`、`qa/boss13_lv3_Attack3.gif` 是第 2、3 套的半速預覽。

| 材質 | NPC 表識別碼 | 封魔塔樓層 | 模型 | 頭像 |
| --- | --- | --- | --- | --- |
| 第 1 套（紫袍） | `tower_boss_13` 骸骨巫妖 | 13／63／113 | `images/models/npc3d/boss13.glb` | `sprites/boss/boss13_lich.png` |
| 第 2 套（白袍青綠） | `tower_boss_31` 霜骨巫妖 | 31／81／131 | `images/models/npc3d/boss13_lv2.glb` | `sprites/boss/boss13_lich_lv2.png` |
| 第 3 套（血紅長袍） | `tower_boss_49` 血咒巫妖 | 49／99／149 | `images/models/npc3d/boss13_lv3.glb` | `sprites/boss/boss13_lich_lv3.png` |
