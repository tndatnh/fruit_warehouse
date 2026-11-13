"""
Seed realistic demo data for FruitWarehouseDB.
Usage: python manage.py seed_data
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.files.base import ContentFile
import datetime
import qrcode
import io

from core.models import (
    Profile, StorageZone, Category, Fruit,
    Sensor, Threshold, SensorData, Batch,
    Order, OrderDetail, ActivityLog
)


class Command(BaseCommand):
    help = "Nạp dữ liệu mẫu ban đầu cho hệ thống quản lý kho trái cây (5 vai trò, 3 buồng kho, SP, Lô hàng + QR)"

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.WARNING("=== BẮT ĐẦU NẠP DỮ LIỆU MẪU ==="))

        # ------------------------------------------------------------------
        # 1. TẠO 5 TÀI KHOẢN VÀ HỒ SƠ PHÂN QUYỀN
        # ------------------------------------------------------------------
        users_info = [
            ("admin", "admin123", "admin", "Nguyễn Hoàng Tiến Đạt (Admin)", "0901234567", "Quản trị viên hệ thống"),
            ("sale01", "sale123", "sales", "Trần Thị Mai (Sales)", "0912345678", "Nhân viên phòng kinh doanh"),
            ("kho01", "kho123", "warehouse", "Lê Văn Hùng (Thủ kho)", "0923456789", "Thủ kho trung tâm"),
            ("ktv01", "ktv123", "iot_tech", "Nguyễn Văn An (KTV IoT)", "0934567890", "Kỹ thuật viên hệ thống cảm biến"),
            ("khach01", "khach123", "customer", "Phạm Thị Hoa (Khách hàng)", "0945678901", "123 Đường Nguyễn Huệ, Q.1, TP.HCM"),
        ]

        for username, password, role, full_name, phone, address in users_info:
            user, created = User.objects.get_or_create(username=username)
            user.set_password(password)
            if role == "admin":
                user.is_staff = True
                user.is_superuser = True
            user.save()

            Profile.objects.update_or_create(
                user=user,
                defaults={
                    "role": role,
                    "full_name": full_name,
                    "phone": phone,
                    "address": address,
                }
            )
            self.stdout.write(f"  ✓ User [{username}] ({role}) đã sẵn sàng.")

        # ------------------------------------------------------------------
        # 2. TẠO 3 BUỒNG BẢO QUẢN & NGƯỠNG AN TOÀN
        # ------------------------------------------------------------------
        zones_data = [
            ("Kho Lạnh Ôn Đới A1", "cold", "Tầng 1 - Dãy A", 2.0, 92.0, "Dành cho Táo, Lê, Nho, Cherry (0 - 4°C, 90-95%)", 0.0, 4.0, 85.0, 95.0),
            ("Kho Mát Nhiệt Đới B1", "cool", "Tầng 1 - Dãy B", 13.0, 88.0, "Dành cho Xoài, Bưởi, Cam, Chuối (12 - 15°C, 85-90%)", 10.0, 15.0, 80.0, 92.0),
            ("Kho Thoáng Khô C1", "dry", "Tầng 2 - Dãy C", 22.0, 70.0, "Dành cho Dưa hấu, Dừa, Nông sản khô (20 - 25°C, 65-75%)", 18.0, 25.0, 60.0, 75.0),
        ]

        zone_objs = {}
        for z_name, z_type, loc, t_temp, t_hum, desc, min_t, max_t, min_h, max_h in zones_data:
            zone, _ = StorageZone.objects.update_or_create(
                name=z_name,
                defaults={
                    "zone_type": z_type,
                    "location": loc,
                    "target_temperature": t_temp,
                    "target_humidity": t_hum,
                    "description": desc,
                }
            )
            zone_objs[z_name] = zone

            Threshold.objects.update_or_create(
                storage_zone=zone,
                defaults={
                    "min_temperature": min_t,
                    "max_temperature": max_t,
                    "min_humidity": min_h,
                    "max_humidity": max_h,
                    "is_alert_enabled": True,
                }
            )
            self.stdout.write(f"  ✓ Buồng kho [{z_name}] & Ngưỡng an toàn ({min_t}°C ~ {max_t}°C).")

        # ------------------------------------------------------------------
        # 3. TẠO CẢM BIẾN IOT (SENSOR)
        # ------------------------------------------------------------------
        sensors_data = [
            ("DHT22_ZONE_A1", "Cảm biến nhiệt ẩm buồng A1", zone_objs["Kho Lạnh Ôn Đới A1"]),
            ("DHT22_ZONE_B1", "Cảm biến nhiệt ẩm buồng B1", zone_objs["Kho Mát Nhiệt Đới B1"]),
            ("DHT22_ZONE_C1", "Cảm biến nhiệt ẩm buồng C1", zone_objs["Kho Thoáng Khô C1"]),
        ]
        sensor_objs = {}
        for s_code, s_name, s_zone in sensors_data:
            sensor, _ = Sensor.objects.update_or_create(
                sensor_code=s_code,
                defaults={
                    "name": s_name,
                    "storage_zone": s_zone,
                    "sensor_type": "DHT22",
                    "status": "online",
                    "last_seen": timezone.now(),
                }
            )
            sensor_objs[s_code] = sensor

            # Nạp dữ liệu đo mẫu gần nhất
            SensorData.objects.create(
                sensor=sensor,
                temperature=s_zone.target_temperature,
                humidity=s_zone.target_humidity,
                recorded_at=timezone.now(),
            )
            self.stdout.write(f"  ✓ Cảm biến [{s_code}] kết nối buồng [{s_zone.name}].")

        # ------------------------------------------------------------------
        # 4. DANH MỤC TRÁI CÂY (CATEGORY)
        # ------------------------------------------------------------------
        cats_data = [
            ("Trái cây nhập khẩu cao cấp", "trai-cay-nhap-khau", "Táo, lê, nho, kiwi nhập khẩu chính ngạch từ Mỹ, New Zealand, Nhật Bản", zone_objs["Kho Lạnh Ôn Đới A1"]),
            ("Trái cây nhiệt đới tươi", "trai-cay-nhiet-doi", "Xoài cát, cam sành, bưởi da xanh thu hoạch từ các vựa miền Tây", zone_objs["Kho Mát Nhiệt Đới B1"]),
            ("Đặc sản dưa & nông sản", "dac-san-dua", "Dưa hấu, dưa lưới bảo quản thông gió thoáng khí", zone_objs["Kho Thoáng Khô C1"]),
        ]
        cat_objs = {}
        for c_name, c_slug, c_desc, c_zone in cats_data:
            cat, _ = Category.objects.update_or_create(
                slug=c_slug,
                defaults={
                    "name": c_name,
                    "description": c_desc,
                    "default_zone": c_zone,
                }
            )
            cat_objs[c_slug] = cat
            self.stdout.write(f"  ✓ Danh mục [{c_name}].")

        # ------------------------------------------------------------------
        # 5. SẢN PHẨM TRÁI CÂY (FRUIT)
        # ------------------------------------------------------------------
        fruits_data = [
            (
                cat_objs["trai-cay-nhap-khau"], "Táo Envy Mỹ (Size 30)", "tao-envy-my", 185000, "kg", 120, "Washington, Hoa Kỳ",
                "Táo Envy giòn ngọt đậm đà, hương thơm tự nhiên, ruột trắng sữa không thâm khi cắt.",
                "Giàu chất xơ hòa tan Pectin giúp giảm Cholesterol. Chứa hàm lượng chất chống oxy hóa cao, Vitamin C và Kali. Chỉ số GI trung bình thấp (36), rất phù hợp cho người ăn kiêng, tiểu đường nhẹ kiểm soát đường huyết."
            ),
            (
                cat_objs["trai-cay-nhap-khau"], "Nho Mẫu Đơn Shine Muscat", "nho-mau-don-shine-muscat", 450000, "hộp 500g", 60, "Okayama, Nhật Bản",
                "Nho không hạt, vỏ mỏng bóng xanh ngọc, vị ngọt thanh mát đậm vị sữa thơm đặc trưng.",
                "Cung cấp Resveratrol chống lão hóa tim mạch, hàm lượng Vitamin B6, C dồi dào giúp tăng cường năng lượng và cải thiện trí nhớ."
            ),
            (
                cat_objs["trai-cay-nhiet-doi"], "Bưởi Da Xanh Bến Tre (Loại 1)", "buoi-da-xanh-ben-tre", 65000, "kg", 250, "Bến Tre, Việt Nam",
                "Tép bưởi hồng mọng nước, vị ngọt thanh không chua, vỏ mỏng ráo múi.",
                "Hàm lượng calo cực thấp, giàu Vitamin C, Vitamin A và chất xơ. Đặc biệt chứa Naringenin giúp tăng độ nhạy Insulin, cực kỳ tốt cho người bệnh tiểu đường và người muốn giảm cân."
            ),
            (
                cat_objs["trai-cay-nhiet-doi"], "Xoài Cát Hòa Lộc Tiền Giang", "xoai-cat-hoa-loc", 95000, "kg", 180, "Tiền Giang, Việt Nam",
                "Thịt xoài vàng ươm, dẻo mịn không xơ, vị ngọt lịm ngát hương thơm quyến rũ.",
                "Dồi dào Vitamin A tốt cho mắt, Vitamin C tăng miễn dịch. Giàu enzyme tiêu hóa amylase tự nhiên."
            ),
            (
                cat_objs["trai-cay-nhiet-doi"], "Cam Sành Hàm Yên", "cam-sanh-ham-yen", 45000, "kg", 300, "Tuyên Quang, Việt Nam",
                "Vỏ sần sùi mọng nước, vị chua ngọt đậm đà, vắt nước uống giải nhiệt tuyệt vời.",
                "Nguồn bổ sung Vitamin C dồi dào, Canxi, Folate và các chất chống oxy hóa giúp tăng đề kháng, thanh lọc cơ thể."
            ),
            (
                cat_objs["dac-san-dua"], "Dưa Hấu Không Hạt Mặt Trời Đỏ", "dua-hau-mat-troi-do", 35000, "kg", 200, "Long An, Việt Nam",
                "Ruột đỏ au mọng nước, không hạt, vị ngọt thanh sảng khoái.",
                "Chứa 92% nước cùng chất chống oxy hóa Lycopene bảo vệ tế bào và tim mạch, Citrulline hỗ trợ cơ bắp."
            ),
        ]

        fruit_objs = {}
        for cat, name, slug, price, unit, stock, origin, desc, nutrition in fruits_data:
            fruit, _ = Fruit.objects.update_or_create(
                slug=slug,
                defaults={
                    "category": cat,
                    "name": name,
                    "price": price,
                    "unit": unit,
                    "stock": stock,
                    "origin": origin,
                    "description": desc,
                    "nutrition_info": nutrition,
                    "is_active": True,
                }
            )
            fruit_objs[slug] = fruit
            self.stdout.write(f"  ✓ Trái cây [{name}] ({price:,.0f} đ/{unit}).")

        # ------------------------------------------------------------------
        # 6. TẠO LÔ HÀNG VÀ SINH ẢNH MÃ QR TỰ ĐỘNG (FEFO READY)
        # ------------------------------------------------------------------
        today = datetime.date.today()
        batches_data = [
            (
                "BATCH-ENVY-001", fruit_objs["tao-envy-my"], zone_objs["Kho Lạnh Ôn Đới A1"],
                120, 120, "Envy Global Produce USA", today - datetime.timedelta(days=10),
                today - datetime.timedelta(days=3), today + datetime.timedelta(days=45), "in_stock"
            ),
            (
                "BATCH-NHO-001", fruit_objs["nho-mau-don-shine-muscat"], zone_objs["Kho Lạnh Ôn Đới A1"],
                60, 60, "Japan Agri Co.", today - datetime.timedelta(days=5),
                today - datetime.timedelta(days=1), today + datetime.timedelta(days=15), "in_stock"
            ),
            # Lô Bưởi 01: HSD sớm hơn (FEFO test lô 1)
            (
                "BATCH-BUOI-001", fruit_objs["buoi-da-xanh-ben-tre"], zone_objs["Kho Mát Nhiệt Đới B1"],
                100, 100, "HTX Nông Nghiệp Bến Tre", today - datetime.timedelta(days=7),
                today - datetime.timedelta(days=2), today + datetime.timedelta(days=12), "in_stock"
            ),
            # Lô Bưởi 02: HSD muộn hơn (FEFO test lô 2)
            (
                "BATCH-BUOI-002", fruit_objs["buoi-da-xanh-ben-tre"], zone_objs["Kho Mát Nhiệt Đới B1"],
                150, 150, "HTX Nông Nghiệp Bến Tre", today - datetime.timedelta(days=2),
                today, today + datetime.timedelta(days=25), "in_stock"
            ),
            (
                "BATCH-XOAI-001", fruit_objs["xoai-cat-hoa-loc"], zone_objs["Kho Mát Nhiệt Đới B1"],
                180, 180, "Vựa Trái Cây Tiền Giang", today - datetime.timedelta(days=4),
                today - datetime.timedelta(days=1), today + datetime.timedelta(days=10), "in_stock"
            ),
            (
                "BATCH-DUA-001", fruit_objs["dua-hau-mat-troi-do"], zone_objs["Kho Thoáng Khô C1"],
                200, 200, "Nông Trại Xanh Long An", today - datetime.timedelta(days=3),
                today, today + datetime.timedelta(days=20), "in_stock"
            ),
        ]

        for b_code, b_fruit, b_zone, init_q, cur_q, supp, h_date, i_date, exp_date, status in batches_data:
            qr_text = b_code  # Chuỗi QR chứa trực tiếp mã lô hàng
            batch, created = Batch.objects.update_or_create(
                batch_code=b_code,
                defaults={
                    "qr_code": qr_text,
                    "fruit": b_fruit,
                    "storage_zone": b_zone,
                    "initial_quantity": init_q,
                    "current_quantity": cur_q,
                    "supplier": supp,
                    "harvest_date": h_date,
                    "import_date": timezone.make_aware(datetime.datetime.combine(i_date, datetime.time(8, 0))),
                    "expiry_date": exp_date,
                    "status": status,
                }
            )

            # Tự động tạo ảnh mã QR nếu chưa có
            if not batch.qr_image:
                qr_img = qrcode.make(qr_text)
                buffer = io.BytesIO()
                qr_img.save(buffer, format='PNG')
                filename = f"{b_code}.png"
                batch.qr_image.save(filename, ContentFile(buffer.getvalue()), save=True)

            self.stdout.write(f"  ✓ Lô hàng [{b_code}] - {b_fruit.name} (HSD: {exp_date.strftime('%d/%m/%Y')}) + Tem QR tạo thành công.")

        # Ghi nhận ActivityLog
        admin_user = User.objects.get(username="admin")
        ActivityLog.objects.create(
            user=admin_user,
            action="seed_data",
            target_table="All",
            description="Đã khởi tạo dữ liệu mẫu ban đầu cho toàn bộ hệ thống",
            ip_address="127.0.0.1",
        )

        self.stdout.write(self.style.SUCCESS("\n=== HOÀN TẤT NẠP DỮ LIỆU MẪU THÀNH CÔNG 100%! ==="))
        self.stdout.write(self.style.SUCCESS("Tài khoản quản trị đăng nhập: admin / admin123"))
        self.stdout.write(self.style.SUCCESS("Đường dẫn quản trị: http://127.0.0.1:8000/admin/"))
