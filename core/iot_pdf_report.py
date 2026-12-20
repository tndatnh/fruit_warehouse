"""
Mô-đun tạo Báo cáo Giám sát Chuỗi lạnh IoT dạng PDF chuẩn A4 (ReportLab).
Hỗ trợ đầy đủ tiếng Việt UTF-8 trên cả Windows (local) và Ubuntu Linux (Azure VPS).
"""

import io
import os
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.widgets.markers import makeMarker

from .models import AlertLog, SensorData, StorageZone

_FONT_REGISTERED = False
FONT_REG = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


def _register_vietnamese_font():
    """Tự động tìm và đăng ký font TrueType hỗ trợ tiếng Việt trên Windows & Linux."""
    global _FONT_REGISTERED, FONT_REG, FONT_BOLD
    if _FONT_REGISTERED:
        return FONT_REG, FONT_BOLD

    candidates = [
        # Windows standard fonts
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf", "VNFont", "VNFontBold"),
        (r"C:\Windows\Fonts\times.ttf", r"C:\Windows\Fonts\timesbd.ttf", "VNFont", "VNFontBold"),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf", "VNFont", "VNFontBold"),
        # Ubuntu / Debian Linux standard fonts
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "VNFont", "VNFontBold"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "VNFont", "VNFontBold"),
        ("/usr/share/fonts/truetype/freefont/FreeSans.ttf", "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf", "VNFont", "VNFontBold"),
    ]
    for reg_path, bold_path, reg_name, bold_name in candidates:
        if os.path.exists(reg_path):
            try:
                pdfmetrics.registerFont(TTFont(reg_name, reg_path))
                if os.path.exists(bold_path):
                    pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                else:
                    pdfmetrics.registerFont(TTFont(bold_name, reg_path))
                FONT_REG = reg_name
                FONT_BOLD = bold_name
                _FONT_REGISTERED = True
                return FONT_REG, FONT_BOLD
            except Exception:
                continue

    _FONT_REGISTERED = True
    return FONT_REG, FONT_BOLD


