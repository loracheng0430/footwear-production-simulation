"""Turn experiment JSON into a grayscale, print-ready Traditional Chinese report."""
from argparse import ArgumentParser
from html import escape
import json
from pathlib import Path

LABEL = {"uniform": "固定比例", "shift": "班內轉移"}
STATIONS = ("lasting", "gluing", "bonding")


def table(caption, columns, rows, numeric=()):
    def row(values, element):
        return "<tr>" + "".join(
            f'<{element} class="{"num" if i in numeric else "text"}">{escape(str(cell))}</{element}>'
            for i, cell in enumerate(values)
        ) + "</tr>"
    return (f"<figure><figcaption>{escape(caption)}</figcaption><table><thead>"
            + row(columns, "th") + "</thead><tbody>"
            + "".join(row(values, "td") for values in rows) + "</tbody></table></figure>")


def paragraph(text):
    return "<p>" + escape(text) + "</p>"


def note(text):
    return '<p class="note">' + escape(text) + "</p>"


def title(text):
    return "<h2>" + escape(text) + "</h2>"


def page(body, number):
    return f'<article>{body}<footer>鞋類組裝線離散事件模擬<span>{number}</span></footer></article>'


def stat(group, metric, digits=2):
    scale = 100 if metric == "shift_on_time" else 1
    return f"{group[metric]['mean'] * scale:.{digits}f}"


def contrast(group, metric, digits=2):
    scale = 100 if metric == "shift_on_time" else 1
    get = lambda key: group[metric][key] * scale
    return f"{get('mean'):+.{digits}f} [{get('low'):+.{digits}f}, {get('high'):+.{digits}f}]"


