"""
Mô-đun Thị giác Máy tính Kiểm định & Phân loại Chất lượng Trái cây (AI Vision – HSV).
Sử dụng thuần Pillow + NumPy (0 VNĐ, < 30 MB RAM, xử lý < 0.2 giây/ảnh).

Quy trình 4 bước:
1. Chuẩn hóa kích thước ảnh & chuyển đổi không gian màu RGB -> HSV (vectorized NumPy).
2. Tách nền tự động (Auto Background Masking) & tính khung định vị đối tượng (Bounding Box).
3. Tính tỷ lệ 4 nhóm sắc tố (% Xanh lục, % Vàng-Cam, % Đỏ tươi, % Nâu-Đen dập úng/tổn thương lạnh).
4. Phân loại 3 Hạng (Loại 1 / Loại 2 / Loại 3), chấm điểm độ tươi (0-100) & đề xuất bảo quản chuẩn TCVN.
"""

import io
import unicodedata
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _no_accent(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFD", text)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D").lower()


def _rgb_to_hsv_np(rgb_float: np.ndarray):
    """Chuyển mảng (H, W, 3) RGB [0..1] sang H [0..360), S [0..1], V [0..1]."""
    r, g, b = rgb_float[..., 0], rgb_float[..., 1], rgb_float[..., 2]
    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    v = maxc
    deltac = maxc - minc

    s = np.zeros_like(maxc)
    nz = maxc > 1e-6
    s[nz] = deltac[nz] / maxc[nz]

    h = np.zeros_like(maxc)
    mask = deltac > 1e-6
    rmask = mask & (maxc == r)
    gmask = mask & (maxc == g) & (~rmask)
    bmask = mask & (~rmask) & (~gmask)

    h[rmask] = (60.0 * ((g[rmask] - b[rmask]) / deltac[rmask])) % 360.0
    h[gmask] = (60.0 * ((b[gmask] - r[gmask]) / deltac[gmask]) + 120.0) % 360.0
    h[bmask] = (60.0 * ((r[bmask] - g[bmask]) / deltac[bmask]) + 240.0) % 360.0
    return h, s, v


def _detect_fruit_key(fruit_name: str) -> str:
    n = _no_accent(fruit_name)
    if "tao" in n or "envy" in n:
        return "tao"
    if "nho" in n or "muscat" in n:
        return "nho"
    if "buoi" in n:
        return "buoi"
    if "xoai" in n:
        return "xoai"
    if "cam" in n:
        return "cam"
    if "dua" in n:
        return "dua"
    return "other"


FRUIT_PROFILES = {
    "tao": {
        "tcvn": "TCVN 9688:2013 (0–4°C, độ ẩm 85–95%, Kho Lạnh Ôn Đới A1)",
        "g1_label": "Vỏ đỏ tươi sáng, căng bóng – Tươi đạt chuẩn Loại 1",
        "g2_label": "Xuất hiện vùng xỉn màu nhẹ / bắt đầu chín mềm – Ưu tiên xuất FEFO",
        "g3_label": "Phát hiện vùng thâm nâu / dập úng rõ rệt – Cần cách ly loại bỏ",
    },
    "nho": {
        "tcvn": "TCVN 10920:2015 (0–2°C, độ ẩm 90–95%, Kho Lạnh Ôn Đới A1)",
        "g1_label": "Quả xanh ngọc đồng đều, cuống tươi – Đạt chuẩn Loại 1",
        "g2_label": "Một số quả ngả vàng/xỉn nhẹ – Ưu tiên xuất bán gấp (FEFO)",
        "g3_label": "Phát hiện nhiều vùng thâm nâu / rụng dập – Cần cách ly ngay",
    },
    "buoi": {
        "tcvn": "TCVN 5006:2025 (10–14°C, độ ẩm 85–90%, Kho Mát Nhiệt Đới B1)",
        "g1_label": "Vỏ xanh đều, căng mọng – Tươi đạt chuẩn Loại 1",
        "g2_label": "Vỏ ngả vàng/rám nắng nhẹ – Ưu tiên xuất bán sớm theo FEFO",
        "g3_label": "Vỏ xuất hiện đốm thâm nâu / tổn thương lạnh – Cần tách lô xử lý",
    },
    "xoai": {
        "tcvn": "TCVN 5008:2007 (12–13°C, độ ẩm 85–95%, Kho Mát B1 – tránh < 10°C)",
        "g1_label": "Màu vàng tươi / xanh ương đồng đều – Đạt chuẩn Loại 1",
        "g2_label": "Xoài đã chín rộ (sinh nhiều khí Ethylene) – Ưu tiên xuất FEFO gấp",
        "g3_label": "Phát hiện đốm thâm đen / tổn thương lạnh (Chilling Injury) – Cách ly ngay",
    },
    "cam": {
        "tcvn": "TCVN 5006:2025 (10–14°C, độ ẩm 85–90%, Kho Mát Nhiệt Đới B1)",
        "g1_label": "Vỏ xanh tươi / vàng cam đều – Tươi đạt chuẩn Loại 1",
        "g2_label": "Vỏ ngả màu chín / rám nhẹ – Ưu tiên xuất bán trước theo FEFO",
        "g3_label": "Phát hiện vùng thâm nâu / dấu hiệu nấm mốc – Cần cách ly khỏi buồng",
    },
    "dua": {
        "tcvn": "Chuẩn kho trung gian (15–20°C, độ ẩm 80–85%, Kho C1)",
        "g1_label": "Vỏ xanh sẫm / ruột đỏ tươi đồng đều – Đạt chuẩn Loại 1",
        "g2_label": "Bề mặt vỏ hơi xỉn / cận hạn bảo quản – Ưu tiên xuất bán sớm",
        "g3_label": "Phát hiện vùng thâm tối / dập nứt – Cần loại bỏ khỏi lô hàng",
    },
    "other": {
        "tcvn": "Quy chuẩn bảo quản lạnh nông sản tươi (TCVN)",
        "g1_label": "Sắc tố bề mặt tươi sáng, đồng đều – Đạt chuẩn Loại 1",
        "g2_label": "Có dấu hiệu chín nhanh / xước nhẹ – Ưu tiên xuất sớm theo FEFO",
        "g3_label": "Phát hiện tỷ lệ vết thâm/dập cao – Cần cách ly kiểm tra ngay",
    },
}


