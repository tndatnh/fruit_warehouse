import os
import django
import json

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fruit_warehouse.settings')
django.setup()

from django.test import RequestFactory
from django.contrib.auth.models import User
from core.models import Order, Profile, ActivityLog
from core.views import api_update_order_status

def run_tests():
    print("=" * 60)
    print("KIỂM THỬ TÍNH NĂNG CẬP NHẬT TRẠNG THÁI ĐƠN HÀNG (FR-06)")
    print("=" * 60)

    # 1. Chuẩn bị tài khoản test
    sales_user, _ = User.objects.get_or_create(username='sales_tester', defaults={'email': 'sales@test.com'})
    sales_profile, _ = Profile.objects.get_or_create(user=sales_user, defaults={'role': 'sales', 'full_name': 'Nhân viên Sales Test'})
    sales_profile.role = 'sales'
    sales_profile.save()

    cust_user, _ = User.objects.get_or_create(username='cust_tester', defaults={'email': 'cust@test.com'})
    cust_profile, _ = Profile.objects.get_or_create(user=cust_user, defaults={'role': 'customer', 'full_name': 'Khách hàng Test'})
    cust_profile.role = 'customer'
    cust_profile.save()

    # 2. Tìm hoặc tạo đơn hàng test
    order = Order.objects.first()
    if not order:
        order = Order.objects.create(
            order_code='TEST_ORD_9999',
            customer=cust_user,
            total_amount=150000,
            shipping_name='Khách hàng Test',
            shipping_phone='0901234567',
            shipping_address='TP. Hồ Chí Minh',
            status='pending'
        )
    order_code = order.order_code
    print(f"[*] Sử dụng đơn hàng: #{order_code} (Trạng thái hiện tại: {order.status})")

    factory = RequestFactory()

    # TEST 1: Cập nhật thành công bởi Sales (pending -> confirmed)
    req1 = factory.post(
        '/sales/api/update-order-status/',
        data=json.dumps({'order_code': order_code, 'status': 'confirmed'}),
        content_type='application/json'
    )
    req1.user = sales_user
    res1 = api_update_order_status(req1)
    data1 = json.loads(res1.content)
    assert res1.status_code == 200, f"Lỗi test 1 HTTP: {res1.status_code}"
    assert data1['success'] is True, f"Lỗi test 1 logic: {data1}"
    order.refresh_from_db()
    assert order.status == 'confirmed', f"Lỗi DB test 1: {order.status}"
    print(f" [PASS] Test 1: Chuyển sang 'confirmed' thành công -> {data1['message']}")

    # TEST 2: Kiểm tra ActivityLog
    log = ActivityLog.objects.filter(target_table='Order', target_id=order.id).order_by('-created_at').first()
    assert log is not None, "Không tìm thấy ActivityLog!"
    assert 'confirmed' in log.description or 'Đã xác nhận' in log.description, f"Nội dung log không đúng: {log.description}"
    print(f" [PASS] Test 2: Đã ghi nhận ActivityLog kiểm toán: '{log.description}'")

    # TEST 3: Tiếp tục chuyển sang shipping
    req2 = factory.post(
        '/sales/api/update-order-status/',
        data=json.dumps({'order_code': order_code, 'status': 'shipping'}),
        content_type='application/json'
    )
    req2.user = sales_user
    res2 = api_update_order_status(req2)
    data2 = json.loads(res2.content)
    assert res2.status_code == 200
    order.refresh_from_db()
    assert order.status == 'shipping'
    print(f" [PASS] Test 3: Chuyển sang 'shipping' thành công -> {data2['message']}")

    # TEST 4: Phân quyền - Khách hàng (customer) bị chặn 403 Forbidden
    req3 = factory.post(
        '/sales/api/update-order-status/',
        data=json.dumps({'order_code': order_code, 'status': 'completed'}),
        content_type='application/json'
    )
    req3.user = cust_user
    res3 = api_update_order_status(req3)
    assert res3.status_code == 403, f"Quyền customer không bị chặn! HTTP: {res3.status_code}"
    print(f" [PASS] Test 4: Chặn tài khoản khách hàng role='customer' an toàn (HTTP 403).")

    # TEST 5: Trạng thái không hợp lệ bị từ chối 400 Bad Request
    req4 = factory.post(
        '/sales/api/update-order-status/',
        data=json.dumps({'order_code': order_code, 'status': 'invalid_xyz'}),
        content_type='application/json'
    )
    req4.user = sales_user
    res4 = api_update_order_status(req4)
    assert res4.status_code == 400
    print(f" [PASS] Test 5: Từ chối trạng thái không hợp lệ (HTTP 400).")

    print("\n" + "=" * 60)
    print("TẤT CẢ 5/5 BÀI KIỂM THỬ ĐÃ VƯỢT QUA 100%!")
    print("=" * 60)

if __name__ == '__main__':
    run_tests()
