"""
Lệnh Terminal mô phỏng phát sóng dữ liệu cảm biến IoT định kỳ (IoT Background Simulator)
Cú pháp chạy:
    python manage.py iot_simulator --cycles 10 --interval 3
"""

import time
import random
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Sensor, StorageZone, SensorData
from core.telegram_utils import send_telegram_alert


class Command(BaseCommand):
    help = "Mô phỏng chuỗi phát tín hiệu đo lường cảm biến ESP32 + DHT22 vào SQL Server"

    def add_arguments(self, parser):
        parser.add_argument('--cycles', type=int, default=5, help='Số chu kỳ đo (mặc định: 5)')
        parser.add_argument('--interval', type=int, default=3, help='Khoảng nghỉ giữa các lần đo tính bằng giây (mặc định: 3)')
        parser.add_argument('--trigger-alert', action='store_true', help='Cố ý phát tín hiệu vượt ngưỡng để kích hoạt cảnh báo Telegram')

    def handle(self, *args, **options):
        cycles = options['cycles']
        interval = options['interval']
        trigger_alert = options['trigger_alert']

        sensors = Sensor.objects.select_related('storage_zone__threshold').all()
        if not sensors.exists():
            self.stdout.write(self.style.ERROR("❌ Không tìm thấy cảm biến nào trong CSDL! Hãy chạy seed_data trước."))
            return

        self.stdout.write(self.style.SUCCESS(f"🚀 Bắt đầu mô phỏng IoT ({cycles} chu kỳ, chu kỳ {interval}s)..."))

        for c in range(1, cycles + 1):
            self.stdout.write(f"\n--- [Chu kỳ {c}/{cycles}] Thời điểm: {timezone.now().strftime('%H:%M:%S')} ---")

            for sensor in sensors:
                zone = sensor.storage_zone
                threshold = getattr(zone, 'threshold', None)

                # Sinh giá trị nhiệt độ và độ ẩm
                if trigger_alert and c == cycles:
                    # Chu kỳ cuối cố ý phát quá nhiệt
                    temperature = round(float(zone.target_temperature) + 8.5, 2)
                    humidity = round(float(zone.target_humidity) - 15.0, 2)
                else:
                    # Giao động tự nhiên quanh mức cài đặt
                    temperature = round(float(zone.target_temperature) + random.uniform(-0.6, 0.6), 2)
                    humidity = round(float(zone.target_humidity) + random.uniform(-1.5, 1.5), 2)

                # Cập nhật Sensor
                sensor.last_seen = timezone.now()
                sensor.status = 'online'
                sensor.save()

                # Lưu SensorData
                SensorData.objects.create(
                    sensor=sensor,
                    temperature=temperature,
                    humidity=humidity,
                    recorded_at=timezone.now()
                )

                # Kiểm tra ngưỡng
                alert_type = None
                if threshold:
                    if temperature > threshold.max_temperature: alert_type = 'over_temp'
                    elif temperature < threshold.min_temperature: alert_type = 'under_temp'
                    elif humidity > threshold.max_humidity: alert_type = 'over_humidity'
                    elif humidity < threshold.min_humidity: alert_type = 'under_humidity'

                if alert_type:
                    send_telegram_alert(zone, sensor, temperature, humidity, alert_type)
                    self.stdout.write(self.style.ERROR(
                        f"  🚨 [{sensor.sensor_code}] {zone.name}: {temperature}°C | {humidity}% -> KÍCH HOẠT CẢNH BÁO [{alert_type}] TELEGRAM!"
                    ))
                else:
                    self.stdout.write(self.style.SUCCESS(
                        f"  ✓ [{sensor.sensor_code}] {zone.name}: {temperature}°C | {humidity}% -> Bình thường"
                    ))

            if c < cycles:
                time.sleep(interval)

        self.stdout.write(self.style.SUCCESS("\n🎉 Hoàn thành chu kỳ mô phỏng IoT! Dữ liệu đã lưu vào SQL Server."))
