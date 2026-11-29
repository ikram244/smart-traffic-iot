#pragma once
#include "Arduino.h"
struct WiFiC { int connected = 3; int status() { return connected; } void mode(int) {} void begin(const char*, const char*) {} void reconnect() {} int localIP() { return 0; } int RSSI() { return -55; } };
inline WiFiC WiFi;
