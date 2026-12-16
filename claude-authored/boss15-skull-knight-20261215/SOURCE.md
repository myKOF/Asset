# 骸骨騎士 BOSS15（巨劍＋盾）

- 來源：`sources/BOSS15.glb` 是使用者提供的封魔塔第 15 隻 BOSS 模型（2026-12-15 由桌面交付）。它已經綁好骨架，右手拿一支法杖，左手持盾。
- 使用者的要求：
  1. 拿掉原本的武器，換成參考圖（圖1）那種巨劍，模型要自己做；
  2. 仔細檢查手腳、腳與披風、盾牌與腳等處有沒有沾黏，並修正；
  3. 盾牌和巨劍是硬質物品，任何動作中都不可變形；
  4. 做跑步、攻擊×3、死亡五段動作，每做好一段就給半速 GIF 預覽。
- 自製：巨劍模型、重新綁定的骨架與蒙皮，以及五段動作，都由 Claude 在 Blender 5.2 中以腳本製作，沒有使用第三方素材。左右以角色自己為準。

## 巨劍（`tools/sword.py` → `exports/sword/`）

- 依圖1以程式建模：
  - 柄頭是金色小骷髏，帶尖刺；
  - 握把是深色纏繩；
  - 護手是金色骷髏，左右各一支往手的方向反曲的紅色角形護手；
  - 劍身為暗色鋼，兩側開刃亮邊，中央有一道暗紅血槽，槽內刻金色符文，刃上有缺口。
- 全長 1.42 米（握把中心到劍尖 1.13 米），6,718 個頂點，貼圖由腳本生成。
- 劍的座標系：原點在握把中心（拳頭握住處），+Z 指向劍尖，劍面朝 ±Y，刃朝 ±X。
- 劍剛性掛在 Weapon 骨上（右手的子骨），所以任何動作都不會變形。

## 模型修正與骨架（`tools/build_rig.py`）

### 去掉原法杖

- 刪除原法杖：兩個以上角落屬於法杖的面都刪掉，並補上拳頭留下的開口。
- 法杖頭的內側紅刃是另外 15 個小殼，浮在右肩甲旁邊，也一併刪除。這是之前攻擊時頭部旁邊出現浮動紅片的原因。

### 盾牌剛性

- 盾牌的面複製出自己的頂點後與身體分開，100% 綁在左手（每個頂點只受一根骨骼影響）。
- 盾牌邊緣與綁帶上被標成身體的碎面，也併入盾牌。
- 檢查結果：任何姿勢下，盾牌各點的相對距離誤差都在 1e-5 米以下。

### 沾黏修正

- 原模型的手腕與披風、腿與披風等處有共用的頂點或邊（含非流形邊、蝴蝶結頂點）。在部位不相容處切開後，同一部位的角再合併回去。
- 權重依部位限制：
  - 腿只受自己那條腿與臀部影響；
  - 披風下半（離地 0.7 米以下）不受大腿骨影響；
  - 頭頸骨只影響身體中軸 0.22 米以內的頂點；
  - 握劍的拳頭全部屬於右手。
- 小殼（≤250 頂點）整塊跟著最近的外部頂點，所以裝飾不會被拉扯變形。
- 同位置的接縫雙頂點權重取平均。
- 以 `tools/stretch.py` 依邊長變化上色檢查。剩下的拉伸都是關節處的正常變形：右腋下、蹲下時的胯部，以及盾牌後緣被遮住的腰側。

### 骨架

- 47 根骨骼：
  - 身體 22 根；
  - 披風裙片鏈 24 根（8 個方向 × 3 節，`Skirt_F1`～`Skirt_FR3`）；
  - 巨劍掛點 Weapon 1 根。
- 網格 12,437 個頂點。

## 動作（`tools/build_anim.py`、共用工具 `tools/anim_lib.py`）

### 共用做法

- 每段動作都是相對於站立姿勢（Walk 第 0 格）的偏移，首尾格與站立姿勢一致。死亡停在最後一格。
- 右手握劍是兩骨 IK。拳頭以約 112° 握住劍身（刃在手指那側）；揮砍時用「槓桿」模型，讓劍與手臂一起繞肩轉，手腕保持接近伸直。手肘的旋轉角以黃金分割法連續求解，不會單格跳動。
- 左手持盾用 FK，手腕自動反向補償，盾牌保持直立。
- 原模型的頭本身向角色左側偏約 21°（以頭盔左右對稱求出）。站立姿勢由頸、頭兩節轉回 −6°／−15°，並抬頭補償跑步時的前傾，讓頭正視前方；各攻擊都從站立姿勢出發，所以都一起轉正。
- 披風：
  - 8 條裙片鏈跟隨大腿，每節依序延遲 1／2／3 格；
  - 依關節的靜止間距避開腿部；
  - 用實際的布料網格點（按蒙皮權重計算）檢查有沒有低於地面或陷進大腿、小腿，有就把那一節往上、往外推開。主要由後面幾節帶動的網格點交給那幾節自己處理；
  - 平躺的小腿（跪地時）不做關節間距推開，只用網格點檢查，披風才能蓋在腿上；
  - 身體傾倒時，披風會隨重力往下垂。