def _build_telemetry_chart(zone_name, readings_asc, font_reg, font_bold):
    """Vẽ biểu đồ vector chuỗi thời gian Nhiệt độ (°C) & Độ ẩm (%RH) sắc nét."""
    d = Drawing(480, 175)
    # Khung nền biểu đồ
    d.add(Rect(0, 0, 480, 175, fillColor=colors.HexColor("#F8FAFC"), strokeColor=colors.HexColor("#CBD5E1"), strokeWidth=0.7))
    d.add(String(12, 158, f"Biểu đồ chuỗi thời gian gần nhất – {zone_name}", fontName=font_bold, fontSize=9.5, fillColor=colors.HexColor("#0F172A")))

    # Chú thích màu (Legend)
    d.add(Line(315, 161, 332, 161, strokeColor=colors.HexColor("#DC2626"), strokeWidth=2))
    d.add(String(336, 158, "Nhiệt độ (°C)", fontName=font_reg, fontSize=8, fillColor=colors.HexColor("#DC2626")))
    d.add(Line(400, 161, 417, 161, strokeColor=colors.HexColor("#2563EB"), strokeWidth=2))
    d.add(String(421, 158, "Độ ẩm (%)", fontName=font_reg, fontSize=8, fillColor=colors.HexColor("#2563EB")))

    if len(readings_asc) < 2:
        d.add(String(150, 82, "Chưa đủ điểm đo (>= 2) để vẽ biểu đồ chuỗi thời gian.", fontName=font_reg, fontSize=9, fillColor=colors.HexColor("#64748B")))
        return d

    temp_pts = [(i, float(r.temperature)) for i, r in enumerate(readings_asc)]
    hum_pts = [(i, float(r.humidity)) for i, r in enumerate(readings_asc)]

    lp = LinePlot()
    lp.x = 42
    lp.y = 26
    lp.height = 120
    lp.width = 418
    lp.data = [temp_pts, hum_pts]
    lp.lines[0].strokeColor = colors.HexColor("#DC2626")
    lp.lines[0].strokeWidth = 1.8
    lp.lines[0].symbol = makeMarker("FilledCircle")
    lp.lines[0].symbol.size = 3.5
    lp.lines[0].symbol.fillColor = colors.HexColor("#DC2626")

    lp.lines[1].strokeColor = colors.HexColor("#2563EB")
    lp.lines[1].strokeWidth = 1.6
    lp.lines[1].symbol = makeMarker("FilledDiamond")
    lp.lines[1].symbol.size = 3.2
    lp.lines[1].symbol.fillColor = colors.HexColor("#2563EB")

    lp.xValueAxis.valueMin = 0
    lp.xValueAxis.valueMax = max(1, len(readings_asc) - 1)
    lp.xValueAxis.valueSteps = [0, len(readings_asc) // 2, len(readings_asc) - 1]
    lp.xValueAxis.labelTextFormat = lambda idx: (
        timezone.localtime(readings_asc[int(round(idx))].recorded_at).strftime("%H:%M")
        if 0 <= int(round(idx)) < len(readings_asc) else ""
    )
    lp.xValueAxis.labels.fontName = font_reg
    lp.xValueAxis.labels.fontSize = 7.5

    all_vals = [v for _, v in temp_pts] + [v for _, v in hum_pts]
    lp.yValueAxis.valueMin = max(0, int(min(all_vals) // 10) * 10)
    lp.yValueAxis.valueMax = min(100, int((max(all_vals) // 10 + 1) * 10))
    lp.yValueAxis.labels.fontName = font_reg
    lp.yValueAxis.labels.fontSize = 7.5
    lp.yValueAxis.visibleGrid = True
    lp.yValueAxis.gridStrokeColor = colors.HexColor("#E2E8F0")

    d.add(lp)
    return d


def generate_iot_report_pdf(user):
    """Sinh file PDF Báo cáo Giám sát Chuỗi lạnh IoT hoàn chỉnh, trả về bytes."""
    font_reg, font_bold = _register_vietnamese_font()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
        title="Báo Cáo Giám Sát Chuỗi Lạnh IoT - FruitFresh",
        author="FruitFresh Cold-Chain IoT System",
    )

    styles = getSampleStyleSheet()
    st_brand = ParagraphStyle("brand", parent=styles["Normal"], fontName=font_bold, fontSize=10, textColor=colors.HexColor("#15803D"), alignment=TA_CENTER, spaceAfter=2)
    st_title = ParagraphStyle("title", parent=styles["Normal"], fontName=font_bold, fontSize=13.2, textColor=colors.HexColor("#0F172A"), alignment=TA_CENTER, spaceAfter=4, leading=17)
    st_meta = ParagraphStyle("meta", parent=styles["Normal"], fontName=font_reg, fontSize=8.8, textColor=colors.HexColor("#475569"), alignment=TA_CENTER, spaceAfter=10, leading=12)
    st_h2 = ParagraphStyle("h2", parent=styles["Normal"], fontName=font_bold, fontSize=11, textColor=colors.HexColor("#0F766E"), spaceBefore=10, spaceAfter=5)
    st_cell = ParagraphStyle("cell", parent=styles["Normal"], fontName=font_reg, fontSize=8.3, textColor=colors.HexColor("#1E293B"), leading=10.5)
    st_cell_c = ParagraphStyle("cellc", parent=st_cell, alignment=TA_CENTER)
    st_cell_b = ParagraphStyle("cellb", parent=st_cell, fontName=font_bold)
    st_hdr = ParagraphStyle("hdr", parent=styles["Normal"], fontName=font_bold, fontSize=8.5, textColor=colors.white, alignment=TA_CENTER, leading=10.5)

    now_local = timezone.localtime(timezone.now())
    reporter = user.get_full_name() or user.username if user and user.is_authenticated else "Kỹ thuật viên IoT"

    elements = []
    # Header
    elements.append(Paragraph("HỆ THỐNG GIÁM SÁT CHUỖI LẠNH IOT & QUẢN LÝ KHO TRÁI CÂY FRUITFRESH", st_brand))
    elements.append(Paragraph("BÁO CÁO GIÁM SÁT MÔI TRƯỜNG KHO LẠNH IOT & CẢNH BÁO SỰ CỐ", st_title))
    elements.append(Paragraph(
        f"Thời gian xuất báo cáo: <b>{now_local.strftime('%H:%M:%S – %d/%m/%Y')}</b> &nbsp;|&nbsp; "
        f"Người lập: <b>{reporter}</b><br/>"
        "Tiêu chuẩn tham chiếu: TCVN 9688:2013 (Táo), TCVN 10920:2015 (Nho), TCVN 5008:2007 (Xoài), TCVN 5006:2025 (Cam/Bưởi)",
        st_meta,
    ))

    # ------------------------------------------------------------------
    # PHẦN I: TỔNG HỢP KPI 3 BUỒNG KHO
    # ------------------------------------------------------------------
    elements.append(Paragraph("I. TỔNG HỢP CHỈ SỐ GIÁM SÁT THEO BUỒNG BẢO QUẢN", st_h2))
    zones = StorageZone.objects.prefetch_related("sensors", "threshold").all().order_by("id")

    kpi_rows = [[
        Paragraph("Buồng bảo quản", st_hdr),
        Paragraph("Ngưỡng chuẩn<br/>(°C / %RH)", st_hdr),
        Paragraph("Nhiệt độ (°C)<br/>Min / TB / Max", st_hdr),
        Paragraph("Độ ẩm (%RH)<br/>Min / TB / Max", st_hdr),
        Paragraph("Số mẫu", st_hdr),
        Paragraph("Đạt chuẩn", st_hdr),
        Paragraph("Đánh giá", st_hdr),
    ]]

    chart_zone_name = "Kho Lạnh"
    chart_readings = []

    for z in zones:
        th = getattr(z, "threshold", None)
        qs = SensorData.objects.filter(sensor__storage_zone=z).order_by("-recorded_at")[:100]
        recs = list(qs)
        if not chart_readings and recs:
            chart_zone_name = z.name
            chart_readings = list(reversed(recs[:20]))

        if th:
            th_str = f"{float(th.min_temperature):.1f}–{float(th.max_temperature):.1f}°C<br/>{float(th.min_humidity):.0f}–{float(th.max_humidity):.0f}%"
        else:
            th_str = f"{float(z.target_temperature):.1f}°C / {float(z.target_humidity):.0f}%"

        if recs:
            temps = [float(r.temperature) for r in recs]
            hums = [float(r.humidity) for r in recs]
            t_str = f"{min(temps):.1f} / {sum(temps)/len(temps):.1f} / {max(temps):.1f}"
            h_str = f"{min(hums):.1f} / {sum(hums)/len(hums):.1f} / {max(hums):.1f}"
            if th:
                ok_cnt = sum(
                    1 for r in recs
                    if float(th.min_temperature) <= float(r.temperature) <= float(th.max_temperature)
                    and float(th.min_humidity) <= float(r.humidity) <= float(th.max_humidity)
                )
            else:
                ok_cnt = len(recs)
            ok_pct = round(ok_cnt / len(recs) * 100, 1)
            status_html = (
                '<font color="#15803D"><b>ĐẠT CHUẨN</b></font>'
                if ok_pct >= 80
                else '<font color="#DC2626"><b>CÓ VI PHẠM</b></font>'
            )
            kpi_rows.append([
                Paragraph(f"<b>{z.name}</b><br/><font size='7.5' color='#64748B'>{z.location or ''}</font>", st_cell),
                Paragraph(th_str, st_cell_c),
                Paragraph(t_str, st_cell_c),
                Paragraph(h_str, st_cell_c),
                Paragraph(str(len(recs)), st_cell_c),
                Paragraph(f"<b>{ok_pct}%</b>", st_cell_c),
                Paragraph(status_html, st_cell_c),
            ])
        else:
            kpi_rows.append([
                Paragraph(f"<b>{z.name}</b>", st_cell),
                Paragraph(th_str, st_cell_c),
                Paragraph("Chưa có dữ liệu", st_cell_c),
                Paragraph("Chưa có dữ liệu", st_cell_c),
                Paragraph("0", st_cell_c),
                Paragraph("–", st_cell_c),
                Paragraph('<font color="#64748B">Chờ tín hiệu</font>', st_cell_c),
            ])

    t_kpi = Table(kpi_rows, colWidths=[4.2*cm, 2.6*cm, 2.8*cm, 2.8*cm, 1.4*cm, 1.8*cm, 2.4*cm], repeatRows=1)
    t_kpi.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_kpi)
    elements.append(Spacer(1, 0.35 * cm))

    # ------------------------------------------------------------------
    # PHẦN II: BIỂU ĐỒ CHUỖI THỜI GIAN
    # ------------------------------------------------------------------
    elements.append(Paragraph("II. BIỂU ĐỒ DIỄN BIẾN NHIỆT ĐỘ – ĐỘ ẨM GẦN NHẤT", st_h2))
    elements.append(_build_telemetry_chart(chart_zone_name, chart_readings, font_reg, font_bold))
    elements.append(Spacer(1, 0.3 * cm))

    # ------------------------------------------------------------------
    # PHẦN III: NHẬT KÝ CẢNH BÁO VƯỢT NGƯỠNG (TELEGRAM)
    # ------------------------------------------------------------------
    elements.append(Paragraph("III. NHẬT KÝ CẢNH BÁO SỰ CỐ VƯỢT NGƯỠNG & TELEGRAM (10 GẦN NHẤT)", st_h2))
    alerts = AlertLog.objects.select_related("storage_zone").order_by("-created_at")[:10]
    alert_labels = {
        "over_temp": "Quá nhiệt (> Max)",
        "under_temp": "Quá lạnh (< Min)",
        "over_humidity": "Quá ẩm (> Max)",
        "under_humidity": "Quá khô (< Min)",
    }

    alert_rows = [[
        Paragraph("STT", st_hdr),
        Paragraph("Thời điểm", st_hdr),
        Paragraph("Buồng kho", st_hdr),
        Paragraph("Loại vi phạm", st_hdr),
        Paragraph("Nhiệt độ", st_hdr),
        Paragraph("Độ ẩm", st_hdr),
        Paragraph("Telegram", st_hdr),
    ]]
    if alerts:
        for idx, a in enumerate(alerts, start=1):
            alert_rows.append([
                Paragraph(str(idx), st_cell_c),
                Paragraph(timezone.localtime(a.created_at).strftime("%d/%m/%Y %H:%M"), st_cell_c),
                Paragraph(a.storage_zone.name if a.storage_zone else "N/A", st_cell),
                Paragraph(f'<font color="#DC2626">{alert_labels.get(a.alert_type, a.alert_type)}</font>', st_cell_c),
                Paragraph(f"<b>{float(a.temperature):.1f}°C</b>", st_cell_c),
                Paragraph(f"{float(a.humidity):.1f}%", st_cell_c),
                Paragraph('<font color="#15803D">Đã gửi</font>' if a.telegram_sent else "Chưa gửi", st_cell_c),
            ])
    else:
        alert_rows.append([Paragraph("Không ghi nhận cảnh báo vi phạm ngưỡng nào trong hệ thống.", st_cell_c), "", "", "", "", "", ""])

    t_alert = Table(alert_rows, colWidths=[1.0*cm, 3.0*cm, 4.2*cm, 3.2*cm, 2.1*cm, 2.0*cm, 2.5*cm], repeatRows=1)
    alert_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B91C1C")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FEF2F2")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if not alerts:
        alert_style.append(("SPAN", (0, 1), (-1, 1)))
    t_alert.setStyle(TableStyle(alert_style))
    elements.append(t_alert)
    elements.append(Spacer(1, 0.3 * cm))

    # ------------------------------------------------------------------
    # PHẦN IV: CHI TIẾT 20 ĐIỂM ĐO CẢM BIẾN GẦN NHẤT
    # ------------------------------------------------------------------
    elements.append(Paragraph("IV. CHI TIẾT DỮ LIỆU ĐO CẢM BIẾN DHT22 GẦN NHẤT (20 BẢN GHI)", st_h2))
    latest_readings = SensorData.objects.select_related("sensor__storage_zone__threshold").order_by("-recorded_at")[:20]

    data_rows = [[
        Paragraph("STT", st_hdr),
        Paragraph("Thời gian đo", st_hdr),
        Paragraph("Mã cảm biến", st_hdr),
        Paragraph("Buồng bảo quản", st_hdr),
        Paragraph("Nhiệt độ", st_hdr),
        Paragraph("Độ ẩm", st_hdr),
        Paragraph("Trạng thái", st_hdr),
    ]]
    for idx, r in enumerate(latest_readings, start=1):
        z = r.sensor.storage_zone if r.sensor else None
        th = getattr(z, "threshold", None) if z else None
        is_ok = True
        if th:
            is_ok = (
                float(th.min_temperature) <= float(r.temperature) <= float(th.max_temperature)
                and float(th.min_humidity) <= float(r.humidity) <= float(th.max_humidity)
            )
        st_txt = '<font color="#15803D">An toàn</font>' if is_ok else '<font color="#DC2626"><b>Vượt ngưỡng</b></font>'
        data_rows.append([
            Paragraph(str(idx), st_cell_c),
            Paragraph(timezone.localtime(r.recorded_at).strftime("%d/%m/%Y %H:%M:%S"), st_cell_c),
            Paragraph(r.sensor.sensor_code if r.sensor else "DHT22", st_cell_c),
            Paragraph(z.name if z else "N/A", st_cell),
            Paragraph(f"{float(r.temperature):.2f}°C", st_cell_c),
            Paragraph(f"{float(r.humidity):.2f}%", st_cell_c),
            Paragraph(st_txt, st_cell_c),
        ])

    t_data = Table(data_rows, colWidths=[1.0*cm, 3.3*cm, 3.1*cm, 4.2*cm, 2.0*cm, 2.0*cm, 2.4*cm], repeatRows=1)
    t_data.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    elements.append(t_data)
    elements.append(Spacer(1, 0.6 * cm))

    # Signature block
    sig_rows = [[
        Paragraph("<b>KỸ THUẬT VIÊN IOT</b><br/><font size='8' color='#64748B'>(Ký và ghi rõ họ tên)</font><br/><br/><br/>" + reporter, st_cell_c),
        Paragraph(f"TP. Hồ Chí Minh, ngày {now_local.day:02d} tháng {now_local.month:02d} năm {now_local.year}<br/><b>QUẢN LÝ KHO LẠNH</b><br/><font size='8' color='#64748B'>(Xác nhận kiểm định)</font>", st_cell_c),
    ]]
    t_sig = Table(sig_rows, colWidths=[9.0 * cm, 9.0 * cm])
    t_sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(t_sig)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
