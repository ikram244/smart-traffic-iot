// Exécute le VRAI firmware sur PC (stubs Arduino + faux client MQTT) et vérifie la liaison MQTT :
// connexion + testament, abonnements, ordres -> LED, accusés, interlock, watchdog, état périodique, fuzz.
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
static bool led(int road, int c) { int b = road * 3 + c; return g_pin[PA[b]] && g_pin[PB[b]]; }
static bool all_red() { return led(0,0) && led(1,0) && !led(0,1) && !led(0,2) && !led(1,1) && !led(1,2); }
static bool dbl_green() { return led(0,2) && led(1,2); }
static std::string last_on(const std::string& t) {
  for (auto it = g_mqtt_pub.rbegin(); it != g_mqtt_pub.rend(); ++it) if (it->first == t) return it->second;
  return "";
}
static void order(const char* r1, const char* r2, int seq, int ttl = 3000) {
  std::string m = std::string("{\"cmd_seq\":") + std::to_string(seq) + ",\"road1\":\"" + r1 + "\",\"road2\":\"" + r2 +
                  "\",\"ttl_ms\":" + std::to_string(ttl) + ",\"seq\":" + std::to_string(seq) + ",\"ts\":1700000000.1,\"src\":\"controleur\"}";
  mqtt.inject(T_COMMANDE, m);
}

int main() {
  setup();
  // connexion : testament + "1" retenu + abonnements
  g_ms += 2500; loop();
  CHECK(mqtt.connected());
  CHECK(last_on(T_EN_LIGNE) == "1");
  CHECK(g_mqtt_sub.size() == 2 && g_mqtt_sub[0] == T_COMMANDE && g_mqtt_sub[1] == T_MODE);
  // état périodique publié
  g_ms += 1100; loop();
  CHECK(last_on(T_ETAT).find("\"mode\":\"auto\"") != std::string::npos);
  // un ordre MQTT fait passer en remote (tout rouge) puis s'applique
  order("green", "red", 1);
  CHECK(mode == "remote" && led(0,2) && led(1,0));
  CHECK(last_on(T_ACK).find("\"cmd_seq\":1,\"code\":200") != std::string::npos);
  CHECK(last_on(T_ACK).find("\"road1\":\"green\"") != std::string::npos);
  // interlock : vert direct sur l'autre voie refusé -> tout rouge + accusé 409
  order("red", "green", 2);
  CHECK(all_red() && last_on(T_ACK).find("\"code\":409") != std::string::npos);
  order("red", "green", 3);
  CHECK(led(1,2) && led(0,0) && last_on(T_ACK).find("\"code\":200") != std::string::npos);
  // ordre invalide -> 400, sorties inchangées
  order("blue", "red", 4);
  CHECK(last_on(T_ACK).find("\"code\":400") != std::string::npos && led(1,2));
  // accusé sans cmd_seq reste un JSON valide
  mqtt.inject(T_COMMANDE, "{\"road1\":\"red\",\"road2\":\"amber\"}");
  CHECK(last_on(T_ACK).find("\"cmd_seq\":0,") != std::string::npos && led(1,1));
  // watchdog : sans nouvel ordre -> tout rouge
  order("red", "red", 5); order("green", "red", 6, 2000);
  g_ms += 1000; loop(); CHECK(led(0,2));
  g_ms += 1500; loop(); CHECK(all_red());
  // changement de mode via MQTT
  mqtt.inject(T_MODE, "{\"mode\":\"auto\"}");
  CHECK(mode == "auto");
  for (int i = 0; i < 100; i++) { g_ms += 100; loop(); CHECK(!dbl_green()); }
  // perte du broker : les feux continuent, reconnexion ensuite
  g_mqtt_up = false; g_ms += 3000; loop(); CHECK(!mqtt.connected());
  g_mqtt_up = true; g_ms += 2100; loop(); CHECK(mqtt.connected());
  // fuzz : jamais deux verts, quel que soit l'ordre reçu
  std::mt19937 rng(7); const char* cols[] = {"red", "amber", "green"};
  for (int i = 0; i < 20000; i++) {
    g_ms += rng() % 700; if (rng() % 4 == 0) loop();
    order(cols[rng() % 3], cols[rng() % 3], 100 + i, 500 + rng() % 3000);
    CHECK(!dbl_green());
  }
  printf("%d vérifications, %d échec(s)\n", checks, fails);
  return fails ? 1 : 0;
}
