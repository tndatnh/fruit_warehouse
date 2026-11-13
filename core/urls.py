"""
URL routes for core app.
"""

from django.urls import path
from . import views

urlpatterns = [
    # E-commerce Storefront
    path("", views.home, name="home"),
    
    # Authentication
    path("login/", views.user_login, name="login"),
    path("register/", views.user_register, name="register"),
    path("logout/", views.user_logout, name="logout"),
    path("auth/google/", views.google_auth, name="google_auth"),
    
    # Role-based Dashboards
    path("warehouse/", views.warehouse_dashboard, name="warehouse_dashboard"),
    path("iot/", views.iot_dashboard, name="iot_dashboard"),
    path("sales/", views.sales_dashboard, name="sales_dashboard"),
    path("sales/api/update-order-status/", views.api_update_order_status, name="api_update_order_status"),

    # Phân hệ Quản lý kho di động & Mã QR (Giai đoạn 3)
    path("warehouse/scan/", views.warehouse_scan, name="warehouse_scan"),
    path("warehouse/api/batch-info/", views.api_batch_info, name="api_batch_info"),
    path("warehouse/api/check-fefo/", views.api_check_fefo, name="api_check_fefo"),
    path("warehouse/api/confirm-inbound/", views.api_confirm_inbound, name="api_confirm_inbound"),
    path("warehouse/api/confirm-outbound/", views.api_confirm_outbound, name="api_confirm_outbound"),
    path("warehouse/import-excel/", views.warehouse_import_excel, name="warehouse_import_excel"),
    path("warehouse/batch/<int:batch_id>/print/", views.warehouse_print_qr, name="warehouse_print_qr"),
    path("warehouse/batches/print/", views.warehouse_print_all_qr, name="warehouse_print_all_qr"),

    # Phân hệ Bán hàng, Giỏ hàng & Thanh toán VNPAY
    path("cart/", views.cart_detail, name="cart_detail"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("cart/update/", views.cart_update, name="cart_update"),
    path("cart/remove/<int:fruit_id>/", views.cart_remove, name="cart_remove"),
    path("checkout/", views.checkout, name="checkout"),
    path("payment/vnpay-return/", views.vnpay_return, name="vnpay_return"),
    path("order-success/<str:order_code>/", views.order_success, name="order_success"),
    path("my-orders/", views.my_orders, name="my_orders"),

    # Phân hệ Giám sát IoT Kho Lạnh & Cảnh Báo Telegram (Giai đoạn 4)
    path("iot/api/telemetry/", views.api_iot_telemetry, name="api_iot_telemetry"),
    path("iot/api/chart-data/", views.api_iot_chart_data, name="api_iot_chart_data"),
    path("iot/api/update-threshold/", views.api_update_threshold, name="api_update_threshold"),
    path("iot/api/test-telegram/", views.api_test_telegram, name="api_test_telegram"),

    # Phân hệ Trợ lý AI Gemini Flash RAG & Function Calling (Giai đoạn 5)
    path("api/ai/chat/", views.api_ai_chat, name="api_ai_chat"),
    path("api/ai/history/", views.api_chat_history, name="api_chat_history"),

    # Minh bạch Chuỗi lạnh IoT cho Khách hàng (FR-20 / UC-05 / BP-07)
    path("api/fruit/<int:fruit_id>/preservation-history/", views.api_fruit_preservation_history, name="api_fruit_preservation_history"),

    # Phân hệ Xuất Báo cáo Nghiệp vụ & In Hóa đơn
    path("warehouse/import-excel/template/", views.download_excel_template, name="download_excel_template"),
    path("warehouse/export/inventory-excel/", views.export_inventory_excel, name="export_inventory_excel"),
    path("sales/export/orders-excel/", views.export_sales_excel, name="export_sales_excel"),
    path("iot/export/telemetry-excel/", views.export_iot_telemetry_excel, name="export_iot_telemetry_excel"),
    path("order/<str:order_code>/invoice/", views.print_order_invoice, name="print_order_invoice"),
]




