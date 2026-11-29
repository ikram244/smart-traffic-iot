#include <WiFi.h>
#include <WebServer.h>
#include <PubSubClient.h>   // Arduino IDE : Outils > Gérer les bibliothèques > « PubSubClient » (Nick O'Leary)

// ===== Wi-Fi et adresse du broker MQTT =====
// Vos valeurs réelles sont dans secrets.h (même dossier, NON publié sur GitHub).
// Pour un nouveau PC : copier secrets.example.h en secrets.h et le remplir.
#if __has_include("secrets.h")
#include "secrets.h"
#else
#define WIFI_SSID "VOTRE_WIFI_2.4GHz"
#define WIFI_MOT_DE_PASSE "VOTRE_MOT_DE_PASSE"
#define MQTT_SERVEUR "192.168.1.10"   // adresse IPv4 du PC (ipconfig)
#endif

const char* ssid = WIFI_SSID;
const char* motdepasse = WIFI_MOT_DE_PASSE;

// ===== MQTT (broker Mosquitto sur le PC) =====
const char* mqttServeur = MQTT_SERVEUR;
const int mqttPort = 1883;
const char* T_COMMANDE = "carrefour/feux/commande";   // ordres du contrôleur (QoS 1)
const char* T_MODE     = "carrefour/esp32/mode";      // {"mode":"auto|rouge|nuit|remote"}
const char* T_ACK      = "carrefour/esp32/ack";       // accusé de chaque ordre
const char* T_ETAT     = "carrefour/esp32/etat";      // état périodique
const char* T_EN_LIGNE = "carrefour/esp32/en_ligne";  // "1" / "0" (testament), retenu

WebServer server(80);
WiFiClient clientWifi;
PubSubClient mqtt(clientWifi);
unsigned long dernierEssaiMqtt = 0;
unsigned long dernierEtatMqtt = 0;
unsigned long seqEtat = 0;     // un compteur par sujet : le PC détecte les pertes par trous dans la suite
unsigned long seqAck = 0;

// Câblage réel (R, O, V pour chaque feu) :
//   Voie 1 bas-gauche  : R=33, O=25, V=32
//   Voie 2 haut-gauche : R=4,  O=18, V=19
//   Voie 1 haut-droite : R=23, O=22, V=21
//   Voie 2 bas-droite  : R=26, O=27, V=13
//                          --- Voie 1 ---   --- Voie 2 ---
const int PA[6] = {33, 25, 32,   4, 18, 19};  // Voie 1 bas-gauche  | Voie 2 haut-gauche
const int PB[6] = {23, 22, 21,  26, 27, 13};  // Voie 1 haut-droite | Voie 2 bas-droite

const int E[4][6] = {
  {1, 0, 0, 0, 0, 1},
  {1, 0, 0, 0, 1, 0},
  {0, 0, 1, 1, 0, 0},
  {0, 1, 0, 1, 0, 0}
};
const unsigned long DUREE[4] = {4000, 2000, 4000, 2000};

String mode = "auto";
int phase = 0;
unsigned long debut = 0;
unsigned long dernierClign = 0;
bool clignote = false;
int cur[6] = {0, 0, 0, 0, 0, 0};

// ===== AJOUT : mode "remote" =====
// Le contrôleur Python (SUMO) est alors le SEUL décideur. Le firmware n'invente jamais de vert :
//  - tout rouge tant qu'aucun ordre valide n'est reçu ;
//  - un vert n'est accepté que si l'autre voie est actuellement ROUGE (sinon tout rouge + erreur 409) ;
//  - sans ordre pendant ttlRemote (ou WiFi perdu) -> tout rouge automatique.
unsigned long dernierOrdre = 0;   // 0 = aucun ordre reçu
unsigned long ttlRemote = 3000;   // ms
String derniereErreur = "";
const int TOUT_ROUGE[6] = {1, 0, 0, 1, 0, 0};

