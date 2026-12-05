# 少量多樣鞋類產線｜Python 離散事件模擬

本專題以**合成資料**實作研究問題。攀鞋、上膠、貼合是示範工站。加工、換款、交期與成本皆為建模假設，未用於估計實際鞋廠績效。

[閱讀程式與圖表（Notebook）](footwear_simulation_walkthrough.ipynb) · [閱讀四頁研究成果報告（PDF）](footwear_simulation/docs/footwear-simulation-report.pdf) · [查看模擬核心](../footwear_simulation/footwear_sim/model.py) · [查看完整實驗結果](../footwear_simulation/results/)
## 示範結果

模型依序模擬攀鞋、上膠與貼合。每班 50 批的情境下，將一個工站的加工時間縮短 10%，其餘條件固定。不同款式組合下，對整線產出最有影響的工站如下。

| 款式組合 | 優先檢查的工站 | 估計每班增加 |
|---|---|---:|
| A 款為主 | 攀鞋 | 34.3 雙 |
| B 款為主 | 上膠 | 26.3 雙 |
| C 款為主 | 貼合 | 33.2 雙 |

專題另比較在製品上限、人力調度、回報延遲及自動上膠。兩種負載共 960 組正式模擬複製，包含 9 項模型測試。模型使用合成資料，結果適用於本專題設定的示範條件。

## 重跑實驗

使用 Python 3.10 或更新版本。模擬、統計與測試只使用 Python 標準函式庫。從 repository 根目錄進入 `footwear_simulation/` 後執行。

```bash
python -m unittest discover -s tests -v
python -m footwear_sim.experiment --reps 120 --lots 50 --out results
python -m footwear_sim.experiment --reps 120 --lots 40 --out results/normal_load
```

Windows 若使用 Python Launcher，將指令開頭的 `python` 換成 `py -3`。重跑會覆寫指定輸出路徑內的 CSV 與 JSON。若要保留交付結果，可將 `--out` 改成新資料夾。

選用的報告重生功能需另安裝 ReportLab。完成兩組實驗後執行：

```bash
python -m pip install -r requirements-report.txt
python scripts/make_report.py --results results --out footwear_report.pdf
```

## 要讀哪些檔案

| 檔案 | 內容 |
|---|---|
| `footwear_sim/model.py` | 事件佇列、站前排隊、款式相依換款、WIP 投料限制、機動人力與資訊延遲 |
| `footwear_sim/experiment.py` | WIP 上限校準、配對策略比較、產能擾動、設備敏感度與損益平衡 |
| `tests/test_model.py` | 單批手算、換款、資源限制、截面指標、資料配對與錯誤輸入 |
| `results/runs.csv` | 逐策略、款式與種子的模擬輸出。比率欄位使用 0 到 1 |
| `results/bottleneck_probes.csv` | 各站單獨減少 10% 加工時間後，相對同種子基準的變化 |
| `results/hourly_utilization.csv` | 基準線各時段的占用率，包含加工及換款 |
| `results/robot_sensitivity.csv` | 改變自動上膠的加工時間倍率，相對 S3 的配對差與區間 |
| `results/investment.csv` | 投資增量成本與損益平衡。若無正向增量，門檻留白 |
| `results/calibration.csv` | 四個投料上限的校準結果 |
| `results/summary.json` | 圖表所用彙總結果，含信賴區間與實驗設定 |
| `results/normal_load/` | 每班 40 批的第二組實驗，輸出結構相同 |

## 如何理解模型

- 每次模擬從空線開始。訂單在約 390 分鐘內到達，觀測窗為 480 分鐘。班末產出與平均 WIP 固定在觀測窗內計算。準交率和平均延誤持續追蹤同批訂單至完工。跨班時人機服務率延用，這是有限期間模型的假設。
- A、B、C 代表三種匿名款式家族。各家族走相同工序，但加工時間不同。換款矩陣依各工站與前一款式設定，新款與前款相同時換款時間為零。
- 每站一台設備與一名既有人員，另有一名可支援攀鞋或上膠的跨訓人員。支援同一批次至完工，不能同時支援兩站。模型只對加工時間套用 20% 的支援倍率，換款時間單獨計算。
- S0 是無投料上限／固定支援上膠。S1 只增加 WIP 上限。S2 改成依站前工作量與交期緊迫度派出機動人力，用 45 分鐘前的快照。S3 以最近一次快照執行相同規則。S2、S3 都每 15 分鐘檢視一次。S4 再增加自動上膠情境，加工與換款時間分別設定成 S3 的 65% 和 70%。
- 每一負載下，各款式組合使用 30 個獨立校準種子選 WIP 上限。先找平均延誤最小的設定，再於每批平均延誤差距 1 分鐘內選 WIP 最低者。正式比較使用另外 120 個種子。各情境以相同種子配對批量、到單、急單標記及加工時間擾動。
- 報告給的是配對差的 95% 近似信賴區間，反映合成實驗的抽樣波動。這些區間不涵蓋現場參數、報價、導入停線或驗證資料不足等不確定性。
- 財務試算用新台幣、五年、折現率 5% 和一年 250 班設計比較情境。S3 的增量資本支出為 12 萬元、年維運 1.8 萬元。S4 相對 S3 的增量資本支出為 150 萬元、年維運 10.5 萬元。將資本支出年金化後與年維運相加，除以每年多準交的批數，得出每多準交一批須創造的最低價值。此數字不代表鞋廠實際收益。

## 從示範模型到場域研究

優先蒐集去識別化的批次工站進出時間、換款起訖、班次內人機可用量、訂單交期與實際回報延遲。以較早時段估計參數，再以保留時段比較班末產出、站前等待與準交率。取得設備報價與導入條件後，才進行個案投資評估。

研究設計參考 Yang, Kuo, Su, & Hou (2015), *Journal of Manufacturing Systems*, 34, 66–73。<https://doi.org/10.1016/j.jmsy.2014.11.010>
