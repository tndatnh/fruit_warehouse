/*
 * ĐỒ ÁN TỐT NGHIỆP: HỆ THỐNG GIÁM SÁT KHO TRÁI CÂY IOT TÍCH HỢP AI
 * Sinh viên thực hiện: Nguyễn Hoàng Tiến Đạt - MSSV: 1150080011
 * Firmware cho THIẾT BỊ THẬT: 1x ESP32 + 1x DHT22 (GPIO 15)
 *
 * HƯỚNG DẪN ĐẤU NỐI DÂY (1 ESP32 + 1 DHT22):
 * - Chân VCC (+) của DHT22  ---> Chân 3V3 trên ESP32
 * - Chân GND (-) của DHT22  ---> Chân GND trên ESP32
 * - Chân DATA (OUT/SDA)     ---> Chân GPIO 15 (ký hiệu D15 hoặc G15) trên ESP32
 * (Lưu ý: Nếu dùng DHT22 loại 4 chân trần chưa có mạch, gắn thêm điện trở 10kΩ giữa VCC và DATA)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include "DHTesp.h"

// 1. Cấu hình WiFi thật (Nhà bạn hoặc Phát WiFi từ điện thoại 2.4GHz)
// LƯU Ý: ESP32 chỉ hỗ trợ WiFi băng tần 2.4GHz (không bắt được WiFi 5GHz)
const char* ssid = "Huy";
const char* password = "13100803";

// 2. Địa chỉ Server Django nhận dữ liệu:
// - Cách 1 (Khuyên dùng khi cùng WiFi): Dùng IP LAN máy tính (xem bằng lệnh 'ipconfig' trên Windows)
//   Ví dụ: "http://192.168.1.15:8000/iot/api/telemetry/"
// - Cách 2 (Khác mạng / Public): Dùng link Tunnel (Cloudflare / Ngrok / LocalTunnel)
const char* serverUrl = "http://192.168.1.14:8000/iot/api/telemetry/";
const char* iotSecretKey = "fruitfresh-iot-secret-2026";

// 3. Khai báo chân GPIO nối cảm biến DHT22 và Mã cảm biến trong DB
const int PIN_DHT22 = 15; // Nối vào chân D15 / GPIO15 trên ESP32
const char* SENSOR_CODE = "DHT22_ZONE_A1"; // Buồng A1: Kho Lạnh Ôn Đới (0 - 4°C)

DHTesp dht;

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("📶 Đang kết nối WiFi: ");
  Serial.println(ssid);
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);

  int retry = 0;
  while (WiFi.status() != WL_CONNECTED && retry < 30) {
    delay(500);
    Serial.print(".");
    retry++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✅ Đã kết nối WiFi! IP ESP32: " + WiFi.localIP().toString());
  } else {
    Serial.println("\n❌ Kết nối WiFi thất bại! Vui lòng kiểm tra tên WiFi (2.4GHz) và mật khẩu.");
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=======================================================");
  Serial.println("  ESP32 + DHT22 THỰC TẾ - GIÁM SÁT KHO LẠNH FRUITFRESH");
  Serial.println("=======================================================");

  // Khởi động cảm biến DHT22
  dht.setup(PIN_DHT22, DHTesp::DHT22);
  Serial.printf("✓ Đã khởi tạo DHT22 tại GPIO %d (Mã: %s)\n", PIN_DHT22, SENSOR_CODE);

  connectWiFi();
}

void loop() {
  // Tự động kết nối lại nếu mất WiFi
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  // Đọc nhiệt độ & độ ẩm từ DHT22 thật
  TempAndHumidity data = dht.getTempAndHumidity();

  if (isnan(data.temperature) || isnan(data.humidity)) {
    Serial.println("❌ Lỗi đọc DHT22! Kiểm tra lại dây VCC (3V3), GND và DATA (GPIO 15).");
  } else {
    Serial.printf("\n📡 [%s] Đo được: Nhiệt độ = %.2f°C | Độ ẩm = %.2f%%\n",
                  SENSOR_CODE, data.temperature, data.humidity);

    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.begin(serverUrl);
      http.setTimeout(10000);
      http.addHeader("Content-Type", "application/json");
      http.addHeader("X-IoT-Secret-Key", iotSecretKey);
      http.addHeader("bypass-tunnel-reminder", "true");

      String jsonPayload = "{";
      jsonPayload += "\"sensor_code\":\"" + String(SENSOR_CODE) + "\",";
      jsonPayload += "\"temperature\":" + String(data.temperature, 2) + ",";
      jsonPayload += "\"humidity\":" + String(data.humidity, 2);
      jsonPayload += "}";

      int httpCode = http.POST(jsonPayload);
      if (httpCode > 0) {
        Serial.printf("   ✅ [Server HTTP %d]: %s\n", httpCode, http.getString().c_str());
      } else {
        Serial.printf("   ❌ [Lỗi gửi HTTP] Mã: %d (%s)\n", httpCode, http.errorToString(httpCode).c_str());
      }
      http.end();
    }
  }

  // DHT22 cần tối thiểu 2 giây giữa mỗi lần đọc; gửi mỗi 5 giây để theo dõi mượt mà
  delay(5000);
}
