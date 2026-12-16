# 契約驗證清單（Contract Validation Checklist v1.1.0）

> 驗證者：D 路。工具：`tools/verify_contract.py`（純 stdlib；jsonschema 若安裝則加跑 schema）。
> 判讀基準：`SPEC.md` v1.1.0 + `LAYER-SEMANTICS.md`（26106 真實層名/Big5/實測缺席）。
> 原則：**不符直接回報 Lead 並修契約或通知 A/C，不得放行假造圖層。** FAIL 未清零不得宣稱合規。

## 0. 執行方式

```bash
# manifest + （建議）真實 DWG 圖層表交叉核對（防假層，必填其一 DWG 來源）
python3 tools/verify_contract.py <manifest.json> --dwgread-json <dwgread -O JSON 輸出>
python3 tools/verify_contract.py <manifest.json> --dwg-layers <layers.txt>   # 每行一層名
python3 tools/verify_contract.py --glb <model.glb>                            # C 產物
python3 -m pytest tests/test_verify_contract.py -q                            # 工具自測
```

DWG 圖層表取得（獨立引擎）：`dwgread -O JSON <dwg> > dump.json`（LibreDWG；或 civilcad inspect 產出之圖層清單，須同源於 DWG 本體）。

## 1. 通用清單（每份交付必查）

| # | 項目 | 檢查 | 依據 | 不合格處置 |
|---|---|---|---|---|
| 1 | schema 字串與版號 | `schema=engcontract/v1`、`contract_version` 符合 semver 且大版=1 | SPEC §9 / V01 | FAIL，退回修正 |
| 2 | JSON Schema 全驗證 | draft2020-12 驗證通過 | V02 | FAIL |
| 3 | 單位 | `units.length=m`（典範一律公尺）；圖面 mm/cm 須宣告 `drawing_units`+`unit_scale_to_m` 且尺度正確 | SPEC §4 / U01-U02 | FAIL（尺度與典範值不符為 WARN，須書面說明） |
| 4 | CRS | `epsg∈{3826,4326}`；status 詞彙合法；VERIFIED 須有 control_points 佐證 | SPEC §1/§8.3 / C01-C02 | FAIL / WARN |
| 5 | 座標範圍 | bbox min<max 且在 TM2 適用範圍；座標有限數值 | C03 | FAIL（畸形）/ WARN（越界可疑） |
| 6 | 高程基準 | `datum + height_type` 合法；非零 `geoid_offset_m` 須有 `geoid_source`；models 的 z 一律 TWVD2001 正高 | SPEC §3 / H01-H02 | FAIL / WARN |
| 7 | 地形誠實 | `terrain.fabricated` 不得為 true；NoData 不得補 0 | SPEC §3 / G01 | FAIL |

## 2. 圖層語義與 Big5（核心，防假造）

| # | 項目 | 檢查 | 依據 |
|---|---|---|---|
| 8 | 典範層名格式 | `name` 符合 `^[A-Z0-9][A-Z0-9_-]*$` | SPEC §5 / L01 |
| 9 | 原始層名未損壞 | `source_layer` 不含 U+FFFD、不含字面 `\U+` escape（AC1018 R14/R15 教訓：自家 round-trip 看不到的掉字須以經典 Big5 交叉） | L02 |
| 10 | Big5 位元組合法 | `source_layer` 可編碼為 classic Big5（CP950），並記錄 hex；純中文層須能以 `big5:<hex>` 原始位元比對 | L03 / LAYER-SEMANTICS §1 |
| 11 | **26106 缺席守衛** | 凡聲稱源自 26106 DWG 者，**隧道/懸臂版/植筋圖層一律 FAIL**（該三類圖層實測不存在）；其幾何必須來自設計斷面尺寸 `structures.*`，並在交付文件標示尺寸來源 | L04 / LAYER-SEMANTICS §2.2 |
| 12 | **假層守衛** | 聲稱的 `source_layer` 必須存在於 DWG 圖層表（dwgread JSON 或 layers.txt） | L05 |
| 13 | 已知層語義一致 | 26106 已知層的 role 與對照表期望一致（橋→structure、排水→drainage、擋土牆→structure、護欄→feature、路面→alignment/feature）；不一致 WARN 並要求說明 | L06 |
| 14 | 材質列舉 | `material` ∈ SPEC §6 12 值 | L07/M04 |

Big5 hex 速查（26106 關鍵層，classic Big5）：橋墩位置 `bef4bc5ba6ecb86d`；LPD-_橋梁河道 `4c50442d5fbef4b1e7aa65b944`；既有橋墩、橋台 `ac4aa6b3bef4bc5ba142bef4a578`；94431箱涵 `3934343331bd63b25b`；94432管涵 `3934343332badeb25b`；94433擋土牆 `3934343333bed7a467c0f0`；94438紐澤西護欄 `3934343338afc3bf41a6e8c540c4e6`。全表見 LAYER-SEMANTICS.md。

