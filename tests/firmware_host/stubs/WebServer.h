#pragma once
#include "Arduino.h"
#include <map>
#include <string>
// Faux WebServer : enregistre les handlers et capture la réponse, pour exécuter le VRAI code du firmware sur PC.
inline std::map<std::string, void (*)()> g_routes;
inline std::string g_body_in, g_resp_body;
inline int g_resp_code = 0;
struct WebServer {
  WebServer(int) {}
  void on(const char* path, int method, void (*h)()) { g_routes[std::to_string(method) + path] = h; }
  void on(const char* path, void (*h)()) { for (int m = 0; m < 3; m++) g_routes[std::to_string(m) + path] = h; }
  void onNotFound(void (*)()) {}
  void begin() {}
  void handleClient() {}
  void sendHeader(const char*, const char*) {}
  void send(int code, const char*, const String& body) { g_resp_code = code; g_resp_body = body.s; }
  void send_P(int code, const char*, const char*) { g_resp_code = code; }
  String arg(const char*) { return String(g_body_in); }
};
