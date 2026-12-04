// Highway Bridge Flood Early-Warning System (ESP32 Wokwi simulation)
// Stand-ins: Wi-Fi + MQTT for the A7670C 4G modem (Wokwi has no cellular part), HC-SR04 for the
// JSN-SR04T ultrasonic, servos for the drop-arm barriers (solenoid latch in the field), LEDs for the
// amber/red LED beacons, SSD1306 OLED for the CAUTION/CLOSED sign. The buzzer is a demo cue only:
// the field unit has no hooter. In the field the latch releases 2 min after the red beacons start;
// at the demo speed (1 sample = 15 min) that delay is shorter than one step, so it is not modelled.
// Two state machines run every sample: FULL (what the server computes with the upstream gauge)
// and LOCAL (bridge sensor only). Outputs follow max(local, remote): Variant D.
// Serial log columns: index,timestamp_utc,state,health,b_eff_mm  <- FULL logic, for parity with
//                     results/expected_states.csv;  then final_state,local_state,mode.
// Barrier latch: once closed, the barrier stays closed until the state is below L3 AND an
// authorised person presses reset (design choice: no automatic reopening).

#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>

#include "config.h"
#include "replay_data.h"
#include "flood_logic.h"

// Pin definitions
#define PIN_TRIG        5
#define PIN_ECHO        18
#define PIN_LED_L1      12
#define PIN_LED_L2      14
#define PIN_LED_L3_A    27   // Bridge end 1 red strobe
#define PIN_LED_L3_B    26   // Bridge end 2 red strobe
#define PIN_BUZZER      25
#define PIN_SERVO_A     13   // Barrier 1
#define PIN_SERVO_B     32   // Barrier 2
#define PIN_SW_MODE     33   // HIGH = REPLAY real flood data, LOW = LIVE HC-SR04 slider
#define PIN_SW_NET      34   // HIGH = NET OK (full), LOW = NET DOWN (Variant D local-only)
#define PIN_BTN_RESET   4    // Manual authorised barrier reset button (INPUT_PULLUP)

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

Servo barrierA;
Servo barrierB;

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* MQTT_BROKER = "broker.hivemq.com";
const int   MQTT_PORT = 1883;

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

AlertState g_local_state;
AlertState g_full_state;

int g_idx = 0;
bool g_barrier_latched = false;
unsigned long g_last_step_ms = 0;
const unsigned long STEP_INTERVAL_MS = 180;  // Fast simulated 15-min replay step

// Returns stage mm, RAW_BELOW_RANGE if there is no echo within range (low water).
// (On the real UART sensor, missing frames would return RAW_NO_DATA -> SILENT.)
int32_t readLiveUltrasonicStageMm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  long dur = pulseIn(PIN_ECHO, HIGH, 30000);
  if (dur <= 0) return RAW_BELOW_RANGE;
  int32_t dist_mm = (int32_t)((dur * 343L) / 2000L);   // 343 m/s; real node compensates with DS18B20
  if (dist_mm > CFG_SENSOR_MAX_RANGE_MM) return RAW_BELOW_RANGE;
  // Wokwi's simulated echo is noise-free, so an untouched slider repeats the same mm value and the
  // logic would (correctly) flag STUCK after 12 samples. A real JSN-SR04T jitters by a few mm, so
  // add +/-3 mm of dither here (LIVE mode only; the replay data already carries 4 mm sensor noise).
  dist_mm += (int32_t)(esp_random() % 7) - 3;
  return CFG_SENSOR_FACE_MM - dist_mm;                  // sensor face is CFG_SENSOR_FACE_MM above datum
}

void ensureMqtt(bool net_ok) {
  if (!net_ok) return;
  if (WiFi.status() != WL_CONNECTED) return;
  if (!mqtt.connected()) {
    mqtt.connect("wharfe-bridge-esp32-demo");
  }
  mqtt.loop();
}

void publishTelemetry(bool net_ok, const char* ts, const StepResult& res, int final_state) {
  if (!net_ok || !mqtt.connected()) return;
  char buf[48];
  snprintf(buf, sizeof(buf), "%d", final_state);
  mqtt.publish("flood/bridge/state", buf, true);
  snprintf(buf, sizeof(buf), "%.3f", res.b_eff_mm / 1000.0f);
  mqtt.publish("flood/bridge/level", buf);
  mqtt.publish("flood/bridge/fault", health_name(res.health));
  if (g_idx % 4 == 0) {
    mqtt.publish("flood/bridge/heartbeat", ts);
  }
}

