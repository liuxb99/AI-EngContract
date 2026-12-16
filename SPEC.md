# AI-EngContract 共用資料交換契約 v1.1.0

> CivilCAD / GeoEarth / Sculta 三套系統共用的座標、單位、高程、圖層、材質與模型定位契約。
> 本文件是唯一權威（single source of truth）；各系統的程式碼是鏡像，不得自創定義。
> 機器可讀驗證：`schema/engcontract-v1.json`（JSON Schema draft 2020-12）。
> 參考實作：`ref/crs.py`（Python，純 stdlib）、`engcontract/`（Go，純 stdlib）。
> 狀態：v1.1.0（2026-12-16，MINOR 加法增補：§7.1 結構宣告、§7.2 相機、§7.3 時態/階段，見 §9）。契約字串固定為 `engcontract/v1`。
> 真實圖層語義對照（26106）：`LAYER-SEMANTICS.md`。

## 0. 定位與既有契約的關係

- 本契約定義**共用交換層**：座標基準（CRS）、工程局部座標、高程基準、單位、圖層命名、材質列舉、模型定位、版本規則。
- 既有 `geoearth-civilcad-contract/v1`（AI-GeoEarth `internal/interop`，Schema 常數）是 GeoEarth↔CivilCAD 的**封包格式**；本契約不取代它，而是約束其中座標/單位/高程欄位的語意：兩者同義欄位以本契約為準，封包格式維持不變，待兩側同步升級後再出 v2 封包（見 §9）。
- 核心原則（沿用 GeoEarth interop 的 fail-closed 精神）：
  1. 每個座標必帶 CRS，永不默認、永不靜默重投影；
  2. 無來源的數值不得編造（高程格網偏差、單位、控制點皆然）；
  3. 驗證不過（schema / 領域守衛）就拒絕，不產出「大概對」的成果；
  4. 派生值必標 provenance 與狀態（`VERIFIED` / `DETECTED_NOT_VERIFIED` / `OPERATOR_OVERRIDE` / `LOCAL`，§8.3），不得把公開圖資定位冒充測量真值。

## 1. CRS：統一投影平面

### 1.1 規範 CRS

| 角色 | CRS | EPSG | 參數 |
|---|---|---|---|
| 工程投影平面（典範） | TWD97 / TM2 zone 121 | **3826** | 中央經線 lon0 = 121°E，k0 = 0.9999，false easting = 250,000 m，false northing = 0 m，橢球 GRS80（a = 6,378,137 m，1/f = 298.257222101） |
| 地理座標 | WGS84 | **4326** | 契約 JSON 內固定 **x = 經度 lon、y = 緯度 lat**（欄位名見 §8；此為契約慣例，不用 EPSG 權威軸序 lat/lon，避免交換歧義） |

- 所有工程幾何的典範平面是 **EPSG:3826（公尺）**；WGS84 僅作地理參照與公開圖資銜接。
- 不在本契約 v1 範圍：EPSG:3825（TM2 zone 119，lon0=119°E）、EPSG:3827/3828（TWD67 跨 datum）。GeoEarth 既有引擎支援 3825 與 3828↔3826（EPSG:15487，精度約 7 m，非測量級），但跨系統交換一律以 3826/4326 為準；需要 3825 的案場須在本契約外另行聲明 zone，禁止靜默混用 （見附錄 C）。

### 1.2 轉換定義（3826 ↔ 4326）

- 僅投影轉換（TM 正反向，以子午線弧長級數展開 + 牛頓迭代精化，參考實作即如此），**不套七參數 datum 轉換**。
  TWD97 以 GRS80 實現，與 ITRF/WGS84 對齊至數公分量級（GeoEarth `internal/gis/twd97.go` 既有聲明）；地籍/法規測量必須使用官方成果，禁止以本轉換冒充控制測量真值。
- 領域守衛（fail-closed）：緯度須在 [-80°, 84°]、經度在 [-180°, 180°]；反向投影 |x−FE|/k0 ≤ 4,000,000 m 且 |y|/k0 ≤ 10,000,000 m；非有限數值（NaN/Inf）一律拒絕。
- 精度目標：往返（4326→3826→4326 與反向）誤差 < 1 mm（參考邊界測試值附錄 B）。

### 1.3 金標對照值（權威來源，測試必須命中）

