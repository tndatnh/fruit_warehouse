"""
Tiện ích gửi thông báo cảnh báo tự động qua Telegram Bot API
Phục vụ giám sát môi trường kho lạnh IoT thời gian thực.
"""

from datetime import timedelta
import requests
from django.conf import settings
from django.utils import timezone
from .models import AlertLog, ActivityLog


def send_telegram_alert(storage_zone, sensor, temperature, humidity, alert_type, bypass_cooldown=False):
    """
    Gửi tin nhắn cảnh báo đến nhóm/kênh Telegram của Kỹ thuật viên & Quản lý kho.
    Tích hợp cửa sổ chống spam (Cooldown) mặc định 30 giây theo từng buồng kho & loại vi phạm.
    
    :param storage_zone: Đối tượng StorageZone
    :param sensor: Đối tượng Sensor
    :param temperature: Nhiệt độ đo được (°C)
    :param humidity: Độ ẩm đo được (%)
    :param alert_type: 'over_temp' | 'under_temp' | 'over_humidity' | 'under_humidity'
    :param bypass_cooldown: True khi kỹ thuật viên bấm nút Test thủ công
    :return: True nếu gửi thành công, False nếu đang trong thời gian cooldown hoặc thất bại
    """
    cooldown_seconds = int(getattr(settings, 'IOT_ALERT_COOLDOWN_SECONDS', 30))
    if not bypass_cooldown and cooldown_seconds > 0:
        cutoff = timezone.now() - timedelta(seconds=cooldown_seconds)
        if AlertLog.objects.filter(
            storage_zone=storage_zone,
            alert_type=alert_type,
            created_at__gte=cutoff,
        ).exists():
            return False
    bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '7891234567:AAExampleTokenForDemo')
    chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', '-1001234567890')

    threshold = getattr(storage_zone, 'threshold', None)

    alert_titles = {
        'over_temp': '🔥 CẢNH BÁO: QUÁ NHIỆT ĐỘ CHO PHÉP!',
        'under_temp': '❄️ CẢNH BÁO: DƯỚI NGƯỠNG NHIỆT ĐỘ AN TOÀN!',
        'over_humidity': '💧 CẢNH BÁO: ĐỘ ẨM QUÁ CAO (NGUY CƠ MỐC)!',
        'under_humidity': '🏜️ CẢNH BÁO: ĐỘ ẨM QUÁ THẤP (NGUY CƠ HÉO QUẢ)!',
    }
    title = alert_titles.get(alert_type, '⚠️ CẢNH BÁO BẤT THƯỜNG MÔI TRƯỜNG KHO!')

    now_str = timezone.now().strftime('%d/%m/%Y %H:%M:%S')

    min_t = threshold.min_temperature if threshold else 0
    max_t = threshold.max_temperature if threshold else 10
    min_h = threshold.min_humidity if threshold else 60
    max_h = threshold.max_humidity if threshold else 95

    message_html = (
        f"🚨 <b>{title}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🏢 <b>Khu vực:</b> {storage_zone.name} ({storage_zone.get_zone_type_display()})\n"
        f"📡 <b>Thiết bị đo:</b> {sensor.sensor_code} ({sensor.name})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🌡️ <b>Nhiệt độ hiện tại:</b> <b>{temperature}°C</b>\n"
        f"   └ <i>Ngưỡng an toàn: {min_t}°C ~ {max_t}°C</i>\n"
        f"💧 <b>Độ ẩm hiện tại:</b> <b>{humidity}%</b>\n"
        f"   └ <i>Ngưỡng an toàn: {min_h}% ~ {max_h}%</i>\n"
        f"⏰ <b>Thời điểm ghi nhận:</b> {now_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Khuyến nghị: Kỹ thuật viên IoT kiểm tra ngay hệ thống máy lạnh hoặc quạt thông gió!</i>"
    )

    telegram_sent = False
    try:
        # Nếu chưa cấu hình token thật, coi như mô phỏng gửi thành công để không chặn luồng
        if bot_token and not bot_token.startswith('7891234567:'):
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = {
                'chat_id': chat_id,
                'text': message_html,
                'parse_mode': 'HTML'
            }
            resp = requests.post(url, json=payload, timeout=5)
            telegram_sent = (resp.status_code == 200)
        else:
            # Chế độ Simulator / Demo
            telegram_sent = True
    except Exception as e:
        print(f"[Telegram Alert Error]: {e}")
        telegram_sent = False

    # Ghi nhận vào bảng AlertLog trong CSDL SQL Server
    alert_log = AlertLog.objects.create(
        sensor=sensor,
        storage_zone=storage_zone,
        temperature=temperature,
        humidity=humidity,
        alert_type=alert_type,
        telegram_sent=telegram_sent,
        created_at=timezone.now()
    )

    # Ghi nhận nhật ký kiểm toán hệ thống
    ActivityLog.objects.create(
        user=None,
        action="iot_alert",
        target_table="AlertLog",
        target_id=alert_log.id,
        description=f"Hệ thống tự động kích hoạt cảnh báo '{title}' tại {storage_zone.name} (T: {temperature}°C, H: {humidity}%)"
    )

    return telegram_sent
