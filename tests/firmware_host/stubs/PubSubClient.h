#pragma once
#include "Arduino.h"
#include "WiFi.h"
#include <string>
#include <vector>
#include <utility>
// Faux client MQTT : enregistre les publications et permet d'injecter des messages reçus.
typedef uint8_t byte;
struct WiFiClient {};
inline std::vector<std::pair<std::string, std::string>> g_mqtt_pub;   // (sujet, message)
inline std::vector<std::string> g_mqtt_sub;
inline bool g_mqtt_up = true;
struct PubSubClient {
  void (*cb)(char*, byte*, unsigned int) = nullptr;
  bool up = false;
  PubSubClient(WiFiClient&) {}
  void setServer(const char*, int) {}
  void setCallback(void (*c)(char*, byte*, unsigned int)) { cb = c; }
  void setBufferSize(int) {}
  bool connected() { return up && g_mqtt_up; }
  bool connect(const char*, const char*, int, bool, const char*) { up = g_mqtt_up; return up; }
  bool publish(const char* t, const char* m, bool = false) { g_mqtt_pub.push_back({t, m}); return true; }
  bool subscribe(const char* t, int = 0) { g_mqtt_sub.push_back(t); return true; }
  void loop() {}
  // test : simule la réception d'un message
  void inject(const char* t, const std::string& m) { cb((char*)t, (byte*)m.data(), (unsigned)m.size()); }
};
