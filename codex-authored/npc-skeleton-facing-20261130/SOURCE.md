# 骷髏朝向修正（2026-11-30）

使用者回報熔岩山燃燒骷髏背向主角。放大正式序列幀確認burning_skull與burning_skull_blue的眼窩、鼻口面朝左，但原metadata.facing=1。兩者改為-1，並同步遊戲build_npc_sprites.py來源；既有renderer依主角左右位置翻面，保留貼身遲滯及死亡朝向。

沒有新增、修改或複製任何圖片／3D模型／外部美術。兩款既有購入授權圖像的來源仍依本庫GandalfHardcore與npc-actions-20261101的既有記錄；本包只保存metadata與獨立驗證。無作圖需求，未使用Mote、imagegen或Blender。

盤點12款骷髏／頭顱／骸骨（包含退役Memento）四動作首末幀：其餘10款原標記為-1且和原圖一致。塔骷髏王boss1／boss1_lv2／boss1_lv3以正式Hero3D載入GLB，核對左右／前後各五動作共60姿態，正面+Z一致，沒有改模型。

review.json記錄兩欄before／after、去除兩個facing之後的全metadata雜湊、全部NPC PNG彙總雜湊及盤點名單。npc.json和遊戲metadata逐位相同，是本次修正的保存版本，不是第二套執行期權威。node verify.cjs <game-root> 可確認同步、其餘metadata及PNG保持、來源設定不回復舊朝向。

隔離正式Pixi／Renderer／場景以前後相同程式與PNG、只切換兩欄metadata重現：八實體修前0/8面向玩家，修後8/8；主角跨越後同樣0/8與8/8。四階級／出手／追擊／死亡與所有盤點角色另由正式tickWorld回歸驗證。完整視覺報告留在本次聊天的visualizations/npc-skeleton-facing-20261130，沒有讀寫玩家存檔。
