// TapAid bracelet firmware · course final version
// Board:   LilyGO TTGO T-Call ESP32 + SIM800L (Arduino IDE: "ESP32 Dev Module")
// Sensors: MAX30102 (heart rate + SpO2) and MPU6050 (accelerometer), both on I2C SDA 21 / SCL 22
//          (same bus as the board's IP5306 power chip: addresses 0x57, 0x68 and 0x75 do not clash)
// Extras:  SOS button GPIO 32 -> GND, vibration motor via NPN on GPIO 33, LED GPIO 13 (on board)
// Libraries (Library Manager): TinyGSM, Adafruit MPU6050, SparkFun MAX3010x Pulse and Proximity Sensor Library
//
// Life-safety path runs on the bracelet only (design ADR-004):
//   alert -> vibrate, 30 s cancel window -> SMS to family -> call family -> THEN report to TapAid Core.
// Reporting uses Wi-Fi + HTTPS, because the SIM800L cannot do modern TLS. The cloud agent never delays the SMS.

#define TINY_GSM_MODEM_SIM800
#define TINY_GSM_RX_BUFFER 1024
#include <TinyGsmClient.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Adafruit_MPU6050.h>
#include "MAX30105.h"
#include "heartRate.h"
#include "spo2_algorithm.h"
#include "secrets.h"            // copy secrets.example.h -> secrets.h

// ---------- TTGO T-Call pins ----------
#define MODEM_RST       5
#define MODEM_PWKEY     4
#define MODEM_POWER_ON  23
#define MODEM_TX        27
#define MODEM_RX        26
#define I2C_SDA         21
#define I2C_SCL         22
#define PIN_BUTTON      32
#define PIN_VIBRO       33
#define PIN_LED         13
#define IP5306_ADDR     0x75

// ---------- thresholds (same as the server's rules) ----------
const unsigned long CANCEL_WINDOW_MS = 30000;
const int HR_HIGH = 130, HR_LOW = 45, SPO2_LOW = 90, BATTERY_LOW = 25;
const unsigned long HR_SUSTAIN_MS = 30000;      // abnormal heart rate must last 30 s
const unsigned long STATUS_EVERY_MS = 15UL * 60 * 1000;

#define SerialAT Serial1
TinyGsm modem(SerialAT);
Adafruit_MPU6050 mpu;
MAX30105 max3010x;

// heart rate (beat detection) and SpO2 (Maxim algorithm on 100 samples)
const byte RATE_SIZE = 4; byte rates[RATE_SIZE]; byte rateSpot = 0; long lastBeat = 0; int beatAvg = 0;
uint32_t irBuf[100], redBuf[100]; int bufLen = 0; int32_t spo2 = 0; int8_t spo2Valid = 0;
int lastSpo2 = 0;

// fall state machine
enum FallState { NORMAL, FREEFALL, IMPACT };
FallState fallState = NORMAL; unsigned long fallT = 0;

unsigned long hrBadSince = 0, spo2BadSince = 0, lastStatus = 0;
bool batteryWarned = false;

// ---------- small helpers ----------
void vibrate(int ms) { digitalWrite(PIN_VIBRO, HIGH); delay(ms); digitalWrite(PIN_VIBRO, LOW); }

int batteryPercent() {                       // IP5306 register 0x78: 4 LED levels
  Wire.beginTransmission(IP5306_ADDR); Wire.write(0x78);
  if (Wire.endTransmission(false) != 0) return -1;
  Wire.requestFrom(IP5306_ADDR, 1);
  if (!Wire.available()) return -1;
  switch (Wire.read() & 0xF0) { case 0x00: return 100; case 0x80: return 75; case 0xC0: return 50; case 0xE0: return 25; default: return 0; }
}

void keepPowerBoostOn() {                    // without this the IP5306 cuts power at low current draw
  Wire.beginTransmission(IP5306_ADDR); Wire.write(0x00); Wire.write(0x37); Wire.endTransmission();
}

float accelG() {
  sensors_event_t a, g, t; mpu.getEvent(&a, &g, &t);
  return sqrt(a.acceleration.x * a.acceleration.x + a.acceleration.y * a.acceleration.y +
              a.acceleration.z * a.acceleration.z) / 9.81;
}

// "moving" or "still": spread of acceleration over 3 seconds
const char* activityNow() {
  float minG = 9, maxG = 0;
  for (int i = 0; i < 60; i++) { float m = accelG(); minG = min(minG, m); maxG = max(maxG, m); delay(50); }
  return (maxG - minG) > 0.25 ? "moving" : "still";
}