| # | EPSG:4326 (lon, lat) | EPSG:3826 (E, N) m | 來源 |
|---|---|---|---|
| G1 | (121.554946130175, 25.037085449678) | (306000, 2770000) | AI-GeoEarth `internal/gis/twd97_test.go:8-9`：pyproj 金標對（ tolerance 反向 1e-7°） |
| G2 | (120.4491, 23.4801) 嘉義市 | (193727.0892, 2597555.4166) | AI-GeoEarth `cmd/geoearth/geo_test.go:11-18`：PROJ 計算值（±0.05 m） |

台東等公開約略經緯度僅供往返自洽測試，不得當投影真值比對（PROJ 金標僅 G1/G2 兩組，誠實標示）。

## 2. 工程局部座標（Local ENU + 方位角旋轉）

工地局部圖（DWG 局部原點、施工放樣）以控制點為原點建立平面局部系。定義如下，參考實作 `LocalFrame` 與之逐字一致：

- 原點：控制點 P0，給定 EPSG:3826 (E0, N0) 與 TWVD2001 正高 H0；選填該點的 WGS84 (lon0, lat0) 作銜接。
- 方位角 `azimuth_deg` θ：局部 **+X 軸**的方位角，順時鐘自格網北起算，單位度。
  （工程習慣 X 向北、Y 向東：θ=0 時 +X=北、+Y=東。）
- 令 dE = E − E0、dN = N − N0（3826 平面差，公尺），局部座標 (x, y, z)：

```
x =  dE·sinθ + dN·cosθ        （沿 θ 方位）
y =  dE·cosθ − dN·sinθ        （θ+90° 方位，θ=0 時向東）
z =  H − H0                    （TWVD2001 正高差，公尺）
```

反向：`dE = x·sinθ + y·cosθ`，`dN = x·cosθ − y·sinθ`，`E = E0+dE, N = N0+dN, H = H0+z`。

- 此 (x, y, z) 是右手測量慣例的平面局部系（X 北、Y 東、Z 上）；模型定位的局部軸定義見 §7（模型本機軸為 X 東、Y 北），兩者不同、禁止混用，轉換須明寫。
- 驗證向量（θ=0，原點北 100 m 點 → (100, 0)；東 100 m 點 → (0, 100)；θ=90° 時北 100 m 點 → (0, −100)）。
- 已知限制：θ 用格網方位（grid azimuth）；真方位與格網方位的收斂角差 v1 不計算，原點經度若給定僅供記錄。局部系尺度視為與 3826 平面同尺（k0 效應由設計者吸收），大範圍（>5 km）應以控制點網平差後再宣告。

## 3. 高程基準：TWVD2001 正高

- 契約典範高程是 **TWVD2001 正高 H（orthometric height，公尺）**，與內政部 DTM（.hdr 宣告 TWVD2001 / EPSG:3826）同基準。
- 橢球高 h（GNSS）與正高 H 的關係：`h = H + N`，N 為大地水準面起伏（geoid undulation）。台灣 N 約 20–25 m 且全島變化達數公尺，**不得以常數猜測**。
- Manifest 的 `vertical` 物件必備欄位（地形/高程轉換參數）：

| 欄位 | 型別 | 說明 |
|---|---|---|
| `datum` | enum | `TWVD2001` \| `ellipsoidal` \| `orthometric` \| `unknown` |
| `height_type` | enum | `orthometric`（H，典範）\| `ellipsoidal`（h） |
| `geoid_offset_m` | number | 該資料水面距橢球面的 N（m）；典範正高且無轉換時為 0 |
| `geoid_source` | string | N 的來源（格網名/成果表/宣告來源）；`geoid_offset_m ≠ 0` 時必填 |

- 轉換規則（fail-closed，沿用 GeoEarth `internal/gis/vertical.go` 的 `ErrNoGeoidModel` 精神）：
  h→H 或 H→h 必須持有具來源的 N（格網內插或具名 offset）；無來源即拒絕轉換，不得把 h 當 H 混用。
  參考實作函式：`convert_height(value, from_offset_m, to_offset_m, source)`，任一 offset ≠ 0 而 source 為空 → 錯誤。
- 地形高程（DEM 採樣、斷面地面線）一律宣告為 TWVD2001 正高並附 `terrain` provenance（§8）；NoData 不得補 0 冒充（沿用 GeoEarth drape/map 精神）。

## 4. 單位

