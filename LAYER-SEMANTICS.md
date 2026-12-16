# 圖層語義對照表（26106 真實層名 ↔ 契約語義 ↔ A/B/C 對齊）

> 目的：三套系統（CivilCAD=A、GeoEarth=B、Sculta=C）對同一批 DWG 圖層給出**同一組語義詞彙**，
> 杜絕「CivilCAD 說擋土牆、Sculta 不認得、GeoEarth 標成樁位」的歧義（用戶令 #8 三套統一圖層語義）。
> 本表只收錄 **26106 真實 DWG 內存在的層名**（含實測缺席項，誠實標示），禁止自編層名。

## 1. 真值來源與方法

| 項目 | 內容 |
|---|---|
| 母檔 | `1151116_plan_profile.dwg`（AI-CivilCAD `data/truth/`，來源 `/sdcard/ADM/1151116_平縱斷面.dwg`；2.7 MB） |
| 解析引擎 | GNU LibreDWG 0.14 `dwgread -O JSON`（獨立引擎，非自家 reader；程序 exit 0，50 MB JSON） |
| 圖層總數 | **197 層**（`object=="LAYER"` 全列） |
| 數量計數 | 實體 `layer` 引用以 handle 低位值（h[2]）對回 LAYER 表計數，56677 個含 layer 欄位物件；計數供相對量級，非絕對真值 |
| Big5 hex | 層名以 classic Big5（CP950 常見字）編碼逐字串列出；本表字元皆為常見字，不涉 WHATWG/CP950 264 差異字（ac1018-cad 技能 R14 教訓）。純中文層在 Sculta 以 `big5:<hex>` 原始位元比對（AI-Sculta `model.go:140`） |
| A 對齊 | CivilCAD DWG 對拍（`deliverables/26106-dwg-native-patch/`）+ GeoEarth facilities 關鍵字表（同源精神，見 §3） |
| B 對齊 | AI-GeoEarth `cmd/geoearth/presentation_goldset.go:362-378` `facilityKeywords`/`facilityClassOf` |
| C 對齊 | AI-Sculta `contract.go:63-81` `Layers.list()` 預設 + `model.go:161-172` `classifyLayer()` + `README.md:50-65` |

## 2. 對照表（26106 實測層）

契約語義詞彙（結構/設施類）：`bridge` 橋梁、`tunnel` 隧道、`retaining_wall` 擋土牆、`drainage` 排水（含箱涵/管涵/溝渠）、`guardrail` 護欄、`pavement` 鋪面、`cantilever_slab` 懸臂版、`road` 道路線形、`section` 斷面。
材質欄為契約候選值；「慣例」表示圖層名本身不證明材質，僅一般工程慣例對應，消費端不得視為實測。

