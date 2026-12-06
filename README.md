# 少量多樣鞋類組裝線的動態瓶頸與投料決策模擬

[研究成果報告（PDF）](footwear_simulation/docs/footwear-simulation-report.pdf) · [實驗 Notebook](footwear_simulation_walkthrough.ipynb)

在規劃鞋類組裝線的研究時，我想先弄清楚兩件事：同一班接到的鞋款數量相同，只改變到單順序，應該優先改善的工站會不會變？如果能更早看到各站的排隊狀況，現場該不該調整投料時間？

我先用 Python 建立攀鞋、上膠與貼合三站的離散事件模擬。每班模擬 480 分鐘，比較 40 批與 44 批兩種到單量，每個到單量與款式時序組合各做 120 次。現階段使用合成資料，目的是先把比較方法做出來，確認進工廠後要蒐集哪些紀錄。

## 我觀察到的結果

- **到單順序會改變優先改善的工站。** 每班 40 批、A 款集中在前段且 C 款集中在後段時，前段縮短攀鞋工時 10%，平均到班末多完成 10.07 雙。後段縮短貼合工時 10%，平均多完成 10.30 雙。
- **線內批數變少，仍要看投料前等了多久。** 每班 44 批、款式班內轉移時，加入 5 批上限使線內在製品下降，投料前等待卻平均增加約 33 至 37 分鐘。在同樣有 5 批上限的情況下，使用檢查當下的工站資料比使用 45 分鐘前的資料，平均準交率高 4.73 個百分點。
- **這次測試中，預測規則未改善整線產出。** 用同一份工站資料比較立即投料與延到下次檢查，規則 E 在四組情境都選擇立即投料，與固定投料組結果相同。若預估準交與完工都相同時仍為了減少線內在製品而延後，投料前等待會增加，準交率也下降。

進入正式研究後，我想優先取得工站緩衝容量、工時、換款、停機與回報時間。這些資料能讓我用保留班次驗證模型，進一步比較哪些情況適合暫緩投料，例如貼合站前已放滿且上膠工站即將完工時。

## 想看程式或重跑

- [模擬模型](footwear_simulation/footwear_sim/model.py)與[實驗程式](footwear_simulation/footwear_sim/experiment.py)
- [結果摘要](footwear_simulation/results/summary.json)、[逐班結果](footwear_simulation/results/runs.csv)與[工站縮時實驗](footwear_simulation/results/bottleneck_probes.csv)
- [事件紀錄範例](footwear_simulation/results/sample_event_trace.csv)與[投料判斷範例](footwear_simulation/results/sample_release_decisions.csv)

模擬與測試只需 Python 3.10 以上。從專案根目錄執行：

```bash
cd footwear_simulation
python -m unittest discover -s tests -v
python -m footwear_sim.experiment --reps 120 --out results_rerun
```

如需重生報告，可以從同一資料夾執行 `python scripts/make_report.py --summary results_rerun/summary.json --out results_rerun/report.html` 產生可列印的 HTML。若要以程式輸出 PDF，可安裝 ReportLab 並執行 `python scripts/print_report.py --summary results_rerun/summary.json --out results_rerun/report.pdf`。可用 `--regular-font`、`--bold-font` 指定支援繁體中文的 TrueType 字型。
