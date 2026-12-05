"""Build the Traditional Chinese project report from the experiment's JSON output."""
from argparse import ArgumentParser
from pathlib import Path
import json

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

pdfmetrics.registerFont(TTFont("FootwearReportCJK", str(Path(__file__).resolve().parents[1] / "assets" / "FootwearReportCJK.ttf")))
FONT = "FootwearReportCJK"
INK = colors.HexColor("#172B36")
SOFT = colors.HexColor("#536773")
ACCENT = colors.HexColor("#087F79")
WARM = colors.HexColor("#B86442")
BLUE = colors.HexColor("#496C99")
GRID = colors.HexColor("#D7E4E7")
PALE = colors.HexColor("#EFF6F5")
MIX = {"A-heavy": "A 款為主", "balanced": "混合款", "B-heavy": "B 款為主", "C-heavy": "C 款為主"}
STATION = {"lasting": "攀鞋", "gluing": "上膠", "bonding": "貼合"}

STYLES = {
    "cover": ParagraphStyle("cover", fontName=FONT, fontSize=27, leading=34, textColor=INK, wordWrap="CJK", spaceAfter=10),
    "heading": ParagraphStyle("heading", fontName=FONT, fontSize=20, leading=27, textColor=INK, wordWrap="CJK", spaceAfter=10),
    "sub": ParagraphStyle("sub", fontName=FONT, fontSize=13, leading=18, textColor=ACCENT, wordWrap="CJK", spaceBefore=10, spaceAfter=5),
    "body": ParagraphStyle("body", fontName=FONT, fontSize=11, leading=17.5, textColor=INK, wordWrap="CJK", spaceAfter=8),
    "small": ParagraphStyle("small", fontName=FONT, fontSize=9.3, leading=14, textColor=SOFT, wordWrap="CJK", spaceAfter=5),
    "cell": ParagraphStyle("cell", fontName=FONT, fontSize=10.2, leading=14.5, textColor=INK, wordWrap="CJK"),
    "label": ParagraphStyle("label", fontName=FONT, fontSize=10, leading=15, textColor=ACCENT, spaceAfter=8),
}


def para(text, kind="body"):
    return Paragraph(text, STYLES[kind])


def table(rows, widths):
    t = Table([[para(str(x), "cell") for x in row] for row in rows], colWidths=widths,
              repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), PALE),
                           ("LINEBELOW", (0, 0), (-1, 0), .8, ACCENT),
                           ("LINEBELOW", (0, 1), (-1, -1), .4, GRID),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 7),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def label(d, x, y, text, size=10, color=SOFT):
    d.add(String(x, y, text, fontName=FONT, fontSize=size, fillColor=color))


def bottlenecks(data):
    d = Drawing(484, 230)
    x0 = 102
    scale = 8.8
    for v in range(0, 41, 10):
        x = x0 + v * scale
        d.add(Line(x, 25, x, 196, strokeColor=GRID, strokeWidth=.6))
        label(d, x - 4, 10, str(v), 9)
    for i, (mix, vals) in enumerate(data["bottlenecks"].items()):
        y = 174 - 44 * i
        label(d, 0, y + 2, MIX[mix], 11, INK)
        for j, (st, scores) in enumerate(vals.items()):
            value = scores["throughput_gain"]["mean"]
            by = y + 12 - 10 * j
            color = (ACCENT, BLUE, WARM)[j]
            d.add(Rect(min(x0, x0 + scale * value), by, scale * abs(value), 7,
                       fillColor=color, strokeColor=None))
            label(d, max(x0, x0 + value * scale) + 4, by, f"{value:+.1f}", 8.2, INK)
    for j, (st, col) in enumerate(zip(STATION.values(), (ACCENT, BLUE, WARM))):
        x = 102 + j * 82
        d.add(Rect(x, 211, 12, 7, fillColor=col, strokeColor=None))
        label(d, x + 17, 210, st, 10)
    return d


def dot_plot(data):
    d = Drawing(484, 237)
    x0, scale = 123, 8.0
    for v in (-10, 0, 10, 20, 30, 40):
        x = x0 + (v + 10) * scale
        d.add(Line(x, 23, x, 203, strokeColor=ACCENT if v == 0 else GRID, strokeWidth=.6))
        label(d, x - 4, 7, str(v), 9)
    for i, (mix, factors) in enumerate(data["deltas"].items()):
        y = 177 - i * 43
        label(d, 0, y + 3, MIX[mix], 11, INK)
        for j, (tag, color) in enumerate(zip(("S2-S1", "S3-S2", "S4-S3"), (WARM, ACCENT, BLUE))):
            a = factors[tag]["on_time"]
            lo, mid, hi = (x0 + (100 * a[k] + 10) * scale for k in ("low", "mean", "high"))
            py = y + 12 - j * 11
            d.add(Line(lo, py, hi, py, strokeColor=color, strokeWidth=1.4))
            d.add(Rect(mid - 2, py - 2, 4, 4, fillColor=color, strokeColor=None))
    for j, (name, color) in enumerate(zip(("調度規則", "回報提速", "自動上膠"), (WARM, ACCENT, BLUE))):
        x = 123 + j * 96
        d.add(Rect(x, 216, 10, 6, fillColor=color, strokeColor=None))
        label(d, x + 15, 214, name, 10)
    return d


