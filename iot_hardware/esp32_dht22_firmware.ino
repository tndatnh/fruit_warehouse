/*
 * ĐỒ ÁN TỐT NGHIỆP: HỆ THỐNG GIÁM SÁT KHO TRÁI CÂY IOT TÍCH HỢP AI
 * Sinh viên thực hiện: Nguyễn Hoàng Tiến Đạt - MSSV: 1150080011
 * Firmware: ESP32 + 3 Cảm biến DHT22 (A1 - GPIO 15, B1 - GPIO 16, C1 - GPIO 17)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include "DHTesp.h"

// 1. Cấu hình WiFi ảo Wokwi
const char* ssid = "Wokwi-GUEST";
const char* password = "";

// 2. URL Tunnel chuẩn HTTP (Không bị nghẽn SSL TLS 1.3 trên Wokwi)
const char* serverUrl = "http://tiendat-fruit-iot.loca.lt/iot/api/telemetry/";
const char* iotSecretKey = "fruitfresh-iot-secret-2026";

// 3. Khai báo 3 chân cảm biến
const int PIN_DHT_A = 15; // Buồng A1: Kho Ôn Đới (0 - 4°C, 85 - 95%)
const int PIN_DHT_B = 16; // Buồng B1: Kho Mát Nhiệt Đới (10 - 15°C, 80 - 92%)
const int PIN_DHT_C = 17; // Buồng C1: Kho Thoáng Khô (18 - 25°C, 60 - 75%)

DHTesp dhtA;
DHTesp dhtB;
DHTesp dhtC;

void sendTelemetry(const char* sensorCode, float temp, float hum) {
  if (isnan(temp) || isnan(hum)) {
    Serial.printf("❌ [%s] Lỗi: Chưa cắm cảm biến ở chân GPIO tương ứng!\n", sensorCode);
    return;
  }

  Serial.printf("\n📡 Đang gửi dữ liệu [%s]: Nhiệt độ = %.1f°C | Độ ẩm = %.1f%%\n", sensorCode, temp, hum);

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(serverUrl);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-IoT-Secret-Key", iotSecretKey);
    http.addHeader("bypass-tunnel-reminder", "true");

    String jsonPayload = "{";
    jsonPayload += "\"sensor_code\":\"" + String(sensorCode) + "\",";
    jsonPayload += "\"temperature\":" + String(temp, 2) + ",";
    jsonPayload += "\"humidity\":" + String(hum, 2);
    jsonPayload += "}";

    int httpCode = http.POST(jsonPayload);
    if (httpCode > 0) {
      Serial.printf("   ✅ [Server Phản hồi] HTTP %d: %s\n", httpCode, http.getString().c_str());
    } else {
      Serial.printf("   ❌ [Lỗi HTTP] Mã: %d (%s)\n", httpCode, http.errorToString(httpCode).c_str());
    }
    http.end();
  } else {
    Serial.println("   ⚠️ WiFi chưa kết nối!");
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=======================================================");
  Serial.println("  HỆ THỐNG GIÁM SÁT KHO LẠNH 3 BUỒNG (A1 - B1 - C1)");
  Serial.println("=======================================================");

  // Khởi động 3 cảm biến
  dhtA.setup(PIN_DHT_A, DHTesp::DHT22);
  dhtB.setup(PIN_DHT_B, DHTesp::DHT22);
  dhtC.setup(PIN_DHT_C, DHTesp::DHT22);
  Serial.println("✓ Đã cấu hình 3 cảm biến tại chân GPIO 15, 16, 17.");

  // Kết nối WiFi Wokwi-GUEST
  Serial.print("📶 Đang kết nối Wokwi-GUEST");
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
  }
  Serial.println("\n✓ Đã kết nối WiFi! IP: " + WiFi.localIP().toString());
}

void loop() {
  Serial.println("\n----------------- BẮT ĐẦU CHU KỲ GỬI 3 BUỒNG -----------------");

  // 1. Buồng A1
  TempAndHumidity dataA = dhtA.getTempAndHumidity();
  sendTelemetry("DHT22_ZONE_A1", dataA.temperature, dataA.humidity);
  delay(1500);

  // 2. Buồng B1
  TempAndHumidity dataB = dhtB.getTempAndHumidity();
  sendTelemetry("DHT22_ZONE_B1", dataB.temperature, dataB.humidity);
  delay(1500);

  // 3. Buồng C1
  TempAndHumidity dataC = dhtC.getTempAndHumidity();
  sendTelemetry("DHT22_ZONE_C1", dataC.temperature, dataC.humidity);

  // Chờ 8 giây cho chu kỳ tiếp theo
  delay(8000);
}