void driveOutputs(int final_state, const StepResult& res, const char* ts, bool replay_mode, bool net_ok) {
  if (final_state == 3) {
    g_barrier_latched = true;
  }
  // Authorised reset button clears latch once state has dropped below L3
  if (digitalRead(PIN_BTN_RESET) == LOW && final_state < 3) {
    g_barrier_latched = false;
  }

  digitalWrite(PIN_LED_L1, final_state == 1 ? HIGH : LOW);
  digitalWrite(PIN_LED_L2, final_state == 2 ? HIGH : LOW);
  bool red_on = (final_state == 3) || g_barrier_latched;
  digitalWrite(PIN_LED_L3_A, red_on ? HIGH : LOW);
  digitalWrite(PIN_LED_L3_B, red_on ? HIGH : LOW);
  digitalWrite(PIN_BUZZER, (final_state == 3) ? HIGH : LOW);

  int angle = red_on ? 90 : 0;
  barrierA.write(angle);
  barrierB.write(angle);

  display.clearDisplay();
  display.setTextSize(2);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  if (red_on)           display.println("CLOSED");
  else if (final_state == 2) display.println("CAUTION");
  else if (final_state == 1) display.println("WATCH");
  else                  display.println("NORMAL");

  display.setTextSize(1);
  display.setCursor(0, 22);
  display.print("Stage: ");
  display.print(res.b_eff_mm / 1000.0f, 2);
  display.print("m  L");
  display.println(final_state);

  display.print("Sensor: ");
  display.print(health_name(res.health));
  display.println(res.up_down ? " UP:DOWN" : "");

  display.print(replay_mode ? "REPLAY " : "LIVE   ");
  display.println(net_ok ? "NET:OK" : "NET:DOWN(D)");

  display.println(ts);
  display.display();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_L1, OUTPUT);
  pinMode(PIN_LED_L2, OUTPUT);
  pinMode(PIN_LED_L3_A, OUTPUT);
  pinMode(PIN_LED_L3_B, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_SW_MODE, INPUT_PULLUP);
  pinMode(PIN_SW_NET, INPUT_PULLUP);
  pinMode(PIN_BTN_RESET, INPUT_PULLUP);

  barrierA.attach(PIN_SERVO_A);
  barrierB.attach(PIN_SERVO_B);
  barrierA.write(0);
  barrierB.write(0);

  Wire.begin(21, 22);
  display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println("Wharfe Flood EWS");
  display.println("Connecting WiFi...");
  display.display();

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 4000) {
    delay(100);
  }
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);

  Serial.println("index,timestamp_utc,state,health,b_eff_mm,final_state,local_state,mode");
}

void loop() {
  if (millis() - g_last_step_ms < STEP_INTERVAL_MS) return;
  g_last_step_ms = millis();

  bool replay_mode = (digitalRead(PIN_SW_MODE) == HIGH);
  bool net_ok      = (digitalRead(PIN_SW_NET) == HIGH);

  ensureMqtt(net_ok);

  if (replay_mode) {
    if (g_idx >= REPLAY_LEN) {
      g_idx = 0;  // Loop replay windows
    }
    if (pgm_read_byte(&replay_reset[g_idx]) == 1) {
      g_local_state.reset();
      g_full_state.reset();
      g_barrier_latched = false;
    }
    int16_t rb = (int16_t)pgm_read_word(&replay_bridge_mm[g_idx]);
    int16_t ru = (int16_t)pgm_read_word(&replay_upstream_mm[g_idx]);
    int16_t r6 = (int16_t)pgm_read_word(&replay_rain6_tenth_mm[g_idx]);
    const char* ts = replay_ts[g_idx];

    // Variant D dual-path: local fallback ALWAYS runs on bridge ESP32
    StepResult local_res = step_alert_logic(g_local_state, rb, -1, 0, false);
    StepResult full_res  = step_alert_logic(g_full_state, rb, ru, r6, true);

    int remote_state = net_ok ? full_res.state : 0;
    int final_state  = (local_res.state > remote_state) ? local_res.state : remote_state;
    const StepResult& active_res = net_ok ? full_res : local_res;

    driveOutputs(final_state, active_res, ts, true, net_ok);
    publishTelemetry(net_ok, ts, active_res, final_state);

    Serial.printf("%d,%s,%d,%s,%d,%d,%d,%s\n",
                  g_idx, ts, full_res.state, health_name(full_res.health), full_res.b_eff_mm,
                  final_state, local_res.state, net_ok ? "NET_OK" : "NET_DOWN_LOCAL_ONLY");
    g_idx++;
  } else {
    int32_t rb = readLiveUltrasonicStageMm();
    StepResult local_res = step_alert_logic(g_local_state, rb, -1, 0, false);
    driveOutputs(local_res.state, local_res, "LIVE_SLIDER", false, net_ok);
    publishTelemetry(net_ok, "LIVE_SLIDER", local_res, local_res.state);
    Serial.printf("LIVE,LIVE_SLIDER,%d,%s,%d,%d,%d,LIVE\n",
                  local_res.state, health_name(local_res.health), local_res.b_eff_mm,
                  local_res.state, local_res.state);
  }
}
