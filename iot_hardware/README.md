# HỆ THỐNG MÔ PHỎNG IOT GIÁM SÁT KHO LẠNH 3 PHÂN KHU (WOKWI + ESP32)

* **Đồ án tốt nghiệp**: Nghiên cứu ứng dụng IoT trong giám sát bảo quản và quản lý kho trái cây tích hợp AI
* **Sinh viên thực hiện**: Nguyễn Hoàng Tiến Đạt - MSSV: 1150080011
* **Link mô phỏng Wokwi trực tuyến**: [https://wokwi.com/projects/479139949731695617](https://wokwi.com/projects/479139949731695617)

---

## 1. SƠ ĐỒ KẾT NỐI PHẦN CỨNG (WOKWI ESP32 DEVKIT V1)

| Phân khu kho | Mã cảm biến | Chân GPIO ESP32 | Nhãn chân trên Wokwi | Ngưỡng nhiệt an toàn | Ngưỡng ẩm an toàn |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Buồng A1 (Ôn đới)** | `DHT22_ZONE_A1` | GPIO 15 | `D15` | 0.0°C - 4.0°C | 85% - 95% |
| **Buồng B1 (Mát nhiệt đới)** | `DHT22_ZONE_B1` | GPIO 16 | `RX2` | 10.0°C - 15.0°C | 80% - 92% |
| **Buồng C1 (Thoáng khô)** | `DHT22_ZONE_C1` | GPIO 17 | `TX2` | 18.0°C - 25.0°C | 60% - 75% |

* Cả 3 cảm biến đều dùng chung đường nguồn `3V3` và `GND.1` từ board ESP32.

---

## 2. QUY TRÌNH KHỞI CHẠY DEMO ĐỒ ÁN

### Bước 1: Khởi động máy chủ Web Django
Mở PowerShell tại thư mục gốc dự án:
```powershell
python manage.py runserver
```

### Bước 2: Khởi động đường truyền Tunnel IoT
Mở thêm 1 cửa sổ PowerShell mới:
```powershell
npx -y localtunnel --port 8000 --subdomain tiendat-fruit-iot
```

### Bước 3: Chạy mô phỏng trên Wokwi
Truy cập link mô phỏng: [https://wokwi.com/projects/479139949731695617](https://wokwi.com/projects/479139949731695617) và nhấn nút **▶ Play (Start simulation)**.

---

## 3. CÁCH KÍCH HOẠT CẢNH BÁO VƯỢT NGƯỠNG (ALARM + TELEGRAM)
1. Khi Wokwi đang chạy, nhấp chuột trái trực tiếp vào cảm biến buồng A1.
2. Kéo thanh trượt nhiệt độ lên **8.5°C** (vượt trần 4.0°C).
3. Hệ thống tự động:
   * Chuyển thẻ buồng A1 trên giao diện web sang **Màu đỏ (Nguy hiểm)**.
   * Còi/chuông báo động trên trình duyệt web kêu lên.
   * **Telegram bot** tự động bắn thông báo cảnh báo khẩn cấp về điện thoại quản lý kho!
