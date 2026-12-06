# 少量多樣鞋類組裝線的動態瓶頸與投料決策模擬

[研究方法與試驗結果（PDF）](footwear_simulation/docs/footwear-simulation-report.pdf)  
[閱讀並重跑 Notebook](footwear_simulation_walkthrough.ipynb)

本專題用 Python 離散事件模型模擬攀鞋、上膠、貼合三站。資料為合成參數。E 方案以當下事件狀態推演投料時點，實廠資料接入與驗證屬後續工作。

## 實驗內容

1. **班內瓶頸**。固定各鞋款的整班批數、每批雙數、到單時點與交期，只改變鞋款在班內出現的順序。前後時窗各測三站加工時間縮短 10% 的效果。
2. **投料與回報**。在無上限／線內上限 5 批、使用目前快照／45 分鐘前快照之間做二因子比較。各方案共用派工規則及人力。
3. **投料時點**。D 有空位即投料。E 比較立即與等到下一個檢查點投料，並在預估逾期批數與完成雙數相同時立即投料。E0 另讓線內在製品成為平手時的第三判斷項，用來檢查延後是否只是把等待移到線外。

## 重跑方式

Python 3.10 以上。核心模擬及測試只使用標準函式庫。解壓縮後，在終端機進入 `footwear_simulation`：

```bash
cd footwear_simulation
python -m unittest discover -s tests -v
python -m footwear_sim.experiment --reps 120 --out results
python scripts/make_report.py
```

最後一行輸出可直接用瀏覽器列印的 HTML。若要由程式直接寫出 PDF，可以安裝 ReportLab 後執行 `python scripts/print_report.py`。可以透過 `--regular-font` 與 `--bold-font` 指定支援繁體中文的 TrueType 字型。要保留本次結果可改用新資料夾作為 `--out`，再以 `--summary` 指向該資料夾的 JSON。

## 程式與資料

| 檔案 | 用途 |
|---|---|
| [model.py](footwear_simulation/footwear_sim/model.py) | 批次事件、三站加工、換款、共用人力、線內上限與投料時點推演 |
| [experiment.py](footwear_simulation/footwear_sim/experiment.py) | 40／44 批、兩種到單時序與配對差 |
| [test_model.py](footwear_simulation/tests/test_model.py) | 包含手算對照、班末指標、延期保護、款式配對與未來資訊檢查 |
| [summary.json](footwear_simulation/results/summary.json) | PDF 使用的平均值與配對信賴區間。準交率以 0 到 1 儲存 |
| [runs.csv](footwear_simulation/results/runs.csv) | 各方案逐班的完工、準交、線內在製品與投料前等待 |
| [bottleneck_probes.csv](footwear_simulation/results/bottleneck_probes.csv) | 各時窗逐站縮時的配對差 |
| [sample_event_trace.csv](footwear_simulation/results/sample_event_trace.csv) | 各負荷與時序的種子 20000，E 與 E0 的工單、批次、工站及事件時間 |
| [sample_release_decisions.csv](footwear_simulation/results/sample_release_decisions.csv) | 同一批示範班次的投料時點。immediate／delay 的三欄依序為預估逾期批數、完成雙數的負值、線內批分鐘 |
