#include <WiFi.h>
#include <WebServer.h>

// Smart Traffic Digital Twin - laboratory prototype only.
// GPIOs are retained from the supplied project; verify your exact ESP32 board.
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
WebServer server(80);

// Logical order per road: Red, Amber, Green. Each output drives two matching LEDs.
const uint8_t PA[6] = {33, 25, 32, 4, 18, 19};
const uint8_t PB[6] = {23, 22, 21, 26, 27, 13};
enum Signal : uint8_t { RED=0, AMBER=1, GREEN=2, OFF=3 };
enum Mode : uint8_t { MODE_FIXED, MODE_ADAPTIVE, MODE_ALL_RED, MODE_NIGHT, MODE_REMOTE };
enum Phase : uint8_t { P_GREEN_1, P_AMBER_1, P_CLEAR_12, P_GREEN_2, P_AMBER_2, P_CLEAR_21, P_NIGHT_FLASH, P_ALL_RED, P_REMOTE };

const uint32_t GREEN_MIN_MS=4000, GREEN_MAX_MS=4000, AMBER_MS=2000, ALL_RED_CLEAR_MS=0, RED_MS=6000, STARVATION_MS=45000;
const uint32_t NIGHT_FLASH_MS=500, WIFI_RETRY_MS=5000, WIFI_LOSS_NOTICE_MS=10000;
const uint8_t MAX_QUEUE=20;

Mode mode=MODE_FIXED;
Phase phase=P_ALL_RED;
Signal road1=RED, road2=RED;
uint8_t queue1=0, queue2=0;
uint16_t arrival1Milli=220, arrival2Milli=200; // milli-vehicles per second, from simulation configuration
uint32_t wait1Ms=0, wait2Ms=0, lastTrafficUpdate=0;
bool ipPrinted=false;
uint32_t phaseStarted=0, phaseDuration=ALL_RED_CLEAR_MS, lastNightToggle=0, lastWifiAttempt=0;
bool nightAmberOn=false;
bool nightPending=false;
uint8_t emergencyRoad=0; // 0=no request, 1=Road 1, 2=Road 2; virtual/demo priority request
uint32_t wifiDisconnectedSince=0;
String lastDecision="Boot safety clearance";
String lastError="";
uint32_t transitionCount=0;
// --- REMOTE mode (added): the Python controller is the ONLY decision maker. ---
// Each POST /api/v1/signal carries a TTL. If no valid command arrives before the TTL expires
// (or Wi-Fi drops), the outputs go to ALL RED by themselves (fail-safe watchdog).
const uint32_t REMOTE_TTL_DEFAULT_MS=3000, REMOTE_TTL_MIN_MS=500, REMOTE_TTL_MAX_MS=10000;
uint32_t remoteCmdAt=0, remoteTtlMs=REMOTE_TTL_DEFAULT_MS;

const char* modeName(Mode m) { switch(m){case MODE_FIXED:return "fixed";case MODE_ADAPTIVE:return "adaptive";case MODE_ALL_RED:return "all_red";case MODE_NIGHT:return "night";case MODE_REMOTE:return "remote";} return "unknown"; }
const char* phaseName(Phase p) { switch(p){case P_GREEN_1:return "green_1";case P_AMBER_1:return "amber_1";case P_CLEAR_12:return "clear_12";case P_GREEN_2:return "green_2";case P_AMBER_2:return "amber_2";case P_CLEAR_21:return "clear_21";case P_NIGHT_FLASH:return "night_flash";case P_ALL_RED:return "all_red";case P_REMOTE:return "remote";} return "unknown"; }
const char* signalName(Signal s) { return s==RED?"red":s==AMBER?"amber":s==GREEN?"green":"off"; }