- **契約內一切長度一律公尺（m）**：座標、里程、高程、尺寸、偏移、尺度換算後的圖形皆是 m。角度一律度（deg)，方位角順時鐘自北。
- 圖面（DWG）若以 mm 繪製，交換時必須在 manifest 宣告，且**只能以宣告權威換算**：

| 欄位 | 說明 |
|---|---|
| `units.length` | 契約輸出單位；固定 `"m"` |
| `units.drawing_units` | 原圖單位：`m` \| `mm` \| `cm`（預設視同 `m`，但圖面非 m 時必填） |
| `units.unit_scale_to_m` | 原圖 1 單位 = 幾公尺：mm → 0.001，cm → 0.01，m → 1.0；`drawing_units ≠ m` 時必填 |

- DWG `$INSUNITS = 0`（unitless，實測多數圖如此）時**禁止假設**，匯入者必須由圖框註記/已知量級宣告 `drawing_units` 並記錄於 provenance；量級偵測只能產出 `DETECTED_NOT_VERIFIED`。
- 換算函式（參考實作）：`convert_length(value, from_unit, to_unit)`，單位集 `{m, mm, cm, km}`，1 km = 1000 m、1 mm = 0.001 m；未知單位拒絕。
- **唯一例外**：`structures.rebar_dowel.diameter_mm`（§7.1）以欄位名自明單位 mm（對應 D16 等鋼筋標稱），是全契約僅有的一個 mm 欄位；其餘一切尺寸皆 m。

## 5. 圖層命名表（典範層）

原則：典範名為大寫 ASCII（`^[A-Z0-9][A-Z0-9_-]*$`）；原圖層名永遠保留於 `source_layer`（無損往返）；語意以 `role` 欄位標示，不靠猜層名。
典範表源自 AI-CivilCAD 實測 1,830 圖層名歸納的建議標準化名稱（`docs/zh/2026-11-02_P11_…§5.2`）與 Civil 3D 內建層。

| 典範層名 | role | 語意 | 實測對應舊名（例） |
|---|---|---|---|
| `C-ROAD-ALGN` | alignment | 平面中心線/線形 | `中心線`、`CL` |
| `C-ROAD-ALGN-LBL` | alignment | 樁號/里程標註 | `中心線標註`、`里程` |
| `C-ROAD-ALGN-CTRL` | control | IP/BP 控制點 | `IP-POINT`、`BP` |
| `C-ROAD-PROF` | profile | 縱斷面設計線 | `設計`、`縱斷面圖` |
| `C-TOPO-EXIST` | profile | 地面線（現況） | `地面線` |
| `C-ROAD-SCTN` | section | 橫斷面幾何 | `LCD-CEN`、`01標-斷面` |
| `C-TOPO-PNTS` | terrain | 測量點 | `3DPOINT`、`S-INSERT` |
| `C-TOPO-CONT` | terrain | 等高線 | `3DPLINE` |
| `C-TOPO-FEAT` | feature | 地形特徵 | `C-TOPO-FEAT`（Civil 3D 原名保留） |
| `C-STRM-PIPE` | drainage | 排水管 | `排水水路-集水井` |
| `C-STRM-STRC` | drainage | 排水結構 | `暗溝-第一標`、`DISH` |
| `C-ROAD-RETWALL` | structure | 擋土牆 | `擋土牆`、`1-擋土措施` |
| `C-ROAD-FEAT` | feature | 道路附屬 | `護欄`、`94438紐澤西護欄` |
| `C-ROAD-RWAY` | feature | 路權線 | `路權線` |
| `C-ROAD-PAVE` | alignment | 生成器鋪面（Sculta 由路面源層生成，見下方生成器規則） | `97914AC路面`、`97915PC路面` |
| `C-ROAD-BRIDGE` | structure | 生成器橋墩/橋台（由橋墩源層生成） | `橋墩位置` |
| `C-ROAD-BRIDGE2` | structure | 生成器橋梁河道線（由 LPD 源層生成） | `LPD-_橋梁河道` |
| `C-ROAD-CORR` / `C-ROAD-LINK` / `C-ROAD-SHAP` / `C-ROAD-MARK` | alignment/feature | Civil 3D 走廊/連結/斷面形/標線 | 同名直接沿用 |
| `TIT-FRAME` / `TIT-TEXT` | title | 圖框/標題欄 | `TIT` |
| `ANNO-DIM` / `ANNO-TEXT` | annotation | 標註/文字 | `DIM`、`TXT/TEXT/CTEXT` |
| `DEFPOINTS` | annotation | 不出圖輔助（專用，禁止承載正式幾何） | `Defpoints` |