def analyze_fruit_image(image_file, fruit_name: str):
    """
    Phân tích ảnh trái cây trên không gian màu HSV + vẽ Bounding Box.
    Trả về dict chứa các chỉ số màu, hạng chất lượng, điểm độ tươi, khuyến nghị & bytes ảnh kết quả.
    """
    img = Image.open(image_file).convert("RGB")
    img.thumbnail((520, 520), Image.Resampling.LANCZOS)
    w, h_px = img.size

    rgb = np.asarray(img, dtype=np.float32) / 255.0
    H, S, V = _rgb_to_hsv_np(rgb)

    # 1. Tách nền tự động (lọc nền trắng/xám sáng + viền đen tuyệt đối + nền đồng màu 4 góc)
    bg_white = (S < 0.14) & (V > 0.72)
    bg_gray = (S < 0.08) & (V > 0.55)
    bg_pure_black = V < 0.04

    # Lấy mẫu 4 góc ảnh để nhận diện nền trơn (giấy/bàn)
    p = max(6, min(14, w // 15, h_px // 15))
    corners = np.concatenate([
        rgb[:p, :p].reshape(-1, 3),
        rgb[:p, -p:].reshape(-1, 3),
        rgb[-p:, :p].reshape(-1, 3),
        rgb[-p:, -p:].reshape(-1, 3),
    ], axis=0)
    corner_std = float(np.mean(np.std(corners, axis=0)))
    bg_corner = np.zeros((h_px, w), dtype=bool)
    if corner_std < 0.10:
        corner_mean = np.mean(corners, axis=0)
        dist = np.linalg.norm(rgb - corner_mean, axis=2)
        bg_corner = dist < 0.14

    fg_mask = ~(bg_white | bg_gray | bg_pure_black | bg_corner)

    # Fallback về vùng trung tâm 72% nếu ảnh chụp full khung không có viền nền
    if np.mean(fg_mask) < 0.08:
        fg_mask = np.zeros((h_px, w), dtype=bool)
        y0, y1 = int(h_px * 0.14), int(h_px * 0.86)
        x0, x1 = int(w * 0.14), int(w * 0.86)
        fg_mask[y0:y1, x0:x1] = True

    # 2. Tính Bounding Box của vùng trái cây (dùng phân vị 3% - 97% để loại bỏ nhiễu rìa)
    ys, xs = np.where(fg_mask)
    x1, x2 = int(np.percentile(xs, 3)), int(np.percentile(xs, 97))
    y1, y2 = int(np.percentile(ys, 3)), int(np.percentile(ys, 97))
    x1, y1 = max(2, x1), max(2, y1)
    x2, y2 = min(w - 3, max(x1 + 20, x2)), min(h_px - 3, max(y1 + 20, y2))

    # 3. Phân tích 4 nhóm sắc tố HSV bên trong vùng trái cây
    # Vùng thâm nâu / dập úng / nấm mốc / tổn thương lạnh (tránh bắt nhầm bóng râm nhẹ ở cuống)
    brown_bruise = (H >= 8.0) & (H <= 44.0) & (V >= 0.05) & (V < 0.35) & (S >= 0.14) & (S < 0.78)
    dark_rot = (V >= 0.04) & (V < 0.19) & (S < 0.52)
    defect_mask = fg_mask & (brown_bruise | dark_rot)

    green_mask = fg_mask & (~defect_mask) & (H >= 52.0) & (H <= 170.0) & (S >= 0.15) & (V >= 0.20)
    yellow_orange_mask = fg_mask & (~defect_mask) & (H >= 16.0) & (H < 52.0) & (S >= 0.20) & (V >= 0.42)
    red_mask = fg_mask & (~defect_mask) & ((H < 16.0) | (H >= 332.0)) & (S >= 0.20) & (V >= 0.22)

    fg_total = max(1, int(np.sum(fg_mask)))
    green_pct = round(float(np.sum(green_mask)) / fg_total * 100.0, 1)
    yellow_orange_pct = round(float(np.sum(yellow_orange_mask)) / fg_total * 100.0, 1)
    red_pct = round(float(np.sum(red_mask)) / fg_total * 100.0, 1)
    defect_pct = round(float(np.sum(defect_mask)) / fg_total * 100.0, 1)

    # 4. Chấm điểm độ tươi & Phân loại 3 Hạng (Grade 1 / 2 / 3)
    fkey = _detect_fruit_key(fruit_name)
    prof = FRUIT_PROFILES[fkey]

    # Tính điểm độ tươi (0-100): vết thâm trừ điểm nặng nhất
    penalty = defect_pct * 3.2
    if fkey == "xoai" and yellow_orange_pct > 75.0 and defect_pct >= 5.0:
        penalty += 8.0  # Xoài chín rộ kèm vết thâm nhẹ -> ưu tiên FEFO
    freshness_score = int(max(10, min(99, round(98.0 - penalty))))

    if defect_pct >= 14.0 or freshness_score < 58:
        grade = "grade_3"
        grade_short = "LOAI 3 - CAN CACH LY"
        box_color = (220, 38, 38)  # Red
        ripeness_label = prof["g3_label"]
        advice = (
            f"CẢNH BÁO CHẤT LƯỢNG (Tỷ lệ vết thâm/dập {defect_pct}%): "
            f"Cần cách ly ngay mẫu/thùng quả này khỏi buồng bảo quản để tránh lây lan nấm mốc và phát tán khí Ethylene. "
            f"Khuyến nghị lập phiếu 'Xuất loại bỏ / hủy hư hỏng' trên phân hệ Quét QR Kho."
        )
    elif defect_pct >= 7.5 or freshness_score < 76:
        grade = "grade_2"
        grade_short = "LOAI 2 - UU TIEN FEFO"
        box_color = (217, 119, 6)  # Amber
        ripeness_label = prof["g2_label"]
        advice = (
            f"ƯU TIÊN XUẤT SỚM FEFO (Vết thâm/xỉn nhẹ {defect_pct}%): "
            f"Lô hàng nên được đẩy lên nhóm ưu tiên xuất bán trước trong 24–48 giờ tới. "
            f"Trong thời gian chờ xuất, duy trì chặt chuẩn {prof['tcvn']}."
        )
    else:
        grade = "grade_1"
        grade_short = "LOAI 1 - DAT CHUAN"
        box_color = (22, 163, 74)  # Green
        ripeness_label = prof["g1_label"]
        advice = (
            f"CHẤT LƯỢNG TỐT (Độ tươi {freshness_score}/100, vết thâm chỉ {defect_pct}%): "
            f"Đạt chuẩn thương phẩm Loại 1. Tiếp tục bảo quản ổn định theo {prof['tcvn']} và theo dõi định kỳ qua cảm biến DHT22."
        )

    # 5. Vẽ ảnh kết quả (Highlight nhẹ vùng vết thâm nếu >= 6% + Bounding Box + Nhãn)
    vis_arr = np.asarray(img, dtype=np.uint8).copy()
    if defect_pct >= 6.0:
        # Phủ nhẹ màu đỏ bán trong suốt lên vùng vết thâm phát hiện được
        vis_arr[defect_mask, 0] = np.clip(vis_arr[defect_mask, 0].astype(np.int32) * 0.55 + 115, 0, 255).astype(np.uint8)
        vis_arr[defect_mask, 1] = (vis_arr[defect_mask, 1].astype(np.int32) * 0.45).astype(np.uint8)
        vis_arr[defect_mask, 2] = (vis_arr[defect_mask, 2].astype(np.int32) * 0.45).astype(np.uint8)

    annotated = Image.fromarray(vis_arr)
    draw = ImageDraw.Draw(annotated)
    # Vẽ khung Bounding Box nét 3px
    for offset in range(3):
        draw.rectangle(
            [max(0, x1 - offset), max(0, y1 - offset), min(w - 1, x2 + offset), min(h_px - 1, y2 + offset)],
            outline=box_color,
        )

    # Vẽ dải nhãn kết quả góc trên khung
    label_text = f"{grade_short} | {freshness_score}/100"
    font = ImageFont.load_default()
    tb = draw.textbbox((0, 0), label_text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    ly1 = max(0, y1 - th - 10)
    ly2 = ly1 + th + 8
    draw.rectangle([x1, ly1, min(w - 1, x1 + tw + 14), ly2], fill=box_color)
    draw.text((x1 + 7, ly1 + 4), label_text, fill=(255, 255, 255), font=font)

    out_buf = io.BytesIO()
    annotated.save(out_buf, format="JPEG", quality=90)
    annotated_bytes = out_buf.getvalue()

    return {
        "green_pct": green_pct,
        "yellow_orange_pct": yellow_orange_pct,
        "red_pct": red_pct,
        "defect_pct": defect_pct,
        "freshness_score": freshness_score,
        "grade": grade,
        "ripeness_label": ripeness_label,
        "preservation_advice": advice,
        "annotated_bytes": annotated_bytes,
    }