void writeLogical(Signal r1, Signal r2) {
  road1=r1; road2=r2;
  // Software interlock: never command both roads green.
  if (r1==GREEN && r2==GREEN) { road1=RED; road2=RED; lastError="Interlock blocked conflicting greens"; }
  Signal a=road1, b=road2;
  const uint8_t out[6] = {uint8_t(a==RED),uint8_t(a==AMBER),uint8_t(a==GREEN),uint8_t(b==RED),uint8_t(b==AMBER),uint8_t(b==GREEN)};
  for (int i=0;i<6;i++) { digitalWrite(PA[i],out[i]?HIGH:LOW); digitalWrite(PB[i],out[i]?HIGH:LOW); }
}
void enterPhase(Phase p, uint32_t duration, const String& reason) {
  phase=p; phaseStarted=millis(); phaseDuration=duration; lastDecision=reason; transitionCount++;
  switch(p) {
    case P_GREEN_1: writeLogical(GREEN,RED); break;
    case P_AMBER_1: writeLogical(AMBER,RED); break;
    case P_CLEAR_12: case P_CLEAR_21: case P_ALL_RED: case P_REMOTE: writeLogical(RED,RED); break;
    case P_GREEN_2: writeLogical(RED,GREEN); break;
    case P_AMBER_2: writeLogical(RED,AMBER); break;
    case P_NIGHT_FLASH: {
      road1=OFF; road2=OFF;
      const uint8_t out[6]={0,0,0,0,0,0};
      for(int i=0;i<6;i++){digitalWrite(PA[i],LOW);digitalWrite(PB[i],LOW);}
      lastNightToggle=millis(); nightAmberOn=false; break;
    }
  }
}
uint32_t greenDurationFor(uint8_t q, uint32_t waitMs, uint16_t arrivalMilli) {
  // Weighted score: queue contributes 0..20, normalized wait contributes 0..5,
  // and configured arrival demand contributes 0..3. It is deterministic and explainable.
  float waitUnits = min(waitMs, 60000UL) / 6000.0f;
  float arrivalRate = arrivalMilli / 1000.0f;
  float score = 1.0f * q + 0.5f * waitUnits + 2.0f * arrivalRate;
  float ratio = score / (score + 6.0f);
  uint32_t d = GREEN_MIN_MS + uint32_t(ratio * (GREEN_MAX_MS-GREEN_MIN_MS));
  return constrain(d, GREEN_MIN_MS, GREEN_MAX_MS);
}
uint8_t chooseRoad() {
  // Hard fairness guard: serve a road once its queue has waited 45 s, unless the other is also overdue.
  if (wait1Ms >= STARVATION_MS && wait2Ms < STARVATION_MS) return 1;
  if (wait2Ms >= STARVATION_MS && wait1Ms < STARVATION_MS) return 2;
  // queue + normalized wait + arrival score; ties alternate to prevent starvation.
  float d1=queue1 + 0.5f*(min(wait1Ms,60000UL)/6000.0f) + 2.0f*(arrival1Milli/1000.0f);
  float d2=queue2 + 0.5f*(min(wait2Ms,60000UL)/6000.0f) + 2.0f*(arrival2Milli/1000.0f);
  if (d1>d2) return 1;
  if (d2>d1) return 2;
  return phase==P_CLEAR_21 ? 1 : 2;
}
void startCycle() {
  uint8_t road;
  if (emergencyRoad==1 || emergencyRoad==2) { road=emergencyRoad; emergencyRoad=0; }
  else if (mode==MODE_ADAPTIVE) road=chooseRoad();
  else road=(phase==P_AMBER_1 || phase==P_CLEAR_12 || phase==P_GREEN_1 || phase==P_ALL_RED) ? 2 : 1;
  if (road==1) enterPhase(P_GREEN_1, GREEN_MIN_MS, mode==MODE_ADAPTIVE?"Adaptive score selected Road 1":"Fixed-time Road 1 green");
  else enterPhase(P_GREEN_2, GREEN_MIN_MS, mode==MODE_ADAPTIVE?"Adaptive score selected Road 2":"Fixed-time Road 2 green");
}
void applyMode(Mode requested) {
  mode=requested; nightPending=false;
  if (mode==MODE_REMOTE) { remoteCmdAt=0; enterPhase(P_REMOTE,0,"Remote mode: all red until the Python controller sends a command"); }
  else if (mode==MODE_ALL_RED) enterPhase(P_ALL_RED,0,"Manual all-red override");
  else if (mode==MODE_NIGHT) {
    // If a road is green, finish an amber interval before all-red clearance and night flashing.
    if (phase==P_GREEN_1) enterPhase(P_AMBER_1,AMBER_MS,"Night requested: Road 1 amber transition");
    else if (phase==P_GREEN_2) enterPhase(P_AMBER_2,AMBER_MS,"Night requested: Road 2 amber transition");
    else enterPhase(P_ALL_RED,ALL_RED_CLEAR_MS,"Night requested: all-red clearance");
    nightPending=true;
  } else { enterPhase(P_ALL_RED,ALL_RED_CLEAR_MS,"Mode change: safety all-red clearance"); }
}