**生成器圖層規則（2026-12-16 Lead 裁定 W4，合法化 `C-ROAD-PAVE`/`C-ROAD-BRIDGE`/`C-ROAD-BRIDGE2`）**：此三層是 Sculta 模型生成器的專用典範層（非 DWG 原生層名），使用條件：

1. 每層必備 `source_layer`，且必須存在於來源 DWG 圖層表（驗證器 L05 守衛）；`entity_count` 應為生成當時的來源實體計數。
2. `role`/`material` 必須對齊 `LAYER-SEMANTICS.md` 的期望：`C-ROAD-PAVE` ← AC 路面為 `asphalt`、PC 路面為 `concrete`，role=`alignment`；`C-ROAD-BRIDGE`/`C-ROAD-BRIDGE2` role=`structure`，material 無另證據時為 `unknown`（橋墩 RC/鋼不猜）。
3. `C-ROAD-BRIDGE`（橋墩位置：墩台點位）與 `C-ROAD-BRIDGE2`（LPD-_橋梁河道：橋址/河道線形）語義域不同，**禁止合併**。
4. 新增任何生成器圖層須先修本表並同步雙語言常數與測試鎖定（`CANONICAL_GENERATOR_LAYERS`），禁止系統自創近似名稱——此即 W4 的長期守則。

禁止：依賴 `AECC_*` 圖層命名（實測 0 命中）；把數字層（`0`/`1`/`7`/`8`）或 `圖層 1` 當語義層。無法歸類者用 `source_layer` 原名 + role=`other`，不得自創近似典範名冒充。

26106（`1151116_plan_profile.dwg`，197 層）真實層名 → 本表典範層/語義的逐項對照（含 Big5 hex、實體數、缺席項：隧道/懸臂版/植筋圖層實測不存在）、以及與 GeoEarth facilities 關鍵字表、Sculta classifier 的對齊缺口，見 **`LAYER-SEMANTICS.md`**（本表之證據附錄，PATCH 級文件）。

## 6. 材質列舉（material enum）

`material` 欄位僅允許下列值（schema enum，三方一致）；細節（強度、級配）放選填的同層 `material_detail` 字串，不編入列舉：

| 值 | 中文 | 備註 |
|---|---|---|
| `concrete` | 混凝土 | RC/預力/無筋不分（v1） |
| `asphalt` | 瀝青（鋪面） | |
| `steel` | 鋼 | 牌號另記 detail |
| `rock` | 岩盤 | |
| `soil` | 土 | |
| `gravel` | 礫石/級配 | |
| `timber` | 木材 | |
| `masonry` | 砌體 | 磚石造 |
| `water` | 水體 | |
| `void` | 虛空（排除體） | 布林運算/開挖體積 |
| `unknown` | 未知 | 預設；誠實標示，不得猜測 |
| `other` | 其他 | v1 不擴充字串前綴，細節記 detail |

未知材質值（含未來版本新增）消費端必須保留原值並視為 `other` 處理，不得崩潰或改寫（§9）。

## 7. 模型定位（placement）

Sculta 模型 / CivilCAD 3D 實體放進工程場景的宣告（`models[]` 元素）：

| 欄位 | 型別 | 說明 |
|---|---|---|
| `name` | string | 模型識別名（必填） |
| `layer` | string | 所屬典範圖層（§5），選填 |
| `material` | enum | §6 列舉，選填（預設 `unknown`） |
| `origin` | {x, y, z} | 模型原點在 `origin_crs` 內的座標（m）。`origin_crs=3826` 時 x=E, y=N, z=TWVD2001 正高 H；4326 時 x=lon, y=lat, z=H |
| `origin_crs` | enum | `3826` \| `4326`（必填，與 origin 配套） |
| `rotation_euler_deg` | [rx, ry, rz] | 與四元數**二選一**（schema oneOf）。定義：R = Rz(rz)·Ry(ry)·Rx(rx)，左乘行向量慣例（column-vector，內在 ZYX = 外在 XYZ 的逆序合成，文件與實作必須同此式） |
| `rotation_quaternion` | [w, x, y, z] | 單位四元數（模 ≈ 1，驗證容差 1e-6）；與 euler 不可同時給 |
| `scale` | number | 均勻尺度 > 0（預設 1.0）；非等比尺度 v1 不支援，待 v2 |