### 各段內容

| 遊戲動作 | 內容 | 格數（30fps） |
| --- | --- | ---: |
| Walk | 持劍跑步：劍直立扛在右肩前，盾牌舉在左前方（循環，站立共用第 0 格） | 20（0.67 秒） |
| Attack1 | 右轉蓄力，把劍舉到背後，左腳往前跨一步、弓步下壓，上身前傾約 46° 跟著劈向前方；揮出時手臂伸直、手腕順勢下壓，劍跟著手臂走（命中約第 16 格），慢慢收招 | 36（1.20 秒） |
| Attack2 | 右轉把劍拉到身後，左腳向左前方大步踏出，腰背一起扭轉，由右向左低位橫掃，掃過約 295°（命中約第 15 格），收招 | 38（1.27 秒） |
| Attack3 | 深蹲蓄力，向前躍起，劍舉到頭後，落地成低弓步（臀部下沉 0.35 米、上身前傾約 44°）重劈，劍尖砸到前方地面（命中約第 22 格），兩步退回 | 46（1.53 秒） |
| Die | 中招後仰，第 9 格巨劍脫手，以剛體翻落並平躺在右前方地面；雙膝跪地、盾牌拄地，披風隨跪下同時向後擺；再向前撲倒，盾牌平放在身旁，披風垂落蓋在腿上 | 80（2.67 秒） |

### 死亡動作的手臂

- 右手放開巨劍後改為 FK，從脫手那格的姿勢跟著身體倒下。
- 跪地與倒地時兩隻手臂的角度由 `build_anim.py` 的 `DieSearch` 模式搜尋，條件是：
  - 手臂與盾牌不低於地面、不穿進軀幹；
  - 跪地時盾牌拄地且直立；
  - 倒地時盾牌平放、手臂貼地。

  執行方式：`blender -b exports/boss15_rig.blend -P tools/build_anim.py -- <exports 絕對路徑> DieSearch <格> <L|R> <kneel|lie>`。

### 檢查

`build_anim.py` 每段都會印出以下項目：手臂與腿的 IK 誤差、手腕彎曲角、盾牌與腿的最近距離、劍與身體的最近距離，以及劍、腳尖、身體、盾牌的最低點。

| 動作 | 結果 |
| --- | --- |
| 五段共通 | 手臂 IK 誤差 ≤ 0.2 公分（Attack1 除外，見下） |
| Walk | 最低點 −0.9 公分 |
| Attack1、Attack2 | 最低點 −0.6 公分；Attack1 劍尖最低離地 6 公分，手臂伸直時 IK 誤差最多 1.4 公分 |
| Attack3 | 最低點 −2.5 公分（起跳前深蹲那格）；劍尖砸地時最多插入 3 公分 |
| Die | 最低點 −4.2 公分（平躺時的膝蓋與腳尖） |

披風陷進腿部（深度超過 1 公分）的網格點總數，修正前→後：Walk 500→167、Die 6665→1799，其餘出現在 Die 平躺後被身體壓住的部分。

## 檔案

- `exports/boss15.glb`：成品，含五段動作。
- `exports/boss15.blend`：可編輯檔。
- `exports/boss15_rig.blend`：綁定後、還沒做動作的檔案，是 `build_anim.py` 的輸入。
- `exports/params.json`：各段的格數與移動速度（Walk 每格 0.06 米）。
- `exports/boss15_skull_knight.png`：頭像，由 `tools/portrait.py` 從成品的 Walk 第 0 格算繪，1080×1080 透明底，半身、略偏右前方（持劍那側）。
- `qa/*.gif`：半速預覽（側面與 3/4 視角）。
- `qa/*_sheet_*.png`：關鍵格拼圖。
- `qa/inspect/`：綁定檢查圖。

## 重建

