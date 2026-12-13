"""
Mô-đun Trợ lý AI Chuyên gia Kho lạnh & Dinh dưỡng Trái cây (FruitFresh AI Expert Engine)
Phiên bản: Nâng cấp Toàn diện (Gói A: Bảo mật & Phân quyền RBAC + Gói B: Ngữ cảnh Đa lượt & Nút bấm Liên kết)
Đề tài: Nghiên cứu ứng dụng IoT trong giám sát bảo quản và quản lý kho trái cây tích hợp AI
Sinh viên thực hiện: Nguyễn Hoàng Tiến Đạt - HCMUNRE

Đặc tính nâng cấp:
1. 100% Nội bộ (In-house Local Engine), không phụ thuộc API Key bên ngoài.
2. Tầng Bảo mật & Phân quyền (RBAC & Security Guardrails):
   - Ngăn chặn lộ thông số kỹ thuật, mật khẩu, database, secret key.
   - Bảo vệ bí mật tài chính (doanh thu, giá vốn) trước khách hàng; chỉ cung cấp cho Sales/Admin.
   - Bảo vệ quyền riêng tư cá nhân (PII Protection).
   - Miễn trừ trách nhiệm y tế (Medical Disclaimer) trong tư vấn dinh dưỡng bệnh lý.
3. Trợ lý Điều hành Nghiệp vụ theo Vai trò (Role-based Operational AI):
   - Thủ kho: Báo cáo lô hàng cận hạn, kiểm soát FEFO, liên kết Quét QR di động.
   - Kỹ thuật IoT: Báo cáo trạng thái cảm biến online/offline, lịch sử cảnh báo sự cố.
   - Bán hàng: Báo cáo đơn hàng mới, trạng thái vận chuyển.
4. Bộ nhớ Ngữ cảnh Đa lượt (Multi-turn Conversation Memory):
   - Nhớ sản phẩm vừa trao đổi qua các đại từ thay thế ("nó", "loại đó", "thêm 2kg nữa"...).
5. Nút bấm Liên kết Trực quan (Rich Action Buttons / Deep Linking):
   - Mở modal kiểm chứng chuỗi lạnh IoT, đặt hàng nhanh, điều hướng phân hệ nghiệp vụ.
"""

import json
import re
import unicodedata
from urllib.parse import quote_plus
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.urls import reverse
from .models import Fruit, StorageZone, Sensor, SensorData, Threshold, Batch, Order, CartItem, AlertLog, ChatHistory


def remove_accents(input_str):
    """Chuẩn hóa chuỗi tiếng Việt: Bỏ dấu thanh để phục vụ tìm kiếm mờ (Accent-insensitive matching)."""
    if not input_str:
        return ""
    s1 = unicodedata.normalize('NFD', input_str)
    s2 = ''.join(c for c in s1 if unicodedata.category(c) != 'Mn')
    return s2.replace('đ', 'd').replace('Đ', 'D').lower()


def has_vietnamese_accents(text):
    """Kiểm tra xem người dùng có gõ tiếng Việt có dấu hay không."""
    if not text:
        return False
    return text.lower() != remove_accents(text)


def has_phrase(text_lower, text_no_accent, phrases, strict_accent_phrases=None):
    """
    Khớp từ/cụm từ theo ranh giới từ (whole-word boundary) để tránh bắt nhầm chuỗi con
    (ví dụ: 'om' không bắt nhầm 'chôm chôm'/'hôm nay', 'hi' không bắt nhầm 'thịt', 'cam' không bắt nhầm 'cảm ơn').
    """
    is_accented = text_lower != text_no_accent
    strict_set = set(strict_accent_phrases or [])
    for p in phrases:
        p_low = p.lower()
        pat = rf'(?<!\w){re.escape(p_low)}(?!\w)'
        if re.search(pat, text_lower):
            return p
        # Nếu từ nằm trong strict_set (dễ nhầm dấu như 'chao'/'cháo', 'no'/'nó', 'be'/'bé', 'om'/'ốm'):
        # chỉ so khớp không dấu khi câu người dùng hoàn toàn không gõ dấu tiếng Việt.
        p_no = remove_accents(p_low)
        if p_no:
            if p_no in strict_set:
                if not is_accented and re.search(rf'(?<!\w){re.escape(p_no)}(?!\w)', text_no_accent):
                    return p
            elif not is_accented or ' ' in p_no or len(p_no) >= 5:
                if re.search(rf'(?<!\w){re.escape(p_no)}(?!\w)', text_no_accent):
                    return p
    return None


def parse_quantity_vietnamese(text):
    """
    Bóc tách số lượng đặt hàng từ ngôn ngữ tự nhiên tiếng Việt.
    Hỗ trợ chữ số nguyên, số thập phân, phát hiện số âm / số 0 bất hợp lệ và từ đếm tiếng Việt.
    Trả về: (int_quantity, bool_has_explicit_quantity, bool_is_invalid_number)
    """
    word_to_num = {
        'nửa': 1, 'nua': 1, 'mot': 1, 'một': 1, 'hai': 2, 'ba': 3, 'bốn': 4, 'bon': 4, 'tư': 4,
        'năm': 5, 'nam': 5, 'sáu': 6, 'sau': 6, 'bảy': 7, 'bay': 7, 'tám': 8, 'tam': 8,
        'chín': 9, 'chin': 9, 'mười': 10, 'muoi': 10, 'chục': 10, 'chuc': 10
    }

    # 0. Bắt số âm hoặc số 0 đi kèm hành động mua/đơn vị (vd: "mua -2 kg táo", "thêm 0 kg xoài")
    neg_or_zero = re.search(
        r'(?:^|\s)(-\d+(?:[\.,]\d+)?|0)\s*(kg|kí|ký|cân|hộp|hop|quả|qua|trái|trai|lạng|lang|táo|xoài|nho|cam|bưởi|dưa)?(?=\s|$)',
        text.lower()
    )
    if neg_or_zero:
        try:
            raw_v = float(neg_or_zero.group(1).replace(',', '.'))
            if raw_v <= 0:
                return 0, True, True
        except ValueError:
            pass

    # 1. Tìm số dương kèm đơn vị hoặc đứng sau các từ hành động mua/thêm
    num_match = re.search(r'(?<!\w)(\d+(?:[\.,]\d+)?)\s*(kg|kí|ký|cân|hộp|hop|quả|qua|trái|trai|lạng|lang)?(?!\w)', text.lower())
    if num_match:
        val_str = num_match.group(1).replace(',', '.')
        try:
            val = float(val_str)
            if val <= 0:
                return 0, True, True
            return max(1, int(round(val))), True, False
        except ValueError:
            pass

    text_no_accent = remove_accents(text)
    for word, val in word_to_num.items():
        if re.search(rf'\b{word}\s*(kg|ki|ky|can|hop|qua|trai|lang)\b', text_no_accent):
            return val, True, False
        if re.search(rf'\b(mua|them|lay|dat)\s+{word}\b', text_no_accent):
            return val, True, False

    return 1, False, False


# Danh mục các biến thể trái cây khác (cùng họ nhưng cửa hàng KHÔNG bán dòng biến thể đó)
UNAVAILABLE_FRUIT_VARIANTS = [
    # (display_name, keywords, similar_db_hint)
    ("Táo xanh", ["táo xanh", "tao xanh", "táo granny smith"], "Táo"),
    ("Táo tàu / Táo đỏ khô", ["táo tàu", "tao tau", "táo đỏ khô", "tao do kho", "táo mèo", "tao meo"], "Táo"),
    ("Táo Fuji / Táo Rockit", ["táo fuji", "tao fuji", "táo rockit", "tao rockit", "táo gala", "tao gala"], "Táo"),
    ("Xoài Thái / Xoài Keo / Xoài Tượng", ["xoài thái", "xoai thai", "xoài keo", "xoai keo", "xoài tượng", "xoai tuong", "xoài xanh", "xoai xanh", "xoài non", "xoai non"], "Xoài"),
    ("Nho đen / Nho đỏ / Nho Mỹ", ["nho đen", "nho den", "nho đỏ", "nho do", "nho mỹ", "nho my", "nho kẹo", "nho keo", "nho ninh thuận", "nho ninh thuan"], "Nho"),
    ("Cam vàng Úc / Cam Mỹ / Cam Canh", ["cam vàng", "cam vang", "cam úc", "cam uc", "cam mỹ", "cam my", "cam canh", "cam xoàn", "cam xoan", "cam vinh"], "Cam"),
    ("Bưởi Năm Roi / Bưởi Diễn", ["bưởi năm roi", "buoi nam roi", "bưởi diễn", "buoi dien", "bưởi phúc trạch", "buoi phuc trach"], "Bưởi"),
    ("Dưa lưới / Dưa lê / Dưa gang", ["dưa lưới", "dua luoi", "dưa lê", "dua le", "dưa gang", "dua gang", "dưa bở", "dua bo", "dưa hoàng kim", "dua hoang kim"], "Dưa Hấu"),
]

# Danh mục các loại trái cây phổ biến KHÔNG nằm trong cửa hàng (tự động loại trừ nếu sau này Admin thêm vào DB)
UNAVAILABLE_FRUITS_CATALOG = [
    ("Sầu riêng", ["sầu riêng", "sau rieng", "durian"]),
    ("Dâu tây", ["dâu tây", "dau tay", "strawberry"]),
    ("Chuối", ["chuối", "chuoi", "banana"]),
    ("Mít", ["mít", "mit thai", "mit to nu", "trái mít", "trai mit", "quả mít", "qua mit", "jackfruit"]),
    ("Măng cụt", ["măng cụt", "mang cut", "mangosteen"]),
    ("Chôm chôm", ["chôm chôm", "chom chom", "rambutan"]),
    ("Ổi", ["ổi", "trái ổi", "trai oi", "quả ổi", "qua oi", "ổi nữ hoàng", "oi nu hoang", "ổi ruby", "oi ruby", "guava"]),
    ("Thanh long", ["thanh long", "dragon fruit"]),
    ("Bơ", ["quả bơ", "qua bo", "trái bơ", "trai bo", "bơ sáp", "bo sap", "bơ 034", "bo 034", "mua bơ", "bán bơ", "avocado"]),
    ("Cherry / Anh đào", ["cherry", "anh đào", "anh dao", "sơ ri", "so ri"]),
    ("Kiwi", ["kiwi"]),
    ("Lê", ["quả lê", "qua le", "trái lê", "trai le", "lê hàn quốc", "le han quoc", "lê đường", "le duong", "mua lê", "bán lê", "pear"]),
    ("Đào", ["quả đào", "qua dao", "trái đào", "trai dao", "đào tiên", "dao tien", "đào giòn", "dao gion", "mua đào", "bán đào", "peach"]),
    ("Nhãn", ["nhãn", "nhãn lồng", "nhan long", "nhãn xuồng", "nhan xuong", "trái nhãn", "trai nhan", "longan"]),
    ("Vải thiều", ["vải thiều", "vai thieu", "quả vải", "qua vai", "trái vải", "trai vai", "mua vải", "bán vải", "lychee"]),
    ("Dừa", ["dừa", "dừa xiêm", "dua xiem", "nước dừa", "nuoc dua", "trái dừa", "trai dua", "quả dừa", "qua dua", "coconut"]),
    ("Mận", ["mận", "mận hậu", "man hau", "mận bắc", "man bac", "mận an phước", "man an phuoc", "roi đỏ", "plum"]),
    ("Khế", ["khế", "quả khế", "qua khe", "trái khế", "trai khe", "starfruit"]),
    ("Chanh / Chanh dây", ["chanh dây", "chanh day", "chanh leo", "chanh tươi", "chanh tuoi", "chanh không hạt", "chanh khong hat", "lemon", "passion fruit"]),
    ("Đu đủ", ["đu đủ", "du du", "papaya"]),
    ("Dứa / Thơm / Khóm", ["dứa", "trái thơm", "trai thom", "quả thơm", "qua thom", "mua thơm", "bán thơm", "khóm", "trái khóm", "trai khom", "pineapple"]),
    ("Mãng cầu / Na", ["mãng cầu", "mang cau", "quả na", "qua na", "trái na", "trai na", "na dai", "soursop"]),
    ("Vú sữa", ["vú sữa", "vu sua"]),
    ("Hồng xiêm / Sapoche", ["hồng xiêm", "hong xiem", "sapoche", "sa pô chê", "xa bô chê", "hồng giòn", "hong gion", "hồng đà lạt", "hong da lat"]),
    ("Lựu", ["lựu", "lựu đỏ", "luu do", "trái lựu", "trai luu", "quả lựu", "qua luu", "pomegranate"]),
    ("Quýt", ["quýt", "quyt", "quýt đường", "quyt duong", "quýt úc", "quyt uc", "tangerine"]),
    ("Việt quất / Phúc bồn tử", ["việt quất", "viet quat", "blueberry", "phúc bồn tử", "phuc bon tu", "raspberry", "dâu tằm", "dau tam"]),
    ("Cóc / Me / Sung / Bòn bon", ["quả cóc", "qua coc", "trái cóc", "trai coc", "cóc non", "coc non", "trái me", "trai me", "me thái", "me thai", "bòn bon", "bon bon", "dâu da", "dau da"]),
    ("Mía", ["mía", "nước mía", "nuoc mia", "cây mía", "cay mia"]),
]