- 模型本機軸意涵：+X 東、+Y 北、+Z 上（ENU 右手系，x×y=z）；placement 把本機座標經 R·scale 後平移至 origin。
- 未給旋轉 = 單位旋轉；未給 scale = 1.0。禁止在旋轉欄位混入弧度。

### 7.1 結構宣告（structures，v1.1.0 加法增補）

施工流程的結構尺寸與材質以 `structures` 物件宣告（schema `$defs/structures`），三個子物件皆選填、給了就必須完整：

| 子物件 | 必填欄位 | 選填欄位 | 語意 |
|---|---|---|---|
| `slab_cantilever` 懸臂版 | `cantilever_width_m`（挑出寬度 m，>0）、`thickness_m`（版厚 m，>0）、`material`（§6） | `length_m`、`material_detail` | 橋面板懸臂/挑版；26106 現況圖無對應圖層（`LAYER-SEMANTICS.md` §2.2），屬改善後結構宣告 |
| `wall_existing` 既有擋土牆 | `height_m`（牆高 m，>0）、`material` | `thickness_m`、`length_m`、`material_detail` | 既有擋土牆量測宣告（對應 `94433擋土牆` 語義，尺寸以測量為準，不由圖層推定） |
| `rebar_dowel` 植筋 | `diameter_mm`（公稱直徑 mm，>0，§4 唯一 mm 例外）、`material`（慣例 `steel`） | `spacing_m`（間距）、`embedment_m`（埋深）、`count`、`material_detail` | 新舊混凝土界面植筋（lacing/dowel），例 D16 = `diameter_mm: 16` |

### 7.2 共用相機參數（camera，v1.1.0 加法增補）

供 GeoEarth（B）與渲染（E）以**同一視角**對照出圖：`camera.origin_crs`（3826/4326，解讀慣例同 placement 的 origin）+ `position` [x,y,z] + `target` [x,y,z]（必填三元組）；選填 `fov_vertical_deg`（(0,180) 開區間）、`aspect` [w,h] 正整數比例（如 [16,9]）、`up` [x,y,z]（預設 [0,0,1]）。

### 7.3 時態與階段（v1.1.0 加法增補）

| 欄位 | 值 | 說明 |
|---|---|---|
| `condition` | `existing` \| `improved` | 現況 / 改善後。同一工址的兩態比較（B/E 對照）以此區分，禁止混述 |
| `construction_stage` | `stage1` \| `stage2` | 一階段 / 二階段施工。與 `condition` 正交（改善後一階段、改善後二階段皆可） |

## 8. Manifest（交換封包字典）

機器定義：`schema/engcontract-v1.json`。要點：

### 8.1 必備

`schema`（固定 `engcontract/v1`）、`contract_version`（semver，§9）、`units`（§4）、`crs`（主平面宣告：`epsg` ∈ {3826, 4326}、`status`）、`vertical`（§3）。
其餘（`frame` 局部系、`layers`、`models`、`terrain`、`control_points`、`bbox_twd97`，以及 v1.1.0 新增的 `condition`、`construction_stage`、`structures`、`camera`）依資料性質選填，但用了就必須完整合法。

### 8.2 座標欄位慣例

- 3826：`e_m`/`n_m`（或點的 `x`=E、`y`=N 並在該物件宣告 epsg）；4326：`lon`/`lat`（JSON 點物件以 `x`=lon、`y`=lat 時必須同宣告 epsg=4326）。
- `bbox_twd97 = [minE, minN, maxE, maxN]`（公尺，3826 平面）。
- schema 為前向相容：頂層 `additionalProperties: true`，消費端忽略未知選填欄位（§9）。

### 8.3 狀態詞彙（status）

`VERIFIED`（經獨立真值驗證）> `OPERATOR_OVERRIDE`（人為宣告）> `DETECTED_NOT_VERIFIED`（量級偵測推定）> `LOCAL`（局部系無絕對基準）。
`crs.status`、`control_points[].status` 等皆用同一詞彙；公開圖資（OSM/NLSC 等）定位不得標 `VERIFIED`。

### 8.4 範例

`examples/manifest.example.json`：台9 場景示範（3826 主平面、TWVD2001、局部系、圖層映射、模型定位與控制點），通過 schema 驗證與參考實作往返測試。