// ---------- modem: SMS + call ----------
void modemOn() {
  pinMode(MODEM_PWKEY, OUTPUT); pinMode(MODEM_RST, OUTPUT); pinMode(MODEM_POWER_ON, OUTPUT);
  digitalWrite(MODEM_PWKEY, LOW); digitalWrite(MODEM_RST, HIGH); digitalWrite(MODEM_POWER_ON, HIGH);
  SerialAT.begin(115200, SERIAL_8N1, MODEM_RX, MODEM_TX);
  delay(3000);
  modem.restart();
}

void smsAndCall(const char* text) {
  bool ok = modem.sendSMS(FAMILY_NUMBER, text);         // 1. SMS first, it must never wait for anything
  Serial.printf("SMS %s: %s\n", ok ? "sent" : "FAILED", text);
  modem.callNumber(FAMILY_NUMBER);                        // 2. then call the family
  Serial.println("Calling family...");
}

// ---------- cloud report (Wi-Fi + HTTPS) ----------
bool sendEvent(const char* type, const char* activity) {
  if (WiFi.status() != WL_CONNECTED) { WiFi.reconnect(); delay(3000); }
  if (WiFi.status() != WL_CONNECTED) { Serial.println("No Wi-Fi: report skipped (SMS already sent)"); return false; }
  WiFiClientSecure tls;
  tls.setInsecure();   // prototype only: pin the server's root certificate before real use
  HTTPClient http;
  http.setTimeout(8000);
  http.begin(tls, SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  char body[220];
  int b = batteryPercent();
  snprintf(body, sizeof(body),
           "{\"device_id\":\"%s\",\"type\":\"%s\",\"bpm\":%d,\"spo2\":%s,\"battery\":%s,\"activity\":\"%s\"}",
           DEVICE_ID, type, beatAvg, lastSpo2 ? String(lastSpo2).c_str() : "null",
           b >= 0 ? String(b).c_str() : "null", activity);
  int code = http.POST(body);
  Serial.printf("POST %s -> %d\n", type, code);
  http.end();
  return code == 200;
}

// ---------- alert flow ----------
bool waitForCancel() {                       // short press during the window = false alarm
  unsigned long t0 = millis();
  while (millis() - t0 < CANCEL_WINDOW_MS) {
    digitalWrite(PIN_VIBRO, (millis() / 1000) % 2 == 0);
    if (digitalRead(PIN_BUTTON) == LOW) { digitalWrite(PIN_VIBRO, LOW); delay(400); return true; }
    delay(20);
  }
  digitalWrite(PIN_VIBRO, LOW);
  return false;
}

void raiseAlert(const char* type) {
  Serial.printf("ALERT: %s\n", type);
  digitalWrite(PIN_LED, HIGH);
  bool isFall = strcmp(type, "fall") == 0;
  if ((isFall || strcmp(type, "sos") == 0) && waitForCancel()) {
    Serial.println("Cancelled by wearer");
    if (isFall) sendEvent("fall_cancelled", "moving");
    digitalWrite(PIN_LED, LOW);
    return;
  }
  const char* activity = activityNow();
  char msg[160];
  snprintf(msg, sizeof(msg), "TapAid %s: %s. Heart rate %d BPM, SpO2 %d%%. Wearer is %s. Please call now.",
           DEVICE_ID, type, beatAvg, lastSpo2, activity);
  smsAndCall(msg);
  sendEvent(type, activity);                 // 3. only now tell TapAid Core (the agent triages it there)
  vibrate(300); delay(200); vibrate(300);
  digitalWrite(PIN_LED, LOW);
}

// ---------- sensors ----------
void readPulseOx() {
  max3010x.check();
  while (max3010x.available()) {
    uint32_t ir = max3010x.getFIFOIR(), red = max3010x.getFIFORed();
    max3010x.nextSample();
    if (ir < 50000) { beatAvg = 0; bufLen = 0; lastSpo2 = 0; continue; }   // not on the skin
    if (checkForBeat(ir)) {
      long delta = millis() - lastBeat; lastBeat = millis();
      float bpm = 60 / (delta / 1000.0);
      if (bpm > 30 && bpm < 220) {
        rates[rateSpot++] = (byte)bpm; rateSpot %= RATE_SIZE;
        int sum = 0; for (byte x = 0; x < RATE_SIZE; x++) sum += rates[x];
        beatAvg = sum / RATE_SIZE;
      }
    }
    irBuf[bufLen] = ir; redBuf[bufLen] = red; bufLen++;
    if (bufLen == 100) {                     // every 100 samples (4 s at 25 Hz): new SpO2 value
      int32_t hrAlgo; int8_t hrValid;
      maxim_heart_rate_and_oxygen_saturation(irBuf, 100, redBuf, &spo2, &spo2Valid, &hrAlgo, &hrValid);
      if (spo2Valid && spo2 > 50 && spo2 <= 100) lastSpo2 = spo2;
      bufLen = 0;
    }
  }
}

void checkFall() {
  float mag = accelG();
  unsigned long now = millis();
  switch (fallState) {
    case NORMAL:   if (mag < 0.4) { fallState = FREEFALL; fallT = now; } break;          // falling
    case FREEFALL: if (mag > 2.5) { fallState = IMPACT; fallT = now; }                  // hit the ground
                   else if (now - fallT > 1000) fallState = NORMAL; break;
    case IMPACT:   if (now - fallT > 2000) {                                              // still 2 s later?
                     if (fabs(mag - 1.0) < 0.15) raiseAlert("fall");
                     fallState = NORMAL;
                   } break;
  }
}

void checkVitals() {
  unsigned long now = millis();
  bool hrBad = beatAvg > 0 && (beatAvg > HR_HIGH || beatAvg < HR_LOW);
  if (!hrBad) hrBadSince = 0; else if (!hrBadSince) hrBadSince = now;
  if (hrBadSince && now - hrBadSince > HR_SUSTAIN_MS) { raiseAlert(beatAvg > HR_HIGH ? "hr_high" : "hr_low"); hrBadSince = 0; }

  bool spo2Bad = lastSpo2 > 0 && lastSpo2 < SPO2_LOW;
  if (!spo2Bad) spo2BadSince = 0; else if (!spo2BadSince) spo2BadSince = now;
  if (spo2BadSince && now - spo2BadSince > HR_SUSTAIN_MS) { raiseAlert("spo2_low"); spo2BadSince = 0; }
}

void checkButton() {                          // hold 3 s = SOS
  if (digitalRead(PIN_BUTTON) != LOW) return;
  unsigned long t0 = millis();
  while (digitalRead(PIN_BUTTON) == LOW) {
    if (millis() - t0 > 3000) { vibrate(200); raiseAlert("sos"); return; }
    delay(10);
  }
}

void checkBatteryAndStatus() {
  int b = batteryPercent();
  if (b >= 0 && b <= BATTERY_LOW && !batteryWarned) { batteryWarned = true; sendEvent("battery_low", "still"); }
  if (b >= 50) batteryWarned = false;
  if (millis() - lastStatus > STATUS_EVERY_MS || lastStatus == 0) { lastStatus = millis(); sendEvent("status", activityNow()); }
}

// ---------- setup / loop ----------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUTTON, INPUT_PULLUP); pinMode(PIN_VIBRO, OUTPUT); pinMode(PIN_LED, OUTPUT);
  Wire.begin(I2C_SDA, I2C_SCL);
  keepPowerBoostOn();

  if (!mpu.begin()) Serial.println("MPU6050 not found: check SDA 21 / SCL 22 and 3.3 V");
  mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

  if (!max3010x.begin(Wire, I2C_SPEED_FAST)) Serial.println("MAX30102 not found");
  // LED power 0x1F, 4-sample average, Red+IR mode, 100 Hz / 4 = 25 Hz effective, pulse 411, range 4096
  max3010x.setup(0x1F, 4, 2, 100, 411, 4096);

  modemOn();
  Serial.print("Waiting for network...");
  Serial.println(modem.waitForNetwork(60000L) ? " OK" : " FAIL (check SIM, antenna, 2G coverage)");

  WiFi.begin(WIFI_NAME, WIFI_PASS);
  for (int i = 0; i < 20 && WiFi.status() != WL_CONNECTED; i++) delay(500);
  Serial.println(WiFi.status() == WL_CONNECTED ? "Wi-Fi connected" : "Wi-Fi not connected (alerts still go by SMS)");

  vibrate(150);
  Serial.println("TapAid ready");
}

void loop() {
  readPulseOx();
  checkFall();
  checkButton();
  checkVitals();
  checkBatteryAndStatus();
  static unsigned long lastPrint = 0;
  if (millis() - lastPrint > 2000) { lastPrint = millis(); Serial.printf("BPM %d | SpO2 %d | battery %d%%\n", beatAvg, lastSpo2, batteryPercent()); }
}
