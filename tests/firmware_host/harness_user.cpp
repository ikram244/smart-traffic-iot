// Exécute le VRAI firmware d'Ikram (+ mode remote) sur PC avec stubs Arduino.
// Vérifie : non-régression des anciens modes, interlock, watchdog TTL, perte WiFi, validation, fuzz.
#include <cstdio>
#include <string>
#include <random>
#include "../../firmware/SmartTrafficESP32/SmartTrafficESP32.ino"
static uint32_t g_ms = 1000;
static int g_pin[64];
uint32_t millis() { return g_ms; }
void pinMode(int, int) {}
void digitalWrite(int p, int v) { g_pin[p] = v; }
void delay(unsigned long ms) { g_ms += ms; }
SerialC Serial;

static int fails = 0, checks = 0;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("ECHEC ligne %d : %s\n", __LINE__, #c); } } while (0)
static int call(int method, const char* path, const std::string& body) {
  g_body_in = body; g_resp_code = 0; g_routes[std::to_string(method) + path](); return g_resp_code;
}
static int post(const char* p, const std::string& b) { return call(1, p, b); }
static int get(const char* p) { return call(0, p, ""); }
static bool led(int road, int c) { int b = road * 3 + c; return g_pin[PA[b]] && g_pin[PB[b]]; }  // road 0/1, c 0=R 1=O 2=V
static bool all_red() { return led(0,0) && led(1,0) && !led(0,1) && !led(0,2) && !led(1,1) && !led(1,2); }
static bool dbl_green() { return led(0,2) && led(1,2); }
static const char* SIG = "/api/v1/signal";

int main() {
  setup();
  CHECK(get("/") == 200 && get("/etat") == 200 && get("/api/v1/status") == 200);
  CHECK(g_resp_body.find("\"mode\":\"auto\"") != std::string::npos);
  // non-régression : mode auto alterne, jamais deux verts
  bool s1 = false, s2 = false;
  for (int i = 0; i < 300; i++) { g_ms += 100; loop(); CHECK(!dbl_green()); s1 |= led(0,2); s2 |= led(1,2); }
  CHECK(s1 && s2);
  g_body_in = "rouge"; // legacy /mode?m=rouge utilise arg("m")
  CHECK(call(0, "/mode", "rouge") == 200 && all_red());
  CHECK(call(0, "/mode", "nuit") == 200);
  for (int i = 0; i < 10; i++) { g_ms += 250; loop(); CHECK(!led(0,2) && !led(1,2)); }
  // remote
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"red\"}") == 409);          // pas en mode remote
  CHECK(post("/api/v1/mode", "{\"mode\":\"bogus\"}") == 400);
  CHECK(post("/api/v1/mode", "{\"mode\":\"remote\"}") == 200 && all_red());
  CHECK(get("/api/v1/status") == 200 && g_resp_body.find("\"mode\":\"remote\"") != std::string::npos);
  g_ms += 5000; loop(); CHECK(all_red());                                       // aucun ordre -> reste rouge
  CHECK(post(SIG, "{\"road1\":\"blue\",\"road2\":\"red\"}") == 400);
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":100}") == 400);
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":2000}") == 200);
  CHECK(led(0,2) && led(1,0) && !led(0,0));
  CHECK(post(SIG, "{\"road1\":\"red\",\"road2\":\"green\"}") == 409 && all_red());   // vert direct refusé
  CHECK(post(SIG, "{\"road1\":\"red\",\"road2\":\"green\"}") == 200 && led(1,2) && led(0,0));
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"green\"}") == 409 && all_red());
  // séquence normale vert -> jaune -> rouge -> vert autre
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":2000}") == 200);
  CHECK(post(SIG, "{\"road1\":\"amber\",\"road2\":\"red\"}") == 200 && led(0,1));
  CHECK(post(SIG, "{\"road1\":\"red\",\"road2\":\"red\"}") == 200);
  CHECK(post(SIG, "{\"road1\":\"red\",\"road2\":\"green\"}") == 200);
  // watchdog TTL (3000 par défaut) puis perte WiFi
  g_ms += 1500; loop(); CHECK(led(1,2));
  g_ms += 4000; loop(); CHECK(all_red());
  CHECK(post(SIG, "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":10000}") == 200 && led(0,2));
  WiFi.connected = 0; loop(); CHECK(all_red()); WiFi.connected = 3;
  // retour au mode auto depuis l'API
  CHECK(post("/api/v1/mode", "{\"mode\":\"auto\"}") == 200);
  for (int i = 0; i < 100; i++) { g_ms += 100; loop(); CHECK(!dbl_green()); }
  // fuzz remote
  CHECK(post("/api/v1/mode", "{\"mode\":\"remote\"}") == 200);
  std::mt19937 rng(11); const char* cols[] = {"red", "amber", "green"};
  for (int i = 0; i < 20000; i++) {
    std::string b = std::string("{\"road1\":\"") + cols[rng() % 3] + "\",\"road2\":\"" + cols[rng() % 3] + "\",\"ttl_ms\":" + std::to_string(500 + rng() % 3000) + "}";
    g_ms += rng() % 700; if (rng() % 4 == 0) loop();
    post(SIG, b);
    CHECK(!dbl_green());
  }
  printf("%d vérifications, %d échec(s)\n", checks, fails);
  return fails ? 1 : 0;
}