def page(canvas, doc):
    width, _ = A4
    canvas.setStrokeColor(GRID)
    canvas.line(53, 42, width - 53, 42)
    canvas.setFillColor(SOFT)
    canvas.setFont(FONT, 9)
    canvas.drawString(53, 27, "鄭宜茹  /  成大製造所乙組申請研究示範")
    canvas.drawRightString(width - 53, 27, str(doc.page))


def describe_interval(v):
    return f"{v['mean']*100:+.1f} [{v['low']*100:+.1f}, {v['high']*100:+.1f}]"


def build(data, normal, output):
    cap = data["cap"]
    reps = data["reps"]
    flow = [
        para("研究作品  /  PYTHON 離散事件模擬", "label"),
        para("少量多樣鞋類產線<br/>動態瓶頸與智慧化投資", "cover"),
        para("鄭宜茹　國立成功大學製造資訊與系統研究所乙組申請研究示範", "small"),
        Spacer(1, 14),
        para("研究問題", "sub"),
        para("在同一條鞋類組裝線上，主力款式改變時，最值得改善的工站會不會跟著改變？如果鞋廠能調整投料、取得更快的生產回報，或只負擔一項設備投資，如何用整線績效比較這些選擇？"),
        table([
            ["研究問題", "模型如何作答"],
            ["瓶頸會轉移嗎？", "固定需求量與人力，改變款式比例。先檢視八個時窗的工站負荷，再逐站縮短加工時間，檢查哪一站的改善能增加整線產出。"],
            ["流程及資訊值多少？", "用同一批模擬訂單比較投料限制、機動支援及回報延遲。以準交率、平均延誤與 WIP 呈現取捨。"],
            ["設備投資先做哪個？", "比較資料回報升級與追加自動上膠，估算每多準交一批須創造的價值，檢查投資順位是否隨款式改變。"],
        ], [145, 344]),
        Spacer(1, 12),
        para("模型的範圍與可驗證性", "sub"),
        para("模擬對象為攀鞋、上膠與貼合三站。三個款式家族共享設備，具不同加工與換款時間。每站有一台設備和固定人力，另有一名機動人員，可支援攀鞋或上膠。模型以批次到單、工站完工與定時回顧推進時計，並記錄待投料與線內 WIP。"),
        para(f"主實驗每班 {data['lots_per_shift']} 批，另以每班 {normal['lots_per_shift']} 批檢查負載影響。每種款式組合各執行 {reps} 次，兩個負載共 {8*reps:,} 組正式複製。策略使用同一組訂單與加工擾動做配對比較，投料上限用獨立種子校準。"),
        para("資料說明　所有加工、需求與成本參數皆為合成假設。此作品驗證方法與模型行為，產線參數尚待實地量測。", "small"),
        PageBreak(),
        para("研究問題一", "label"),
        para("瓶頸會隨款式組合轉移", "heading"),
        para("主實驗固定每班 50 批的到單量。以現況基準為底，每次只把指定工站的加工時間縮短 10%，保留原本換款時間與人力，再比較 480 分鐘內完成的鞋雙數。這項測試用來辨識在合成環境中最值得先驗證的工站。"),
        para("個別工站縮短加工後的整線產出變化（雙／班）", "sub"),
        bottlenecks(data),
        Spacer(1, 14),
    ]
    rows = [["款式組合", "每班 40 批", "每班 50 批"]]
    for mix in data["bottlenecks"]:
        values = []
        for s in (normal, data):
            best, scores = max(s["bottlenecks"][mix].items(), key=lambda kv: kv[1]["throughput_gain"]["mean"])
            a = scores["throughput_gain"]
            values.append(f"{STATION[best]}  {a['mean']:+.1f} 雙  [{a['low']:+.1f}, {a['high']:+.1f}]")
        rows.append([MIX[mix], *values])
    flow += [
        table(rows, [99, 195, 195]), Spacer(1, 8),
        para("表列各組平均產出改善最多的工站，以及對基準差值的近似 95% 信賴區間。工站排序依估計平均值。逐時窗占用率與每次複製的結果另附於 CSV。", "small"),
        para("在兩個需求水準下，A 款為主時先檢查攀鞋，B 款為主時先檢查上膠，C 款為主時先檢查貼合。換款、跨站等待及人力配置都可能改變整線結果，因此設備優先順序需要跟著產品組合檢驗。"),
        PageBreak(),
        para("研究問題二", "label"),
        para("分辨投料、調度與回報速度的效果", "heading"),
        table([
            ["情境", "逐步改動的決策"],
            ["S0 現況基準", "依到單順序投料，機動人力固定可支援上膠。"],
            ["S1 投料管制", f"沿用 S0，限制線內同時最多 {cap} 批。"],
            ["S2 延遲資訊調度", "每 15 分鐘檢視攀鞋與上膠的站前工作量及交期，依 45 分鐘前的快照調度機動人力。"],
            ["S3 回報提速", "沿用 S2 的調度規則，改用該次檢視時間的最新快照。"],
            ["S4 自動上膠", "沿用 S3。上膠加工採原時間 65%，換款採原時間 70%。"],
        ], [130, 359]),
        Spacer(1, 10),
        para("相鄰策略的準交率差（百分點）與配對近似 95% 信賴區間", "sub"),
        dot_plot(data),
    ]
    a = data["deltas"]["A-heavy"]
    b = data["deltas"]["B-heavy"]
    c = data["deltas"]["C-heavy"]
    flow += [
        para(f"在 A 款為主時，S1 平均少 {abs(a['S1-S0']['wip']['mean']):.1f} 批線內 WIP，準交率變化為 {a['S1-S0']['on_time']['mean']*100:+.1f} 個百分點。回報提速後，A 款準交率再提高 {a['S3-S2']['on_time']['mean']*100:.1f} 個百分點。"),
        para(f"在 B 款為主時，延遲資訊調度使準交率變動 {b['S2-S1']['on_time']['mean']*100:+.1f} 個百分點。C 款為主時，回報提速的估計差接近零，且區間跨過零。支援規則與瓶頸位置須一併檢驗。", "body"),
        PageBreak(),
        para("研究問題三", "label"),
        para("把產線效益轉為可比較的投資門檻", "heading"),
        para("以 S2 為既有條件，先比較資料回報升級（S3），再比較其上的自動上膠增量（S4）。資本支出以 5% 折現率與五年年限年金化，再加維運費。將年度增量成本除以每年預估新增準交批數，得到每多準交一批所需創造的價值。"),
    ]
    def cost_cell(v):
        return "無正向增量" if v is None else f"{v:,.0f}"
    lookup = {(x["mix"], x["option"]): x["break_even_ntd_per_on_time_lot"] for x in data["finance"]}
    flow += [
        table([["主實驗（50 批／班）", "S3 回報升級", "S4 再加自動上膠"]]
              + [[label, cost_cell(lookup[m, "reporting"]),
                  cost_cell(lookup[m, "robot_increment"])] for m, label in MIX.items()], [155, 150, 184]),
        Spacer(1, 8),
        para("表格單位為新台幣／每多準交一批。年度 250 班、回報升級資本支出 12 萬元、設備追加 150 萬元，以及維運費均為示範假設。表中使用平均效果，C 款回報升級效果區間跨過零，該門檻特別不穩定。", "small"),
        para("如何做出優先決策", "sub"),
        para("若資本預算為 30 萬元，示範組合中只能先評估回報升級。若預算容許設備投資，B 款為主時值得優先確認上膠節拍與報價。C 款為主時，應先補做貼合工站的觀察與小規模測試，再決定是否投資。"),
        para("進場後的驗證", "sub"),
        para("先用工站進出、換款起訖與現場回報時間校準模型，再以保留班次核對產出與等待。設備方案加入實際報價、導入停線、可處理款式與良率。另附四組上膠加工時間倍率的敏感度資料，供檢查設備效能假設。"),
        para("方法參考　Yang, T., Kuo, Y., Su, C.-T., &amp; Hou, C.-L. (2015). Lean production system design for fishing net manufacturing using lean principles and simulation optimization. Journal of Manufacturing Systems, 34, 66–73. <link href='https://doi.org/10.1016/j.jmsy.2014.11.010' color='#087F79'>DOI 10.1016/j.jmsy.2014.11.010</link>", "small"),
    ]
    SimpleDocTemplate(str(output), pagesize=A4, leftMargin=53, rightMargin=53,
                      topMargin=45, bottomMargin=59, title="少量多樣鞋類產線 Python 模擬",
                      author="鄭宜茹").build(flow, onFirstPage=page, onLaterPages=page)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=Path("results"))
    p.add_argument("--out", type=Path, default=Path("footwear_report.pdf"))
    args = p.parse_args()
    load = lambda path: json.loads(path.read_text(encoding="utf-8"))
    build(load(args.results / "summary.json"), load(args.results / "normal_load" / "summary.json"), args.out)
