# 🍎 FRUITFRESH — HỆ THỐNG GIÁM SÁT BẢO QUẢN VÀ QUẢN LÝ KHO TRÁI CÂY IOT TÍCH HỢP AI

> **Đồ án tốt nghiệp ngành Công nghệ Phần mềm**  
> **Sinh viên thực hiện:** Nguyễn Hoàng Tiến Đạt — **MSSV:** `1150080011` — **Lớp:** `11_ĐH_CNPM1`  
> **Giảng viên hướng dẫn:** ThS. Nguyễn Thanh Truyền  
> **Trường:** Đại học Tài nguyên và Môi trường TP. Hồ Chí Minh (HCMUNRE)

---

## 1. Cấu trúc mã nguồn
* `core/` — Tầng xử lý nghiệp vụ Django:
  * `models.py`: 15 bảng chuẩn hóa 3NF trên Microsoft SQL Server.
  * `views.py`: Thương mại điện tử, minh bạch chuỗi lạnh IoT, quản lý kho QR/FEFO, nhập/xuất Excel, VNPAY Sandbox/COD.
  * `ai_assistant.py`: Trợ lý AI cục bộ (Local Expert Engine — chi phí 0 VNĐ) hỗ trợ tư vấn dinh dưỡng, tra cứu đơn hàng/lô hàng gửi link bấm xem trực tiếp, Function Calling thêm giỏ hàng tự động và phân quyền RBAC.
  * `mobile_api.py`: REST API xác thực Bearer Token phục vụ ứng dụng di động Flutter Native.
  * `telegram_utils.py` & `vnpay_utils.py`: Cảnh báo sự cố kho lạnh qua Telegram Bot API và ký số thanh toán HMAC-SHA512 VNPAY Sandbox.
* `iot_hardware/` — Firmware nhúng cho vi điều khiển ESP32 + cảm biến DHT22:
  * `esp32_real_dht22.ino`: Firmware cho mạch phần cứng thật (1 ESP32 + 1 DHT22 nối GPIO 15).
  * `esp32_dht22_firmware.ino` & `diagram.json`: Firmware & sơ đồ mô phỏng 3 buồng kho trên Wokwi.
* `mobile_app/` — Mã nguồn ứng dụng di động **Flutter Native (`FruitFresh Kho IoT`)** gồm 4 màn hình: Đăng nhập, Quét Camera QR FEFO, Danh sách Lô hàng và Giám sát IoT Realtime.
* `create_db.sql` — Script SQL khởi tạo cơ sở dữ liệu `FruitWarehouseDB` trên Microsoft SQL Server.

---

## 2. Hướng dẫn cài đặt và chạy dự án (Web Django + SQL Server)

### Bước 1: Tạo cơ sở dữ liệu trên Microsoft SQL Server
1. Mở **SQL Server Management Studio (SSMS)**.
2. Mở và chạy file `create_db.sql` để tạo database **`FruitWarehouseDB`**.

### Bước 2: Cài đặt thư viện Python và cấu hình môi trường
```powershell
cd fruit_warehouse
pip install -r requirements.txt
```
Copy file `.env.example` thành `.env` và điền thông tin kết nối SQL Server của máy bạn (cài sẵn *ODBC Driver 17/18 for SQL Server*).

### Bước 3: Khởi tạo bảng và nạp dữ liệu mẫu
```powershell
python manage.py migrate
python manage.py seed_data
```

### Bước 4: Khởi chạy máy chủ Web
```powershell
python manage.py runserver 0.0.0.0:8000
```
*(Truy cập trên máy tính tại: `http://127.0.0.1:8000/`)*

---

## 3. Danh sách 5 tài khoản Demo (Phân quyền RBAC)

| Vai trò | Tên đăng nhập | Mật khẩu | Đường dẫn chính |
| :--- | :--- | :--- | :--- |
| **Quản trị viên (Admin)** | `admin` | `admin123` | `/admin/` |
| **Thủ kho (Warehouse)** | `kho01` | `kho123` | `/warehouse/` và `/warehouse/scan/` |
| **Kỹ thuật viên IoT** | `ktv01` | `ktv123` | `/iot/` |
| **Nhân viên bán hàng (Sales)** | `sale01` | `sale123` | `/sales/` |
| **Khách hàng (Customer)** | `khach01` | `khach123` | `/` và `/my-orders/` |

---

## 4. Hướng dẫn chạy Phần cứng ESP32 + DHT22 & App Flutter

### A. Phần cứng thực tế (ESP32 + DHT22)
* Đấu nối 3 dây: `VCC (+)` ➜ `3V3`, `GND (-)` ➜ `GND`, `DATA (out)` ➜ `GPIO 15 (D15)`.
* Mở `iot_hardware/esp32_real_dht22.ino`, cập nhật `ssid`, `password` (WiFi 2.4GHz) và `serverUrl` theo IPv4 LAN của máy chủ Django, sau đó nạp code vào mạch ESP32.

### B. Ứng dụng di động Flutter Native (Android)
* Cài file `FruitFresh_Kho_IoT.apk` (trong gói Drive Demo) hoặc build từ thư mục `mobile_app/`:
  ```powershell
  cd mobile_app
  flutter pub get
  flutter build apk --release
  ```
* Mở app trên điện thoại (cùng WiFi với máy chủ), nhập địa chỉ Server dạng `http://<IP_MAY_TINH>:8000`, đăng nhập bằng `kho01` / `kho123` hoặc `ktv01` / `ktv123`.