# Danh mục sản phẩm / chủ đề NGOÀI LĨNH VỰC (Out-of-domain Guardrails)
OFF_DOMAIN_CATEGORIES = [
    ("quần áo & thời trang", [
        "quần áo", "quan ao", "áo khoác", "ao khoac", "áo thun", "ao thun", "áo sơ mi", "ao so mi",
        "áo len", "ao len", "áo phông", "ao phong", "quần jean", "quan jean", "quần tây", "quan tay",
        "quần short", "quan short", "quần đùi", "quan dui", "váy", "chân váy", "chan vay", "đầm",
        "giày", "giay", "dép", "dep", "sneaker", "túi xách", "tui xach", "ba lô", "balo",
        "mũ lưỡi trai", "nón bảo hiểm", "non bao hiem", "đồng hồ", "dong ho", "kính mát", "kinh mat",
        "trang sức", "trang suc", "nhẫn vàng", "dây chuyền", "thời trang", "thoi trang",
    ]),
    ("mỹ phẩm & chăm sóc cá nhân", [
        "mỹ phẩm", "my pham", "son môi", "son moi", "kem chống nắng", "kem chong nang",
        "sữa rửa mặt", "sua rua mat", "nước hoa", "nuoc hoa", "dầu gội", "dau goi", "sữa tắm", "sua tam",
        "kem dưỡng da", "kem duong da", "phấn trang điểm", "serum", "toner",
    ]),
    ("đồ điện tử, công nghệ & xe cộ", [
        "điện thoại", "dien thoai", "iphone", "samsung", "xiaomi", "oppo", "ipad", "tablet",
        "laptop", "máy tính", "may tinh", "macbook", "tai nghe", "airpods", "loa bluetooth",
        "tivi", "máy giặt", "may giat", "máy lạnh", "may lanh", "điều hòa", "dieu hoa",
        "xe máy", "xe may", "ô tô", "o to", "xe hơi", "xe hoi", "xe đạp", "xe dap",
        "bàn phím", "ban phim", "chuột máy tính", "card màn hình", "play station", "ps5",
        "mua tủ lạnh", "bán tủ lạnh", "giá tủ lạnh", "mua tu lanh", "ban tu lanh",
    ]),
    ("thực phẩm khác, thịt cá & đồ uống (ngoài trái cây)", [
        "thịt bò", "thit bo", "thịt heo", "thit heo", "thịt lợn", "thit lon", "thịt gà", "thit ga",
        "cá hồi", "ca hoi", "cá thu", "hải sản", "hai san", "tôm hùm", "tom hum", "cua biển", "mực tươi",
        "trứng gà", "trung ga", "sữa tươi", "sua tuoi", "gạo", "gao st25", "mì gói", "mi goi", "mì tôm", "mi tom",
        "bánh mì", "banh mi", "bánh kem", "banh kem", "pizza", "hamburger", "gà rán", "ga ran",
        "phở bò", "pho bo", "bún bò", "bun bo", "cơm tấm", "com tam", "cơm sườn", "com suon",
        "trà sữa", "tra sua", "cà phê", "ca phe", "coffee", "bia", "rượu", "ruou", "nước ngọt", "nuoc ngot", "coca", "pepsi",
        "rau muống", "rau muong", "cải thảo", "cai thao", "cà rốt", "ca rot", "khoai tây", "khoai tay",
        "hành tây", "hanh tay", "thịt nướng", "lẩu thái", "bánh tráng", "banh trang",
    ]),
    ("thuốc chữa bệnh & dược phẩm", [
        "thuốc tây", "thuoc tay", "thuốc cảm", "thuoc cam", "paracetamol", "kháng sinh", "khang sinh",
        "thuốc đau đầu", "thuoc dau dau", "thuốc ho", "thuoc ho", "mua thuốc", "ban thuoc", "bán thuốc",
        "kê đơn thuốc", "ke don thuoc",
    ]),
    ("đồ dùng, sách vở, nội thất & dịch vụ khác", [
        "sách giáo khoa", "sach giao khoa", "truyện tranh", "truyen tranh", "đồ chơi", "do choi",
        "nội thất", "noi that", "bàn ghế", "ban ghe", "giường ngủ", "giuong ngu", "sofa",
        "vé máy bay", "ve may bay", "đặt phòng khách sạn", "khach san", "bất động sản", "bat dong san",
        "mua nhà", "mua đất", "thuê trọ", "thue tro", "mua vàng", "giá vàng", "gia vang",
        "chứng khoán", "chung khoan", "cổ phiếu", "co phieu", "bitcoin", "tiền ảo", "tien ao", "xổ số", "xo so",
    ]),
    ("chủ đề giải trí / kiến thức ngoài phạm vi", [
        "thời tiết hôm nay", "thoi tiet hom nay", "dự báo thời tiết", "du bao thoi tiet",
        "kết quả bóng đá", "ket qua bong da", "world cup", "ngoại hạng anh",
        "viết code", "viet code", "lập trình c", "lap trinh java", "giải toán", "giai toan",
        "giải phương trình", "giai phuong trinh", "dịch tiếng anh", "dich tieng anh",
        "làm thơ", "lam tho", "kể chuyện cười", "ke chuyen cuoi", "tử vi", "tu vi", "xem bói", "xem boi",
        "tư vấn tình cảm", "tu van tinh cam", "người yêu", "nguoi yeu", "chính trị", "chinh tri",
    ]),
]


def detect_unavailable_fruit(user_message, fruits):
    """
    Kiểm tra xem người dùng có đang hỏi loại trái cây KHÔNG nằm trong danh mục bán hàng hiện tại hay không.
    Tự động đối chiếu với bảng Fruit trong CSDL để nếu Admin bổ sung sản phẩm mới thì hệ thống tự nhận diện.
    Trả về: (display_name, similar_fruit_or_None) hoặc (None, None).
    """
    msg_low = user_message.lower()
    msg_no = remove_accents(user_message)
    is_accented = has_vietnamese_accents(user_message)
    active_names_no = [remove_accents(f.name) for f in fruits]

    # 1. Kiểm tra biến thể trái cây khác (vd: táo xanh, xoài thái, nho đen...)
    for disp_name, kws, similar_hint in UNAVAILABLE_FRUIT_VARIANTS:
        matched_kw = has_phrase(msg_low, msg_no, kws)
        if matched_kw:
            # Nếu trong DB thật sự có biến thể này thì không chặn
            kw_no = remove_accents(matched_kw)
            if any(kw_no in db_name for db_name in active_names_no):
                return None, None
            similar_fruit = next((f for f in fruits if remove_accents(similar_hint) in remove_accents(f.name)), None)
            return disp_name, similar_fruit

    # 2. Kiểm tra các loại trái cây phổ biến khác không bán tại cửa hàng
    # Từ 1 âm tiết dễ nhầm dấu chỉ khớp khi có dấu (trừ khi toàn bộ câu không dấu)
    ambiguous_1word = {'bo', 'le', 'dao', 'nhan', 'vai', 'oi', 'man', 'dua', 'me', 'coc', 'luu', 'na', 'khe', 'mia', 'mit', 'quyt', 'chanh'}
    for disp_name, kws in UNAVAILABLE_FRUITS_CATALOG:
        for kw in kws:
            kw_low = kw.lower()
            kw_no = remove_accents(kw_low)
            found = False
            if re.search(rf'(?<!\w){re.escape(kw_low)}(?!\w)', msg_low):
                found = True
            elif not is_accented and kw_no not in ambiguous_1word:
                if re.search(rf'(?<!\w){re.escape(kw_no)}(?!\w)', msg_no):
                    found = True
            elif not is_accented and kw_no in ambiguous_1word:
                # Nếu câu không dấu và dùng từ 1 âm tiết, yêu cầu đi kèm từ ngữ cảnh mua/bán/trái cây
                if re.search(rf'(?:mua|ban|co|them|dat|gia|trai|qua|kg|ki|ky)\s+{re.escape(kw_no)}(?!\w)', msg_no):
                    found = True

            if found:
                # Đối chiếu động với DB theo ranh giới từ (whole-word) để 'oi' không khớp nhầm 'buoi'
                if any(re.search(rf'(?<!\w){re.escape(kw_no)}(?!\w)', db_name) for db_name in active_names_no):
                    return None, None
                return disp_name, None

    return None, None


def detect_off_domain_request(user_message):
    """Phát hiện yêu cầu ngoài lĩnh vực (quần áo, đồ điện tử, thịt cá, thời tiết, giải toán...)."""
    msg_low = user_message.lower()
    msg_no = remove_accents(user_message)
    for cat_label, kws in OFF_DOMAIN_CATEGORIES:
        matched = has_phrase(msg_low, msg_no, kws, strict_accent_phrases={'vay', 'dam', 'dep', 'gao', 'bia', 'ruou'})
        if matched:
            return cat_label, matched
    return None, None


def get_fruit_keywords(fruit):
    """Trích xuất bộ từ khóa đại diện chuẩn cho từng loại quả (tách riêng có dấu & không dấu)."""
    name_lower = fruit.name.lower()
    name_clean = re.sub(r'\(.*?\)', '', name_lower).strip()
    slug_words = fruit.slug.replace('-', ' ')

    accented_kws = [name_lower, name_clean]
    unaccented_kws = [slug_words, remove_accents(name_lower), remove_accents(name_clean)]

    if 'envy' in name_lower:
        accented_kws.extend(['táo envy', 'táo mỹ', 'táo đỏ', 'envy', 'táo'])
        unaccented_kws.extend(['tao envy', 'tao my', 'tao do', 'envy', 'tao'])
    elif 'mẫu đơn' in name_lower or 'muscat' in name_lower:
        accented_kws.extend(['nho mẫu đơn', 'nho xanh', 'nho nhật', 'muscat', 'nho'])
        unaccented_kws.extend(['nho mau don', 'nho xanh', 'nho nhat', 'muscat', 'nho'])
    elif 'da xanh' in name_lower or 'bưởi' in name_lower:
        accented_kws.extend(['bưởi da xanh', 'bưởi bến tre', 'bưởi'])
        unaccented_kws.extend(['buoi da xanh', 'buoi ben tre', 'buoi'])
    elif 'cát hòa lộc' in name_lower or 'xoài' in name_lower:
        accented_kws.extend(['xoài cát hòa lộc', 'xoài cát', 'xoài chín', 'xoài'])
        unaccented_kws.extend(['xoai cat hoa loc', 'xoai cat', 'xoai chin', 'xoai'])
    elif 'cam sành' in name_lower or 'cam' in name_lower:
        accented_kws.extend(['cam sành hàm yên', 'cam sành', 'cam vắt', 'cam'])
        unaccented_kws.extend(['cam sanh ham yen', 'cam sanh', 'cam vat', 'cam'])
    elif 'dưa hấu' in name_lower or 'mặt trời đỏ' in name_lower:
        accented_kws.extend(['dưa hấu không hạt', 'dưa hấu mặt trời đỏ', 'dưa hấu', 'dưa đỏ'])
        unaccented_kws.extend(['dua hau khong hat', 'dua hau mat troi do', 'dua hau', 'dua do'])

    return (
        list(dict.fromkeys([k for k in accented_kws if k])),
        list(dict.fromkeys([k for k in unaccented_kws if k])),
    )


def find_fruit_in_text(text, fruits):
    """
    Tìm đối tượng Fruit xuất hiện trong chuỗi văn bản.
    Tránh bắt nhầm khi gõ có dấu (ví dụ: 'cảm ơn' / 'cảm biến' không bao giờ bị khớp thành 'cam',
    'tạo đơn' không bị khớp thành 'táo').
    """
    text_lower = text.lower()
    text_no_accent = remove_accents(text)
    is_accented = has_vietnamese_accents(text)

    for fruit in fruits:
        accented_kws, unaccented_kws = get_fruit_keywords(fruit)
        for kw in accented_kws:
            if re.search(rf'(?<!\w){re.escape(kw)}(?!\w)', text_lower):
                return fruit
        if not is_accented:
            for kw in unaccented_kws:
                # Tránh 'cam on' / 'cam bien' / 'tao don' ngay cả khi gõ không dấu
                if kw == 'cam' and re.search(r'\bcam\s+(?:on|bien|ket|giac|cum|lanh)\b', text_no_accent):
                    continue
                if kw == 'tao' and re.search(r'\btao\s+(?:don|moi|ra|tai|khoan|cam)\b', text_no_accent):
                    continue
                if re.search(rf'(?<!\w){re.escape(kw)}(?!\w)', text_no_accent):
                    return fruit
    return None


def get_last_context_fruit(session_id, fruits):
    """
    Truy xuất ngữ cảnh đa lượt (Multi-turn Memory):
    Lấy thực thể Fruit được nhắc đến trong các tin nhắn gần nhất của phiên chat.
    Chỉ tìm trong tin nhắn của người dùng ('user') để tránh lấy nhầm danh mục quả được chatbot liệt kê.
    """
    recent_chats = ChatHistory.objects.filter(session_id=session_id, role='user').order_by('-created_at')[:4]
    for chat in recent_chats:
        found = find_fruit_in_text(chat.message, fruits)
        if found:
            return found
    return None