```
blender -b --factory-startup --python-exit-code 1 -P tools/sword.py -- <abs>/exports/sword
blender -b --factory-startup --python-exit-code 1 -P tools/build_rig.py -- sources/BOSS15.glb exports/sword/BOSS15_Sword.glb <abs>/exports
blender -b exports/boss15_rig.blend --python-exit-code 1 -P tools/build_anim.py -- <abs>/exports
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss15.glb <abs>/exports/boss15_skull_knight.png
sh tools/preview.sh Attack1 0,6,11,13,15,17,22,29
```

`build_anim.py` 後面可以加上動作名稱（例如 `Attack2,Die`），只重做那幾段，Walk 一定會做。只有不加動作名稱時，成品才會包含全部五段。

## 第 2 套材質（藍鋼金甲、酒紅披風）

- 來源 `sources/BOSS15_2.glb`：使用者 2026-12-16 交付，沒有骨架。它和首套原檔的三角面與 UV 完全相同，頂點只差一個整體的旋轉（約 21°）與縮放（約 1.056 倍），仿射殘差 0，所以不重新綁定。
- `tools/skin_swap.cjs`（沿用骸骨巫妖的工具）：
  - 依材質用途（底色、金屬粗糙、法線）把 BOSS15_2 的三張貼圖換進 `exports/boss15.glb` 的身體材質（唯一有法線貼圖的材質）；
  - `--sword` 再把巨劍各材質的底色圖換成 `exports/sword_lv2/` 裡同名的 PNG；
  - 網格、權重、骨架、Weapon 掛點與五段動畫的資料區塊都和首套逐位元相同。
- 巨劍配色：`tools/sword.py --palette lv2` 用和首套相同的雜訊與種子產生貼圖。用 `--palette lv1` 產生的圖和首套成品內嵌的巨劍貼圖逐像素相同，以此確認流程正確。

| 部位 | 第 1 套 | 第 2 套 |
| --- | --- | --- |
| 劍身 | 暗鋼 | 藍鋼 |
| 刃口 | 亮鋼 | 帶藍的亮銀 |
| 護手、符文、柄頭 | 金 | 較亮的金 |
| 血槽、角形護手 | 血紅 | 酒紅（配合披風與頭角） |
| 握把 | 深褐皮革 | 深藍皮革 |
| 骷髏 | 骨色 | 象牙色 |

- 成品：`exports/boss15_lv2.glb`；頭像 `exports/boss15_skull_knight_lv2.png`；半速 GIF 與關鍵格拼圖在 `qa/boss15_lv2/`；實機驗證在 `qa/runtime_lv2/`（遊戲 2026-12-16 依 17 隻 × 3 套重排後在第 32 層）。

```
blender -b --factory-startup --python-exit-code 1 -P tools/sword.py -- <abs>/exports/sword_lv2 --palette lv2
node tools/skin_swap.cjs exports/boss15.glb sources/BOSS15_2.glb exports/boss15_lv2.glb --sword exports/sword_lv2
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss15_lv2.glb <abs>/exports/boss15_skull_knight_lv2.png
sh tools/preview.sh Attack1 8,11,13,14,15,16,17,19,24,30 boss15_lv2
```

首套動作若再修改，重跑 `build_anim.py` 之後再跑上面第二行即可同步第 2 套。

## 第 3 套材質（黑金甲、紫披風）

- 來源 `sources/BOSS15_3.glb`：使用者 2026-12-16 交付，沒有骨架。和首套原檔一樣，三角面與 UV 完全相同，只差同一個整體的旋轉與縮放（仿射殘差 0），做法和第 2 套相同。
- 巨劍配色 `tools/sword.py --palette lv3`：黑鋼劍身、亮銀刃口、深金護手與符文、紫色血槽與角形護手、黑色握把、骨色骷髏。顏色取自第 3 套的底色貼圖。
- 成品 `exports/boss15_lv3.glb`；頭像 `exports/boss15_skull_knight_lv3.png`；半速 GIF 與關鍵格拼圖在 `qa/boss15_lv3/`；遊戲第 49 層（名稱「冥骸騎士」）實機驗證在 `qa/runtime_lv3/`。

```
blender -b --factory-startup --python-exit-code 1 -P tools/sword.py -- <abs>/exports/sword_lv3 --palette lv3
node tools/skin_swap.cjs exports/boss15.glb sources/BOSS15_3.glb exports/boss15_lv3.glb --sword exports/sword_lv3
blender -b --factory-startup --python-exit-code 1 -P tools/portrait.py -- exports/boss15_lv3.glb <abs>/exports/boss15_skull_knight_lv3.png
```