const char PAGE[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Carrefour intelligent</title>
<style>
body{font-family:Arial;background:#1b1f27;color:#fff;text-align:center;margin:0;padding:10px}
canvas{width:100%;max-width:600px;border-radius:12px;background:#000}
button{font-size:16px;padding:12px 18px;margin:6px;border:0;border-radius:10px;background:#444;color:#fff}
button.actif{background:#0a84ff}
</style></head><body>
<h2>Carrefour intelligent</h2>
<canvas id="c" width="600" height="600"></canvas>
<p id="info"></p>
<div>
<button id="b-auto" onclick="cmd('auto')">Automatique</button>
<button id="b-rouge" onclick="cmd('rouge')">Tout rouge</button>
<button id="b-nuit" onclick="cmd('nuit')">Mode nuit</button>
</div>
<script>
var cv=document.getElementById("c");
var g=cv.getContext("2d");
var W=600,S=236,I0=240,I1=360,LEN=34;
var etat={mode:"auto",v1:"rouge",v2:"rouge",reste:0};
var cars=[[],[]];
var tSpawn=[0,1];
var COL=["#4da3ff","#f5d142","#e8e8e8","#b06bff","#ff7a59","#3fd0c9"];
var COLORS={rouge:"#ff3b30",orange:"#ff9500",vert:"#34c759"};
var DIM={rouge:"#4a1a17",orange:"#4a3000",vert:"#143a20"};

function inter(c){return c.p>I0&&(c.p-LEN)<I1;}
function occupe(list){
  for(var i=0;i<list.length;i++){if(inter(list[i]))return true;}
  return false;
}

function update(dt){
  var nuit=(etat.mode=="nuit");
  var v=nuit?55:95;
  for(var k=0;k<2;k++){
    var list=cars[k];
    list.sort(function(a,b){return b.p-a.p;});
    var etK=(k==0)?etat.v1:etat.v2;
    var autre=cars[1-k];
    for(var i=0;i<list.length;i++){
      var c=list[i];
      var np=c.p+v*dt;
      if(i>0){
        var lim=list[i-1].p-LEN-10;
        if(np>lim)np=lim;
      }
      if(np<c.p)np=c.p;
      if(c.p<=S+0.01&&np>S){
        var bloque=false;
        if(!nuit&&etK!="vert")bloque=true;
        if(occupe(autre))bloque=true;
        if(nuit&&k==1){
          for(var j=0;j<cars[0].length;j++){
            var a=cars[0][j];
            if(a.p>S-90&&(a.p-LEN)<I1)bloque=true;
          }
        }
        if(bloque)np=S;
      }
      c.p=np;
    }
    cars[k]=list.filter(function(c){return c.p<W+LEN+20;});
    tSpawn[k]-=dt;
    if(tSpawn[k]<=0){
      var ok=true;
      for(var m=0;m<cars[k].length;m++){
        if(cars[k][m].p<LEN+14)ok=false;
      }
      if(ok){
        cars[k].push({p:0,col:COL[Math.floor(Math.random()*COL.length)]});
        tSpawn[k]=1.5+Math.random()*2.5;
      }
    }
  }
}

function feu(x,y,horiz,ordre,courant){
  var w=horiz?104:36;
  var h=horiz?36:104;
  g.fillStyle="#111";
  g.fillRect(x,y,w,h);
  for(var i=0;i<3;i++){
    var cx=horiz?x+18+i*34:x+18;
    var cy=horiz?y+18:y+18+i*34;
    var col=ordre[i];
    var on=(col==courant);
    g.beginPath();
    g.arc(cx,cy,13,0,6.283);
    if(on){
      g.shadowBlur=18;
      g.shadowColor=COLORS[col];
      g.fillStyle=COLORS[col];
    }else{
      g.shadowBlur=0;
      g.fillStyle=DIM[col];
    }
    g.fill();
    g.shadowBlur=0;
  }
}

function dessiner(){
  g.clearRect(0,0,W,W);
  g.fillStyle="#2f6b3a";
  g.fillRect(0,0,W,W);
  g.fillStyle="#3a3d44";
  g.fillRect(0,240,W,120);
  g.fillRect(240,0,120,W);
  g.strokeStyle="#e8e8e8";
  g.lineWidth=2;
  g.setLineDash([14,12]);
  g.beginPath();
  g.moveTo(0,300);g.lineTo(240,300);
  g.moveTo(360,300);g.lineTo(W,300);
  g.moveTo(300,0);g.lineTo(300,240);
  g.moveTo(300,360);g.lineTo(300,W);
  g.stroke();
  g.setLineDash([]);
  g.fillStyle="#ffffff";
  g.fillRect(S-4,300,4,60);
  g.fillRect(240,S-4,60,4);

  feu(116,372,true,["vert","orange","rouge"],etat.v1);
  feu(380,192,true,["rouge","orange","vert"],etat.v1);
  feu(196,116,false,["vert","orange","rouge"],etat.v2);
  feu(368,384,false,["rouge","orange","vert"],etat.v2);

  g.fillStyle="#ffffff";
  g.font="bold 16px Arial";
  g.fillText("Voie 1 \u2192",10,228);
  g.fillText("Voie 2 \u2193",372,24);

  for(var i=0;i<cars[0].length;i++){
    var a=cars[0][i];
    g.fillStyle=a.col;
    g.fillRect(a.p-LEN,321,LEN,18);
    g.fillStyle="#1b1f27";
    g.fillRect(a.p-11,323,8,14);
  }
  for(var j=0;j<cars[1].length;j++){
    var b=cars[1][j];
    g.fillStyle=b.col;
    g.fillRect(261,b.p-LEN,18,LEN);
    g.fillStyle="#1b1f27";
    g.fillRect(263,b.p-11,14,8);
  }
}

var dernier=0;
function boucle(t){
  var dt=Math.min((t-dernier)/1000,0.05);
  dernier=t;
  update(dt);
  dessiner();
  requestAnimationFrame(boucle);
}
requestAnimationFrame(boucle);

function cmd(m){
  fetch("/mode?m="+m).then(lire);
}
function lire(){
  fetch("/etat").then(function(r){return r.json();}).then(function(d){
    etat=d;
    ["auto","rouge","nuit"].forEach(function(m){
      document.getElementById("b-"+m).classList.toggle("actif",m==d.mode);
    });
    var t="Mode : "+d.mode;
    if(d.mode=="auto"){t+=" | Temps restant : "+(d.reste/1000).toFixed(1)+" s";}
    document.getElementById("info").innerText=t;
  }).catch(function(){
    document.getElementById("info").innerText="Connexion perdue avec l'ESP32";
  });
}
setInterval(lire,500);
lire();
</script></body></html>
)rawliteral";

String couleur(int r, int o, int v) {
  if (r) return "rouge";
  if (o) return "orange";
  if (v) return "vert";
  return "eteint";
}

// Chaque signal logique est envoyé aux 2 feux de la voie
void ecrire(const int e[6]) {
  for (int i = 0; i < 6; i++) {
    cur[i] = e[i];
    digitalWrite(PA[i], e[i]);
    digitalWrite(PB[i], e[i]);
  }
}

void appliquerPhase() {
  ecrire(E[phase]);
  Serial.print("Auto - phase ");
  Serial.println(phase);
}

// ===== AJOUT : outils du mode remote =====
bool estToutRouge() {
  return cur[0] && !cur[1] && !cur[2] && cur[3] && !cur[4] && !cur[5];
}

void passerRemote() {
  mode = "remote";
  dernierOrdre = 0;
  derniereErreur = "";
  ecrire(TOUT_ROUGE);
  Serial.println("Mode remote : tout rouge, en attente du controleur Python");
}

// Lit la valeur d'une clé dans un petit JSON plat : {"road1":"green","ttl_ms":3000}
String valeurJson(const String& corps, const char* cle) {
  String aiguille = String("\"") + cle + "\"";
  int i = corps.indexOf(aiguille);
  if (i < 0) return "";
  i = corps.indexOf(':', i + aiguille.length());
  if (i < 0) return "";
  i++;
  while (i < (int)corps.length() && (corps[i] == ' ' || corps[i] == '"')) i++;
  int fin = i;
  while (fin < (int)corps.length() && corps[fin] != '}' && corps[fin] != ',' && corps[fin] != '"' && corps[fin] != ' ') fin++;
  return corps.substring(i, fin);
}

int codeCouleur(const String& s) {   // 0 rouge, 1 orange, 2 vert, -1 invalide
  if (s == "red") return 0;
  if (s == "amber" || s == "yellow") return 1;
  if (s == "green") return 2;
  return -1;
}

const char* nomCouleur(int r, int o, int v) {
  if (r) return "red";
  if (o) return "amber";
  if (v) return "green";
  return "off";
}

void pageAccueil() {
  server.send_P(200, "text/html", PAGE);
}

void donnees() {
  long reste = (long)DUREE[phase] - (long)(millis() - debut);
  if (reste < 0) reste = 0;
  String json = "{\"mode\":\"" + mode + "\",";
  json += "\"v1\":\"" + couleur(cur[0], cur[1], cur[2]) + "\",";
  json += "\"v2\":\"" + couleur(cur[3], cur[4], cur[5]) + "\",";
  json += "\"reste\":" + String(reste) + "}";
  server.send(200, "application/json", json);
}

void changerMode() {
  String m = server.arg("m");
  if (m == "auto") {
    mode = "auto";
    phase = 0;
    debut = millis();
    appliquerPhase();
  } else if (m == "rouge") {
    mode = "rouge";
    int e[6] = {1, 0, 0, 1, 0, 0};
    ecrire(e);
    Serial.println("Mode tout rouge");
  } else if (m == "nuit") {
    mode = "nuit";
    dernierClign = 0;
    Serial.println("Mode nuit");
  } else if (m == "remote") {
    passerRemote();
  }
  server.send(200, "text/plain", "ok");
}

// ===== AJOUT : API JSON pour le contrôleur Python =====
// GET /api/v1/status
void apiStatus() {
  String j = "{\"api_version\":1,\"mode\":\"" + mode + "\",";
  j += "\"road1\":\"" + String(nomCouleur(cur[0], cur[1], cur[2])) + "\",";
  j += "\"road2\":\"" + String(nomCouleur(cur[3], cur[4], cur[5])) + "\",";
  j += "\"remote_ttl_ms\":" + String((long)ttlRemote) + ",";
  j += "\"remote_age_ms\":" + String(dernierOrdre ? (long)(millis() - dernierOrdre) : 0L) + ",";
  j += "\"error\":\"" + derniereErreur + "\"}";
  server.send(200, "application/json", j);
}

// POST /api/v1/mode  {"mode":"remote"|"auto"|"rouge"|"nuit"}
void apiMode() {
  String m = valeurJson(server.arg("plain"), "mode");
  if (m == "remote") {
    passerRemote();
  } else if (m == "auto") {
    mode = "auto"; phase = 0; debut = millis(); appliquerPhase();
  } else if (m == "rouge" || m == "all_red") {
    mode = "rouge"; ecrire(TOUT_ROUGE);
  } else if (m == "nuit" || m == "night") {
    mode = "nuit"; dernierClign = 0;
  } else {
    server.send(400, "application/json", "{\"error\":\"mode invalide\"}");
    return;
  }
  server.send(200, "application/json", "{\"ok\":true,\"mode\":\"" + mode + "\"}");
}

// Applique un ordre du contrôleur (commun à HTTP et MQTT). Retourne 200, 400 ou 409.
// Interlock : un vert exige que l'AUTRE voie soit actuellement rouge sur les sorties.
int appliquerOrdre(const String& corps) {
  int c1 = codeCouleur(valeurJson(corps, "road1"));
  int c2 = codeCouleur(valeurJson(corps, "road2"));
  String st = valeurJson(corps, "ttl_ms");
  long ttl = 3000;
  if (st.length()) {
    char* fin = nullptr;
    ttl = strtol(st.c_str(), &fin, 10);
    if (fin == st.c_str() || *fin != '\0' || ttl < 500 || ttl > 10000) c1 = -1;
  }
  if (c1 < 0 || c2 < 0) {
    derniereErreur = "Ordre invalide";
    return 400;
  }
  bool conflit = (c1 == 2 && c2 == 2) || (c1 == 2 && !cur[3]) || (c2 == 2 && !cur[0]);
  if (conflit) {
    ecrire(TOUT_ROUGE);
    derniereErreur = "Interlock : ordre conflictuel refuse, tout rouge";
    return 409;
  }
  int e[6] = {c1 == 0, c1 == 1, c1 == 2, c2 == 0, c2 == 1, c2 == 2};
  ecrire(e);
  dernierOrdre = millis();
  ttlRemote = (unsigned long)ttl;
  derniereErreur = "";
  return 200;
}

// POST /api/v1/signal  {"road1":"green|amber|red","road2":"...","ttl_ms":3000}   (mode remote uniquement)
void apiSignal() {
  if (mode != "remote") {
    server.send(409, "application/json", "{\"error\":\"mode remote requis\"}");
    return;
  }
  int code = appliquerOrdre(server.arg("plain"));
  if (code == 400) {
    server.send(400, "application/json", "{\"error\":\"road1/road2 = red|amber|green ; ttl_ms 500..10000\"}");
  } else if (code == 409) {
    server.send(409, "application/json", "{\"error\":\"interlock: vert conflictuel refuse, tout rouge\"}");
  } else {
    server.send(200, "application/json", "{\"ok\":true}");
  }
}

// ===== MQTT =====
String etatJson() {
  String j = "{\"mode\":\"" + mode + "\",";
  j += "\"road1\":\"" + String(nomCouleur(cur[0], cur[1], cur[2])) + "\",";
  j += "\"road2\":\"" + String(nomCouleur(cur[3], cur[4], cur[5])) + "\",";
  j += "\"remote_age_ms\":" + String(dernierOrdre ? (long)(millis() - dernierOrdre) : 0L) + ",";
  j += "\"rssi\":" + String((long)WiFi.RSSI()) + ",";
  j += "\"seq\":" + String(++seqEtat) + ",";
  j += "\"src\":\"esp32\",";
  j += "\"error\":\"" + derniereErreur + "\"}";
  return j;
}

void changerModeTexte(const String& m) {
  if (m == "remote") {
    passerRemote();
  } else if (m == "auto") {
    mode = "auto"; phase = 0; debut = millis(); appliquerPhase();
  } else if (m == "rouge" || m == "all_red") {
    mode = "rouge"; ecrire(TOUT_ROUGE);
  } else if (m == "nuit" || m == "night") {
    mode = "nuit"; dernierClign = 0;
  }
}

void recevoirMqtt(char* topic, byte* payload, unsigned int longueur) {
  String corps;
  for (unsigned int i = 0; i < longueur; i++) corps += (char)payload[i];
  String sujet(topic);
  if (sujet == T_COMMANDE) {
    // Un ordre MQTT du contrôleur fait passer la carte en mode remote (départ tout rouge).
    if (mode != "remote") passerRemote();
    int code = appliquerOrdre(corps);
    String seqOrdre = valeurJson(corps, "cmd_seq");
    if (seqOrdre.length() == 0) seqOrdre = "0";
    String ack = "{\"cmd_seq\":" + seqOrdre + ",\"code\":" + String(code) + ",";
    ack += "\"road1\":\"" + String(nomCouleur(cur[0], cur[1], cur[2])) + "\",";
    ack += "\"road2\":\"" + String(nomCouleur(cur[3], cur[4], cur[5])) + "\",";
    ack += "\"seq\":" + String(++seqAck) + ",\"src\":\"esp32\",";
    ack += "\"error\":\"" + derniereErreur + "\"}";
    mqtt.publish(T_ACK, ack.c_str());
  } else if (sujet == T_MODE) {
    changerModeTexte(valeurJson(corps, "mode"));
    mqtt.publish(T_ETAT, etatJson().c_str());
  }
}

void gererMqtt() {
  if (WiFi.status() != WL_CONNECTED) return;
  unsigned long maintenant = millis();
  if (!mqtt.connected()) {
    if (maintenant - dernierEssaiMqtt < 2000) return;      // nouvel essai toutes les 2 s, sans bloquer les feux
    dernierEssaiMqtt = maintenant;
    String id = "esp32-carrefour-" + String((unsigned long)(maintenant & 0xFFFF));
    // Testament (Last Will) : si la carte disparaît, le broker publie "0" sur en_ligne.
    if (mqtt.connect(id.c_str(), T_EN_LIGNE, 1, true, "0")) {
      mqtt.publish(T_EN_LIGNE, "1", true);
      mqtt.subscribe(T_COMMANDE, 1);
      mqtt.subscribe(T_MODE, 1);
      Serial.println("MQTT connecte au broker");
    }
    return;
  }
  mqtt.loop();
  if (maintenant - dernierEtatMqtt >= 1000) {
    dernierEtatMqtt = maintenant;
    mqtt.publish(T_ETAT, etatJson().c_str());
  }
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < 6; i++) {
    pinMode(PA[i], OUTPUT);
    pinMode(PB[i], OUTPUT);
    digitalWrite(PA[i], LOW);
    digitalWrite(PB[i], LOW);
  }

  // Test de câblage au démarrage : chaque couleur s'allume 0,4 s
  // ordre : R1, O1, V1, R2, O2, V2 (les 2 feux de la voie ensemble)
  for (int i = 0; i < 6; i++) {
    digitalWrite(PA[i], HIGH);
    digitalWrite(PB[i], HIGH);
    delay(400);
    digitalWrite(PA[i], LOW);
    digitalWrite(PB[i], LOW);
  }

  // Les feux démarrent tout de suite, même sans WiFi
  debut = millis();
  appliquerPhase();

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, motdepasse);
  Serial.print("Connexion au WiFi");
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Adresse IP : ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WiFi non connecte : les feux fonctionnent quand meme");
  }

  server.on("/", pageAccueil);
  server.on("/etat", donnees);
  server.on("/mode", changerMode);
  server.on("/api/v1/status", HTTP_GET, apiStatus);
  server.on("/api/v1/mode", HTTP_POST, apiMode);
  server.on("/api/v1/signal", HTTP_POST, apiSignal);
  server.begin();

  mqtt.setServer(mqttServeur, mqttPort);
  mqtt.setCallback(recevoirMqtt);
  mqtt.setBufferSize(512);

  debut = millis();
  appliquerPhase();
}

void loop() {
  server.handleClient();
  gererMqtt();
  unsigned long maintenant = millis();

  if (mode == "auto") {
    if (maintenant - debut >= DUREE[phase]) {
      phase = (phase + 1) % 4;
      debut = maintenant;
      appliquerPhase();
    }
  } else if (mode == "nuit") {
    if (maintenant - dernierClign >= 500) {
      dernierClign = maintenant;
      clignote = !clignote;
      int e[6] = {0, clignote, 0, 0, clignote, 0};
      ecrire(e);
    }
  } else if (mode == "remote") {
    // Watchdog : pas d'ordre récent (ou WiFi perdu) -> tout rouge, sans rien décider d'autre.
    bool expire = (dernierOrdre == 0) || (maintenant - dernierOrdre > ttlRemote) || (WiFi.status() != WL_CONNECTED);
    if (expire && !estToutRouge()) {
      ecrire(TOUT_ROUGE);
      derniereErreur = "Watchdog : ordre expire ou WiFi perdu, tout rouge";
    }
  }
}