def report(data):
    conditions = data["conditions"]
    p1 = """
<h1>少量多樣鞋類組裝線的動態瓶頸<br>與投料決策模擬</h1>
<p class="subtitle">研究方法與合成資料試驗</p>"""
    p1 += paragraph("我想先弄清楚，同一班各款的訂單量一樣，只改變到單順序，哪一站最值得先改善。也想比較工站回報提早後，投料或人力支援的決定會不會跟著改變。申請階段尚未取得合作工廠的資料，因此先用合成訂單建立 Python 模型，確認方法可行，並整理正式研究要蒐集的資料。")
    p1 += title("一、研究設計")
    p1 += paragraph("以攀鞋、上膠、貼合三個連續工站為例，先比較款式到單時序對瓶頸的影響，再分開檢驗投料上限、工站回報延遲，最後比較固定投料與依工站狀態預測的投料方式。各班從空線開始。每站一台設備，另有一名跨訓人員能支援攀鞋或上膠，支援單批至完工，該批加工時間縮短 20%。")
    p1 += table("表 1　模型輸入與假設", ("項目", "設定"), [
        ("工單與批次", "示範中每個工單一批，每批 8 至 16 雙（等機率）。前 390 分鐘按批數切成等長區間，每區隨機到一批。"),
        ("交期", "每班抽取約六分之一批次為急單，到單後 66 分鐘到期。一般單為 120 分鐘。"),
        ("加工時間", "攀鞋／上膠／貼合，A：0.86／0.46／0.49，B：0.47／0.92／0.51，C：0.56／0.54／0.95。單位為分鐘／雙，逐站乘以平均為 1、對數標準差為 0.16 的擾動。"),
        ("換款時間", "款式與前一批不同時，依工站與前款計 4 至 7 分鐘。班初第一批免換款。"),
        ("資源與順序", "批次依序經三站。線內同站先到先做，各站之間採無上限緩衝，另測全線在製品上限。"),
    ])
    p1 += title("二、績效指標")
    p1 += paragraph("每班產出為 480 分鐘內完工的雙數。準交率分母為班內到期批次，超過各自交期或班末仍未完工者列為逾期。在製品為班內已投料但未完工批數的時間加權平均。投料前等待從到單計至投料，未投料者只計到班末。")
    p1 += note(f"每種負荷與款式時序各跑 {data['reps']} 班。方案共用同一批訂單、亂數加工擾動及急單設定，按種子配對。區間為合成實驗差值的近似 95% 信賴區間。所有參數均為合成設定。")

    p2 = title("三、班內款式時序與瓶頸檢驗")
    p2 += paragraph("固定全班各款總批數、到單時點、每批雙數和交期，只改變款式先後。固定比例組使兩段款式分布接近，班內轉移組把 A 款集中在前段、C 款集中在後段。以第 195 分鐘切分兩個時窗，後段持續觀測至班末。")
    p2 += table("表 2　到單款式分布（A／B／C 批數）", ("每班到單", "時序", "前段", "後段"), [
        (40, "固定比例", "8／6／6", "8／6／6"), (40, "班內轉移", "12／6／2", "4／6／10"),
        (44, "固定比例", "9／6／7", "9／7／6"), (44, "班內轉移", "13／6／3", "5／7／10"),
    ], (2, 3))
    p2 += paragraph("瓶頸測試固定跨訓人員支援上膠。從相同輸入重跑，只把指定時窗內開始該站作業的批次，其加工時間縮短 10%，換款時間照原設定。以班末增產量判定該時窗優先改善的工站。")
    rows = []
    for lots, groups in conditions.items():
        for pattern, group in groups.items():
            for segment, window in group["probes"].items():
                rows.append((lots, LABEL[pattern], "前段" if segment == "early" else "後段",
                             *(f"{window[k]['mean']:+.2f}" for k in STATIONS)))
    p2 += table("表 3　單站縮時 10% 的平均班末增產（雙／班）",
                ("每班到單", "時序", "縮時時窗", "攀鞋", "上膠", "貼合"), rows, (3, 4, 5))
    first = conditions["40"]["shift"]["probes"]
    p2 += paragraph(f"以 40 批班內轉移組為例，前段改善攀鞋平均增產 {first['early']['lasting']['mean']:.2f} 雙，後段改善貼合平均增產 {first['late']['bonding']['mean']:.2f} 雙。固定比例組則在前、後段都以攀鞋的平均增產最高。工站排序以本組合成參數和班末產出為依據。")

    p3 = title("四、投料上限與回報延遲")
    p3 += paragraph("採二因子、四情境。第一因子為無上限或線內最多 5 批。第二因子為目前檢查點快照或使用 45 分鐘前快照。每 15 分鐘依相同規則評估攀鞋與上膠的站前工作量，交期剩不到 60 分鐘的排隊批次加權 1.5 倍，再安排一名跨訓人員支援。")
    sets = [("A", "無", "45 分鐘"), ("B", "5 批", "45 分鐘"), ("C", "無", "0 分鐘"), ("D", "5 批", "0 分鐘")]
    p3 += table("表 4　實驗因子", ("情境", "線內上限", "回報延遲"), sets)
    p3 += paragraph("表 5 以 44 批、班內轉移組為例。用 D − B 評估有投料上限時回報提速的影響，用 (D − C) − (B − A) 檢查投料與回報是否出現交互作用。完整負荷與時序對照見實驗輸出。")
    higher = conditions["44"]["shift"]
    p3 += table("表 5　44 批、班內轉移的配對差（平均值與近似 95% 信賴區間）",
                ("比較", "產出（雙／班）", "準交（百分點）", "投料前等待（分）"), [
        (label, *(contrast(higher["contrasts"][key], m) for m in
                  ("throughput", "shift_on_time", "shift_prerelease")))
        for label, key in (("延遲下加入上限", "B-A"), ("提速下加入上限", "D-C"),
                           ("有上限時提速", "D-B"), ("兩因子交互作用", "(D-C)-(B-A)"))
    ], (1, 2, 3))
    improved = higher["contrasts"]["D-B"]
    p3 += paragraph(f"在此 44 批、班內轉移情境下，維持線內上限 5 批，回報延遲從 45 分鐘降為 0 分鐘，準交率平均增加 {100 * improved['shift_on_time']['mean']:.2f} 個百分點，投料前等待平均減少 {-improved['shift_prerelease']['mean']:.2f} 分鐘。0 分鐘指每 15 分鐘檢查時使用當下資料。交互作用的準交率區間涵蓋零。")
    older = higher["contrasts"]["B-A"]
    current = higher["contrasts"]["D-C"]
    p3 += paragraph(f"加入 5 批上限後，使用延遲回報與當下回報時，線內平均在製品分別少 {-older['wip']['mean']:.2f} 批與 {-current['wip']['mean']:.2f} 批，但投料前等待分別多 {older['shift_prerelease']['mean']:.2f} 分鐘與 {current['shift_prerelease']['mean']:.2f} 分鐘。")

    p4 = title("五、依工站快照比較兩個投料時點")
    p4 += paragraph("D 有空位即依到單順序投料。E 沿用 D 的回報、人力與 5 批上限，每次有空位時，用同一個快照比較立即投料與延到下一個 15 分鐘檢查點。透過工單、批次與工站時間戳記錄到單、放行、換款、加工與完工。快照取當時站前批數、加工中批次及已到單的交期。兩方案以最多 90 分鐘觀測預計逾期批數和完成雙數，先選預計逾期少者，再比較完成雙數。若兩項都相同，E 立即投料。")
    p4 += paragraph("另以 E0 檢查平手時再比較線內在製品的影響。兩規則每批最多主動延後一次。推演使用平均工時，維持當下的人力支援目標，尚未到單與實際未來加工擾動都不帶入推演。")
    rows = []
    for lots, groups in conditions.items():
        for pattern, g in groups.items():
            for policy in ("E", "E0"):
                delta = g["contrasts"][policy + "-D"]
                rows.append((f"{lots}／{LABEL[pattern]}", policy, f"{g['average_deferred'][policy]:.1f}",
                             f"{delta['throughput']['mean']:+.2f}",
                             f"{100 * delta['shift_on_time']['mean']:+.2f}",
                             f"{delta['shift_prerelease']['mean']:+.2f}"))
    p4 += table("表 6　相對 D 的產出、準交率與投料前等待差", 
                ("批數／時序", "規則", "延後次數／班", "產出（雙）", "準交（百分點）", "等待（分）"),
                rows, (2, 3, 4, 5))
    p4 += paragraph("E 在四組情境都立即投料，結果與 D 相同。E0 平均每班約延後 30 次，線內在製品下降，但投料前等待增加且準交率降低。在目前固定批次順序、工站間緩衝無上限的模型裡，單靠調整放行時點沒有觀察到產出改善。")
    example = conditions["40"]["shift"]["first_sample_defer"]
    if example:
        now = example["time_min"]
        first, later = example["immediate"], example["delay"]
        checkpoint = (int(now // 15) + 1) * 15
        p4 += paragraph(f"以 40 批、班內轉移的示範班次為例，第 {now:.2f} 分鐘的 {example['batch_id']} 可立即投料或等到第 {checkpoint} 分鐘。兩方案皆預估 {first[0]} 批逾期、完成 {-first[1]} 雙。E0 因線內在製品由 {first[2]:.2f} 降至 {later[2]:.2f} 批分鐘而延後。此指標只累計線內時間。")
    p4 += title("六、正式研究要驗證的問題")
    p4 += paragraph("我會用實際工時、換款、停機與回報紀錄重新估計模型，也會記錄各站之間能暫放幾批。再用保留班次比較模型與實際產出及準交率，進一步檢驗在什麼工站狀態下暫緩投料有幫助。")
    return "".join(page(body, i) for i, body in enumerate((p1, p2, p3, p4), 1))


CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; color: #171717; font: 10.7pt/1.55 'Noto Sans CJK TC','PingFang TC','Microsoft JhengHei',sans-serif; }
article { width: 210mm; height: 297mm; padding: 17mm 21mm 18mm; position: relative; break-after: page; }
article:last-child { break-after: auto; }
h1 { font-size: 23pt; line-height: 1.30; margin: 1mm 0 2mm; font-weight: 700; }
.subtitle { margin: 0 0 7mm; font-size: 11pt; color: #4a4a4a; }
h2 { font-size: 15pt; margin: 0 0 3.5mm; line-height: 1.35; }
p + h2, figure + h2 { margin-top: 6mm; }
p { margin: 0 0 3.3mm; }
.note { color: #494949; font-size: 9.2pt; line-height: 1.48; margin-top: 3mm; }
figure { margin: 3.5mm 0 4.3mm; }
figcaption { font-size: 10.1pt; font-weight: 700; margin-bottom: 1.5mm; }
table { border-collapse: collapse; width: 100%; font-size: 9.4pt; line-height: 1.40; }
th, td { border-bottom: 0.22mm solid #d3d3d3; padding: 1.55mm 1.7mm; vertical-align: top; }
th { background: #eeeeee; border-top: 0.28mm solid #999; font-weight: 700; }
td:first-child, th:first-child { white-space: nowrap; }
.text { text-align: left; }
.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
footer { position: absolute; bottom: 12mm; left: 21mm; right: 21mm; border-top: 0.2mm solid #c5c5c5;
         padding-top: 2mm; color: #535353; font-size: 9pt; }
footer span { float: right; }
@media screen { article { margin: 0 auto 1rem; box-shadow: 0 0 1rem #ddd; } }
"""


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--summary", type=Path, default=Path("results/summary.json"))
    cli.add_argument("--out", type=Path, default=Path("docs/footwear-simulation-report.html"))
    args = cli.parse_args()
    data = json.loads(args.summary.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
                        '<title>鞋類組裝線模擬研究報告</title><style>' + CSS + "</style><body>"
                        + report(data) + "</body></html>", encoding="utf-8")


if __name__ == "__main__":
    main()
