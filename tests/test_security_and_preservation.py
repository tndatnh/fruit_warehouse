import os
import sys
import json

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

os.environ['DJANGO_SETTINGS_MODULE'] = 'fruit_warehouse.settings'

import django
from django.conf import settings

db_file = 'test_security_suite.sqlite3'
if os.path.exists(db_file):
    try:
        os.remove(db_file)
    except Exception:
        pass

# Cấu hình dynamic SQLite database phục vụ unit & integration test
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
print("Migrating schema to test database...")
call_command('migrate', verbosity=0)

from django.test import Client
from django.contrib.auth.models import User
from core.models import Profile, Fruit, Category, StorageZone, Sensor, Threshold, Batch, Order, OrderDetail, SensorData
from datetime import date, timedelta
from django.utils import timezone

def run_tests():
    print("=" * 60)
    print("BAT DAU KIEM THU TOAN DIEN BAO MAT & CHUOI LANH IOT")
    print("=" * 60)

    client = Client()

    # 1. Setup test users
    customer_user, _ = User.objects.get_or_create(username='test_customer', defaults={'email': 'cust@test.com'})
    customer_user.set_password('pass123')
    customer_user.save()
    Profile.objects.update_or_create(user=customer_user, defaults={'role': 'customer'})

    customer_user_2, _ = User.objects.get_or_create(username='test_customer_2', defaults={'email': 'cust2@test.com'})
    customer_user_2.set_password('pass123')
    customer_user_2.save()
    Profile.objects.update_or_create(user=customer_user_2, defaults={'role': 'customer'})

    warehouse_user, _ = User.objects.get_or_create(username='test_warehouse', defaults={'email': 'wh@test.com'})
    warehouse_user.set_password('pass123')
    warehouse_user.save()
    Profile.objects.update_or_create(user=warehouse_user, defaults={'role': 'warehouse'})

    # 2. Setup mock Fruit & Category & Zone & Threshold & Sensor
    zone, _ = StorageZone.objects.get_or_create(
        name='Kho Lạnh Test Zone A',
        defaults={'zone_type': 'cold', 'target_temperature': 4.0, 'target_humidity': 85.0}
    )
    threshold, _ = Threshold.objects.get_or_create(
        storage_zone=zone,
        defaults={'min_temperature': 2.0, 'max_temperature': 8.0, 'min_humidity': 80.0, 'max_humidity': 95.0}
    )
    sensor, _ = Sensor.objects.get_or_create(
        sensor_code='DHT22_TEST',
        defaults={'name': 'Cảm biến DHT22 Kho Lạnh Test', 'storage_zone': zone, 'status': 'online'}
    )

    cat, _ = Category.objects.get_or_create(name='Trái cây Test', slug='trai-cay-test', defaults={'default_zone': zone})
    fruit, _ = Fruit.objects.get_or_create(
        name='Táo Rockit New Zealand',
        defaults={'category': cat, 'price': 85000, 'stock': 100, 'unit': 'hộp', 'slug': 'tao-rockit-nz'}
    )
    fruit.stock = 100
    fruit.save()

    # Tạo batch
    batch, _ = Batch.objects.get_or_create(
        batch_code='TEST-BATCH-2026',
        defaults={
            'qr_code': 'BATCH_TEST-BATCH-2026',
            'fruit': fruit,
            'storage_zone': zone,
            'supplier': 'Hải Đăng Farm',
            'initial_quantity': 100,
            'current_quantity': 100,
            'import_date': timezone.now(),
            'expiry_date': date.today() + timedelta(days=20),
            'status': 'in_stock'
        }
    )

    # ----------------------------------------------------
    # TEST 1: Chặn Khách hàng gọi API Nhập/Xuất kho (RBAC)
    # ----------------------------------------------------
    client.force_login(customer_user)
    resp = client.post('/warehouse/api/confirm-inbound/', data=json.dumps({'batch_code': 'TEST'}), content_type='application/json')
    assert resp.status_code == 403, f"Test 1 Failed: Expected 403 for customer inbound, got {resp.status_code}"
    print("[PASS] Test 1.1: Khách hàng gọi api_confirm_inbound bị chặn 403 Forbidden.")

    resp = client.post('/warehouse/api/confirm-outbound/', data=json.dumps({'batch_code': 'TEST'}), content_type='application/json')
    assert resp.status_code == 403, f"Test 1.2 Failed: Expected 403 for customer outbound, got {resp.status_code}"
    print("[PASS] Test 1.2: Khách hàng gọi api_confirm_outbound bị chặn 403 Forbidden.")

    # Kiểm tra quyền nhân viên kho hợp lệ
    client.force_login(warehouse_user)
    resp = client.get(f'/warehouse/api/check-fefo/?batch_id={batch.id}')
    assert resp.status_code == 200, f"Test 1.3 Failed: Warehouse user should be allowed, got {resp.status_code}"
    print("[PASS] Test 1.3: Thủ kho truy cập api_check_fefo thành công (200 OK).")

    # ----------------------------------------------------
    # TEST 2: Chống IDOR xem đơn hàng người khác
    # ----------------------------------------------------
    order_cust2 = Order.objects.create(
        customer=customer_user_2,
        order_code='ORD-TEST-002',
        shipping_name='Cust 2',
        shipping_phone='0987654321',
        shipping_address='TP HCM',
        total_amount=100000,
        status='pending'
    )
    # Customer 1 truy cập đơn của Customer 2
    client.force_login(customer_user)
    resp = client.get(f'/order-success/{order_cust2.order_code}/')
    assert resp.status_code == 302, f"Test 2 Failed: IDOR not blocked with redirect, got status {resp.status_code}"
    print("[PASS] Test 2: Chống IDOR thành công (Customer 1 bị chuyển hướng, không thể xem đơn của Customer 2).")

    # ----------------------------------------------------
    # TEST 3: Bảo vệ API IoT Telemetry (Secret Key)
    # ----------------------------------------------------
    client.logout()
    # 3.1: Gửi telemetry không có key -> 403
    resp = client.post('/iot/api/telemetry/', data=json.dumps({'temperature': 5.5, 'humidity': 85.0}), content_type='application/json')
    assert resp.status_code == 403, f"Test 3.1 Failed: Expected 403 without secret key, got {resp.status_code}"
    print("[PASS] Test 3.1: Gọi Telemetry không có Secret Key bị từ chối 403 Forbidden.")

    # 3.2: Gửi telemetry có Header X-IoT-Secret-Key hợp lệ
    resp = client.post(
        '/iot/api/telemetry/',
        data=json.dumps({'temperature': 4.5, 'humidity': 88.0, 'zone_id': zone.id, 'sensor_code': 'DHT22_TEST'}),
        content_type='application/json',
        HTTP_X_IOT_SECRET_KEY='fruitfresh-iot-secret-2026'
    )
    assert resp.status_code == 200, f"Test 3.2 Failed: Expected 200 with valid key, got {resp.status_code} ({resp.content})"
    res_json = resp.json()
    assert res_json.get('success') is True
    print("[PASS] Test 3.2: Gửi Telemetry kèm Header X-IoT-Secret-Key thành công (200 OK).")

    # ----------------------------------------------------
    # TEST 4: Checkout trừ tồn kho & Hoàn tồn khi hủy đơn
    # ----------------------------------------------------
    client.force_login(customer_user)
    initial_stock = fruit.stock
    # Thêm vào giỏ
    client.post('/cart/add/', data=json.dumps({'fruit_id': fruit.id, 'quantity': 4}), content_type='application/json')
    
    # Thực hiện checkout
    checkout_data = {
        'shipping_name': 'Nguyen Van Test',
        'shipping_phone': '0912345678',
        'shipping_address': '123 Đường Test, Quận 1',
        'payment_method': 'COD',
        'notes': 'Giao gio hanh chinh'
    }
    resp = client.post('/checkout/', data=checkout_data)
    assert resp.status_code == 302, f"Test 4.1 Failed: Expected 302 redirect after checkout, got {resp.status_code}"
    
    fruit.refresh_from_db()
    assert fruit.stock == initial_stock - 4, f"Test 4.1 Failed: Stock not deducted atomically! Was {initial_stock}, now {fruit.stock}"
    print(f"[PASS] Test 4.1: Checkout bảo vệ toàn vẹn: Fruit.stock bị trừ ngay lập tức ({initial_stock} -> {fruit.stock}).")

    # Lấy order vừa tạo
    created_order = Order.objects.filter(customer=customer_user).latest('id')
    
    # Nhân viên Sales hủy đơn -> phải hoàn lại tồn kho
    sales_user, _ = User.objects.get_or_create(username='test_sales', defaults={'email': 'sales@test.com'})
    Profile.objects.update_or_create(user=sales_user, defaults={'role': 'sales'})
    client.force_login(sales_user)

    resp = client.post('/sales/api/update-order-status/', data=json.dumps({
        'order_code': created_order.order_code,
        'status': 'cancelled'
    }), content_type='application/json')
    assert resp.status_code == 200, f"Test 4.2 Failed: Status update failed ({resp.status_code})"

    fruit.refresh_from_db()
    assert fruit.stock == initial_stock, f"Test 4.3 Failed: Stock was not restored on cancellation! Current: {fruit.stock}"
    print(f"[PASS] Test 4.2: Hủy đơn hàng tự động hoàn lại Fruit.stock về {fruit.stock} hộp.")

    # ----------------------------------------------------
    # TEST 5: API Minh bạch Chuỗi lạnh IoT (FR-20)
    # ----------------------------------------------------
    client.logout() # Khách hàng vãng lai truy cập
    resp = client.get(f'/api/fruit/{fruit.id}/preservation-history/')
    assert resp.status_code == 200, f"Test 5 Failed: Expected 200, got {resp.status_code}"
    pres_data = resp.json()
    assert pres_data['success'] is True
    assert pres_data['batch']['batch_code'] == 'TEST-BATCH-2026'
    assert pres_data['storage_zone']['name'] == 'Kho Lạnh Test Zone A'
    assert 'preservation_stats' in pres_data
    assert 'cold_chain_status' in pres_data
    assert len(pres_data['recent_readings']) > 0
    print("[PASS] Test 5: API Minh bạch Chuỗi lạnh IoT (/api/fruit/<id>/preservation-history/) hoạt động hoàn hảo:")
    print(f"       + Mã lô FEFO: {pres_data['batch']['batch_code']}")
    print(f"       + Buồng lạnh: {pres_data['storage_zone']['name']} (Chuẩn: {pres_data['storage_zone']['temp_min']}°C - {pres_data['storage_zone']['temp_max']}°C)")
    print(f"       + Đánh giá bảo quản: {pres_data['cold_chain_status']['label']}")
    print(f"       + Số đo thực tế gần nhất: {pres_data['recent_readings'][0]['temperature']}°C / {pres_data['recent_readings'][0]['humidity']}%")

    print("=" * 60)
    print("HOAN TAT! TAT CA 5 BAI TEST BAO MAT & CHUOI LANH IOT DEU DAT 100%!")
    print("=" * 60)

if __name__ == '__main__':
    try:
        run_tests()
    finally:
        # Cleanup test sqlite database file
        if os.path.exists('test_security_suite.sqlite3'):
            try:
                os.remove('test_security_suite.sqlite3')
            except Exception:
                pass
        if os.path.exists('test_suite.sqlite3'):
            try:
                os.remove('test_suite.sqlite3')
            except Exception:
                pass
        if os.path.exists('test_db_switch.py'):
            try:
                os.remove('test_db_switch.py')
            except Exception:
                pass
