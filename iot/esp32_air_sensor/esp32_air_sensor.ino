// BreatheSmart AI - ESP32 indoor air sensor
// Hardware: ESP32 DevKit + PMS5003 (PM2.5/PM10, UART) + MH-Z19B (CO2, UART) + DHT22 (temp/humidity)
// Wiring:  PMS5003 TX -> GPIO16 (RX2)   MH-Z19B TX -> GPIO26, RX -> GPIO27   DHT22 data -> GPIO4
// Libraries: PMS Library (fu-hsi), MHZ19 (WifWaf), DHT sensor library (Adafruit), ArduinoJson
// Posts JSON to the backend: POST http://<server>:8000/api/iot/readings every 30 s.

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <PMS.h>
#include <MHZ19.h>
#include <DHT.h>

const char* WIFI_SSID = "YOUR_WIFI";
const char* WIFI_PASS = "YOUR_PASSWORD";
const char* SERVER    = "http://192.168.1.10:8000/api/iot/readings";  // your laptop's IP
const char* ROOM      = "Living room";
const char* DEVICE_ID = "esp32-living";

HardwareSerial pmsSerial(2);
HardwareSerial co2Serial(1);
PMS pms(pmsSerial);
PMS::DATA pmsData;
MHZ19 mhz;
DHT dht(4, DHT22);

void setup() {
  Serial.begin(115200);
  pmsSerial.begin(9600, SERIAL_8N1, 16, 17);
  co2Serial.begin(9600, SERIAL_8N1, 26, 27);
  mhz.begin(co2Serial);
  mhz.autoCalibration(false);
  dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\nWiFi connected");
}

void loop() {
  float pm25 = NAN, pm10 = NAN;
  pms.requestRead();
  if (pms.readUntil(pmsData, 2000)) { pm25 = pmsData.PM_AE_UG_2_5; pm10 = pmsData.PM_AE_UG_10_0; }
  int co2 = mhz.getCO2();
  float t = dht.readTemperature();
  float h = dht.readHumidity();

  StaticJsonDocument<256> doc;
  doc["device"] = DEVICE_ID; doc["room"] = ROOM;
  doc["pm25"] = pm25; doc["pm10"] = pm10; doc["co2"] = co2; doc["temp"] = t; doc["humidity"] = h;
  String body; serializeJson(doc, body);

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(SERVER);
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(body);
    Serial.printf("POST %d %s\n", code, body.c_str());
    http.end();
  }
  delay(30000);
}