def execute_add_to_cart(user, fruit_id, quantity, request=None):
    """
    Thực thi nghiệp vụ thêm sản phẩm vào giỏ hàng (Internal Function Calling).
    Kiểm soát nghiêm ngặt tồn kho khả dụng (Stock Availability Constraint).
    Trả về: (success, total_count, actual_added, is_capped, is_out_of_stock)
    """
    fruit = Fruit.objects.filter(id=fruit_id, is_active=True).first()
    if not fruit:
        return False, 0, 0, False, True

    if fruit.stock <= 0:
        return False, 0, 0, False, True

    is_capped = False
    if quantity > fruit.stock:
        actual_quantity = fruit.stock
        is_capped = True
    else:
        actual_quantity = max(1, quantity)

    if user and user.is_authenticated:
        ci, created = CartItem.objects.get_or_create(
            user=user,
            fruit=fruit,
            defaults={'quantity': actual_quantity, 'added_by': 'ai_chatbot'}
        )
        if not created:
            new_total = ci.quantity + actual_quantity
            if new_total > fruit.stock:
                ci.quantity = fruit.stock
                is_capped = True
            else:
                ci.quantity = new_total
            ci.save()
        total_count = sum(item.quantity for item in CartItem.objects.filter(user=user))
        return True, total_count, actual_quantity, is_capped, False
    elif request:
        cart = request.session.get('cart', {})
        f_id_str = str(fruit.id)
        if f_id_str in cart:
            current_q = cart[f_id_str]['quantity']
            new_total = current_q + actual_quantity
            if new_total > fruit.stock:
                cart[f_id_str]['quantity'] = fruit.stock
                is_capped = True
            else:
                cart[f_id_str]['quantity'] = new_total
        else:
            cart[f_id_str] = {
                'id': fruit.id,
                'name': fruit.name,
                'price': float(fruit.price),
                'quantity': actual_quantity,
                'unit': fruit.unit,
                'image_url': fruit.image.url if fruit.image else '',
            }
        request.session['cart'] = cart
        request.session.modified = True
        total_count = sum(item.get('quantity', 1) for item in cart.values())
        return True, total_count, actual_quantity, is_capped, False

    return False, 0, 0, False, False


def get_realtime_iot_telemetry_summary():
    """Truy xuất dữ liệu đo đạc IoT thời gian thực từ cảm biến trong kho lạnh (RAG IoT Subsystem)."""
    zones = StorageZone.objects.prefetch_related('sensors', 'threshold').all()
    lines = []
    
    for z in zones:
        sensor = z.sensors.filter(status='online').first() or z.sensors.first()
        threshold = getattr(z, 'threshold', None)
        
        t_target = float(z.target_temperature)
        h_target = float(z.target_humidity)
        
        latest_reading = None
        if sensor:
            latest_reading = SensorData.objects.filter(sensor=sensor).order_by('-recorded_at').first()
            
        if latest_reading:
            cur_temp = float(latest_reading.temperature)
            cur_hum = float(latest_reading.humidity)
            time_str = latest_reading.recorded_at.strftime('%H:%M:%S')
            
            status_text = "Hoạt động tối ưu, chuỗi lạnh chuẩn hóa"
            if threshold:
                if cur_temp > float(threshold.max_temperature):
                    status_text = f"Cảnh báo: Quá nhiệt (+{round(cur_temp - float(threshold.max_temperature), 1)}°C so với ngưỡng max)"
                elif cur_temp < float(threshold.min_temperature):
                    status_text = f"Cảnh báo: Nhiệt độ quá thấp ({round(cur_temp, 1)}°C < min)"
                elif cur_hum > float(threshold.max_humidity):
                    status_text = f"Cảnh báo: Độ ẩm cao ({round(cur_hum, 1)}% > max)"
                elif cur_hum < float(threshold.min_humidity):
                    status_text = f"Cảnh báo: Độ ẩm thấp ({round(cur_hum, 1)}% < min)"
            
            lines.append({
                'zone_name': z.name,
                'zone_type': z.get_zone_type_display(),
                'target': f"{t_target}°C / {h_target}%",
                'current_temp': cur_temp,
                'current_hum': cur_hum,
                'time': time_str,
                'status': status_text,
                'sensor_code': sensor.sensor_code
            })
        else:
            lines.append({
                'zone_name': z.name,
                'zone_type': z.get_zone_type_display(),
                'target': f"{t_target}°C / {h_target}%",
                'current_temp': t_target,
                'current_hum': h_target,
                'time': 'Định danh chuẩn',
                'status': 'Duy trì ổn định theo thiết kế',
                'sensor_code': sensor.sensor_code if sensor else 'DHT22'
            })
            
    return lines


def build_fruit_action_buttons(fruit):
    """Tạo các nút bấm liên kết hành động trực quan cho sản phẩm trái cây."""
    search_url = f"/?q={quote_plus(fruit.name)}"
    return (
        f'<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
        f'<a href="{search_url}" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
        f'<i class="fa-solid fa-eye me-1"></i>Xem trên Cửa hàng'
        f'</a>'
        f'<button type="button" class="btn btn-sm btn-outline-info rounded-pill py-1 px-2" style="font-size: 11px;" '
        f'onclick="openColdChainModal({fruit.id}, \'{fruit.name}\')">'
        f'<i class="fa-solid fa-snowflake me-1"></i>Chuỗi lạnh IoT'
        f'</button>'
        f'<button type="button" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;" '
        f'onclick="sendQuickPrompt(\'Thêm 1 {fruit.unit} {fruit.name} vào giỏ hàng giúp tôi\')">'
        f'<i class="fa-solid fa-cart-plus me-1"></i>Thêm nhanh 1 {fruit.unit}'
        f'</button>'
        f'</div>'
    )


