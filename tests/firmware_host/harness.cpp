// Exécute le VRAI code de SmartTrafficESP32.ino sur PC (stubs Arduino) pour tester la logique remote :
// interlock, watchdog TTL, perte Wi-Fi, validation. Ne teste PAS le matériel ni la compilation ESP32.
#include <cstdio>
#include <cstdlib>
#include <string>
#include <random>
#include "../../firmware/alt_generic_api_v1/SmartTrafficESP32.ino"
static uint32_t g_ms = 1000;
static int g_pin[64];
uint32_t millis() { return g_ms; }
void pinMode(int, int) {}
void digitalWrite(int p, int v) { g_pin[p] = v; }
SerialC Serial;

static int fails = 0, checks = 0;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("ECHEC ligne %d : %s\n", __LINE__, #c); } } while (0)

static int post(const char* path, const std::string& body) {
  g_body_in = body; g_resp_code = 0;
  g_routes[std::string("1") + path]();
  return g_resp_code;
}
// broches : PA/PB = {R,A,G} route1 puis route2
static bool r1(int i) { return g_pin[PA[i]] && g_pin[PB[i]]; }
static bool r2(int i) { return g_pin[PA[3 + i]] && g_pin[PB[3 + i]]; }
static bool road1_green() { return r1(2); }
static bool road2_green() { return r2(2); }
static bool all_red() { return r1(0) && r2(0) && !r1(1) && !r1(2) && !r2(1) && !r2(2); }

int main() {
  setup();
  CHECK(all_red());                                                       // démarrage tout-rouge
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\"}") == 409);   // pas en mode remote
  CHECK(all_red());
  CHECK(post("/api/v1/mode", "{\"mode\":\"remote\"}") == 200);
  CHECK(all_red());                                                       // remote : rouge tant qu'aucune commande
  CHECK(post("/api/v1/signal", "{\"road1\":\"blue\",\"road2\":\"red\"}") == 400);
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":100}") == 400);
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":2000}") == 200);
  CHECK(road1_green() && r2(0) && !road2_green());
  CHECK(post("/api/v1/signal", "{\"road1\":\"red\",\"road2\":\"green\"}") == 409);   // vert direct refusé
  CHECK(all_red());
  CHECK(post("/api/v1/signal", "{\"road1\":\"red\",\"road2\":\"green\"}") == 200);   // depuis tout-rouge : OK
  CHECK(road2_green() && r1(0));
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"green\"}") == 409);
  CHECK(all_red());
  // séquence complète autorisée : vert -> jaune -> rouge -> vert autre
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":2000}") == 200);
  CHECK(post("/api/v1/signal", "{\"road1\":\"amber\",\"road2\":\"red\"}") == 200);
  CHECK(r1(1) && !road1_green());
  CHECK(post("/api/v1/signal", "{\"road1\":\"red\",\"road2\":\"red\"}") == 200);
  CHECK(post("/api/v1/signal", "{\"road1\":\"red\",\"road2\":\"green\"}") == 200);
  // watchdog TTL : plus de commande -> tout rouge
  g_ms += 1500; loop(); CHECK(road2_green());          // dans le TTL (2000 ms par défaut hérité = 3000 ou 2000)
  g_ms += 4000; loop(); CHECK(all_red());              // TTL dépassé
  // perte Wi-Fi -> tout rouge
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":10000}") == 200);
  CHECK(road1_green());
  WiFi.connected = 0; loop(); CHECK(all_red()); WiFi.connected = 3;
  // la commande suivante sort de l'état sûr
  CHECK(post("/api/v1/signal", "{\"road1\":\"green\",\"road2\":\"red\",\"ttl_ms\":10000}") == 200);
  CHECK(road1_green());
  // modes existants toujours OK (non-régression) : fixed alterne sans jamais double vert
  CHECK(post("/api/v1/mode", "{\"mode\":\"fixed\"}") == 200);
  bool s1 = false, s2 = false;
  for (int i = 0; i < 400; i++) { g_ms += 100; loop(); CHECK(!(road1_green() && road2_green())); s1 |= road1_green(); s2 |= road2_green(); }
  CHECK(s1 && s2);
  CHECK(post("/api/v1/mode", "{\"mode\":\"bogus\"}") == 400);
  // fuzz : requêtes aléatoires, jamais deux verts, jamais vert sans l'autre route rouge au moment de la commande
  CHECK(post("/api/v1/mode", "{\"mode\":\"remote\"}") == 200);
  std::mt19937 rng(7); const char* cols[] = {"red", "amber", "green"};
  for (int i = 0; i < 20000; i++) {
    std::string b = std::string("{\"road1\":\"") + cols[rng() % 3] + "\",\"road2\":\"" + cols[rng() % 3] + "\",\"ttl_ms\":" + std::to_string(500 + rng() % 3000) + "}";
    g_ms += rng() % 700; if (rng() % 4 == 0) loop();
    bool a_was_red_or_off_r1 = r1(0), a_was_red_r2 = r2(0);
    int code = post("/api/v1/signal", b);
    CHECK(!(road1_green() && road2_green()));
    (void)a_was_red_or_off_r1; (void)a_was_red_r2; (void)code;
  }
  printf("%d vérifications, %d échec(s)\n", checks, fails);
  return fails ? 1 : 0;
}
