import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fruit_warehouse.settings')
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model
from core.models import Profile, Order

User = get_user_model()

def test_export_endpoints():
    print("=" * 60)
    print("KIỂM THỬ CÁC CHỨC NĂNG XUẤT FILE & BÁO CÁO NGHIỆP VỤ")
    print("=" * 60)

    admin_user = User.objects.filter(is_superuser=True).first()
    if not admin_user:
        admin_user, _ = User.objects.get_or_create(username="test_admin_export", defaults={"email": "ad@ex.com"})
        admin_user.is_superuser = True
        admin_user.save()
        Profile.objects.get_or_create(user=admin_user, defaults={"full_name": "Admin Export", "role": "admin"})

    client = Client()
    client.force_login(admin_user)

    endpoints = [
        {
            "name": "Tải biểu mẫu Excel nhập kho (Template)",
            "url": "/warehouse/import-excel/template/",
            "expected_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
        {
            "name": "Xuất Báo cáo Tồn kho & Cảnh báo FEFO (Excel)",
            "url": "/warehouse/export/inventory-excel/",
            "expected_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
        {
            "name": "Xuất Báo cáo Doanh thu & Đơn hàng (Excel)",
            "url": "/sales/export/orders-excel/",
            "expected_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
        {
            "name": "Xuất Nhật ký Cảm biến & Cảnh báo IoT (Excel)",
            "url": "/iot/export/telemetry-excel/",
            "expected_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
    ]

    for ep in endpoints:
        resp = client.get(ep["url"])
        print(f"\n- Kiểm tra '{ep['name']}':")
        print(f"  -> URL: {ep['url']}")
        print(f"  -> HTTP Status: {resp.status_code}")
        print(f"  -> Content-Type: {resp.headers.get('Content-Type')}")
        content_len = len(resp.content) if not resp.streaming else sum(len(c) for c in resp.streaming_content)
        print(f"  -> Content-Length: {content_len} bytes")
        assert resp.status_code == 200, f"Failed at {ep['name']}"
        assert ep["expected_type"] in resp.headers.get("Content-Type", ""), "MIME Type mismatch"

    # Kiểm tra in hóa đơn đơn hàng
    order = Order.objects.first()
    if order:
        inv_url = f"/order/{order.order_code}/invoice/"
        resp = client.get(inv_url)
        print(f"\n- Kiểm tra 'In Hóa Đơn Bán Hàng':")
        print(f"  -> URL: {inv_url}")
        print(f"  -> HTTP Status: {resp.status_code}")
        assert resp.status_code == 200
        assert "HÓA ĐƠN BÁN HÀNG" in resp.content.decode("utf-8")
        print(f"  -> Thành công: Đã render giao diện hóa đơn đơn hàng #{order.order_code}!")

    print("\n" + "=" * 60)
    print("KẾT QUẢ: TOÀN BỘ CÁC CHỨC NĂNG XUẤT FILE HOẠT ĐỘNG HOÀN HẢO!")
    print("=" * 60)

if __name__ == "__main__":
    test_export_endpoints()
