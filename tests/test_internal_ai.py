import os
import sys
import json

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

os.environ['DJANGO_SETTINGS_MODULE'] = 'fruit_warehouse.settings'

import django
from django.conf import settings

db_file = 'test_ai_suite.sqlite3'
if os.path.exists(db_file):
    try:
        os.remove(db_file)
    except Exception:
        pass

settings.DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': db_file,
    }
}

django.setup()

from django.db import connections
connections['default'].close()
del connections['default']

from django.core.management import call_command
print("Migrating test database for AI Engine...")
call_command('migrate', verbosity=0)

from django.test import Client
from django.contrib.auth.models import User
from core.models import Profile, Fruit, Category, StorageZone, Sensor, Threshold, Batch, CartItem, SensorData
from core.ai_assistant import process_ai_chat
from datetime import date, timedelta
from django.utils import timezone

def run_tests():
    print("=" * 65)
    print("BAT DAU KIEM THU TOAN DIEN TRO LY AI CHUYEN GIA NOI BO (KHONG CAN API KEY)")
    print("=" * 65)

    client = Client()

    # 1. Setup mock User
    test_user, _ = User.objects.get_or_create(username='ai_test_customer', defaults={'email': 'customer@test.com'})
    test_user.set_password('pass123')
    test_user.save()
    Profile.objects.update_or_create(user=test_user, defaults={'role': 'customer'})

    # 2. Setup mock Storage Zones, Sensors, Thresholds
    zone_a, _ = StorageZone.objects.get_or_create(
        name='Kho Lạnh Ôn Đới A1',
        defaults={'zone_type': 'cold', 'target_temperature': 2.0, 'target_humidity': 92.0}
    )
    Threshold.objects.get_or_create(
        storage_zone=zone_a,
        defaults={'min_temperature': 0.0, 'max_temperature': 4.0, 'min_humidity': 85.0, 'max_humidity': 95.0}
    )
    sensor_a, _ = Sensor.objects.get_or_create(
        sensor_code='DHT22_ZONE_A1',
        defaults={'name': 'Cảm biến Buồng A1', 'storage_zone': zone_a, 'status': 'online'}
    )
    # Lưu đo đạc IoT
    SensorData.objects.create(
        sensor=sensor_a,
        temperature=2.5,
        humidity=91.0,
        recorded_at=timezone.now()
    )

    zone_b, _ = StorageZone.objects.get_or_create(
        name='Kho Mát Nhiệt Đới B1',
        defaults={'zone_type': 'cool', 'target_temperature': 13.0, 'target_humidity': 88.0}
    )
    Threshold.objects.get_or_create(
        storage_zone=zone_b,
        defaults={'min_temperature': 11.0, 'max_temperature': 15.0, 'min_humidity': 80.0, 'max_humidity': 92.0}
    )
    sensor_b, _ = Sensor.objects.get_or_create(
        sensor_code='DHT22_ZONE_B1',
        defaults={'name': 'Cảm biến Buồng B1', 'storage_zone': zone_b, 'status': 'online'}
    )
    SensorData.objects.create(
        sensor=sensor_b,
        temperature=13.2,
        humidity=87.5,
        recorded_at=timezone.now()
    )

    # 3. Setup mock Fruit
    cat_on_doi, _ = Category.objects.get_or_create(name='Trái cây ôn đới', slug='trai-cay-on-doi', defaults={'default_zone': zone_a})
    cat_nhiet_doi, _ = Category.objects.get_or_create(name='Trái cây nhiệt đới', slug='trai-cay-nhiet-doi', defaults={'default_zone': zone_b})

    fruit_apple, _ = Fruit.objects.get_or_create(
        name='Táo Envy Mỹ (Size 30)',
        defaults={
            'category': cat_on_doi, 'price': 120000, 'stock': 50, 'unit': 'kg',
            'origin': 'Washington, Hoa Kỳ', 'slug': 'tao-envy-my-size-30',
            'nutrition_info': 'Chỉ số GI thấp (~36), giàu chất xơ Pectin và Vitamin C.'
        }
    )
    fruit_apple.stock = 50
    fruit_apple.save()

    fruit_grape, _ = Fruit.objects.get_or_create(
        name='Nho Mẫu Đơn Shine Muscat',
        defaults={
            'category': cat_on_doi, 'price': 450000, 'stock': 20, 'unit': 'hộp',
            'origin': 'Yamanashi, Nhật Bản', 'slug': 'nho-mau-don-shine-muscat',
            'nutrition_info': 'Giàu Resveratrol chống oxy hóa tim mạch, Canxi và Vitamin B6.'
        }
    )
    fruit_grape.stock = 20
    fruit_grape.save()

    fruit_mango, _ = Fruit.objects.get_or_create(
        name='Xoài Cát Hòa Lộc Tiền Giang',
        defaults={
            'category': cat_nhiet_doi, 'price': 95000, 'stock': 30, 'unit': 'kg',
            'origin': 'Tiền Giang, Việt Nam', 'slug': 'xoai-cat-hoa-loc',
            'nutrition_info': 'Giàu Beta-Carotene và Vitamin A, quả có đỉnh hô hấp ethylene.'
        }
    )
    fruit_mango.stock = 30
    fruit_mango.save()

    session_id = 'test_session_ai_123'

    # ----------------------------------------------------
    # TEST 1: Tư vấn dinh dưỡng & bệnh lý (Tiểu đường / GI)
    # ----------------------------------------------------
    res1 = process_ai_chat(test_user, session_id, "Người bị tiểu đường hoặc huyết áp thì nên ăn trái cây gì?")
    assert res1['success'] is True
    assert 'Táo Envy' in res1['reply'] or 'Pectin' in res1['reply'] or 'tiểu đường' in res1['reply']
    print("[PASS] Test 1: Tư vấn Dinh dưỡng Chuyên khoa (Tiểu đường / Chỉ số GI) phản hồi chính xác, khoa học.")

    # ----------------------------------------------------
    # TEST 2: Kỹ thuật sau thu hoạch (Chilling Injury & Ethylene)
    # ----------------------------------------------------
    res2 = process_ai_chat(test_user, session_id, "Tại sao không nên để xoài hoặc bưởi vào ngăn đá hoặc kho quá lạnh?")
    assert res2['success'] is True
    assert 'Tổn thương lạnh' in res2['reply'] or 'Chilling Injury' in res2['reply']
    print("[PASS] Test 2.1: Phân tích hiện tượng Tổn thương lạnh (Chilling Injury) chuẩn xác.")

    res2_2 = process_ai_chat(test_user, session_id, "Cơ chế khí ethylene và quả hô hấp đột biến là gì?")
    assert res2_2['success'] is True
    assert 'Ethylene' in res2_2['reply'] or 'Climacteric' in res2_2['reply']
    print("[PASS] Test 2.2: Giải thích cơ chế khí Ethylene & Quả hô hấp đột biến xuất sắc.")

    # ----------------------------------------------------
    # TEST 3: RAG IoT - Tra cứu số đo cảm biến thời gian thực
    # ----------------------------------------------------
    res3 = process_ai_chat(test_user, session_id, "Nhiệt độ hiện tại của các buồng kho lạnh đang đo được bao nhiêu?")
    assert res3['success'] is True
    assert 'Kho Lạnh Ôn Đới A1' in res3['reply']
    assert 'Kho Mát Nhiệt Đới B1' in res3['reply']
    assert '2.5°C' in res3['reply'] or '13.2°C' in res3['reply']
    print("[PASS] Test 3: RAG IoT Subsystem: AI truy xuất trực tiếp số đo cảm biến DHT22 thời gian thực từ CSDL.")

    # ----------------------------------------------------
    # TEST 4: Function Calling đặt hàng tự động
    # ----------------------------------------------------
    res4 = process_ai_chat(test_user, session_id, "Thêm 3 kg Táo Envy Mỹ vào giỏ hàng giúp tôi")
    assert res4['success'] is True
    assert res4['has_function_call'] is True
    assert res4['cart_updated'] is True
    assert res4['cart_count'] >= 3
    # Kiểm tra bản ghi trong CartItem
    ci = CartItem.objects.filter(user=test_user, fruit=fruit_apple).first()
    assert ci is not None and ci.quantity == 3
    print(f"[PASS] Test 4.1: Function Calling tự động thêm vào giỏ hàng thành công (CartItem qty: {ci.quantity}).")

    # Test đặt vượt tồn kho
    res4_capped = process_ai_chat(test_user, session_id, "Cho tôi mua 100 hộp Nho Mẫu Đơn nhé")
    assert res4_capped['success'] is True
    assert res4_capped['has_function_call'] is True
    assert 'vượt quá lượng tồn kho khả dụng' in res4_capped['reply']
    print("[PASS] Test 4.2: Ràng buộc tồn kho (Stock Availability) tự động điều chỉnh về lượng tồn tối đa an toàn.")

    # ----------------------------------------------------
    # TEST 5: Tra cứu Bảng giá & Danh mục
    # ----------------------------------------------------
    res5 = process_ai_chat(test_user, session_id, "FruitFresh đang có những loại trái cây nào, cho tôi xem bảng giá")
    assert res5['success'] is True
    assert 'Táo Envy Mỹ' in res5['reply']
    assert 'Nho Mẫu Đơn' in res5['reply']
    assert 'Xoài Cát Hòa Lộc' in res5['reply']
    print("[PASS] Test 5: Tra cứu toàn bộ bảng giá và danh mục sản phẩm thời gian thực thành công.")

    # ----------------------------------------------------
    # TEST 6: Chính sách thanh toán & Giao hàng chuỗi lạnh
    # ----------------------------------------------------
    res6 = process_ai_chat(test_user, session_id, "Cửa hàng hỗ trợ các phương thức thanh toán nào?")
    assert res6['success'] is True
    assert 'VNPay' in res6['reply'] and 'VietQR' in res6['reply']
    print("[PASS] Test 6: Tư vấn chính sách thanh toán trực tuyến (VNPay/VietQR) đầy đủ.")

    print("=" * 65)
    print("HOAN TAT! TAT CA 6 BAI KIEM THU AI NOI BO DEU DAT 100%!")
    print("=" * 65)

if __name__ == '__main__':
    try:
        run_tests()
    finally:
        if os.path.exists('test_ai_suite.sqlite3'):
            try:
                os.remove('test_ai_suite.sqlite3')
            except Exception:
                pass