## 9. 版本規則

- `contract_version` 是 semver `MAJOR.MINOR.PATCH`（例 `1.0.0`）；`schema` 字串 `engcontract/v1` 鎖定 MAJOR。
- **MAJOR**（v2）：刪欄位、改欄位語意、刪列舉值、改軸序/單位定義等破壞變更。消費端遇不支援的 MAJOR 必須拒絕，不得默默解讀。
- **MINOR**：僅新增選填欄位/新列舉值。舊消費端忽略未知選填欄位；遇未知列舉值保留並降級處理（材質→`other`、role→`other`）。v1.1.0 即此類：新增 `condition`/`construction_stage`/`structures`/`camera`，`contract_version` 由 1.0.0 升 1.1.0，`schema` 維持 `engcontract/v1`。
- **PATCH**：文件/範例/實作修正，不改欄位語意。
- 變更紀律：任何語意變更先改本 SPEC 與 schema，兩語言參考實作同步與測試同 PR；已發布列舉值永不回收復用。
- 既有 `geoearth-civilcad-contract/v1` 的升版（若需引用本契約欄位）以其自身版本規則另行宣告，不自動跟隨本契約版號。

## 10. 驗證與一致性

- 交付前：python `ref/crs.py` 與 Go `engcontract/` 兩實作的金標（G1/G2）、往返 <1 mm、局部系向量、單位/高度 fail-closed 測試全綠（證據數字見專案交付紀錄）。
- 消費端實作檢查表：schema 驗證 → 領域守衛 → 單位/高度來源 → status 誠實標示，任一不過即拒絕並回報原因。
- 機讀驗證工具：`tools/verify_contract.py`（manifest/GLB/假層守衛/Big5/26106 缺席守衛）+ 人工清單 `tools/CHECKLIST.md`；交付驗收以其 FAIL 清零為放行條件之一。

## 附錄 A：CivilCAD 鏡像建議（僅建議，不改 CivilCAD 碼）

> 本附錄供 A 路參考；D 路不修改 AI-CivilCAD 任何檔案，避免與 A 路衝突。CivilCAD 為 Go 專案，建議如下：

1. 新增 `internal/engcontract/`，內容與本 repo `engcontract/` 逐檔相同（同 package 行、同函式名），僅改檔案頭註解的出典一行；CI 加「與 AI-EngContract diff 檢查」，漂移即紅燈。
2. DWG 匯入路徑：讀 `$INSUNITS` 與量級 → 產出 `units` 宣告（unitless 時標 `DETECTED_NOT_VERIFIED` 人工確認）；圖層名經對照表（§5）映射 role，原文存 `source_layer`。
3. 幾何輸出：依 §1/§4 寫出 3826 公尺座標，不在 CivilCAD 內重寫 TM 公式（呼叫鏡像函式）。
4. 待 A 路排程：鏡像落地與 `geoearth-civilcad-contract/v1` 欄位對齊（`crs.epsg/status`、`vertical` 宣告）另開變更單，格式不變、語意對齊本契約。

## 附錄 B：數值證據（金標與往返）

- 金標 G1/G2 見 §1.3（pyproj/PROJ 來源，repo 內既有測試值）。
- 往返案例：嘉義 (120.4491, 23.4801)、台北金標點、台東公開約略點 (121.15, 22.75)（僅自洽，非真值）、(250000, 2600020)、(193000, 2500000)、(320000, 2650000) 的 3826 往返。實測最大誤差由測試輸出（門檻 < 1 mm），見交付紀錄。
- 公式出典：AI-GeoEarth `internal/gis/twd97.go`（Snyder TM 級數）與 `tools/gps-map/twd97.py`；本 repo 參考實作在此基礎上加反向牛頓精化。

## 附錄 C：範圍外與限制

- TWD97[2020] 與 TWD97 原版差異（公分級）、台灣大地水準面格網本身、七參數轉換、收斂角計算、非等比 scale、依 EPSG 權威軸序 (lat, lon) 的輸入：皆不在 v1。
- TM 級數在遠離中央經線（|lon−121°| 大）精度下降；契約適用範圍為台灣本島與離島（lon 約 118–123°）；守衛拒絕明顯越界值，但邊界附近請以金標測試自驗。
- 本契約是交換格式與座標語意，不是測量成果的法律效力來源。
