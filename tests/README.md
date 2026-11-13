# BỘ KIỂM THỬ TỰ ĐỘNG (AUTOMATED TEST SUITE)
## Đề tài: Nghiên cứu ứng dụng IoT trong giám sát bảo quản và quản lý kho trái cây tích hợp AI
**Sinh viên thực hiện**: Nguyễn Hoàng Tiến Đạt (MSSV: 1150080011)

Thư mục này chứa các kịch bản kiểm thử độc lập (Integration & Unit Tests) phục vụ đánh giá chất lượng hệ thống:
1. 	est_ai_advanced_packages.py: Kiểm thử Trợ lý AI Chuyên gia Nội bộ (Phân quyền RBAC, Guardrail an toàn, Ngữ cảnh đa lượt, Nút bấm liên kết).
2. 	est_security_and_preservation.py: Kiểm thử Toàn vẹn giao dịch đặt hàng (Atomicity), Chống Race Condition, Phòng ngừa IDOR và API Chuỗi lạnh IoT (FR-20).
3. 	est_internal_ai.py: Kiểm thử Bộ suy diễn NLP & RAG IoT thời gian thực không cần API Key bên ngoài.
4. 	est_export_files.py: Kiểm thử chức năng xuất báo cáo Excel (Báo cáo doanh thu, Tồn kho FEFO, Nhật ký cảm biến IoT).
5. 	est_google_auth.py: Kiểm thử luồng xác thực Google OAuth 2.0.
6. 	est_update_order_status.py: Kiểm thử vòng đời trạng thái đơn hàng và tự động hoàn tồn khi hủy đơn.