String jsonEscape(const String& s) { String out=""; for(size_t i=0;i<s.length();i++){char c=s[i]; if(c=='"'||c=='\\')out+='\\'; if(c=='\n'||c=='\r')continue; out+=c;} return out; }
void sendStatus() {
  uint32_t elapsed=millis()-phaseStarted;
  uint32_t remaining=phaseDuration>elapsed?phaseDuration-elapsed:0;
  String j="{";
  j += "\"api_version\":1,";
  j += "\"mode\":\""+String(modeName(mode))+"\",";
  j += "\"phase\":\""+String(phaseName(phase))+"\",";
  j += "\"road1\":\""+String(signalName(road1))+"\",\"road2\":\""+String(signalName(road2))+"\",";
  j += "\"remaining_ms\":"+String(remaining)+",";
  j += "\"remote_ttl_ms\":"+String(remoteTtlMs)+",\"remote_age_ms\":"+String(remoteCmdAt?millis()-remoteCmdAt:0)+",";
  j += "\"ambulance_road\":"+String(emergencyRoad)+",";
  j += "\"queue_estimate\":{\"road1\":"+String(queue1)+",\"road2\":"+String(queue2)+"},";
  j += "\"waiting_estimate_ms\":{\"road1\":"+String(wait1Ms)+",\"road2\":"+String(wait2Ms)+"},";
  j += "\"arrival_demand_veh_s\":{\"road1\":"+String(arrival1Milli/1000.0f,3)+",\"road2\":"+String(arrival2Milli/1000.0f,3)+"},";
  j += "\"wifi_connected\":"+String(WiFi.status()==WL_CONNECTED?"true":"false")+",";
  j += "\"error\":\""+jsonEscape(lastError)+"\",\"decision\":\""+jsonEscape(lastDecision)+"\",";
  j += "\"transitions\":"+String(transitionCount)+"}";
  server.send(200,"application/json",j);
}
String bodyValue(const String& body,const char* key) {
  String needle=String("\"")+key+"\""; int i=body.indexOf(needle); if(i<0)return "";
  i=body.indexOf(':',i+needle.length()); if(i<0)return ""; i++;
  while(i<(int)body.length() && (body[i]==' '||body[i]=='\"'))i++;
  int end=i; while(end<(int)body.length() && body[end]!='}' && body[end]!=',' && body[end]!='\"' && body[end]!=' ' )end++;
  return body.substring(i,end);
}
bool parseBoundedInt(const String& s,int minV,int maxV,int& out) {
  if(!s.length())return false; char* end=nullptr; long v=strtol(s.c_str(),&end,10);
  if(end==s.c_str()||*end!='\0'||v<minV||v>maxV)return false; out=(int)v; return true;
}
void setCors() { server.sendHeader("Access-Control-Allow-Origin","*"); server.sendHeader("Access-Control-Allow-Methods","GET,POST,OPTIONS"); server.sendHeader("Access-Control-Allow-Headers","Content-Type"); }
void handleOptions(){setCors();server.send(204,"text/plain","");}
void handleRoot(){setCors();server.send(200,"text/plain; charset=utf-8","ESP32 Smart Traffic API is online. Run the Vite dashboard separately; see docs/api.md.");}
void handleStatus(){setCors();sendStatus();}
void handleMode(){
  setCors(); String body=server.arg("plain"); String requested=bodyValue(body,"mode");
  if(requested=="fixed")applyMode(MODE_FIXED);
  else if(requested=="adaptive")applyMode(MODE_ADAPTIVE);
  else if(requested=="all_red")applyMode(MODE_ALL_RED);
  else if(requested=="night")applyMode(MODE_NIGHT);
  else if(requested=="remote")applyMode(MODE_REMOTE);
  else { server.send(400,"application/json","{\"error\":\"Invalid mode\",\"allowed\":[\"fixed\",\"adaptive\",\"all_red\",\"night\",\"remote\"]}"); return; }
  server.send(200,"application/json","{\"ok\":true,\"mode\":\""+String(modeName(mode))+"\"}");
}
void handleAmbulance(){
  setCors(); String body=server.arg("plain"); String r=bodyValue(body,"road");
  if(r=="1") emergencyRoad=1;
  else if(r=="2") emergencyRoad=2;
  else if(r=="0" || r=="clear") emergencyRoad=0;
  else { server.send(400,"application/json","{\"error\":\"road must be 1, 2, or 0 to clear\"}"); return; }
  lastDecision = emergencyRoad ? String("Ambulance priority queued for Road ")+String(emergencyRoad) : String("Ambulance priority cleared");
  server.send(200,"application/json",String("{\"ok\":true,\"ambulance_road\":")+String(emergencyRoad)+"}");
}
void handleTraffic(){
  setCors(); String body=server.arg("plain"); int q1,q2; String s1=bodyValue(body,"road1"),s2=bodyValue(body,"road2");
  int w1=0,w2=0,a1=arrival1Milli,a2=arrival2Milli; String sw1=bodyValue(body,"waiting1_ms"),sw2=bodyValue(body,"waiting2_ms"),sa1=bodyValue(body,"arrival1_milli"),sa2=bodyValue(body,"arrival2_milli");
  if(!parseBoundedInt(s1,0,MAX_QUEUE,q1)||!parseBoundedInt(s2,0,MAX_QUEUE,q2)||
     (sw1.length()&&!parseBoundedInt(sw1,0,60000,w1))||(sw2.length()&&!parseBoundedInt(sw2,0,60000,w2))||
     (sa1.length()&&!parseBoundedInt(sa1,0,1500,a1))||(sa2.length()&&!parseBoundedInt(sa2,0,1500,a2))){
    server.send(400,"application/json","{\"error\":\"queues must be 0..20; waiting values 0..60000 ms; arrival values 0..1500 milli-vehicles/s\"}"); return;
  }
  queue1=q1; queue2=q2; wait1Ms=w1; wait2Ms=w2; arrival1Milli=a1; arrival2Milli=a2; lastTrafficUpdate=millis();
  // Browser-provided estimates are simulation data, never physical sensor readings.
  server.send(200,"application/json","{\"ok\":true,\"source\":\"browser_simulation\"}");
}