## 3. 模型定位與結構宣告

| # | 項目 | 檢查 | 依據 |
|---|---|---|---|
| 15 | placement | `origin_crs∈{3826,4326}`、origin 有限、euler/quaternion 二選一、四元數模≈1（1e-6）、scale>0 | SPEC §7 / M01-M03 |
| 16 | structures 尺寸 | `slab_cantilever`（挑寬/版厚>0）、`wall_existing`（牆高>0）、`rebar_dowel`（徑 mm>0、間距/埋深>0 若給）皆須材質；植筋材質非 steel 為 WARN | SPEC §7.1 / S02 |
| 17 | 尺寸來源 | 懸臂版/植筋/擋土牆尺寸若無圖層來源，交付文件必須載明「來自設計斷面尺寸」及出處檔案/圖號，不得冒充圖層量得 | §2-11 判讀規則 |
| 18 | camera | position/target 三元有限、fov∈(0,180)、aspect 正整數；B/E 同視角須共用同一組參數值（逐欄比對） | SPEC §7.2 / S03 |

## 4. 時態欄位（condition / construction_stage）

| # | 項目 | 檢查 | 依據 |
|---|---|---|---|
| 19 | condition | 值 ∈ {existing, improved}；同一工址現況與改善後不得混在同一 manifest 冒充單態；圖名/檔名若標「現況/改善後」須與欄位一致 | SPEC §7.3 / S01 |
| 20 | construction_stage | 值 ∈ {stage1, stage2}；與 condition 正交，不得以 stage 冒充 condition | SPEC §7.3 / S01 |
| 21 | 交叉一致 | 若交付同時含兩態兩階段共四組合，manifest 陣列須逐份標示，不得只在檔名暗示 | 人工核對 + S01 |

## 5. A（CivilCAD 彩色 DWG2004 / AC1018）專屬

| # | 項目 | 檢查 |
|---|---|---|
| 22 | 容器 | AC1018 檔頭合法（code page 41 ANSI_950、儲存版本配對），LibreDWG 可獨立讀取，`read_error` 同母檔級 |
| 23 | 字串 | 層名/文字無字面假碼；重新另存語義（handle/layer/text 多重集）零漂移（ac1018-cad R20 判讀） |
| 24 | 顏色語義 | 彩色圖層的 ACI 顏色須對照 CivilCAD §5.3 實測分布（文字2/地面線3/設計1/輔助8/一般7）；顏色不得冒充材質或語義分類，三者分離 |
| 25 | 圖層表 | 交付 DWG 的圖層全表以 dwgread JSON 備查，與 manifest `source_layer` 集合逐項核對（DENY 假層） |

## 6. C（Sculta GLB）專屬

| # | 項目 | 檢查 |
|---|---|---|
| 26 | GLB 容器 | magic/version/length 合法，JSON chunk 可解析（GLB1-GLB2） |
| 27 | 單位與座標 | glTF 單位為公尺（節點 translation/scale 有限、量級合理）；若 GLB 含工程座標，須另附 manifest 宣告 origin_crs 與座標系，裸 GLB 不得自稱 3826 |
| 28 | 語義映射 | segment 型態僅 road/bridge/tunnel（C 既有 SegType）；橋段層名須命中對照表之 bridge 層（橋墩位置/LPD-_橋梁河道，Big5 原始位元或 unicode 擇一成立並留證）；箱涵/管涵現況屬 culvert 未映射，須如實標示不得謊報 drainage 段；無隧道層不得出隧道段 |
| 29 | extras 合約 | 若 nodes/asset extras 含 condition/construction_stage/material，值須合法（GLB3） |

## 7. 判讀規則（26106 缺席結論的執行）

1. 26106 無隧道、無懸臂版、無植筋圖層——此結論由 LibreDWG 全表（197 層）實測得出，維持不變。
2. A/C 在構造詳圖或 3D 幾何中出現的懸臂版、植筋、隧道結構，數量/尺寸**必須來自設計斷面或結構計算文件**，交付時註明來源；凡以「DWG 圖層量得」宣稱者一律 FAIL。
3. 反之，凡 26106 實測存在的層（橋墩位置、LPD-_橋梁河道、94432管涵、94433擋土牆、94438紐澤西護欄、97914AC路面 等），A/C 必須以本清單 §2 的 Big5/語義對照消費，缺漏須申報（例如 C 的 culvert 缺口），不得靜默丟棄後宣稱完整。

## 8. 回報格式

驗證回報須含：受驗檔案與 SHA256（或路徑+時間）、工具指令與 exit code、FAIL/WARN 逐項清單、結論（PASS / FAIL-退回A/C / 契約待修）。僅當 FAIL=0 才可由驗證者簽核放行；WARN 須逐項由交付方書面說明或由 Lead 裁決。