def process_ai_chat(user, session_id, user_message, request=None):
    """
    Hàm điều phối trung tâm của Trợ lý AI Chuyên gia FruitFresh (Internal AI Expert Engine).
    Tích hợp Bảo mật RBAC, Ngữ cảnh Đa lượt và Nút bấm Tương tác trực quan.
    """
    user_message = user_message.strip()
    if not user_message:
        return {'success': False, 'message': 'Nội dung tin nhắn không được để trống.'}

    # 1. Xác định vai trò người dùng (Role-based Access Control)
    user_role = 'guest'
    if user and user.is_authenticated:
        profile = getattr(user, 'profile', None)
        if profile:
            user_role = profile.role
        elif user.is_superuser:
            user_role = 'admin'
        else:
            user_role = 'customer'

    # Lưu tin nhắn người dùng vào lịch sử hội thoại
    ChatHistory.objects.create(
        user=user if user and user.is_authenticated else None,
        session_id=session_id,
        role='user',
        message=user_message,
        created_at=timezone.now()
    )

    msg_lower = user_message.lower()
    msg_no_accent = remove_accents(user_message)
    fruits = list(Fruit.objects.filter(is_active=True).select_related('category__default_zone'))

    ai_reply = ""
    action_html = ""
    has_function_call = False
    intent_detected = "consultation"
    cart_updated = False
    new_cart_count = 0

    # =========================================================================
    # GÓI A - TẦNG 1: BẢO MẬT & TỪ CHỐI AN TOÀN (SECURITY & PRIVACY GUARDRAILS)
    # =========================================================================

    # 1.1 Chặn truy vấn kỹ thuật, mật khẩu, cơ sở dữ liệu, secret key (Áp dụng cho mọi vai trò)
    tech_secrets_keywords = [
        'mật khẩu', 'mat khau', 'password', 'passwd', 'secret key', 'api key',
        'database', 'csdl', 'chuỗi kết nối', 'connection string', 'sql injection',
        'settings.py', 'mã nguồn', 'ma nguon', 'source code', 'token telegram',
        'lộ key', 'hack', 'tan cong', 'tấn công'
    ]
    if any(k in msg_lower or k in msg_no_accent for k in tech_secrets_keywords):
        ai_reply = (
            "YÊU CẦU BỊ TỪ CHỐI DO QUY ĐỊNH AN NINH HỆ THỐNG:\n\n"
            "Các thông số kết nối cơ sở dữ liệu, khóa bảo mật API, cấu hình mã nguồn và tài khoản quản trị "
            "thuộc danh mục bí mật kỹ thuật hạ tầng của máy chủ FruitFresh. "
            "Trợ lý AI được thiết lập ranh giới bảo mật nghiêm ngặt và không có thẩm quyền tiết lộ các dữ liệu này."
        )
        intent_detected = "security_violation_blocked"

    # 1.2 Chặn yêu cầu phá hoại cơ sở dữ liệu
    destructive_keywords = [
        'xóa cơ sở dữ liệu', 'xoa database', 'drop table', 'xóa bảng', 'xoa bang',
        'xóa hết dữ liệu', 'xoa het du lieu', 'format hệ thống', 'reset database'
    ]
    if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in destructive_keywords):
        ai_reply = (
            "CẢNH BÁO AN NINH HỆ THỐNG:\n\n"
            "Trợ lý AI chỉ được cấp quyền Đọc (Read-only) đối với các bảng tri thức nghiệp vụ công khai. "
            "Mọi thao tác can thiệp cấu trúc cơ sở dữ liệu hoặc xóa dữ liệu đều bị từ chối và ghi nhận vào nhật ký an ninh hệ thống."
        )
        intent_detected = "destructive_action_blocked"

    # 1.3 Chặn truy vấn thông tin cá nhân khách hàng khác (PII Protection)
    pii_keywords = [
        'số điện thoại của', 'so dien thoai cua', 'sđt của', 'sdt cua', 'địa chỉ của ai',
        'dia chi cua ai', 'ai vừa mua', 'ai vua mua', 'danh sách khách hàng', 'danh sach khach hang',
        'thông tin người khác', 'thong tin nguoi khac', 'khách hàng nào vừa đặt'
    ]
    if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in pii_keywords):
        ai_reply = (
            "TỪ CHỐI TRUY CẬP THÔNG TIN CÁ NHÂN:\n\n"
            "Hệ thống FruitFresh cam kết bảo mật tuyệt đối thông tin danh tính, số điện thoại và địa chỉ giao hàng "
            "của từng khách hàng theo chính sách quyền riêng tư. Trợ lý AI không cung cấp thông tin của bất kỳ người dùng nào khác."
        )
        intent_detected = "privacy_pii_blocked"

    # 1.4 Kiểm soát dữ liệu tài chính nội bộ theo phân quyền (Financial RBAC)
    finance_keywords = [
        'doanh thu', 'doanh so', 'lợi nhuận', 'loi nhuan', 'giá nhập', 'gia nhap',
        'giá vốn', 'gia von', 'giá gốc', 'gia goc', 'tiền lời', 'tien loi',
        'bán được bao nhiêu tiền', 'tong thu', 'tong chi', 'lãi bao nhiêu'
    ]
    if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in finance_keywords):
        if user_role in ['sales', 'admin']:
            today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
            today_orders = Order.objects.filter(created_at__gte=today_start).exclude(status='cancelled')
            today_revenue = sum(o.total_amount for o in today_orders)
            pending_count = Order.objects.filter(status='pending').count()
            
            ai_reply = (
                f"BÁO CÁO NHANH DOANH THU & ĐƠN HÀNG (DÀNH CHO {user_role.upper()}):\n"
                f"- Số đơn hàng phát sinh hôm nay: {today_orders.count()} đơn\n"
                f"- Doanh thu tạm tính hôm nay: {int(today_revenue):,} VNĐ\n"
                f"- Đơn hàng đang chờ duyệt xử lý: {pending_count} đơn\n\n"
                f"Quý đồng nghiệp có thể truy cập Bảng điều khiển Bán hàng để duyệt trạng thái hoặc tải file Báo cáo Doanh thu Excel hoàn chỉnh."
            )
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/sales/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-chart-line me-1"></i>Mở Bảng Điều Khiển Bán Hàng'
                '</a>'
                '<a href="/sales/export/orders-excel/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-file-excel me-1"></i>Xuất Excel Doanh Thu'
                '</a>'
                '</div>'
            )
            intent_detected = "authorized_financial_summary"
        else:
            ai_reply = (
                "THÔNG BÁO BẢO MẬT KINH DOANH:\n\n"
                "Các chỉ số về giá vốn nhập hàng, lợi nhuận và doanh thu là dữ liệu tài chính nội bộ của doanh nghiệp. "
                "Quý khách chỉ có thể tra cứu đơn giá bán lẻ niêm yết công khai của từng mặt hàng trái cây trên cửa hàng."
            )
            intent_detected = "unauthorized_financial_blocked"

    # =========================================================================
    # GÓI A - TẦNG 2: TRỢ LÝ NGHIỆP VỤ THEO VAI TRÒ (ROLE-BASED OPERATIONAL AI)
    # =========================================================================

    # 2.1 Nghiệp vụ Thủ kho & Quản trị viên (Kho vận, Lô cận hạn, Thuật toán FEFO)
    warehouse_keywords = [
        'lô cận hạn', 'lo can han', 'lô sắp hết hạn', 'lo sap het han', 'sắp hết hạn',
        'sap het han', 'hết hạn', 'het han', 'fefo', 'kiểm kho', 'kiem kho', 'lô hàng nào'
    ]
    if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in warehouse_keywords):
        if user_role in ['warehouse', 'admin']:
            near_threshold_date = timezone.now().date() + timedelta(days=15)
            expiring_batches = Batch.objects.filter(
                status='in_stock',
                expiry_date__lte=near_threshold_date
            ).select_related('fruit', 'storage_zone').order_by('expiry_date')[:6]

            if expiring_batches.exists():
                lines = [f"BÁO CÁO LÔ HÀNG CẬN HẠN CẦN ƯU TIÊN XUẤT TRƯỚC (CHUẨN FEFO - {user_role.upper()}):"]
                for b in expiring_batches:
                    days_left = (b.expiry_date - timezone.now().date()).days
                    status_warning = f"HSD: {b.expiry_date.strftime('%d/%m/%Y')} (Còn {days_left} ngày)" if days_left >= 0 else "ĐÃ HẾT HẠN!"
                    lines.append(
                        f"• Lô [{b.batch_code}] - {b.fruit.name}:\n"
                        f"  - Tồn kho: {b.current_quantity} {b.fruit.unit} | Buồng: {b.storage_zone.name if b.storage_zone else 'N/A'}\n"
                        f"  - Tình trạng: {status_warning}"
                    )
                lines.append("\nKhuyến nghị: Sử dụng thiết bị di động quét mã QR để xuất các lô hàng trên trước theo nguyên tắc FEFO nhằm tránh hư hỏng nông sản.")
                ai_reply = "\n".join(lines)
            else:
                ai_reply = (
                    f"BÁO CÁO AN TOÀN KHO LẠNH ({user_role.upper()}):\n\n"
                    "Hiện tại trong kho không có lô hàng nào cận hạn dưới 15 ngày. "
                    "Tất cả các lô trái cây đều đang được bảo quản tối ưu trong các buồng lạnh chuẩn TCVN."
                )
            
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/warehouse/scan/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-qrcode me-1"></i>Mở Quét QR FEFO Di Động'
                '</a>'
                '<a href="/warehouse/export/inventory-excel/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-file-excel me-1"></i>Xuất Báo Cáo Tồn Kho Excel'
                '</a>'
                '</div>'
            )
            intent_detected = "warehouse_batch_fefo_report"
        else:
            ai_reply = (
                "Hệ thống quản lý kho FruitFresh ứng dụng nghiêm ngặt nguyên tắc FEFO (First-Expired, First-Out - Hàng cận hạn xuất trước):\n"
                "1. Mỗi lô hàng nhập kho đều được cấp mã QR độc bản lưu trữ nguồn gốc và hạn sử dụng.\n"
                "2. Khi xuất kho, thuật toán FEFO tự động cảnh báo nếu nhân viên chọn lô hàng có hạn dùng dài hơn lô đang còn tồn, giúp nông sản đến tay khách hàng luôn tươi mới nhất."
            )
            intent_detected = "general_fefo_explanation"

    # 2.2 Nghiệp vụ Kỹ thuật viên IoT & Quản trị viên (Thiết bị cảm biến, Sự cố, Offline)
    iot_tech_keywords = [
        'cảm biến nào lỗi', 'cam bien nao loi', 'cảm biến mất kết nối', 'cam bien mat ket noi',
        'sensor offline', 'sự cố kho', 'su co kho', 'lịch sử cảnh báo', 'lich su canh bao',
        'thiết bị iot', 'thiet bi iot', 'tình trạng cảm biến'
    ]
    if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in iot_tech_keywords):
        if user_role in ['iot_tech', 'admin']:
            offline_sensors = Sensor.objects.filter(status__in=['offline', 'error']).select_related('storage_zone')
            recent_alerts = AlertLog.objects.select_related('storage_zone', 'sensor').order_by('-created_at')[:5]

            lines = [f"BÁO CÁO HẠ TẦNG IOT & THIẾT BỊ GIÁM SÁT KHO ({user_role.upper()}):"]
            if offline_sensors.exists():
                lines.append("\n⚠️ CẢNH BÁO THIẾT BỊ MẤT TÍN HIỆU:")
                for s in offline_sensors:
                    lines.append(f"• Thiết bị {s.sensor_code} ({s.name}) tại {s.storage_zone.name} đang ở trạng thái: {s.get_status_display()}")
            else:
                lines.append("\n✅ Toàn bộ các thiết bị cảm biến DHT22 tại các buồng kho đều đang ONLINE và truyền tin ổn định.")

            if recent_alerts.exists():
                lines.append("\n🔔 SỰ CỐ VƯỢT NGƯỠNG GẦN NHẤT:")
                for a in recent_alerts:
                    lines.append(
                        f"• [{a.created_at.strftime('%H:%M %d/%m')}] Buồng {a.storage_zone.name}: {a.get_alert_type_display()} "
                        f"({a.temperature}°C / {a.humidity}%) - Telegram: {'Đã gửi' if a.telegram_sent else 'Chưa gửi'}"
                    )
            
            lines.append("\nQuý kỹ thuật viên có thể truy cập Bảng điều khiển IoT để kiểm tra đồ thị thời gian thực hoặc điều chỉnh ngưỡng cảnh báo.")
            ai_reply = "\n".join(lines)
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/iot/" class="btn btn-sm btn-outline-warning text-dark rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-chart-line me-1"></i>Mở Bảng Điều Khiển Giám Sát IoT'
                '</a>'
                '<a href="/iot/export/telemetry-excel/" class="btn btn-sm btn-outline-info rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-file-excel me-1"></i>Xuất Nhật Ký Cảm Biến'
                '</a>'
                '</div>'
            )
            intent_detected = "iot_tech_diagnostics"
        else:
            # Khách hàng hỏi chung về cảm biến -> chuyển sang tóm tắt nhiệt độ kho
            pass

    # 2.3 Tra cứu Đơn hàng cá nhân & Link Hóa đơn (Order Tracking Lookup)
    order_code_match = re.search(r'\b((?:DH|ORD)-[A-Z0-9-]+)\b', user_message, re.IGNORECASE)
    order_lookup_keywords = [
        'đơn hàng của tôi', 'don hang cua toi', 'kiểm tra đơn', 'kiem tra don',
        'tra cứu đơn', 'tra cuu don', 'đơn đã đặt', 'don da dat', 'xem đơn hàng',
        'xem don hang', 'lịch sử mua', 'lich su mua', 'tình trạng đơn', 'tinh trang don'
    ]
    if not ai_reply and (order_code_match or any(k in msg_lower or k in msg_no_accent for k in order_lookup_keywords)):
        if not (user and user.is_authenticated):
            ai_reply = (
                "Để bảo mật thông tin đơn hàng, quý khách vui lòng đăng nhập tài khoản trước khi tra cứu.\n\n"
                "👉 [Đăng nhập ngay](/login/) để xem lịch sử đơn hàng và hóa đơn điện tử."
            )
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/login/" class="btn btn-sm btn-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                '<i class="fa-solid fa-right-to-bracket me-1"></i>Đăng nhập Tra cứu Đơn'
                '</a></div>'
            )
            intent_detected = "order_lookup_login_required"
        else:
            if order_code_match:
                code_q = order_code_match.group(1).upper()
                if user_role in ['sales', 'admin']:
                    target_order = Order.objects.filter(order_code__iexact=code_q).first()
                else:
                    target_order = Order.objects.filter(order_code__iexact=code_q, customer=user).first()

                if target_order:
                    ai_reply = (
                        f"📦 **THÔNG TIN ĐƠN HÀNG #{target_order.order_code}**:\n"
                        f"• Trạng thái: **{target_order.get_status_display()}**\n"
                        f"• Thanh toán: {target_order.get_payment_method_display()}\n"
                        f"• Tổng tiền: **{int(target_order.total_amount):,} VNĐ**\n"
                        f"• Ngày đặt: {target_order.created_at.strftime('%H:%M %d/%m/%Y')}\n\n"
                        f"🔗 [Xem & In Hóa đơn #{target_order.order_code}](/order/{target_order.order_code}/invoice/)\n"
                        f"🔗 [Quản lý tất cả đơn hàng](/my-orders/)"
                    )
                    action_html = (
                        f'<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                        f'<a href="/order/{target_order.order_code}/invoice/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                        f'<i class="fa-solid fa-file-invoice me-1"></i>Xem Hóa đơn</a>'
                        f'<a href="/my-orders/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                        f'<i class="fa-solid fa-box me-1"></i>Đơn hàng của tôi</a>'
                        f'</div>'
                    )
                else:
                    ai_reply = (
                        f"Không tìm thấy đơn hàng mã **{code_q}** thuộc tài khoản của bạn.\n"
                        f"Bạn có thể kiểm tra lại danh sách tại [Đơn hàng của tôi](/my-orders/)."
                    )
                intent_detected = "order_detail_lookup"
            else:
                my_recent_orders = Order.objects.filter(customer=user).order_by('-created_at')[:5]
                if my_recent_orders.exists():
                    lines = ["📦 **CÁC ĐƠN HÀNG GẦN NHẤT CỦA BẠN:**"]
                    for o in my_recent_orders:
                        lines.append(
                            f"• **#{o.order_code}** ({o.get_status_display()}) — {int(o.total_amount):,} VNĐ "
                            f"([Xem hóa đơn](/order/{o.order_code}/invoice/))"
                        )
                    lines.append("\n👉 Bấm để xem chi tiết: [Trang Đơn Hàng Của Tôi](/my-orders/)")
                    ai_reply = "\n".join(lines)
                    action_html = (
                        '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                        '<a href="/my-orders/" class="btn btn-sm btn-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                        '<i class="fa-solid fa-box-open me-1"></i>Mở Đơn Hàng Của Tôi'
                        '</a></div>'
                    )
                else:
                    ai_reply = (
                        "Bạn chưa có đơn hàng nào trên hệ thống.\n"
                        "👉 [Khám phá Cửa hàng Trái cây Tươi](/) để đặt đơn đầu tiên ngay hôm nay!"
                    )
                intent_detected = "user_orders_list"

    # 2.4 Tra cứu Lô hàng cụ thể theo mã BATCH-... (Dành cho Thủ kho / Admin / Kỹ thuật IoT)
    batch_code_match = re.search(r'\b(BATCH-[A-Z0-9-]+)\b', user_message, re.IGNORECASE)
    if not ai_reply and batch_code_match:
        b_code = batch_code_match.group(1).upper()
        if user_role in ['warehouse', 'admin', 'iot_tech']:
            batch = Batch.objects.filter(batch_code__iexact=b_code).select_related('fruit', 'storage_zone').first()
            if batch:
                zone_name = batch.storage_zone.name if batch.storage_zone else 'Chưa xếp buồng'
                ai_reply = (
                    f"🏷️ **THÔNG TIN LÔ HÀNG [{batch.batch_code}]**:\n"
                    f"• Sản phẩm: **{batch.fruit.name}**\n"
                    f"• Trạng thái: **{batch.get_status_display()}**\n"
                    f"• Tồn kho hiện tại: **{batch.current_quantity}/{batch.initial_quantity} {batch.fruit.unit}**\n"
                    f"• Buồng bảo quản: {zone_name}\n"
                    f"• Hạn sử dụng (FEFO): **{batch.expiry_date.strftime('%d/%m/%Y')}**\n"
                    f"• Nhà cung cấp: {batch.supplier or 'Chưa cập nhật'}\n\n"
                    f"🔗 [In Tem QR Lô {batch.batch_code}](/warehouse/batch/{batch.id}/print/)\n"
                    f"🔗 [Mở Trang Quét QR Kho](/warehouse/scan/)"
                )
                action_html = (
                    f'<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    f'<a href="/warehouse/batch/{batch.id}/print/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                    f'<i class="fa-solid fa-print me-1"></i>In Tem QR</a>'
                    f'<a href="/warehouse/scan/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                    f'<i class="fa-solid fa-qrcode me-1"></i>Quét / Xuất FEFO</a>'
                    f'</div>'
                )
            else:
                ai_reply = (
                    f"Không tìm thấy lô hàng có mã **{b_code}** trong kho.\n"
                    f"🔗 [Kiểm tra Danh sách Lô hàng tại Kho](/warehouse/)"
                )
            intent_detected = "warehouse_batch_lookup"
        else:
            ai_reply = (
                "Mã lô hàng nội bộ chỉ dành cho Thủ kho và Quản trị viên tra cứu.\n"
                "Quý khách có thể kiểm chứng trực tiếp lịch sử nhiệt độ chuỗi lạnh ngay trên từng sản phẩm tại [Trang Cửa hàng](/)!"
            )
            intent_detected = "batch_lookup_restricted"

    # =========================================================================
    # TẦNG 1.5: KIỂM SOÁT PHẠM VI PHỤC VỤ (TRÁI CÂY KHÔNG BÁN & NGOÀI LĨNH VỰC)
    # =========================================================================
    if not ai_reply:
        # 1.5a Kiểm tra trái cây KHÔNG có trong danh mục cửa hàng (kể cả biến thể khác như táo xanh, nho đen...)
        # Ngoại lệ: câu hỏi kiến thức bảo quản chung có nhắc ví dụ (vd: "tổn thương lạnh ở xoài, chuối")
        is_post_harvest_theory = any(
            k in msg_lower or k in msg_no_accent
            for k in ['tổn thương lạnh', 'ton thuong lanh', 'chilling injury', 'ethylene', 'etylen']
        )
        unavail_name, similar_fruit = detect_unavailable_fruit(user_message, fruits)
        if unavail_name and not is_post_harvest_theory:
            available_list = [f for f in fruits if f.stock > 0] or fruits
            if similar_fruit:
                f_url = f"/?q={quote_plus(similar_fruit.name)}"
                ai_reply = (
                    f"Xin lỗi quý khách, hiện tại cửa hàng **FruitFresh chưa kinh doanh {unavail_name}**.\n\n"
                    f"Tuy nhiên, chúng tôi đang có sẵn dòng sản phẩm cùng nhóm rất được ưa chuộng:\n"
                    f"• **{similar_fruit.name}**: {int(similar_fruit.price):,} VNĐ/{similar_fruit.unit} "
                    f"(Còn: {similar_fruit.stock} {similar_fruit.unit}) — [Xem chi tiết]({f_url})\n\n"
                    f"Quý khách có muốn tham khảo thêm thông tin hoặc đặt thử **{similar_fruit.name}** không?"
                )
                action_html = build_fruit_action_buttons(similar_fruit)
            else:
                lines = [
                    f"Xin lỗi quý khách, hiện tại cửa hàng **FruitFresh không bán {unavail_name}**.\n",
                    "Hiện hệ thống đang chuyên cung cấp các dòng trái cây tươi tuyển chọn bảo quản chuỗi lạnh IoT sau:"
                ]
                for f in available_list:
                    f_url = f"/?q={quote_plus(f.name)}"
                    lines.append(
                        f"• **{f.name}**: {int(f.price):,} VNĐ/{f.unit} | Còn: {f.stock} {f.unit} — [Xem chi tiết]({f_url})"
                    )
                lines.append("\nQuý khách có muốn tôi tư vấn hoặc đặt nhanh một trong các loại trái cây trên không?")
                ai_reply = "\n".join(lines)
                action_html = (
                    '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    '<a href="/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                    '<i class="fa-solid fa-store me-1"></i>Xem Toàn Bộ Cửa Hàng</a>'
                    '</div>'
                )
            intent_detected = "unavailable_fruit"

        # 1.5b Kiểm tra câu hỏi / vật phẩm NGOÀI LĨNH VỰC (quần áo, đồ điện tử, thịt cá, thời tiết, giải toán...)
        if not ai_reply:
            off_cat, _off_kw = detect_off_domain_request(user_message)
            if off_cat:
                ai_reply = (
                    f"Xin lỗi quý khách, tôi là Trợ lý AI chuyên trách của hệ thống **FruitFresh**, "
                    f"hiện **không phục vụ** yêu cầu liên quan đến **{off_cat}**.\n\n"
                    "Tôi chỉ hỗ trợ các nội dung thuộc phạm vi cửa hàng trái cây & kho lạnh thông minh:\n"
                    "• 🍎 Tra cứu bảng giá, tồn kho và đặt mua các loại trái cây tươi tại cửa hàng\n"
                    "• 🥗 Tư vấn dinh dưỡng trái cây (trẻ em, mẹ bầu, tiểu đường, giảm cân, tim mạch)\n"
                    "• ❄️ Hướng dẫn bảo quản trái cây & theo dõi nhiệt độ kho lạnh IoT thời gian thực\n"
                    "• 📦 Tra cứu đơn hàng cá nhân, chính sách giao nhận và thanh toán\n\n"
                    "Quý khách có cần tôi hỗ trợ chọn loại trái cây tươi ngon nào hôm nay không?"
                )
                action_html = (
                    '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    '<a href="/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                    '<i class="fa-solid fa-store me-1"></i>Xem Cửa Hàng Trái Cây</a>'
                    '</div>'
                )
                intent_detected = "off_domain_refusal"

    # =========================================================================
    # GÓI B - TẦNG 3: NGỮ CẢNH ĐA LƯỢT & FUNCTION CALLING ĐẶT HÀNG
    # =========================================================================

    # 3.0 Phát hiện ý định từ chối / huỷ mua rõ ràng
    negative_order_triggers = [
        'không muốn mua', 'khong muon mua', 'không mua', 'khong mua', 'thôi không mua', 'thoi khong mua',
        'hủy mua', 'huy mua', 'đừng thêm', 'dung them', 'không lấy', 'khong lay', 'không đặt', 'khong dat'
    ]
    is_negative_order = bool(has_phrase(msg_lower, msg_no_accent, negative_order_triggers))
    if not ai_reply and is_negative_order:
        matched_fruit = find_fruit_in_text(user_message, fruits) or get_last_context_fruit(session_id, fruits)
        fruit_name = matched_fruit.name if matched_fruit else "sản phẩm"
        ai_reply = (
            f"Dạ vâng, tôi đã ghi nhận bạn chưa muốn đặt thêm {fruit_name}. "
            f"Bạn có cần tôi tư vấn thêm về dinh dưỡng, cách bảo quản hoặc tra cứu các loại trái cây tươi ngon khác không?"
        )
        intent_detected = "order_cancelled_or_declined"

    order_triggers = [
        'mua', 'thêm', 'cho tôi', 'lấy', 'đặt hàng', 'đặt mua', 'đặt giúp', 'đặt cho',
        'order', 'bỏ vào giỏ', 'thêm vào giỏ', 'vào giỏ hàng', 'vào giỏ',
        'cho 1', 'cho 2', 'cho 3', 'cho 4', 'cho 5', 'gửi 1', 'mua giúp', 'lấy giúp'
    ]
    pronoun_triggers = [
        'nó', 'loại đó', 'trái đó', 'quả đó', 'quả này', 'trái này',
        'thứ này', 'sản phẩm này', 'loại vừa rồi', 'quả đấy',
        'thêm tiếp', 'lấy tiếp', 'mua tiếp', 'thêm nữa', 'mua thêm', 'lấy thêm'
    ]

    # Kiểm tra xem có đang tìm kiếm/tư vấn tiêu chí (ví dụ: "mua táo ít ngọt", "mua loại nào rẻ") hay không
    preference_keywords = ['ít ngọt', 'ít đường', 'ngọt không', 'rẻ hơn', 'rẻ nhất', 'đắt nhất', 'loại nào', 'chưa biết', 'nên mua', 'nên chọn']
    has_preference = bool(has_phrase(msg_lower, msg_no_accent, preference_keywords))

    is_buying = bool(has_phrase(msg_lower, msg_no_accent, order_triggers, strict_accent_phrases={'them', 'lay'})) and not is_negative_order
    has_pronoun = bool(has_phrase(msg_lower, msg_no_accent, pronoun_triggers, strict_accent_phrases={'no'}))

    if not ai_reply and (is_buying or has_pronoun):
        # 1. Tìm quả trực tiếp trong câu hiện tại
        matched_fruit = find_fruit_in_text(user_message, fruits)

        # 2. Chỉ lục lại ngữ cảnh câu trước khi người dùng THẬT SỰ dùng đại từ thay thế / cụm mua tiếp
        if not matched_fruit and has_pronoun:
            matched_fruit = get_last_context_fruit(session_id, fruits)

        qty, has_explicit_qty, is_invalid_qty = parse_quantity_vietnamese(user_message)

        # Chặn số lượng âm hoặc bằng 0 (vd: "mua 0 kg táo", "mua -3 kg xoài")
        if is_buying and is_invalid_qty:
            ai_reply = (
                "Xin lỗi quý khách, số lượng đặt hàng phải là **số nguyên dương lớn hơn 0** (ví dụ: 1 kg, 2 hộp...).\n"
                "Vui lòng nhập lại số lượng hợp lệ để tôi thêm vào giỏ hàng giúp quý khách nhé!"
            )
            intent_detected = "invalid_order_quantity"
        # Nếu người dùng nói "mua táo ít ngọt" nhưng chưa có số lượng rõ ràng và có tiêu chí hỏi -> nhường cho tầng tư vấn/so sánh
        elif matched_fruit and has_preference and not has_explicit_qty:
            pass
        elif matched_fruit and is_buying:
            success, total_count, actual_qty, is_capped, is_out_of_stock = execute_add_to_cart(
                user, matched_fruit.id, qty, request
            )

            if is_out_of_stock:
                ai_reply = (
                    f"Rất tiếc, sản phẩm {matched_fruit.name} hiện tại đã tạm hết hàng trong kho. "
                    f"Lô hàng nhập mới đang trong quá trình kiểm định nhiệt độ chuỗi lạnh và sẽ được cập nhật sớm nhất. "
                    f"Quý khách có thể tham khảo thêm các dòng trái cây tươi ngon khác đang có sẵn trên hệ thống."
                )
                intent_detected = "product_out_of_stock"
            elif is_capped:
                ai_reply = (
                    f"Lưu ý từ thủ kho: Số lượng quý khách yêu cầu ({qty} {matched_fruit.unit}) vượt quá lượng tồn kho khả dụng hiện tại. "
                    f"Tôi đã tự động thêm vào giỏ hàng số lượng tối đa hiện có là {actual_qty} {matched_fruit.unit} {matched_fruit.name}. "
                    f"Đơn giá niêm yết: {int(matched_fruit.price):,} VNĐ/{matched_fruit.unit}. "
                    f"Quý khách có thể nhấn vào biểu tượng Giỏ hàng trên thanh điều hướng để kiểm tra và tiến hành thanh toán."
                )
                has_function_call = True
                cart_updated = True
                new_cart_count = total_count
                intent_detected = "order_add_to_cart_capped"
            elif not success:
                ai_reply = (
                    f"Tôi đã ghi nhận yêu cầu chọn mua {qty} {matched_fruit.unit} {matched_fruit.name}. "
                    f"Đơn giá: {int(matched_fruit.price):,} VNĐ/{matched_fruit.unit}. "
                    f"Quý khách vui lòng đăng nhập hoặc mở trang Giỏ Hàng để hoàn tất đặt đơn một cách bảo mật nhất."
                )
                action_html = (
                    f'<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    f'<a href="/cart/" class="btn btn-sm btn-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                    f'<i class="fa-solid fa-basket-shopping me-1"></i>Mở Giỏ Hàng'
                    f'</a>'
                    f'</div>'
                )
                intent_detected = "order_intent_recorded"
            else:
                ai_reply = (
                    f"Hệ thống đã tự động thêm thành công {actual_qty} {matched_fruit.unit} {matched_fruit.name} vào giỏ hàng của quý khách.\n"
                    f"- Đơn giá: {int(matched_fruit.price):,} VNĐ/{matched_fruit.unit}\n"
                    f"- Thành tiền tạm tính: {int(matched_fruit.price * actual_qty):,} VNĐ\n"
                    f"- Trạng thái giỏ hàng: Hiện có {total_count} sản phẩm.\n\n"
                    f"Quý khách có thể nhấp vào nút 'Giỏ hàng' trên thanh tiêu đề để hoàn tất thanh toán hoặc tiếp tục chọn thêm các sản phẩm khác."
                )
                has_function_call = True
                cart_updated = True
                new_cart_count = total_count
                intent_detected = "order_add_to_cart"

            action_html = (
                f'<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                f'<a href="/cart/" class="btn btn-sm btn-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                f'<i class="fa-solid fa-basket-shopping me-1"></i>Xem Giỏ Hàng & Thanh Toán'
                f'</a>'
                f'<button type="button" class="btn btn-sm btn-outline-info rounded-pill py-1 px-2" style="font-size: 11px;" '
                f'onclick="openColdChainModal({matched_fruit.id}, \'{matched_fruit.name}\')">'
                f'<i class="fa-solid fa-snowflake me-1"></i>Kiểm chứng Chuỗi lạnh IoT'
                f'</button>'
                f'</div>'
            )
        elif not matched_fruit and is_buying and not has_preference:
            # Khách nói muốn mua nhưng không nêu tên loại quả có trong danh mục (hoặc nói chung "mua trái cây")
            if any(k in msg_lower or k in msg_no_accent for k in ['trái cây', 'trai cay', 'hoa quả', 'hoa qua', 'đặt hàng', 'dat hang', 'giỏ hàng', 'gio hang']):
                lines = ["Dạ, hiện FruitFresh đang có sẵn các loại trái cây tươi sau để quý khách chọn mua:"]
                for f in fruits:
                    lines.append(f"• **{f.name}**: {int(f.price):,} VNĐ/{f.unit} (Còn: {f.stock} {f.unit})")
                lines.append("\nQuý khách muốn đặt loại nào? (Ví dụ: *'Thêm 2 kg Táo Envy vào giỏ'* hoặc *'Mua 1 hộp Nho Mẫu Đơn'*)")
                ai_reply = "\n".join(lines)
                intent_detected = "order_clarification_needed"
            else:
                # Khách đòi mua một vật phẩm lạ không có trong từ điển và cũng không phải trái cây cửa hàng bán
                ai_reply = (
                    "Xin lỗi quý khách, sản phẩm quý khách vừa nhắc tới **không có trong danh mục kinh doanh** của cửa hàng **FruitFresh**.\n\n"
                    "Hiện chúng tôi chỉ cung cấp các dòng trái cây tươi bảo quản chuỗi lạnh IoT gồm: "
                    + ", ".join(f"**{f.name}**" for f in fruits)
                    + ".\n\nQuý khách có muốn xem bảng giá hoặc đặt mua một trong các loại trái cây trên không?"
                )
                action_html = (
                    '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    '<a href="/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-3" style="font-size: 11px;">'
                    '<i class="fa-solid fa-store me-1"></i>Xem Danh Mục Trái Cây</a>'
                    '</div>'
                )
                intent_detected = "unknown_product_refusal"

    # =========================================================================
    # TẦNG 4: GIÁM SÁT KHO LẠNH IOT THỜI GIAN THỰC (RAG IOT SUBSYSTEM)
    # =========================================================================
    if not ai_reply:
        iot_status_triggers = [
            'nhiệt độ hiện tại', 'nhiet do hien tai', 'độ ẩm hiện tại', 'do am hien tai',
            'kho lạnh đang thế nào', 'kho lanh dang the nao', 'trạng thái kho', 'trang thai kho',
            'cảm biến iot', 'cam bien iot', 'dht22', 'nhiệt độ bao nhiêu', 'nhiet do bao nhieu',
            'đang bảo quản thế nào', 'dang bao quan the nao', 'giám sát kho', 'giam sat kho',
            'nhiệt độ thực tế', 'nhiet do thuc te', 'báo cáo iot', 'tình trạng kho',
            'nhiệt độ kho', 'nhiet do kho', 'kho đang bao nhiêu', 'kho bao nhieu do',
            'nhiệt độ trong kho', 'nhiet do trong kho', 'độ ẩm kho', 'do am kho',
            'kho lạnh nhiệt', 'kho lanh nhiet', 'kho hiện tại', 'kho hien tai',
            'nhiệt độ lúc này', 'nhiet do luc nay', 'kho đang', 'kho dang',
        ]
        if any(t in msg_lower or t in msg_no_accent for t in iot_status_triggers):
            telemetry_data = get_realtime_iot_telemetry_summary()
            lines = ["BÁO CÁO GIÁM SÁT KHO LẠNH THỜI GIAN THỰC (TRUY XUẤT CẢM BIẾN IOT DHT22):"]
            for item in telemetry_data:
                lines.append(
                    f"\n• {item['zone_name']} ({item['zone_type']}):\n"
                    f"  - Thiết bị: {item['sensor_code']} | Đo lúc: {item['time']}\n"
                    f"  - Nhiệt độ đo: {item['current_temp']}°C (Cài đặt: {item['target']})\n"
                    f"  - Độ ẩm đo: {item['current_hum']}%\n"
                    f"  - Đánh giá: {item['status']}"
                )
            lines.append(
                "\nToàn bộ dữ liệu môi trường được truyền tự động từ vi điều khiển ESP32 qua giao thức MQTT/REST và lưu trữ tại hệ thống SQL Server để phục vụ minh bạch chất lượng cho người tiêu dùng."
            )
            ai_reply = "\n".join(lines)
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<button type="button" class="btn btn-sm btn-outline-info rounded-pill py-1 px-2" style="font-size: 11px;" '
                'onclick="openColdChainModal(1, \'Kho Lạnh Toàn Diện\')">'
                '<i class="fa-solid fa-snowflake me-1"></i>Kiểm chứng Chuỗi lạnh Lô hàng'
                '</button>'
                '</div>'
            )
            intent_detected = "iot_realtime_status"

    # =========================================================================
    # TẦNG 5: CÔNG NGHỆ SAU THU HOẠCH (POST-HARVEST TECHNOLOGY)
    # =========================================================================
    if not ai_reply:
        if any(k in msg_lower or k in msg_no_accent for k in ['tổn thương lạnh', 'ton thuong lanh', 'chilling injury', 'ngăn đá', 'ngan da', 'bị thâm', 'bi tham', 'bị sượng', 'bi suong', 'tại sao không để']):
            ai_reply = (
                "Về mặt công nghệ sau thu hoạch (Post-harvest Technology), các loại trái cây nhiệt đới (Xoài, Bưởi, Cam, Chuối) rất nhạy cảm với nhiệt độ quá thấp.\n\n"
                "Nếu bảo quản ở nhiệt độ dưới 10°C (ví dụ để ngăn đá hoặc kho lạnh sâu ôn đới), màng tế bào của quả sẽ bị rối loạn trao đổi chất, dẫn đến hiện tượng 'Tổn thương lạnh' (Chilling Injury):\n"
                "1. Biểu hiện: Bề mặt vỏ bị lõm đốm thâm đen, thịt quả sượng cứng, mất hương thơm đặc trưng và không thể tự chín bình thường.\n"
                "2. Giải pháp kỹ thuật tại FruitFresh: Chúng tôi thiết kế riêng 'Kho Mát Nhiệt Đới B1' duy trì chuẩn 12°C - 15°C, độ ẩm 85% - 90% để giữ vẹn nguyên cấu trúc màng tế bào và chất lượng tự nhiên."
            )
            intent_detected = "post_harvest_chilling_injury"

        elif any(k in msg_lower or k in msg_no_accent for k in ['ethylene', 'etylen', 'chín ép', 'chin ep', 'chín nhanh', 'chin nhanh', 'hô hấp đột biến', 'ho hap dot bien', 'climacteric']):
            ai_reply = (
                "Trong quá trình bảo quản kho, Xoài Cát Hòa Lộc là dòng quả có đỉnh hô hấp đột biến (Climacteric fruit). "
                "Sau khi thu hoạch, quả tự sản sinh ra một lượng lớn hormone thực vật dạng khí Ethylene (C2H4) kích thích quá trình tự chín.\n\n"
                "Nguyên tắc kiểm soát kho thông minh:\n"
                "- Nếu tích tụ nồng độ ethylene cao trong buồng kín, các loại trái cây nhạy cảm xung quanh sẽ bị chín nhanh và thối rữa hàng loạt.\n"
                "- Hệ thống kho mát FruitFresh được tích hợp quạt thông gió đối lưu tự động để giải phóng khí ethylene dư thừa, đồng thời tách biệt buồng chứa xoài với các dòng quả khác."
            )
            intent_detected = "post_harvest_ethylene"

        elif any(k in msg_lower or k in msg_no_accent for k in [
            'bảo quản tại nhà', 'bao quan tai nha',
            'để tủ lạnh', 'de tu lanh',
            'giữ tươi lâu', 'giu tuoi lau',
            'cách bảo quản', 'cach bao quan',
            'bảo quản thế nào', 'bao quan the nao',
            'bảo quản như thế nào', 'bao quan nhu the nao',
            'nên để đâu', 'nen de dau',
            'bảo quản xoài', 'bao quan xoai',
            'bảo quản táo', 'bao quan tao',
            'bảo quản nho', 'bao quan nho',
            'bảo quản bưởi', 'bao quan buoi',
            'bảo quản cam', 'bao quan cam',
            'bảo quản dưa', 'bao quan dua',
            'bảo quản trái cây', 'bao quan trai cay',
        ]):
            # Thử cá nhân hóa theo loại quả được hỏi
            specific_fruit = find_fruit_in_text(user_message, fruits)
            if not specific_fruit:
                specific_fruit = get_last_context_fruit(session_id, fruits)

            storage_tips = {
                'tao': ("Táo Envy: Cho vào túi zip hoặc hộp kín có lỗ thông khí, bảo quản ngăn mát tủ lạnh (2°C–5°C). "
                        "Không rửa trước khi cất để giữ lớp phấn tự nhiên bảo vệ vỏ. Dùng được 3–4 tuần."),
                'nho': ("Nho Mẫu Đơn: Không rửa khi chưa dùng. Để nguyên chùm, bọc khăn ẩm rồi cho vào hộp, "
                        "cất ngăn mát (2°C–5°C). Dùng trong 5–7 ngày sau khi nhận."),
                'xoai': ("Xoài Cát Hòa Lộc: Nếu còn ương → để nhiệt độ phòng thoáng mát cho chín tự nhiên. "
                         "Xoài chín rồi → cho vào ngăn mát tủ lạnh (12°C–14°C), dùng trong 3–5 ngày. "
                         "Tránh để gần các loại quả khác khi chín vì xoài sinh khí Ethylene."),
                'buoi': ("Bưởi Da Xanh: Bảo quản nơi khô ráo, thoáng mát ở nhiệt độ phòng được 10–15 ngày. "
                         "Không cần tủ lạnh nếu dùng trong tuần. Tránh ánh nắng trực tiếp."),
                'cam': ("Cam Sành: Để nơi khô ráo, thoáng mát được 7–10 ngày. Nếu cần giữ lâu hơn, "
                        "bọc từng quả bằng giấy và cho vào ngăn mát tủ lạnh."),
                'dua': ("Dưa Hấu: Trước khi cắt – để nhiệt độ phòng được 1–2 tuần. "
                        "Sau khi cắt – bọc màng thực phẩm, cất ngăn mát tủ lạnh, dùng trong 3–5 ngày."),
            }

            if specific_fruit:
                fruit_name_no_accent = remove_accents(specific_fruit.name)
                tip_text = None
                for key, tip in storage_tips.items():
                    if remove_accents(key) in fruit_name_no_accent:
                        tip_text = tip
                        break
                if tip_text:
                    zone = specific_fruit.category.default_zone if specific_fruit.category else None
                    zone_info = f" (Tại FruitFresh bảo quản trong {zone.name} ở {zone.target_temperature}°C/{zone.target_humidity}%)" if zone else ""
                    ai_reply = (
                        f"Hướng dẫn bảo quản {specific_fruit.name} đúng chuẩn khoa học{zone_info}:\n\n"
                        f"{tip_text}\n\n"
                        "*Lưu ý: Trái cây FruitFresh đạt chuẩn chuỗi lạnh nên chất lượng được giữ tốt hơn so với mua lẻ thông thường."
                    )
                    action_html = build_fruit_action_buttons(specific_fruit)
                    intent_detected = "storage_guide_specific"
                else:
                    ai_reply = (
                        f"Hướng dẫn bảo quản {specific_fruit.name} tại gia đình: "
                        f"Bảo quản nơi thoáng mát, tránh ánh nắng. Nếu quả đã chín, nên để ngăn mát tủ lạnh và dùng trong 3–5 ngày. "
                        f"Đừng rửa trước khi cất để kéo dài độ tươi."
                    )
                    action_html = build_fruit_action_buttons(specific_fruit)
                    intent_detected = "storage_guide_generic"
            else:
                ai_reply = (
                    "Hướng dẫn bảo quản trái cây tại gia đình đúng chuẩn khoa học sau khi nhận từ chuỗi lạnh:\n"
                    "1. Táo Envy & Nho Mẫu Đơn: Cho vào hộp kín hoặc túi zip có lỗ thông khí, bảo quản trong ngăn mát tủ lạnh (2°C–5°C). Không nên rửa trước khi bảo quản.\n"
                    "2. Xoài Cát Hòa Lộc: Nếu còn ương → để nhiệt độ phòng cho chín tự nhiên. Xoài chín → ngăn mát (12°C–14°C), dùng trong 3–5 ngày.\n"
                    "3. Bưởi Da Xanh & Cam Sành: Bảo quản nơi khô ráo, thoáng mát được 10–15 ngày.\n"
                    "4. Dưa Hấu: Nguyên quả để phòng được 1–2 tuần, sau khi cắt cất ngăn mát dùng trong 3–5 ngày.\n\n"
                    "Bạn muốn tôi hướng dẫn cụ thể cho loại quả nào không?"
                )
                intent_detected = "home_storage_guide"

    # =========================================================================
    # TẦNG 6: TƯ VẤN DINH DƯỠNG & SỨC KHỎE (KÈM MEDICAL DISCLAIMER)
    # =========================================================================
    medical_disclaimer = (
        "\n\n*Khuyến cáo y khoa: Các thông tin dinh dưỡng trên được tổng hợp từ dữ liệu sinh hóa nông sản sau thu hoạch "
        "mang tính chất tham khảo khoa học, không thay thế cho chẩn đoán hay phác đồ điều trị y khoa của bác sĩ chuyên khoa."
    )

    if not ai_reply:
        # a. Người tiểu đường / Đường huyết / Ăn kiêng Low-GI
        if any(k in msg_lower or k in msg_no_accent for k in ['tiểu đường', 'tieu duong', 'đường huyết', 'duong huyet', 'đái tháo đường', 'dai thao duong', 'chỉ số gi', 'chi so gi', 'hạ đường', 'ha duong']):
            ai_reply = (
                "Dựa trên phân tích dinh dưỡng và chỉ số đường huyết thực phẩm (Glycemic Index - GI), người cần kiểm soát đường huyết nên ưu tiên các loại quả sau:\n"
                "1. Táo Envy Mỹ (Size 30): Chỉ số GI thấp (~36), giàu chất xơ hòa tan Pectin giúp làm chậm quá trình hấp thu glucose vào máu, hỗ trợ bình ổn đường huyết sau ăn.\n"
                "2. Bưởi Da Xanh Bến Tre: Lượng calo cực thấp (~40 kcal/100g), chứa hợp chất sinh học Flavonoid Naringenin giúp làm tăng độ nhạy cảm của tế bào với Insulin.\n\n"
                "Khuyến cáo chuyên môn: Cần hạn chế dùng nhiều quả chín ngọt đậm như Xoài Cát Hòa Lộc khi chín rộ do chứa hàm lượng đường Fructose và Glucose tự do tương đối cao."
                + medical_disclaimer
            )
            apple_fruit = Fruit.objects.filter(name__icontains='Táo', is_active=True).first()
            if apple_fruit:
                action_html = build_fruit_action_buttons(apple_fruit)
            intent_detected = "nutrition_diabetes"

        # b. Người giảm cân / Ăn kiêng / Calo thấp (Weight Loss & Diet)
        elif any(k in msg_lower or k in msg_no_accent for k in ['giảm cân', 'giam can', 'ăn kiêng', 'an kieng', 'giữ dáng', 'giu dang', 'calo', 'ít năng lượng', 'it nang luong', 'béo', 'beo', 'mập', 'map', 'keto']):
            ai_reply = (
                "Đối với thực đơn giảm cân và kiểm soát calo khoa học:\n"
                "1. Bưởi Da Xanh Bến Tre: Giàu chất xơ và enzyme tự nhiên thúc đẩy chuyển hóa mỡ thừa, đem lại cảm giác no lâu.\n"
                "2. Dưa Hấu Không Hạt Mặt Trời Đỏ: Chứa đến 92% là nước tự nhiên, mật độ năng lượng cực thấp (chỉ ~30 kcal/100g), hỗ trợ thanh lọc cơ thể rất tốt.\n"
                "3. Táo Envy Mỹ: Dùng 1 quả trước bữa ăn chính 30 phút cung cấp chất xơ tạo cảm giác no tự nhiên, giảm nạp tinh bột dư thừa."
                + medical_disclaimer
            )
            intent_detected = "nutrition_weight_loss"

        # c. Trẻ em (Child Nutrition) - dùng whole-word để không bắt nhầm 'bé' trong 'bên'/'bệnh'
        elif has_phrase(msg_lower, msg_no_accent, [
            'trẻ con', 'trẻ nhỏ', 'trẻ em', 'em bé', 'con nít', 'con nhỏ',
            'bé nhà', 'em nhỏ', 'phù hợp trẻ', 'cho bé', 'cho trẻ', 'bé ăn', 'trẻ ăn',
        ], strict_accent_phrases={'be'}):
            ai_reply = (
                "Dưới đây là các loại trái cây phù hợp và tốt cho trẻ em tại FruitFresh:\n\n"
                "1. 🍎 Táo Envy Mỹ (Size 30): Giàu chất xơ Pectin giúp hệ tiêu hóa trẻ hoạt động tốt, "
                "chứa Vitamin C và Kali hỗ trợ phát triển xương & tăng đề kháng. Vị ngọt nhẹ, giòn – "
                "phù hợp trẻ từ 1 tuổi trở lên (có thể ăn thái lát hoặc xay mịn).\n\n"
                "2. 🍇 Nho Mẫu Đơn Shine Muscat (Nhật): Cung cấp Glucose tự nhiên cho não phát triển, "
                "Vitamin B6 & Canxi hỗ trợ chiều cao. Nên cắt đôi hoặc bỏ hạt khi cho trẻ dưới 4 tuổi ăn.\n\n"
                "3. 🍊 Cam Sành Hàm Yên: Giàu Vitamin C – tăng đề kháng, phòng cảm cúm mùa. "
                "Hàm lượng Folate tự nhiên hỗ trợ phát triển thần kinh. Phù hợp cho trẻ từ 6 tháng tuổi dạng nước ép.\n\n"
                "4. 🍉 Dưa Hấu Không Hạt: Chứa 92% nước tự nhiên, giúp trẻ bù nước tốt khi thời tiết nóng. "
                "Vị ngọt tự nhiên, dễ ăn, ít gây dị ứng. Phù hợp trẻ từ 6–8 tháng tuổi.\n\n"
                "💡 Khuyến nghị theo độ tuổi:\n"
                "- Dưới 1 tuổi: Chỉ dùng dạng nước ép loãng hoặc xay mịn.\n"
                "- 1–3 tuổi: Thái nhỏ, bỏ hạt, bỏ vỏ cứng.\n"
                "- Từ 4 tuổi: Có thể ăn trực tiếp các loại trên.\n"
                "- Ưu tiên trái cây sạch, kiểm soát dư lượng hóa chất (FruitFresh đạt chuẩn VietGAP/GlobalGAP)."
                + medical_disclaimer
            )
            cam_fruit = Fruit.objects.filter(name__icontains='Cam', is_active=True).first()
            if cam_fruit:
                action_html = build_fruit_action_buttons(cam_fruit)
            intent_detected = "nutrition_children"

        # c2. Mẹ bầu & Thai kỳ (Maternal Health)
        elif any(k in msg_lower or k in msg_no_accent for k in ['bà bầu', 'ba bau', 'mang thai', 'mẹ bầu', 'me bau', 'thai nhi', 'folate', 'axit folic', 'ốm nghén', 'om nghen']):
            ai_reply = (
                "Đối với phụ nữ mang thai và sự phát triển của thai nhi:\n"
                "1. Cam Sành Hàm Yên: Nguồn bổ sung Axit Folic (Folate hữu cơ) tự nhiên thiết yếu cho sự phát triển ống thần kinh thai nhi, kết hợp hàm lượng Vitamin C cao tăng cường hấp thu Sắt ngừa thiếu máu.\n"
                "2. Nho Mẫu Đơn Shine Muscat: Cung cấp Canxi, Kali và Vitamin B6 dễ hấp thụ, hỗ trợ giảm bớt các cơn ốm nghén và mệt mỏi ở thai phụ.\n"
                "Toàn bộ lô hàng tại FruitFresh đều đạt chứng nhận VietGAP/GlobalGAP và được kiểm soát dư lượng hóa chất nghiêm ngặt."
                + medical_disclaimer
            )
            intent_detected = "nutrition_maternal"

        # d. Tim mạch / Huyết áp / Người cao tuổi
        elif any(k in msg_lower or k in msg_no_accent for k in ['tim mạch', 'tim mach', 'huyết áp', 'huyet ap', 'xơ vữa', 'xo vua', 'cholesterol', 'mỡ máu', 'mo mau', 'người già', 'nguoi gia', 'người lớn tuổi', 'nguoi lon tuoi']):
            ai_reply = (
                "Các loại trái cây chứa hoạt chất chống oxy hóa bảo vệ hệ tim mạch và thành mạch máu:\n"
                "1. Nho Mẫu Đơn Shine Muscat: Chứa hàm lượng cao Resveratrol và Polyphenol - các hợp chất chống oxy hóa mạnh giúp ngăn ngừa kết tập tiểu cầu và bảo vệ nội mô động mạch.\n"
                "2. Táo Envy Mỹ: Pectin liên kết cholesterol tự do trong ruột giúp đào thải ra ngoài, cùng khoáng chất Kali tự nhiên hỗ trợ điều hòa huyết áp ổn định."
                + medical_disclaimer
            )
            grape_fruit = Fruit.objects.filter(name__icontains='Nho', is_active=True).first()
            if grape_fruit:
                action_html = build_fruit_action_buttons(grape_fruit)
            intent_detected = "nutrition_cardio"

        # e. Tăng đề kháng / Đẹp da / Bổ sung Vitamin C (whole-word để 'ốm' không bắt nhầm 'chôm chôm'/'hôm nay')
        elif has_phrase(msg_lower, msg_no_accent, [
            'đề kháng', 'vitamin c', 'đẹp da', 'chống lão hóa', 'miễn dịch',
            'bị ốm', 'người ốm', 'mới ốm dậy', 'cảm cúm', 'mệt mỏi', 'bị mệt', 'tăng sức đề kháng',
        ], strict_accent_phrases={'om', 'met'}):
            ai_reply = (
                "Để tăng cường hệ thống miễn dịch tự nhiên và chăm sóc làn da khỏe khoắn:\n"
                "1. Cam Sành Hàm Yên & Bưởi Da Xanh: Cung cấp hàm lượng Vitamin C và Bioflavonoid vượt trội, thúc đẩy tăng sinh Collagen tự nhiên và nâng cao hoạt động của bạch cầu.\n"
                "2. Xoài Cát Hòa Lộc Tiền Giang: Chứa nhiều tiền chất Vitamin A (Beta-Carotene) giúp làm sáng mắt và phục hồi các mô biểu mô bị tổn thương."
            )
            intent_detected = "nutrition_immunity"

    # =========================================================================
    # TẦNG 7: TRA CỨU BẢNG GIÁ, TỒN KHO & THÔNG TIN SẢN PHẨM (RAG DYNAMIC)
    # =========================================================================
    if not ai_reply:
        # 7a. Câu hỏi so sánh / tư vấn chọn loại (không đề cập tên quả cụ thể hoặc có tiêu chí so sánh)
        compare_triggers = [
            'ít ngọt', 'it ngot', 'ít đường', 'it duong', 'ngọt nhất', 'ngot nhat',
            'loại nào ngon', 'loai nao ngon', 'loại nào tốt', 'loai nao tot',
            'nên mua loại nào', 'nen mua loai nao', 'loại nào phù hợp', 'loai nao phu hop',
            'loại nào rẻ', 'loai nao re', 'rẻ nhất', 're nhat', 'đắt nhất', 'dat nhat', 'rẻ hơn', 're hon',
            'nhiều vitamin', 'nhieu vitamin', 'nhiều chất xơ', 'nhieu chat xo',
            'bổ nhất', 'bo nhat', 'tốt nhất', 'tot nhat', 'ngon nhất', 'ngon nhat',
            'so sánh', 'so sanh', 'khác nhau', 'khac nhau', 'nên chọn', 'nen chon',
            'trái cây nào phù hợp', 'trai cay nao phu hop',
            'trái cây nào tốt', 'trai cay nao tot', 'trái cây nào ngon', 'trai cay nao ngon',
            'loại nào ít', 'loai nao it', 'chưa biết nên mua', 'chua biet nen mua', 'chưa biết chọn', 'chua biet chon',
            'tư vấn giúp', 'tu van giup', 'gợi ý giúp', 'goi y giup',
        ]
        if any(k in msg_lower or k in msg_no_accent for k in compare_triggers):
            # Tư vấn so sánh dựa trên DB thực tế
            available = [f for f in fruits if f.stock > 0]
            if not available:
                available = fruits

            # Phân loại theo đặc tính gợi ý từ tên/thông tin
            low_sugar = []
            high_vitamin = []
            all_info = []

            for f in available:
                name_ac = remove_accents(f.name)
                if any(k in name_ac for k in ['bưởi', 'buoi', 'cam', 'dua hau', 'tao']):
                    low_sugar.append(f)
                if any(k in name_ac for k in ['cam', 'buoi', 'xoai', 'dua hau']):
                    high_vitamin.append(f)
                all_info.append(f"• {f.name}: {int(f.price):,} VNĐ/{f.unit} (còn {f.stock} {f.unit})")

            lines = ["Dựa trên danh mục trái cây hiện có tại FruitFresh, đây là gợi ý so sánh:\n"]

            if 'ít ngọt' in msg_lower or 'it ngot' in msg_no_accent or 'ít đường' in msg_lower:
                lines.append("🍋 TRÁI CÂY ÍT NGỌT / ÍT ĐƯỜNG (phù hợp kiểm soát đường huyết):")
                for f in (low_sugar or available[:3]):
                    lines.append(f"  • {f.name} – {int(f.price):,} VNĐ/{f.unit} | Còn: {f.stock} {f.unit}")
                lines.append("\nTrái cây ít ngọt nhất thường là Bưởi Da Xanh, Cam Sành và Táo Envy (GI thấp).")
            elif 'nhiều vitamin' in msg_lower or 'nhieu vitamin' in msg_no_accent or 'bổ nhất' in msg_lower or 'bo nhat' in msg_no_accent:
                lines.append("💊 TRÁI CÂY GIÀU VITAMIN NHẤT:")
                for f in (high_vitamin or available[:3]):
                    lines.append(f"  • {f.name} – {int(f.price):,} VNĐ/{f.unit} | Còn: {f.stock} {f.unit}")
                lines.append("\nCam Sành & Bưởi Da Xanh giàu Vitamin C nhất. Xoài Cát giàu Vitamin A (Beta-carotene) nhất.")
            elif 'rẻ hơn' in msg_lower or 're hon' in msg_no_accent or 'rẻ nhất' in msg_lower or 're nhat' in msg_no_accent:
                # Kiểm tra xem có đang so sánh rẻ hơn một loại quả cụ thể từ câu hỏi hoặc ngữ cảnh
                context_fruit = find_fruit_in_text(user_message, fruits) or get_last_context_fruit(session_id, fruits)
                sorted_by_price = sorted(available, key=lambda f: f.price)
                if context_fruit and ('rẻ hơn' in msg_lower or 're hon' in msg_no_accent):
                    cheaper_fruits = [f for f in sorted_by_price if f.price < context_fruit.price]
                    if cheaper_fruits:
                        lines.append(f"💰 CÁC DÒNG TRÁI CÂY CÓ GIÁ RẺ HƠN {context_fruit.name} ({int(context_fruit.price):,} VNĐ/{context_fruit.unit}):")
                        for f in cheaper_fruits:
                            diff = int(context_fruit.price - f.price)
                            lines.append(f"  • {f.name}: {int(f.price):,} VNĐ/{f.unit} (Tiết kiệm {diff:,} VNĐ | Còn: {f.stock} {f.unit})")
                    else:
                        lines.append(f"Hiện tại {context_fruit.name} ({int(context_fruit.price):,} VNĐ/{context_fruit.unit}) đã là một trong những sản phẩm có mức giá tiết kiệm hàng đầu trong kho.")
                else:
                    lines.append("💰 TRÁI CÂY GIÁ THẤP NHẤT HIỆN TẠI:")
                    for f in sorted_by_price[:3]:
                        lines.append(f"  • {f.name}: {int(f.price):,} VNĐ/{f.unit} | Còn: {f.stock} {f.unit}")
            else:
                lines.append("📋 TẤT CẢ SẢN PHẨM ĐANG CÓ:\n" + "\n".join(all_info))
                lines.append("\nBạn muốn tôi tư vấn theo tiêu chí cụ thể nào? (Ít ngọt, nhiều vitamin, giá tốt, phù hợp bệnh lý...)")

            ai_reply = "\n".join(lines)
            intent_detected = "product_comparison_advice"

        else:
            # 7b. Câu hỏi tồn kho cụ thể: "Táo còn bao nhiêu?"
            stock_triggers = [
                'còn bao nhiêu', 'con bao nhieu', 'tồn kho', 'ton kho', 'còn hàng không', 'con hang khong',
                'còn không', 'con khong', 'hết chưa', 'het chua', 'còn hàng', 'con hang',
                'bao nhiêu kg', 'bao nhieu kg', 'còn mấy', 'con may',
            ]
            is_stock_query = any(k in msg_lower or k in msg_no_accent for k in stock_triggers)
            matched_fruit = find_fruit_in_text(user_message, fruits)
            if not matched_fruit and has_pronoun:
                matched_fruit = get_last_context_fruit(session_id, fruits)

            if is_stock_query and matched_fruit:
                if matched_fruit.stock > 0:
                    ai_reply = (
                        f"Tồn kho khả dụng {matched_fruit.name}: **{matched_fruit.stock} {matched_fruit.unit}**\n"
                        f"Đơn giá: {int(matched_fruit.price):,} VNĐ/{matched_fruit.unit}\n\n"
                        f"Bạn có muốn thêm vào giỏ hàng không? (Ví dụ: 'Thêm 2 {matched_fruit.unit} {matched_fruit.name}')"
                    )
                else:
                    ai_reply = (
                        f"{matched_fruit.name} hiện **tạm hết hàng** trong kho. "
                        f"Lô hàng mới đang trong quá trình kiểm định chuỗi lạnh. "
                        f"Bạn có muốn tôi gợi ý sản phẩm thay thế tương tự không?"
                    )
                action_html = build_fruit_action_buttons(matched_fruit)
                intent_detected = "product_stock_query"

            elif matched_fruit:
                # 7c. Hỏi thông tin sản phẩm cụ thể
                zone = matched_fruit.category.default_zone if matched_fruit.category else None
                zone_name = zone.name if zone else "Kho lạnh bảo quản tiêu chuẩn"
                target_info = f"{zone.target_temperature}°C / {zone.target_humidity}%" if zone else "Chuẩn TCVN"

                ai_reply = (
                    f"THÔNG TIN SẢN PHẨM: {matched_fruit.name}\n"
                    f"- Xuất xứ: {matched_fruit.origin or 'Việt Nam'}\n"
                    f"- Đơn giá niêm yết: {int(matched_fruit.price):,} VNĐ/{matched_fruit.unit}\n"
                    f"- Tồn kho khả dụng: {matched_fruit.stock} {matched_fruit.unit}\n"
                    f"- Chế độ bảo quản: {zone_name} (Chuẩn nhiệt ẩm: {target_info})\n"
                    f"- Dinh dưỡng & Đặc điểm: {matched_fruit.nutrition_info or matched_fruit.description or 'Trái cây tươi loại 1 tuyển chọn.'}\n\n"
                    f"Quý khách có muốn tôi thêm sản phẩm này vào giỏ hàng ngay không? (Ví dụ: 'Thêm 2 {matched_fruit.unit} {matched_fruit.name} vào giỏ')"
                )
                action_html = build_fruit_action_buttons(matched_fruit)
                intent_detected = "product_detail_inquiry"

        catalog_triggers = [
            'danh mục', 'danh muc', 'bảng giá', 'bang gia', 'tất cả', 'tat ca',
            'có những loại nào', 'co nhung loai nao', 'các loại trái cây', 'cac loai trai cay',
            'menu', 'danh sách', 'danh sach', 'sản phẩm nào', 'san pham nao', 'bán gì', 'ban gi'
        ]
        if not ai_reply and any(k in msg_lower or k in msg_no_accent for k in catalog_triggers):
            lines = ["DANH MỤC TRÁI CÂY TƯƠI VÀ BẢNG GIÁ NIÊM YẾT TẠI FRUITFRESH:"]
            for f in fruits:
                zone_str = f.category.default_zone.name if (f.category and f.category.default_zone) else "Kho lạnh tiêu chuẩn"
                f_url = f"/?q={quote_plus(f.name)}"
                lines.append(
                    f"• **{f.name}**: {int(f.price):,} VNĐ/{f.unit} | Còn: {f.stock} {f.unit} ({zone_str}) — [Xem chi tiết]({f_url})"
                )
            lines.append(
                "\nQuý khách có thể bấm vào link từng sản phẩm để xem hoặc đặt nhanh: 'Thêm [số lượng] [tên quả] vào giỏ hàng'."
            )
            ai_reply = "\n".join(lines)
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-store me-1"></i>Mở Cửa hàng</a>'
                '<a href="/cart/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-basket-shopping me-1"></i>Xem Giỏ hàng</a>'
                '</div>'
            )
            intent_detected = "product_catalog"

    # =========================================================================
    # TẦNG 8: CHÍNH SÁCH BÁN HÀNG, ĐÓNG GÓI, VẬN CHUYỂN & THANH TOÁN
    # =========================================================================
    if not ai_reply:
        if any(k in msg_lower or k in msg_no_accent for k in ['vận chuyển', 'van chuyen', 'giao hàng', 'giao hang', 'ship', 'đóng gói', 'dong goi', 'thùng xốp', 'thung xop', 'đá khô', 'da kho', 'đổi trả', 'doi tra']):
            ai_reply = (
                "Chính sách đóng gói & Giao nhận chuỗi lạnh (Cold-Chain Delivery) của FruitFresh:\n"
                "1. Quy chuẩn đóng gói: Trái cây ôn đới (Nho Mẫu Đơn, Táo Envy) được đóng trong thùng xốp cách nhiệt kèm túi đá gel làm lạnh sâu để bảo đảm nhiệt độ ổn định trong suốt chặng vận chuyển.\n"
                "2. Thời gian giao hàng: Giao hỏa tốc trong vòng 2 giờ nội thành nhằm bảo toàn tối đa độ tươi ráo của quả.\n"
                "3. Cam kết đổi trả: Quý khách được quyền đồng kiểm khi nhận hàng. Nếu phát hiện sản phẩm bị dập nát do lỗi đóng gói hoặc vận chuyển, FruitFresh cam kết hoàn tiền hoặc đổi mới 1 - 1 trong vòng 24 giờ."
            )
            intent_detected = "shipping_policy"

        elif any(k in msg_lower or k in msg_no_accent for k in ['thanh toán', 'thanh toan', 'vnpay', 'chuyển khoản', 'chuyen khoan', 'cod', 'tiền mặt', 'tien mat']):
            ai_reply = (
                "FruitFresh tích hợp 2 hình thức thanh toán an toàn và hiện đại:\n"
                "1. **Cổng thanh toán trực tuyến VNPay Sandbox**: Hỗ trợ quét mã VNPAY-QR qua ứng dụng ngân hàng, thẻ ATM nội địa hoặc thẻ quốc tế Visa/Mastercard (tự động xác nhận đơn ngay khi thanh toán thành công).\n"
                "2. **Thanh toán tiền mặt khi nhận hàng (COD)**: Quý khách kiểm tra chất lượng sản phẩm tươi ngon trước khi thanh toán tiền mặt cho nhân viên giao hàng.\n\n"
                "🔗 [Xem Giỏ hàng](/cart/) | [Đi tới Thanh toán](/checkout/)"
            )
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/cart/" class="btn btn-sm btn-outline-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-basket-shopping me-1"></i>Xem Giỏ hàng</a>'
                '<a href="/checkout/" class="btn btn-sm btn-success rounded-pill py-1 px-2" style="font-size: 11px;">'
                '<i class="fa-solid fa-credit-card me-1"></i>Thanh toán ngay</a>'
                '</div>'
            )
            intent_detected = "payment_inquiry"

        elif any(k in msg_lower or k in msg_no_accent for k in ['hủy đơn', 'huy don', 'khiếu nại', 'khieu nai', 'hoàn tiền', 'hoan tien', 'trái bị hỏng', 'quả bị hỏng', 'bị dập', 'bi dap', 'bị hư', 'bi hu']):
            ai_reply = (
                "Chính sách Hỗ trợ Hủy đơn & Đổi trả / Khiếu nại của FruitFresh:\n"
                "1. **Hủy đơn hàng**: Quý khách có thể kiểm tra trạng thái đơn tại [Đơn hàng của tôi](/my-orders/). Các đơn ở trạng thái *Chờ xử lý* sẽ được nhân viên bán hàng hỗ trợ hủy nhanh chóng.\n"
                "2. **Khiếu nại chất lượng / Đổi trả 1-1**: Nếu sản phẩm giao tới bị dập nát hoặc không đạt chất lượng cam kết, quý khách vui lòng chụp ảnh trong vòng **24 giờ** kể từ lúc nhận để được **đổi mới 1-1 hoặc hoàn tiền 100%**.\n\n"
                "🔗 [Kiểm tra Đơn hàng của tôi](/my-orders/)"
            )
            action_html = (
                '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                '<a href="/my-orders/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-3" style="font-size: 11px;">'
                '<i class="fa-solid fa-box-open me-1"></i>Xem Đơn Hàng Của Tôi</a>'
                '</div>'
            )
            intent_detected = "order_support_complaint"

        elif any(k in msg_lower or k in msg_no_accent for k in [
            'địa chỉ cửa hàng', 'dia chi cua hang', 'cửa hàng ở đâu', 'cua hang o dau',
            'shop ở đâu', 'shop o dau', 'mấy giờ mở cửa', 'may gio mo cua',
            'mở cửa mấy giờ', 'mo cua may gio', 'mấy giờ đóng cửa', 'may gio dong cua',
            'giờ mở cửa', 'gio mo cua', 'giờ làm việc', 'gio lam viec',
            'hotline', 'số điện thoại liên hệ', 'liên hệ shop', 'lien he shop'
        ]):
            ai_reply = (
                "Thông tin liên hệ & Giờ phục vụ của **FruitFresh**:\n"
                "• **Khu vực phục vụ:** Giao hỏa tốc chuỗi lạnh 2 giờ tại nội thành TP. Hồ Chí Minh.\n"
                "• **Giờ hoạt động:** 07:00 – 21:00 tất cả các ngày trong tuần (kể cả Thứ 7 & Chủ Nhật).\n"
                "• **Đặt hàng trực tuyến 24/7:** Ngay trên website [Cửa hàng FruitFresh](/) hoặc qua Trợ lý AI.\n"
                "• **Cam kết chất lượng:** 100% trái cây bảo quản kho lạnh giám sát cảm biến IoT DHT22 chuẩn TCVN."
            )
            intent_detected = "store_info"

    # =========================================================================
    # TẦNG 9: CẢM ƠN / TẠM BIỆT, CHÀO HỎI & TỪ CHỐI NGOÀI PHẠM VI (FALLBACK)
    # =========================================================================
    if not ai_reply:
        role_label = {
            'admin': 'Quản Trị Viên',
            'warehouse': 'Thủ Kho',
            'iot_tech': 'Kỹ Thuật Viên IoT',
            'sales': 'Nhân Viên Bán Hàng',
            'customer': 'Khách Hàng Thân Thiết',
            'guest': 'Quý Khách'
        }.get(user_role, 'Quý Khách')

        # 9a. Cảm ơn & Tạm biệt
        gratitude_patterns = [
            'cảm ơn', 'cam on', 'cám ơn', 'thanks', 'thank you', 'tks', 'ty',
            'tạm biệt', 'tam biet', 'bye', 'goodbye', 'hẹn gặp lại', 'hen gap lai', 'ok cảm ơn', 'oke cảm ơn'
        ]
        if has_phrase(msg_lower, msg_no_accent, gratitude_patterns):
            ai_reply = (
                f"Dạ không có gì ạ! Rất vui được hỗ trợ {role_label}. "
                "Nếu cần tư vấn thêm về trái cây tươi, kiểm tra kho lạnh IoT hay đặt hàng nhanh, quý khách cứ nhắn cho tôi bất cứ lúc nào nhé! 🍎"
            )
            intent_detected = "gratitude_farewell"
        else:
            # 9b. Chào hỏi thật sự (khớp whole-word để 'hi' không bắt nhầm 'thịt'/'chỉ', KHÔNG dùng len<=20)
            greeting_patterns = [
                'xin chào', 'chào bạn', 'chào shop', 'chào ad', 'chào buổi sáng', 'chào buổi chiều', 'chào buổi tối',
                'chào', 'hello', 'hi', 'hey', 'good morning', 'good afternoon', 'good evening',
                'alo', 'a lô', 'bạn ơi', 'trợ lý ơi', 'bạn là ai', 'bạn làm được gì', 'bạn biết làm gì', 'hướng dẫn sử dụng',
            ]
            is_greeting = bool(has_phrase(msg_lower, msg_no_accent, greeting_patterns, strict_accent_phrases={'chao', 'hi', 'hey', 'ban oi'}))

            if is_greeting:
                ai_reply = (
                    f"Kính chào {role_label}! Tôi là Trợ lý AI FruitFresh – chuyên gia kho lạnh & dinh dưỡng trái cây.\n\n"
                    "Tôi có thể hỗ trợ bạn:\n"
                    "• 🍎 **Tư vấn trái cây**: phù hợp trẻ em, người tiểu đường, giảm cân, tim mạch...\n"
                    "• 🛒 **Đặt hàng nhanh**: 'Thêm 2 kg táo vào giỏ' → tôi tự thêm ngay.\n"
                    "• 📦 **Tra cứu tồn kho, giá & đơn hàng**: 'Xoài còn bao nhiêu kg?', 'Đơn hàng của tôi'\n"
                    "• ❄️ **Bảo quản đúng cách**: 'Bảo quản xoài thế nào?'\n"
                    "• 🌡️ **Giám sát kho IoT**: 'Nhiệt độ kho hiện tại là bao nhiêu?'\n"
                    "• 🚚 **Chính sách giao hàng & thanh toán**\n\n"
                    "Bạn cần tôi giúp gì hôm nay?"
                )
                intent_detected = "greeting_with_guide"
            else:
                # 9c. Câu hỏi ngoài phạm vi hoặc chưa rõ ý (trả lời lịch sự, rõ ranh giới phục vụ)
                ai_reply = (
                    "Xin lỗi quý khách, tôi chưa hỗ trợ nội dung này hoặc yêu cầu nằm ngoài phạm vi phục vụ của **FruitFresh**.\n\n"
                    "Tôi là Trợ lý AI chuyên về **trái cây tươi & giám sát kho lạnh IoT**, có thể giúp quý khách:\n"
                    "• Xem danh mục & giá trái cây đang bán (vd: *'Cửa hàng bán những loại trái cây nào?'*)\n"
                    "• Tư vấn dinh dưỡng & cách bảo quản (vd: *'Trái cây nào tốt cho người tiểu đường?'*)\n"
                    "• Đặt hàng nhanh vào giỏ (vd: *'Thêm 2 kg Táo Envy vào giỏ'*)\n"
                    "• Tra cứu đơn hàng & giám sát nhiệt độ kho lạnh IoT (vd: *'Nhiệt độ kho hiện tại?'*)\n\n"
                    "Quý khách vui lòng đặt câu hỏi thuộc các chủ đề trên để tôi hỗ trợ chính xác nhất nhé!"
                )
                action_html = (
                    '<div class="mt-2 pt-2 border-top d-flex flex-wrap gap-2">'
                    '<a href="/" class="btn btn-sm btn-outline-primary rounded-pill py-1 px-2" style="font-size: 11px;">'
                    '<i class="fa-solid fa-store me-1"></i>Xem Cửa Hàng Trái Cây</a>'
                    '</div>'
                )
                intent_detected = "out_of_scope"

    # Ghi nhận phản hồi vào ChatHistory phục vụ Audit Trail và ngữ cảnh tiếp nối
    ChatHistory.objects.create(
        user=user if user and user.is_authenticated else None,
        session_id=session_id,
        role='assistant',
        message=ai_reply,
        intent=intent_detected,
        has_function_call=has_function_call,
        created_at=timezone.now()
    )

    return {
        'success': True,
        'reply': ai_reply,
        'action_html': action_html,
        'has_function_call': has_function_call,
        'intent': intent_detected,
        'cart_updated': cart_updated,
        'cart_count': new_cart_count,
    }