bool parseSignal(const String& s, Signal& out) {
  if (s=="red") { out=RED; return true; }
  if (s=="amber"||s=="yellow") { out=AMBER; return true; }
  if (s=="green") { out=GREEN; return true; }
  return false;
}
// POST /api/v1/signal  {"road1":"green|amber|red","road2":"...","ttl_ms":3000}  (only in REMOTE mode)
void handleSignal(){
  setCors();
  if (mode!=MODE_REMOTE) { server.send(409,"application/json","{\"error\":\"remote mode required: POST /api/v1/mode {\\\"mode\\\":\\\"remote\\\"}\"}"); return; }
  String body=server.arg("plain"); Signal r1,r2; int ttl=REMOTE_TTL_DEFAULT_MS; String st=bodyValue(body,"ttl_ms");
  if(!parseSignal(bodyValue(body,"road1"),r1)||!parseSignal(bodyValue(body,"road2"),r2)||(st.length()&&!parseBoundedInt(st,REMOTE_TTL_MIN_MS,REMOTE_TTL_MAX_MS,ttl))){
    server.send(400,"application/json","{\"error\":\"road1/road2 must be red|amber|green; ttl_ms 500..10000\"}"); return;
  }
  // Interlock: a road may turn green only if the OTHER road is currently RED on the outputs.
  // (the loop() watchdog forces RED when the TTL expired, so road1/road2 reflect the real outputs)
  if ((r1==GREEN&&r2==GREEN)||(r1==GREEN&&road2!=RED)||(r2==GREEN&&road1!=RED)) {
    writeLogical(RED,RED); lastError="Remote interlock: conflicting command refused, all red"; lastDecision=lastError;
    server.send(409,"application/json","{\"error\":\"interlock: conflicting green refused, outputs set to all red\"}"); return;
  }
  if (r1!=road1||r2!=road2) transitionCount++;
  writeLogical(r1,r2); remoteCmdAt=millis(); remoteTtlMs=ttl; phase=P_REMOTE; lastError="";
  lastDecision=String("Remote command: road1=")+signalName(road1)+" road2="+signalName(road2);
  server.send(200,"application/json",String("{\"ok\":true,\"road1\":\"")+signalName(road1)+"\",\"road2\":\""+signalName(road2)+"\"}");
}
void handleNotFound(){setCors();server.send(404,"application/json","{\"error\":\"Not found\"}");}

