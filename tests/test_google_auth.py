import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fruit_warehouse.settings')
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model
from core.models import Profile, ActivityLog

User = get_user_model()

def test_google_and_email_auth():
    print("=" * 60)
    print("KIỂM THỬ XÁC THỰC GOOGLE SIGN-IN & ĐĂNG NHẬP BẰNG EMAIL")
    print("=" * 60)

    client = Client()

    # 1. Kiểm thử Đăng nhập nhanh Google với tài khoản mới toanh
    print("\n[1] Đăng nhập Google với người dùng mới (Chưa có trong CSDL):")
    google_email_1 = "test.google.user1@gmail.com"
    User.objects.filter(email=google_email_1).delete()

    post_data = {
        "email": google_email_1,
        "full_name": "Nguyễn Hoàng Tiến Đạt (Google Test)"
    }
    resp = client.post("/auth/google/", data=post_data, content_type="application/json")
    print(f"  -> HTTP Status: {resp.status_code}")
    assert resp.status_code == 200, "Google auth request failed"
    resp_data = resp.json()
    print(f"  -> Response: success={resp_data.get('success')}, message={resp_data.get('message')}")
    assert resp_data.get("success") is True

    # Kiểm tra CSDL
    user_created = User.objects.filter(email=google_email_1).first()
    assert user_created is not None, "User not created in DB"
    assert hasattr(user_created, "profile"), "Profile not created"
    assert user_created.profile.role == "customer", "Role must be 'customer' (Zero-Trust)"
    print(f"  -> Tạo User thành công: Username={user_created.username}, Role={user_created.profile.role}, FullName={user_created.profile.full_name}")

    # 2. Kiểm thử Đăng nhập lại tài khoản Google cũ (Account Linking)
    print("\n[2] Đăng nhập lại với tài khoản Google cũ (Account Linking):")
    client.logout()
    resp_relogin = client.post("/auth/google/", data=post_data, content_type="application/json")
    assert resp_relogin.status_code == 200
    assert resp_relogin.json().get("success") is True
    # Kiểm tra không sinh thêm user trùng lặp
    user_count = User.objects.filter(email=google_email_1).count()
    assert user_count == 1, f"Expected 1 user, found {user_count}"
    print("  -> Liên kết tài khoản chính xác: Không tạo bản ghi trùng lặp.")

    # 3. Kiểm thử Đăng nhập bằng Email thông qua Form Đăng nhập thường (/login/)
    print("\n[3] Đăng nhập form /login/ bằng EMAIL thay vì Username:")
    # Tạo user mẫu có email và mật khẩu
    email_user, _ = User.objects.get_or_create(
        username="user_email_test",
        defaults={"email": "customertest@gmail.com"}
    )
    email_user.set_password("MyPassword123")
    email_user.save()
    Profile.objects.get_or_create(user=email_user, defaults={"full_name": "Customer Email Test", "role": "customer"})

    client.logout()
    login_resp = client.post("/login/", {
        "username": "customertest@gmail.com",  # Người dùng gõ Email vào ô đăng nhập
        "password": "MyPassword123"
    })
    # Thành công sẽ redirect 302 về trang chủ
    print(f"  -> HTTP Status Code: {login_resp.status_code}")
    assert login_resp.status_code == 302, "Login by email failed"
    print("  -> Đăng nhập bằng Email thành công! Điều hướng người dùng hợp lệ.")

    # 4. Kiểm thử Đăng nhập form /login/ bằng Username thông thường
    print("\n[4] Đăng nhập form /login/ bằng USERNAME truyền thống:")
    client.logout()
    login_user_resp = client.post("/login/", {
        "username": "user_email_test",  # Người dùng gõ Username
        "password": "MyPassword123"
    })
    assert login_user_resp.status_code == 302
    print("  -> Đăng nhập bằng Username truyền thống vẫn hoạt động hoàn hảo 100%!")

    # 5. Kiểm tra ActivityLog
    print("\n[5] Kiểm tra nhật ký bảo mật trong ActivityLog:")
    logs = ActivityLog.objects.filter(action="google_login").order_by("-created_at")[:2]
    print(f"  -> Đã ghi nhận {logs.count()} lượt đăng nhập Google vào bảng ActivityLog của SQL Server:")
    for l in logs:
        print(f"     * [{l.created_at.strftime('%H:%M:%S')}] {l.description}")

    print("\n" + "=" * 60)
    print("KẾT QUẢ: TẤT CẢ CÁC BÀI KIỂM THỬ XÁC THỰC GOOGLE ĐỀU ĐẠT 100%!")
    print("=" * 60)

if __name__ == "__main__":
    test_google_and_email_auth()
