# AI-EngContract

CivilCAD / GeoEarth / Sculta 三套共用資料交換契約（權威規格：[SPEC.md](SPEC.md) v1.0.0）。

| 路徑 | 內容 |
|---|---|
| `SPEC.md` | 契約規格：CRS（3826/4326）、工程局部 ENU、高程 TWVD2001、單位（m 典範 / mm 圖面宣告）、圖層命名表、材質列舉、模型定位、版本規則 |
| `schema/engcontract-v1.json` | JSON Schema（draft 2020-12）驗證 manifest |
| `examples/manifest.example.json` | 範例 manifest（通過 schema 驗證；座標為 CivilCAD P11 樣本註記示範值，非測量成果） |
| `ref/crs.py` | Python 參考實作（純 stdlib）：TM 正反向（級數+牛頓精化）、局部 ENU、單位、高度 fail-closed |
| `engcontract/*.go` | Go 鏡像（純 stdlib）：同等函式與型別；GeoEarth 副本位於 `AI-GeoEarth/internal/engcontract` |
| `tests/test_crs.py` | Python 測試：PROJ/pyproj 金標 G1/G2、往返 <1 mm、局部系向量、schema |
| `tools/verify_contract.py` + `tools/CHECKLIST.md` | 契約驗證工具與清單（D 路驗證者）：manifest/GLB 合規、Big5/假層/26106 缺席守衛 |

快速驗證：

```bash
python3 ref/crs.py                                    # 自檢往返
python3 -m pytest tests/ -q                           # 或 python3 -m unittest discover -s tests
go test ./engcontract/ -v
```

金標來源：G1 = AI-GeoEarth `internal/gis/twd97_test.go`（pyproj），
G2 = AI-GeoEarth `cmd/geoearth/geo_test.go`（PROJ）。台東公開約略座標僅往返自洽，不作真值。
