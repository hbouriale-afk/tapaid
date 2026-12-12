// TapAid · standalone test: MPU6050 (accelerometer + gyroscope) fall detection on the LilyGO TTGO ESP32
// Board:    LilyGO TTGO T-Call ESP32 (Arduino IDE: "ESP32 Dev Module"). Works on any ESP32.
// Library:  Adafruit MPU6050 (Library Manager; it also installs Adafruit Unified Sensor + BusIO)
// Wiring:   MPU6050 VCC -> 3V3 · GND -> GND · SDA -> GPIO 21 · SCL -> GPIO 22
// Optional: LED on GPIO 13 (on-board on the T-Call) lights for 5 s when a fall is detected
// Use:      Serial Monitor at 115200. Hold the board, drop it onto a cushion/bed and leave it still.
//
// Fall = 1) free fall (total acceleration < 0.4 g)
//        2) then impact within 1 s (> 2.5 g) or a fast rotation (> 200 deg/s, from the gyroscope)
//        3) then lying still for 2 s (about 1 g, rotation < 20 deg/s)
#include <Wire.h>
#include <Adafruit_MPU6050.h>

#define I2C_SDA 21
#define I2C_SCL 22
#define PIN_LED 13

const float FREEFALL_G = 0.4, IMPACT_G = 2.5, ROTATION_DPS = 200, STILL_DPS = 20;

Adafruit_MPU6050 mpu;
enum State { NORMAL, FREEFALL, IMPACT };
State state = NORMAL;
unsigned long stateT = 0, ledOffAt = 0, lastPrint = 0;
float peakG = 0, peakDps = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  Wire.begin(I2C_SDA, I2C_SCL);
  while (!mpu.begin()) {
    Serial.println("MPU6050 not found: check VCC 3V3, GND, SDA 21, SCL 22");
    delay(1000);
  }
  mpu.setAccelerometerRange(MPU6050_RANGE_8_G);   // impacts can exceed 4 g
  mpu.setGyroRange(MPU6050_RANGE_500_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  Serial.println("MPU6050 OK. Drop test ready.");
}

void loop() {
  sensors_event_t a, g, t;
  mpu.getEvent(&a, &g, &t);
  float accG = sqrt(a.acceleration.x * a.acceleration.x + a.acceleration.y * a.acceleration.y +
                    a.acceleration.z * a.acceleration.z) / 9.81;                       // 1.0 when still
  float dps = sqrt(g.gyro.x * g.gyro.x + g.gyro.y * g.gyro.y + g.gyro.z * g.gyro.z) * 57.2958;  // rad/s -> deg/s
  unsigned long now = millis();

  switch (state) {
    case NORMAL:
      if (accG < FREEFALL_G) { state = FREEFALL; stateT = now; peakG = 0; peakDps = 0; Serial.println("-> free fall"); }
      break;
    case FREEFALL:
      peakG = max(peakG, accG); peakDps = max(peakDps, dps);
      if (accG > IMPACT_G || dps > ROTATION_DPS) { state = IMPACT; stateT = now; Serial.printf("-> impact %.1f g, %.0f deg/s\n", accG, dps); }
      else if (now - stateT > 1000) { state = NORMAL; Serial.println("   no impact, ignored"); }
      break;
    case IMPACT:
      peakG = max(peakG, accG); peakDps = max(peakDps, dps);
      if (now - stateT > 2000) {
        if (fabs(accG - 1.0) < 0.15 && dps < STILL_DPS) {
          Serial.printf("*** FALL DETECTED *** peak %.1f g, peak rotation %.0f deg/s, now still\n", peakG, peakDps);
          digitalWrite(PIN_LED, HIGH); ledOffAt = now + 5000;
        } else {
          Serial.println("   moving after impact: not a fall");
        }
        state = NORMAL;
      }
      break;
  }

  if (ledOffAt && now > ledOffAt) { digitalWrite(PIN_LED, LOW); ledOffAt = 0; }
  if (now - lastPrint > 500 && state == NORMAL) {         // live values twice a second
    lastPrint = now;
    Serial.printf("acc %.2f g | gyro %6.1f deg/s | ax %.1f ay %.1f az %.1f m/s2\n",
                  accG, dps, a.acceleration.x, a.acceleration.y, a.acceleration.z);
  }
  delay(10);   // ~100 readings per second
}