| 26106 真實層名 | Big5 hex | 實體數 | 契約語義 | 建議 role / material | B: GeoEarth class | C: Sculta classify |
|---|---|---|---|---|---|---|
| `橋墩位置` | `bef4bc5ba6ecb86d` | 9 | bridge | structure / unknown（RC 或鋼皆可能，不猜） | 橋梁（「橋」命中） | **命中 bridge**：unicode 精確或 `big5:bef4bc5ba6ecb86d`（預設表含此名） |
| `LPD-_橋梁河道` | `4c50442d5fbef4b1e7aa65b944` | 21 | bridge | structure / unknown | 橋梁（「橋梁」命中） | **命中 bridge**：`LPD-_*` ASCII 前綴萬用字元（Big5 DXF 原始位元亦可） |
| `既有橋墩、橋台` | `ac4aa6b3bef4bc5ba142bef4a578` | 6 | bridge | structure / unknown | 橋梁（「橋」命中） | ⚠️ **缺口**：C 預設表未含此名 → 目前不命中，建議 C 補 `既有橋墩、橋台` 或前綴萬用 |
| `94431箱涵` | `3934343331bd63b25b` | 1 | drainage | drainage / concrete（慣例：RC 箱涵） | 涵洞（「箱涵」命中） | ⚠️ v1 未映射：未分類片段忽略並計數（`main.go:187` 自述） |
| `94432管涵` | `3934343332badeb25b` | 213 | drainage | drainage / unknown（管涵材質多變） | 涵洞（「管涵」命中） | ⚠️ 同上未映射（213 實體為本圖最大結構層，C 端優先補 culvert 語義） |
| `94433擋土牆` | `3934343333bed7a467c0f0` | 23 | retaining_wall | structure / concrete（慣例：RC 擋土牆） | 擋土牆（命中） | 非 C segment 語義（擋土牆不是中心線段型態，C 不分類，屬 feature 層） |
| `94438紐澤西護欄` | `3934343338afc3bf41a6e8c540c4e6` | 9 | guardrail | feature / unknown（RC 或鋼，不猜） | （無「護欄」關鍵字，不命中→退樁位/控制點 fallback） | 非 segment 語義 |
| `97914AC路面` | `39373931344143b8f4adb1` | 102 | pavement | alignment / asphalt（AC = 瀝青混凝土，代碼可證） | （無「路面」關鍵字） | 非 segment 語義（鋪面由 section 參數決定，非圖層分類） |
| `97915PC路面` | `39373931355043b8f4adb1` | 15 | pavement | alignment / concrete（PC = 水泥混凝土路面，代碼可證） | （同上） | 同上 |
| `94213c鬆路面道路` | `393432313363c350b8f4adb1b944b8f4` | 7 | pavement | feature / gravel（未鋪裝粒料，慣例低信心） | （不命中） | 同上 |
| `95116a露天溝、渠` | `393531313661c553a4d1b7bea142b4eb` | 55 | drainage | drainage / unknown | 排水（「溝渠」命中） | 未映射（ignored+counted） |
| `95116b遮蔽溝、渠` | `393531313662be42bdaab7bea142b4eb` | 41 | drainage | drainage / unknown | 排水（「溝渠」命中） | 未映射 |
| `98121b暗溝高程` | `393831323162b774b7beb0aab57b` | 2 | drainage | drainage / unknown | （含「溝」惟關鍵字為「溝渠/邊溝」，不命中） | 未映射 |
| `96923排水人孔` | `3936393233b1c6a4f4a448a4d5` | 1 | drainage | drainage / unknown | 排水（「排水」命中） | 未映射 |
| `96923a方形排水人孔` | `393639323361a4e8a7ceb1c6a4f4a448a4d5` | 1 | drainage / unknown | 排水（命中） | 未映射 |
| `94218人行道` | `3934323138a448a6e6b944` | 1 | pavement | feature / unknown | （不命中） | 非 segment 語義 |
| `93210d板牆` | `393332313064aa4fc0f0` | 1 | retaining_wall（候選） | structure / unknown | （不命中：「擋土牆」全名才命中） | 非 segment 語義；**不得**逕認懸臂版 |

### 2.1 線形/斷面/標註層（對齊 SPEC §5 典範表）

| 真實層名 | Big5 hex | 實體數 | 契約語義 | 典範層（SPEC §5） | B / C 對齊 |
|---|---|---|---|---|---|
| `中心線` | `a4a4a4dfbd75` | 1 | road | `C-ROAD-ALGN` | C：`CL,ROAD` 預設不含「中心線」，unicode exact 需另加 |
| `中心線標註` | `a4a4a4dfbd75bcd0b5f9` | 116 | road（標註） | `C-ROAD-ALGN-LBL` | B fallback：里程文字來源之一 |
| `里程` | `a8bdb57b` | 4 | road | `C-ROAD-ALGN-LBL` | B：`里程`/`stationTextRe` fallback 樁位 |
| `ROAD-里程文字` / `ROAD_T11A_中心里程` | `524f41442da8bdb57ba4e5a672` / `524f41445f543131415fa4a4a4dfa8bdb57b` | 90 / 45 | road | `C-ROAD-ALGN-LBL` | C：預設 `ROAD` 為精確比對（無 `*`），`ROAD-*` 前綴**不自動命中**，需 `ROAD-*` 萬用 ⚠️ |
| `ROAD-樁點` / `ROAD-變化樁` / `ROAD-橫交線` / `ROAD_T11A_中心座標` | 見附（同前碼法） | 105/15/105/33 | road/control | `C-ROAD-ALGN-CTRL` | C 同上需萬用字元 |
| `縱斷` / `縱斷面圖` / `縱斷面圖坡度` | `c161c25f` 等 | 72/574/— | section（縱斷面） | `C-ROAD-PROF` | — |
| `IPTXT` | ASCII | 6 | control（文字） | `C-ROAD-ALGN-CTRL`（語意） | B：IP-POINT fallback 的文字側 |

### 2.2 實測缺席項（禁止自編，誠實標示）