void setup(){
  Serial.begin(115200);
  for(int i=0;i<6;i++){pinMode(PA[i],OUTPUT);pinMode(PB[i],OUTPUT);}
  // Boot into all red before starting Wi-Fi or HTTP.
  writeLogical(RED,RED); phase=P_ALL_RED; phaseStarted=millis(); phaseDuration=RED_MS;
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  lastWifiAttempt=millis();
  server.on("/",HTTP_GET,handleRoot);
  server.on("/api/v1/status",HTTP_GET,handleStatus);
  server.on("/api/v1/mode",HTTP_POST,handleMode);
  server.on("/api/v1/traffic",HTTP_POST,handleTraffic);
  server.on("/api/v1/ambulance",HTTP_POST,handleAmbulance);
  server.on("/api/v1/signal",HTTP_POST,handleSignal);
  server.on("/api/v1/status",HTTP_OPTIONS,handleOptions);
  server.on("/api/v1/mode",HTTP_OPTIONS,handleOptions);
  server.on("/api/v1/traffic",HTTP_OPTIONS,handleOptions);
  server.on("/api/v1/ambulance",HTTP_OPTIONS,handleOptions);
  server.on("/api/v1/signal",HTTP_OPTIONS,handleOptions);
  server.onNotFound(handleNotFound); server.begin();
  Serial.println("Smart Traffic API started; boot state all red.");
  if(WiFi.status()==WL_CONNECTED){Serial.print("ESP32 IP: ");Serial.println(WiFi.localIP());ipPrinted=true;}
}
void loop(){
  server.handleClient(); uint32_t now=millis();
  if(WiFi.status()==WL_CONNECTED && !ipPrinted){Serial.print("ESP32 IP: ");Serial.println(WiFi.localIP());ipPrinted=true;}
  if(lastTrafficUpdate!=0 && now-lastTrafficUpdate>5000){queue1=queue2=0;wait1Ms=wait2Ms=0;arrival1Milli=arrival2Milli=0;}
  if(WiFi.status()!=WL_CONNECTED){
    if(wifiDisconnectedSince==0)wifiDisconnectedSince=now;
    if(now-lastWifiAttempt>=WIFI_RETRY_MS){lastWifiAttempt=now;WiFi.reconnect();}
    // Lab policy: continue the last local schedule; dashboard commands are unavailable.
    // This is not a certified real-world fail-safe strategy.
  } else wifiDisconnectedSince=0;

  if(mode==MODE_REMOTE){
    // Watchdog: no fresh command (TTL) or no Wi-Fi -> ALL RED. The firmware never decides a green by itself here.
    bool expired = remoteCmdAt==0 || (now-remoteCmdAt)>remoteTtlMs || WiFi.status()!=WL_CONNECTED;
    if(expired && (road1!=RED||road2!=RED)){ writeLogical(RED,RED); lastError="Remote watchdog: TTL expired or Wi-Fi lost, all red"; lastDecision=lastError; transitionCount++; }
    return;
  }
  if(mode==MODE_ALL_RED){writeLogical(RED,RED);return;}
  if(mode==MODE_NIGHT && nightPending){
    if(now-phaseStarted>=phaseDuration){
      if(phase==P_AMBER_1 || phase==P_AMBER_2) enterPhase(P_ALL_RED,ALL_RED_CLEAR_MS,"Night transition: all-red clearance");
      else if(phase==P_ALL_RED){enterPhase(P_NIGHT_FLASH,0,"Night mode: flashing amber on both roads, red outputs off");nightPending=false;}
    }
    return;
  }
  if(mode==MODE_NIGHT){
    if(now-lastNightToggle>=NIGHT_FLASH_MS){lastNightToggle=now;nightAmberOn=!nightAmberOn;
      road1=nightAmberOn?AMBER:OFF;road2=nightAmberOn?AMBER:OFF;
      // Night mode flashes amber on both roads; no green is ever commanded.
      const uint8_t out[6]={0,uint8_t(nightAmberOn),0,0,uint8_t(nightAmberOn),0};
      for(int i=0;i<6;i++){digitalWrite(PA[i],out[i]?HIGH:LOW);digitalWrite(PB[i],out[i]?HIGH:LOW);}
    } return;
  }
  if(now-phaseStarted<phaseDuration)return;
  switch(phase){
    case P_ALL_RED: startCycle(); break;
    case P_GREEN_1: enterPhase(P_AMBER_1,AMBER_MS,"Road 1 green ended; amber transition"); break;
    case P_AMBER_1: startCycle(); break;
    case P_CLEAR_12: startCycle(); break;
    case P_GREEN_2: enterPhase(P_AMBER_2,AMBER_MS,"Road 2 green ended; amber transition"); break;
    case P_AMBER_2: startCycle(); break;
    case P_CLEAR_21: startCycle(); break;
    case P_NIGHT_FLASH: break;
  }
}
