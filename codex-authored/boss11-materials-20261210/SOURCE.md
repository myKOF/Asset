# 炎斧魔王 BOSS11 第二、三套材質

- `sources/BOSS11_2.glb` 和 `sources/BOSS11_3.glb` 由使用者提供，含身體模型與貼圖。另沿用首套專案自製骨架、五段動作、蒙皮資料及長斧。未引入其他素材。
- Blender 4.5.10 以對齊後的頂點位置移植原蒙皮。最遠配對距離約 0.00000101 公尺；保留附件原始身體貼圖、UV 與三角面，以及首套長斧幾何與 Weapon 骨骼。兩份 GLB 的五段動作各 375 條動畫軌，時間和關鍵幀與首套正式版逐位元相同。
- 第 2 套長斧的金屬為鐵灰色，第 3 套為古銅色。刀身保留原有鍛造紋理明暗，斧刃及符紋使用同色系金屬，握把沿用原木與皮革。
- 第 2 套對應 `tower_boss_29`，出現在第 29／79／129 層。第 3 套對應 `tower_boss_47`，出現在第 47／97／147 層。

## 重建

在本素材包目錄執行以下指令。首套的相鄰素材包保留已核准的骨架及頭像算繪程式。

```powershell
$base = '../../claude-authored/boss11-axe-demon-20261210'
blender -b --factory-startup --python-exit-code 1 -P tools/build_variants.py -- "$base/exports/boss11.blend" sources exports
foreach ($tier in 2,3) {
    blender -b --factory-startup --python-exit-code 1 -P "$base/tools/portrait.py" -- "exports/boss11_lv$tier.glb" "exports/boss11_axe_demon_lv$tier.png"
}
python tools/verify_variants.py "$base/exports/boss11.glb" sources exports/boss11_lv2.glb exports/boss11_lv3.glb
```

遊戲倉庫使用 `node tools/boss11/export.cjs --apply` 匯出，使用 `--check` 驗證雜湊。
