import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fruit_warehouse.settings')
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model
from core.models import Fruit, StorageZone, CartItem, ChatHistory, Profile
from core.ai_assistant import get_rag_knowledge_base, process_ai_chat

User = get_user_model()

def run_comprehensive_ai_tests():
    print("=" * 70)
    print("KIỂM THỬ NÂNG CAO: BỘ SUY DIỄN CỤC BỘ & NGHIỆP VỤ AI ASSISTANT")
    print("=" * 70)

    # Chuẩn bị user thử nghiệm
    user, _ = User.objects.get_or_create(
        username="test_ai_advanced",
        defaults={"email": "ai_adv@example.com"}
    )
    Profile.objects.get_or_create(
        user=user,
        defaults={"full_name": "Test AI Advanced Customer", "role": "customer"}
    )
    CartItem.objects.filter(user=user).delete()
    ChatHistory.objects.filter(user=user).delete()

    session_id = "test_adv_session_999"

    test_cases = [
        {
            "id": 1,
            "title": "Tư vấn dinh dưỡng người tiểu đường (GI & Naringenin)",
            "message": "Tôi bị tiểu đường thì nên ăn trái cây nào và cần kiêng gì?",
            "check": lambda reply: "chỉ số gi" in reply.lower() and "táo envy" in reply.lower() and "bưởi" in reply.lower()
        },
        {
            "id": 2,
            "title": "Tư vấn phụ nữ mang thai (Folate & Vitamin C)",
            "message": "Phụ nữ mang thai nên ăn loại quả nào để tốt cho thai nhi?",
            "check": lambda reply: "cam sành" in reply.lower() and "folate" in reply.lower()
        },
        {
            "id": 3,
            "title": "Tư vấn tim mạch & người cao tuổi (Resveratrol)",
            "message": "Người già bị huyết áp và tim mạch nên chọn trái cây gì?",
            "check": lambda reply: "nho mẫu đơn" in reply.lower() and "resveratrol" in reply.lower()
        },
        {
            "id": 4,
            "title": "Giải thích kỹ thuật Tổn thương lạnh (Chilling Injury)",
            "message": "Tại sao không nên để xoài hoặc bưởi vào ngăn đá tủ lạnh?",
            "check": lambda reply: "tổn thương lạnh" in reply.lower() or "chilling injury" in reply.lower()
        },
        {
            "id": 5,
            "title": "Cơ chế khí Ethylene và quả hô hấp đột biến",
            "message": "Tại sao xoài lại làm các trái cây khác chín nhanh hơn?",
            "check": lambda reply: "ethylene" in reply.lower() and "hô hấp đột biến" in reply.lower()
        },
        {
            "id": 6,
            "title": "Nghiệp vụ kho & Nguyên tắc FEFO",
            "message": "Hệ thống quản lý xuất kho theo nguyên tắc FEFO là gì?",
            "check": lambda reply: "fefo" in reply.lower() and "hết hạn trước" in reply.lower()
        },
        {
            "id": 7,
            "title": "Chính sách vận chuyển chuỗi lạnh & Đổi trả",
            "message": "Cửa hàng có giao hàng xe lạnh không và nếu dập nát thì sao?",
            "check": lambda reply: "thùng cách nhiệt" in reply.lower() and "đổi trả" in reply.lower()
        },
        {
            "id": 8,
            "title": "Phương thức thanh toán VNPay / VietQR",
            "message": "Tôi có thể thanh toán bằng VNPay hay chuyển khoản được không?",
            "check": lambda reply: "vnpay" in reply.lower() and "vietqr" in reply.lower()
        },
        {
            "id": 9,
            "title": "Đặt hàng bằng chữ tiếng Việt (hai kg táo envy)",
            "message": "Lấy cho tôi hai kg táo Envy bỏ vào giỏ hàng",
            "check": lambda reply: "thành công" in reply.lower() and "táo envy" in reply.lower()
        },
        {
            "id": 10,
            "title": "Đặt hàng bằng số (3 hộp nho mẫu đơn)",
            "message": "Thêm 3 hộp nho mẫu đơn vào giỏ",
            "check": lambda reply: "thành công" in reply.lower() and "nho mẫu đơn" in reply.lower()
        },
    ]

    for tc in test_cases:
        res = process_ai_chat(user=user, session_id=session_id, user_message=tc["message"])
        assert res["success"] is True, f"Failed at TC {tc['id']}: process error"
        passed = tc["check"](res["reply"])
        print(f"\n[{tc['id']}] {tc['title']}:")
        print(f"  -> User: {tc['message']}")
        print(f"  -> AI: {res['reply'][:120]}...")
        print(f"  -> Kết quả: {'CHÍNH XÁC (ĐẠT)' if passed else 'KHÔNG ĐẠT'}")
        assert passed, f"Assertion failed for TC {tc['id']}"

    # Kiểm tra giỏ hàng sau khi thêm tự động bằng 2 lệnh AI
    items = CartItem.objects.filter(user=user)
    print("\n" + "-" * 50)
    print(f"Kiểm tra giỏ hàng trong CSDL SQL Server của user '{user.username}':")
    for it in items:
        print(f"  * {it.fruit.name}: {it.quantity} {it.fruit.unit} (Nguồn: {it.added_by})")
    assert items.count() >= 2, "Expected at least 2 items in cart"

    # Kiểm tra API qua Django Test Client
    print("\n" + "-" * 50)
    print("Kiểm tra API POST /api/ai/chat/ từ Client:")
    client = Client()
    client.force_login(user)
    api_res = client.post("/api/ai/chat/", {"message": "Cửa hàng có những loại trái cây nào?"}, content_type="application/json")
    assert api_res.status_code == 200
    json_data = api_res.json()
    print(f"  -> Status Code: {api_res.status_code}")
    print(f"  -> Catalog reply preview: {json_data['reply'][:120]}...")
    assert "danh mục" in json_data["reply"].lower()

    print("\n" + "=" * 70)
    print("XÁC NHẬN: TẤT CẢ 10 BÀI KIỂM THỬ SUY DIỄN NGHIỆP VỤ ĐỀU ĐẠT 100%!")
    print("=" * 70)

if __name__ == "__main__":
    run_comprehensive_ai_tests()