| 語義 | 26106 實測 | 處置 |
|---|---|---|
| tunnel 隧道 | **無任何隧道層**（`隧道`/`TUNNEL` 探針 0 命中；Sculta `contract.go:79` 亦自述「26106 has NO tunnel layer」） | 契約保留 `tunnel` 語義 + C 通用名 `TUNNEL`，本圖不出隧道段 |
| cantilever_slab 懸臂版 | **無懸臂/翼板/橋面板層**（探針 0 命中；`93210d板牆` 僅 1 實體，不得冒充） | 語義保留供改善後（improved）結構宣告，見 SPEC §7.1 `structures.slab_cantilever`；現況圖無此層 |
| rebar_dowel 植筋 | 圖層無植筋層（施工詳圖性質，非平面圖層） | 以 `structures.rebar_dowel` 宣告（SPEC §7.1），不對應圖層名 |
| `IP-POINT` | 本圖無此層名（`IP-` 探針 0；有 `IPTXT`） | B 的 IP-POINT fallback 在本圖不觸發，屬實測結果非遺漏 |

## 3. 三方關鍵字/分類器對照（原文出處）

| 來源 | 橋 | 隧道 | 涵洞/排水 | 擋土牆 | 護欄/鋪面/懸臂 |
|---|---|---|---|---|---|
| B `facilityKeywords`（GeoEarth goldset:362-368） | 橋梁/橋/bridge→橋梁 | 隧道/tunnel→隧道 | 箱涵/管涵/涵洞/涵管/culvert→涵洞；排水/邊溝/排水溝/溝渠/drainage→排水 | 擋土牆/retaining→擋土牆 | 無（邊坡/堤防另有；護欄、路面、懸臂版不在表內） |
| C `Layers.list()` 預設（Sculta contract.go:80） | `BRIDGE,LPD-_*,橋墩位置,LPD-_橋梁河道`→SegBridge | `TUNNEL`→SegTunnel | 無 culvert（v1 未映射） | 無（非 segment 型態） | 無（由 section 參數/模型參數決定） |
| C 比對方式（model.go:135-172） | unicode 精確（lowercase ASCII 不敏感）/ 前綴 `*` 萬用 / `big5:<hex>` 原始位元 | 同左 | 同左 | — | — |
| A（CivilCAD 26106 對拍） | 圖層原名保留（`source_layer`）+ 本表語義映射；格式仍 `geoearth-civilcad-contract/v1`，語意對齊本契約（SPEC 附錄 A） | | | | |

## 4. 對齊缺口與建議動作（交 Lead 排程，不在本表逕改 A/B/C 碼）

1. **C 補 culvert**：`94431箱涵`/`94432管涵`（213 實體）目前被忽略，建議 Sculta 新增 culvert segment 或至少 feature 計數輸出，並把 `94431*`/`94432*`（含 Big5 hex `...bd63b25b`/`...badeb25b`）加入預設。
2. **C 補萬用前綴**：road 預設加 `ROAD-*` 與 `ROAD_T11A_*`、`中心線`；bridge 加 `既有橋墩、橋台`（hex 見表）。
3. **B 補護欄/路面關鍵字**（選配）：facilities 產品定位為點設施標註，護欄/鋪面屬線狀設施，未命中屬設計範圍外；若要標註需另開產品語義，不在本表擴張。
4. **A 寫出**：CivilCAD 匯出時以本表把真實層名映射至 SPEC §5 典範層 + §6 材質候選，`source_layer` 保留原文、`status` 誠實標示（本圖 CRS 為量級推定 `DETECTED_NOT_VERIFIED`，見 SPEC §8.3）。

## 5. 版本

本表為 AI-EngContract v1.1.0 的附隨對照（PATCH 級文件增補，不改欄位語意）。26106 母檔或分類器變更時，須同步更新 Big5 hex、實體數與缺口欄，並保留本版歷史數字（197 層、橋墩 9 / LPD 21 / 管涵 213）以便稽核。

## 6. W4 裁定（2026-12-16，Lead）

C 的生成器圖層 `C-ROAD-PAVE`（←`97914AC路面` asphalt/alignment）、`C-ROAD-BRIDGE`（←`橋墩位置` structure）、`C-ROAD-BRIDGE2`（←`LPD-_橋梁河道` structure）已在 SPEC §5 合法化，並立生成器守則：必備真實 `source_layer`（L05）、role/material 對齊本表期望、BRIDGE 與 BRIDGE2 禁止合併、新增生成器層須先修 SPEC 並鎖定雙語言常數。W5（out/out-taipei 補標 condition/stage）由 C 下次重產處理，驗證器維持選填。
