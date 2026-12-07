"""Génère node_red/flows_carrefour.json (à importer dans Node-RED : menu ☰ → Importer → Deploy).

Organisation des nœuds (onglet « 🚦 Carrefour intelligent ») : 6 groupes qui suivent la chaîne du projet
  ① Capteur (caméra + YOLO)  ② Décision (contrôleur / IA)  ③ Actionneur (ESP32)
  ④ Qualité de service MQTT  ⑤ Commandes (Node-RED → système)  ⑥ Moniteur d'architecture
+ un onglet « 📘 Documentation » (nœuds commentaires : architecture, protocoles, QoS, étapes).
Tableau de bord (http://127.0.0.1:1880/ui) : pages « Supervision » et « Architecture & MQTT ».

Lancer :  python node_red/construire_flux.py
"""
from __future__ import annotations

import json
from pathlib import Path

FLOW, DOC = "flow_carrefour", "flow_doc"
nodes: list[dict] = []


def add(n: dict) -> dict:
    nodes.append(n)
    return n


# ---------------------------------------------------------------- configuration
add({"id": FLOW, "type": "tab", "label": "🚦 Carrefour intelligent", "disabled": False,
     "info": "Chaîne IoT du feu intelligent : capteur → décision → actionneur, via MQTT (Mosquitto)."})
add({"id": DOC, "type": "tab", "label": "📘 Documentation du projet", "disabled": False,
     "info": "Explications : architecture, MQTT, QoS, testament, étapes."})
add({"id": "v3_broker1", "type": "mqtt-broker", "name": "Mosquitto local", "broker": "127.0.0.1", "port": "1883",
     "clientid": "nodered-carrefour", "autoConnect": True, "usetls": False, "protocolVersion": "4", "keepalive": "30",
     "cleansession": True, "birthTopic": "carrefour/nodered/en_ligne", "birthQos": "1", "birthPayload": "1",
     "birthRetain": "true", "closeTopic": "carrefour/nodered/en_ligne", "closeQos": "1", "closePayload": "0",
     "closeRetain": "true", "willTopic": "carrefour/nodered/en_ligne", "willQos": "1", "willPayload": "0",
     "willRetain": "true"})
add({"id": "v3_uibase1", "type": "ui_base", "theme": {
    "name": "theme-dark",
    "lightTheme": {"default": "#0094CE", "baseColor": "#0094CE", "baseFont": "-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif", "edited": False},
    "darkTheme": {"default": "#097479", "baseColor": "#2f80ed", "baseFont": "-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif", "edited": True, "reset": False},
    "customTheme": {"name": "Untitled Theme 1", "default": "#4B7930", "baseColor": "#4B7930", "baseFont": "-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif"},
    "themeState": {"base-color": {"default": "#097479", "value": "#2f80ed", "edited": True},
                   "page-titlebar-backgroundColor": {"value": "#13233a", "edited": True},
                   "page-backgroundColor": {"value": "#0e1116", "edited": True},
                   "page-sidebar-backgroundColor": {"value": "#10151c", "edited": True},
                   "group-textColor": {"value": "#4fa3ff", "edited": True},
                   "group-borderColor": {"value": "#232e3d", "edited": True},
                   "group-backgroundColor": {"value": "#151b24", "edited": True},
                   "widget-textColor": {"value": "#e8edf2", "edited": True},
                   "widget-backgroundColor": {"value": "#2f80ed", "edited": True},
                   "widget-borderColor": {"value": "#151b24", "edited": True},
                   "base-font": {"value": "-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif"}},
    "angularTheme": {"primary": "indigo", "accents": "blue", "warn": "red", "background": "grey", "palette": "dark"}},
    "site": {"name": "Feu intelligent IoT", "hideToolbar": "false", "allowSwipe": "true", "lockMenu": "false",
             "allowTempTheme": "true", "dateFormat": "DD/MM/YYYY",
             "sizes": {"sx": 48, "sy": 48, "gx": 6, "gy": 6, "cx": 6, "cy": 6, "px": 0, "py": 0}}})
add({"id": "v3_tab_sup", "type": "ui_tab", "name": "Supervision", "icon": "fa-traffic-light", "order": 1,
     "disabled": False, "hidden": False})
add({"id": "v3_tab_arch", "type": "ui_tab", "name": "Architecture & MQTT", "icon": "fa-sitemap", "order": 2,
     "disabled": False, "hidden": False})
for gid, name, tab, order, width in [
        ("v3_g_feux", "🚦 Feux — décision", "v3_tab_sup", 1, 6), ("v3_g_cam", "🎥 Caméra (YOLO)", "v3_tab_sup", 2, 6),
        ("v3_g_traf", "🚗 Jumeau numérique SUMO", "v3_tab_sup", 3, 8), ("v3_g_esp", "💡 ESP32", "v3_tab_sup", 4, 6),
        ("v3_g_cmd", "🎛️ Commandes (QoS 1)", "v3_tab_sup", 5, 6),
        ("v3_g_arch", "🔁 Chaîne IoT en direct", "v3_tab_arch", 1, 16), ("v3_g_top", "📨 Sujets MQTT", "v3_tab_arch", 2, 10),
        ("v3_g_qos", "📶 Qualité de service", "v3_tab_arch", 3, 8)]:
    add({"id": gid, "type": "ui_group", "name": name, "tab": tab, "order": order, "disp": True, "width": str(width),
         "collapse": False, "className": ""})

# ---------------------------------------------------------------- outils de mise en page
COLW, ROWH = 330, 60
groups: dict[str, list[str]] = {}


def node(gid: str, col: int, row: int, y0: int, n: dict) -> dict:
    n.setdefault("z", FLOW)
    n["x"], n["y"] = 230 + col * COLW, y0 + row * ROWH
    n["g"] = gid
    groups.setdefault(gid, []).append(n["id"])
    return add(n)


def comment(gid, col, row, y0, nid, name, info):
    return node(gid, col, row, y0, {"id": nid, "type": "comment", "name": name, "info": info, "wires": []})


def mqtt_in(gid, col, row, y0, nid, topic, qos, wires):
    return node(gid, col, row, y0, {"id": nid, "type": "mqtt in", "name": f"{topic}  (QoS {qos})", "topic": topic,
                                "qos": str(qos), "datatype": "auto-detect", "broker": "v3_broker1", "nl": False,
                                "rap": True, "rh": 0, "inputs": 0, "wires": [wires]})


def mqtt_out(gid, col, row, y0, nid, topic, qos):
    return node(gid, col, row, y0, {"id": nid, "type": "mqtt out", "name": f"{topic}  (QoS {qos})", "topic": topic,
                                "qos": str(qos), "retain": "false", "respTopic": "", "contentType": "",
                                "userProps": "", "correl": "", "expiry": "", "broker": "v3_broker1", "wires": []})


def func(gid, col, row, y0, nid, name, code, wires, outputs=1, info=""):
    return node(gid, col, row, y0, {"id": nid, "type": "function", "name": name, "func": code, "outputs": outputs,
                                "noerr": 0, "initialize": "", "finalize": "", "libs": [], "info": info,
                                "wires": wires})


def ui_text(gid, col, row, y0, nid, group, order, label, fmt, width=6):
    return node(gid, col, row, y0, {"id": nid, "type": "ui_text", "group": group, "order": order, "width": str(width),
                                "height": "1", "name": label, "label": label, "format": fmt,
                                "layout": "row-spread", "className": "", "wires": []})


def ui_tpl(gid, col, row, y0, nid, group, order, name, html, width, height):
    return node(gid, col, row, y0, {"id": nid, "type": "ui_template", "group": group, "name": name, "order": order,
                                "width": str(width), "height": str(height), "format": html, "storeOutMessages": True,
                                "fwdInMessages": False, "resendOnRefresh": True, "templateScope": "local",
                                "className": "", "wires": [[]]})


def ui_chart(gid, col, row, y0, nid, group, order, label, width, height, ymin=""):
    return node(gid, col, row, y0, {"id": nid, "type": "ui_chart", "name": label, "group": group, "order": order,
                                "width": str(width), "height": str(height), "label": label, "chartType": "line",
                                "legend": "true", "xformat": "HH:mm:ss", "interpolate": "linear", "nodata": "",
                                "dot": False, "ymin": ymin, "ymax": "", "removeOlder": "2", "removeOlderPoints": "",
                                "removeOlderUnit": "60", "cutout": 0, "useOneColor": False, "useUTC": False,
                                "colors": ["#4fa3ff", "#f39c12", "#2ecc71", "#9b59b6", "#e74c3c", "#1abc9c",
                                           "#f1c40f", "#95a5a6", "#34495e"],
                                "outputs": 1, "useDifferentColor": False, "className": "", "wires": [[]]})


def ui_gauge(gid, col, row, y0, nid, group, order, title, unit, mx):
    return node(gid, col, row, y0, {"id": nid, "type": "ui_gauge", "name": title, "group": group, "order": order,
                                "width": "3", "height": "3", "gtype": "donut", "title": title, "label": unit,
                                "format": "{{value}}", "min": 0, "max": mx,
                                "colors": ["#2ecc71", "#f1c40f", "#e74c3c"], "seg1": "", "seg2": "", "diff": False,
                                "className": "", "wires": []})


def ui_button(gid, col, row, y0, nid, group, order, label, payload, wire, bg=""):
    return node(gid, col, row, y0, {"id": nid, "type": "ui_button", "name": label, "group": group, "order": order,
                                "width": "3", "height": "1", "passthru": False, "label": label, "tooltip": "",
                                "color": "", "bgcolor": bg, "className": "", "icon": "", "payload": payload,
                                "payloadType": "json", "topic": "", "topicType": "str", "wires": [[wire]]})


# ---------------------------------------------------------------- ① capteur : caméra + YOLO
Y = 80
comment("G1", 0, 0, Y, "c1", "① CAPTEUR : la vidéo (caméra) analysée par YOLO",
        "Le script Python analyse la vidéo et publie chaque seconde sur **carrefour/video/comptage** "
        "(QoS 0 : une mesure perdue est remplacée par la suivante).\n\nContenu : véhicules présents / à l'arrêt "
        "par axe, piétons, cumuls.")
mqtt_in("G1", 0, 1, Y, "in_cam", "carrefour/video/comptage", 0, ["fn_cam"])
func("G1", 1, 1, Y, "fn_cam", "valider + répartir",
     "const p = msg.payload;\nif (typeof p !== 'object' || p.a_presents === undefined) { node.warn('message caméra invalide'); return null; }\n"
     "node.status({fill:'green', shape:'dot', text:`A ${p.a_presents} · B ${p.b_presents} · 🚶 ${p.pietons}`});\n"
     "return [{payload:p.a_presents}, {payload:p.b_presents}, {payload:p.pietons},\n"
     " [{topic:'arrêt A', payload:p.a_arret}, {topic:'arrêt B', payload:p.b_arret}, {topic:'piétons', payload:p.pietons}]];",
     [["ga_camA"], ["ga_camB"], ["txt_ped"], ["ch_cam"]], outputs=4,
     info="Vérifie le message JSON puis l'envoie vers les jauges et le graphique.")
ui_gauge("G1", 2, 0, Y, "ga_camA", "v3_g_cam", 1, "Axe A", "véhicules", 20)
ui_gauge("G1", 2, 1, Y, "ga_camB", "v3_g_cam", 2, "Axe B", "véhicules", 20)
ui_text("G1", 2, 2, Y, "txt_ped", "v3_g_cam", 3, "🚶 Piétons", "{{msg.payload}}")
ui_chart("G1", 2, 3, Y, "ch_cam", "v3_g_cam", 4, "Files et piétons (caméra)", 6, 4)

# ---------------------------------------------------------------- ② décision : contrôleur / IA
Y = 420
comment("G2", 0, 0, Y, "c2", "② DÉCISION : le contrôleur (Python + SUMO)",
        "Le contrôleur lit les files (caméra ou jumeau SUMO), décide la couleur et la durée des feux, et publie "
        "**carrefour/feux/etat** chaque seconde (QoS 0) et **carrefour/stats**.\n\nNode-RED affiche, trace les "
        "files et lève une alerte si une file dépasse 15 véhicules.")
mqtt_in("G2", 0, 1, Y, "in_etat", "carrefour/feux/etat", 0, ["tpl_feux", "fn_files", "fn_alerte"])
func("G2", 1, 1, Y, "fn_files", "files A / B",
     "const p = msg.payload;\nnode.status({fill: p.sig_a==='green'?'green':'red', shape:'dot', text:`${p.phase} · files ${p.queue_a}/${p.queue_b}`});\n"
     "return [[{topic:'File A', payload:p.queue_a}, {topic:'File B', payload:p.queue_b}]];", [["ch_files"]])
func("G2", 1, 2, Y, "fn_alerte", "alerte bouchon (≥ 15)",
     "const p = msg.payload; const lim = 15; let a = null;\nif (p.queue_a >= lim) a = 'Axe A : ' + p.queue_a + ' véhicules en file';\n"
     "else if (p.queue_b >= lim) a = 'Axe B : ' + p.queue_b + ' véhicules en file';\nif (!a) return null;\n"
     "const now = Date.now(); if (now - (context.get('t') || 0) < 30000) return null; context.set('t', now);\n"
     "return {topic: '⚠️ Bouchon', payload: a};", [["toast"]])
node("G2", 2, 2, Y, {"id": "toast", "type": "ui_toast", "position": "top right", "displayTime": "5",
                     "highlight": "#e74c3c", "sendall": True, "outputs": 0, "ok": "OK", "cancel": "", "raw": False,
                     "className": "", "topic": "", "name": "notification", "wires": []})
ui_tpl("G2", 2, 0, Y, "tpl_feux", "v3_g_feux", 1, "feux A / B", """<style>
.feux{display:flex;justify-content:center;gap:28px;margin-top:6px}.feu{background:#0b0e12;padding:8px 10px;border-radius:14px;border:1px solid #232e3d}
.lampe{width:34px;height:34px;border-radius:50%;margin:6px auto;background:#262b31;transition:all .2s}
.r{background:#ff3b30;box-shadow:0 0 16px #ff3b30}.y{background:#ffc21a;box-shadow:0 0 16px #ffc21a}.g{background:#1bff5a;box-shadow:0 0 16px #1bff5a}
.lab{text-align:center;font-weight:600;color:#9fb3c8}.why{font-size:13px;opacity:.9;text-align:center;margin-top:8px}</style>
<div class="feux">
 <div><div class="lab">Axe A</div><div class="feu"><div class="lampe" ng-class="{r: msg.payload.sig_a=='red'}"></div>
  <div class="lampe" ng-class="{y: msg.payload.sig_a=='yellow'}"></div><div class="lampe" ng-class="{g: msg.payload.sig_a=='green'}"></div></div></div>
 <div><div class="lab">Axe B</div><div class="feu"><div class="lampe" ng-class="{r: msg.payload.sig_b=='red'}"></div>
  <div class="lampe" ng-class="{y: msg.payload.sig_b=='yellow'}"></div><div class="lampe" ng-class="{g: msg.payload.sig_b=='green'}"></div></div></div>
</div>
<div class="why"><b>{{msg.payload.phase}}</b> — {{msg.payload.reason}}</div>""", 6, 6)
ui_chart("G2", 2, 1, Y, "ch_files", "v3_g_traf", 1, "Files d'attente SUMO (véhicules à l'arrêt)", 8, 4, "0")
mqtt_in("G2", 0, 3, Y, "in_stats", "carrefour/stats", 0, ["txt_wait", "txt_pass"])
ui_text("G2", 1, 3, Y, "txt_wait", "v3_g_traf", 2, "⏱️ Attente moyenne", "{{msg.payload.mean_wait_s}} s", 8)
ui_text("G2", 1, 4, Y, "txt_pass", "v3_g_traf", 3, "🚗 Passés au carrefour / dans le réseau",
        "{{msg.payload.passed_junction}} / {{msg.payload.in_network}}", 8)

# ---------------------------------------------------------------- ③ actionneur : ESP32
Y = 800
comment("G3", 0, 0, Y, "c3", "③ ACTIONNEUR : l'ESP32 et ses LED",
        "Le contrôleur envoie l'ordre sur **carrefour/feux/commande** (QoS 1 : il doit arriver).\n"
        "L'ESP32 répond sur **carrefour/esp32/ack**, publie son état sur **carrefour/esp32/etat**.\n\n"
        "**Testament (Last Will)** : si l'ESP32 se déconnecte brutalement, le broker publie lui-même « 0 » sur "
        "**carrefour/esp32/en_ligne** (message retenu).")
mqtt_in("G3", 0, 1, Y, "in_online", "carrefour/esp32/en_ligne", 1, ["fn_online"])
func("G3", 1, 1, Y, "fn_online", "en ligne ?",
     "const on = String(msg.payload) === '1';\nnode.status({fill: on?'green':'red', shape:'dot', text: on?'connecté':'hors ligne'});\n"
     "msg.payload = on ? '🟢 connecté' : '🔴 hors ligne (testament MQTT)';\nreturn msg;", [["txt_online"]])
ui_text("G3", 2, 1, Y, "txt_online", "v3_g_esp", 1, "Carte ESP32", "{{msg.payload}}")
mqtt_in("G3", 0, 2, Y, "in_espetat", "carrefour/esp32/etat", 0, ["fn_espetat", "trg_watch"])
func("G3", 1, 2, Y, "fn_espetat", "LED + Wi-Fi",
     "const p = msg.payload; const ic = {red:'🔴', yellow:'🟡', green:'🟢'};\n"
     "return [{payload: `${p.mode} · route 1 ${ic[p.road1]||p.road1} · route 2 ${ic[p.road2]||p.road2}`}, {payload: p.rssi + ' dBm'}];",
     [["txt_espetat"], ["txt_rssi"]], outputs=2)
ui_text("G3", 2, 2, Y, "txt_espetat", "v3_g_esp", 2, "LED", "{{msg.payload}}")
ui_text("G3", 2, 3, Y, "txt_rssi", "v3_g_esp", 3, "Signal Wi-Fi", "{{msg.payload}}")
node("G3", 1, 3, Y, {"id": "trg_watch", "type": "trigger", "name": "chien de garde : 10 s sans état",
                     "op1": "", "op2": "⚠️ aucun état depuis 10 s", "op1type": "nul", "op2type": "str",
                     "duration": "10", "extend": True, "overrideDelay": False, "units": "s", "reset": "",
                     "bytopic": "all", "topic": "topic", "outputs": 1, "wires": [["txt_watch"]]})
ui_text("G3", 2, 4, Y, "txt_watch", "v3_g_esp", 4, "Surveillance", "{{msg.payload}}")
mqtt_in("G3", 0, 4, Y, "in_ack", "carrefour/esp32/ack", 0, ["fn_ack"])
func("G3", 1, 4, Y, "fn_ack", "compter les accusés",
     "const n = (context.get('n') || 0) + 1; context.set('n', n);\nnode.status({text: n + ' accusés'});\n"
     "return {payload: n + ' ordres confirmés par la carte'};", [["txt_ack"]])
ui_text("G3", 2, 5, Y, "txt_ack", "v3_g_esp", 5, "Accusés de réception", "{{msg.payload}}")

# ---------------------------------------------------------------- ④ qualité de service
Y = 1220
comment("G4", 0, 0, Y, "c4", "④ QUALITÉ DE SERVICE MQTT",
        "Le moniteur QoS (Python) mesure pour chaque sujet : latence, pertes (trous dans les numéros de séquence), "
        "doublons et débit, plus l'acquittement du broker (PUBACK, QoS 1) et l'aller-retour ESP32. Il publie sur "
        "**carrefour/qos**.")
mqtt_in("G4", 0, 1, Y, "in_qos", "carrefour/qos", 0, ["tpl_qos", "fn_lat"])
func("G4", 1, 1, Y, "fn_lat", "latences (ms)",
     "const s = msg.payload.sujets || {}; const out = [];\nconst pick = {'carrefour/feux/etat':'feux/etat', 'carrefour/feux/commande':'feux/commande', 'carrefour/video/comptage':'vidéo'};\n"
     "for (const k in pick) { if (s[k] && s[k].latence_moy_ms !== null) out.push({topic: pick[k], payload: s[k].latence_moy_ms}); }\n"
     "if (msg.payload.rtt_esp32_moy_ms !== null) out.push({topic:'aller-retour ESP32', payload: msg.payload.rtt_esp32_moy_ms});\nreturn [out];",
     [["ch_lat"]])
ui_chart("G4", 2, 1, Y, "ch_lat", "v3_g_qos", 2, "Latence MQTT (ms)", 8, 4, "0")
ui_tpl("G4", 2, 0, Y, "tpl_qos", "v3_g_qos", 1, "tableau QoS", """<style>.q{width:100%;font-size:12px;border-collapse:collapse}.q th{color:#9fb3c8;font-weight:600;text-align:center;padding:3px}
.q td{text-align:center;padding:3px;border-top:1px solid #232e3d}.q td:first-child,.q th:first-child{text-align:left}.ok{color:#2ecc71}.ko{color:#ff6b5b}</style>
<table class="q"><tr><th>sujet</th><th>QoS</th><th>reçus</th><th>perte</th><th>latence</th><th>msg/s</th></tr>
<tr ng-repeat="(k, s) in msg.payload.sujets"><td>{{k.replace('carrefour/','')}}</td><td>{{s.qos}}</td><td>{{s.recus}}</td>
<td ng-class="{ok: s.perte_pct==0, ko: s.perte_pct>0}">{{s.perte_pct}} %</td><td>{{s.latence_moy_ms}} ms</td><td>{{s.debit_msg_s}}</td></tr></table>
<p style="font-size:12px;color:#9fb3c8">PUBACK broker (QoS 1) : <b>{{msg.payload.puback_moy_ms}} ms</b> · aller-retour ESP32 : <b>{{msg.payload.rtt_esp32_moy_ms}} ms</b></p>""", 8, 5)

# ---------------------------------------------------------------- ⑤ commandes
Y = 1480
comment("G5", 0, 0, Y, "c5", "⑤ COMMANDES : Node-RED → système (QoS 1)",
        "Les boutons du tableau de bord envoient une commande JSON. Le nœud « horodater + valider » ajoute l'heure "
        "et un numéro, refuse les actions inconnues, puis publie sur **carrefour/cmd** (contrôleur) ou "
        "**carrefour/esp32/mode** (carte), en QoS 1 : une commande ne doit pas se perdre.")
for i, (bid, lab, pay, bg) in enumerate([
        ("bt_urg", "🚨 Urgence", '{"action": "urgence"}', "#c0392b"),
        ("bt_rep", "✅ Reprendre", '{"action": "reprendre"}', "#27ae60"),
        ("bt_pause", "⏸ Pause", '{"action": "pause"}', "#34495e"),
        ("bt_cont", "▶ Continuer", '{"action": "continuer"}', "#2f80ed")]):
    ui_button("G5", 0, 1 + i, Y, bid, "v3_g_cmd", 1 + i, lab, pay, "fn_cmd", bg)
func("G5", 1, 2, Y, "fn_cmd", "horodater + valider",
     "const ok = ['urgence','reprendre','pause','continuer'];\nif (!ok.includes(msg.payload.action)) { node.warn('commande refusée'); return null; }\n"
     "const seq = (context.get('seq') || 0) + 1; context.set('seq', seq);\nmsg.payload.seq = seq; msg.payload.ts = Date.now() / 1000; msg.payload.source = 'node-red';\n"
     "node.status({fill:'blue', shape:'ring', text: msg.payload.action + ' #' + seq});\nreturn msg;", [["out_cmd"]])
mqtt_out("G5", 2, 2, Y, "out_cmd", "carrefour/cmd", 1)
ui_button("G5", 0, 5, Y, "bt_auto", "v3_g_cmd", 5, "ESP32 : auto", '{"mode": "auto"}', "out_mode", "")
ui_button("G5", 0, 6, Y, "bt_nuit", "v3_g_cmd", 6, "ESP32 : nuit", '{"mode": "nuit"}', "out_mode", "")
mqtt_out("G5", 2, 5, Y, "out_mode", "carrefour/esp32/mode", 1)

# ---------------------------------------------------------------- ⑥ moniteur d'architecture
Y = 1960
comment("G6", 0, 0, Y, "c6", "⑥ MONITEUR : tous les messages (carrefour/#)",
        "Abonnement à **carrefour/#** (le # = tous les sous-sujets). Chaque message est compté par sujet ; une fois "
        "par seconde on calcule le débit (msg/s) et on anime le schéma de la page « Architecture & MQTT ».")
mqtt_in("G6", 0, 1, Y, "in_all", "carrefour/#", 0, ["fn_count"])
func("G6", 1, 1, Y, "fn_count", "compter par sujet",
     "const c = flow.get('compte') || {}; const k = msg.topic;\nc[k] = c[k] || {n: 0, last: 0, prev: 0, extrait: ''};\n"
     "c[k].n++; c[k].last = Date.now();\nlet p = msg.payload; try { p = typeof p === 'string' ? p : JSON.stringify(p); } catch (e) {}\n"
     "c[k].extrait = String(p).slice(0, 70);\nflow.set('compte', c);\nreturn null;", [[]])
node("G6", 0, 2, Y, {"id": "tick", "type": "inject", "name": "chaque seconde", "props": [{"p": "payload"}],
                     "repeat": "1", "crontab": "", "once": True, "onceDelay": "1", "topic": "", "payload": "",
                     "payloadType": "date", "wires": [["fn_rate"]]})
func("G6", 1, 2, Y, "fn_rate", "débit + activité",
     "const c = flow.get('compte') || {}; const now = Date.now(); const out = {};\n"
     "const qos = {'carrefour/video/comptage':0,'carrefour/feux/etat':0,'carrefour/feux/commande':1,'carrefour/esp32/ack':0,'carrefour/esp32/etat':0,'carrefour/esp32/en_ligne':1,'carrefour/stats':0,'carrefour/qos':0,'carrefour/cmd':1,'carrefour/esp32/mode':1,'carrefour/nodered/en_ligne':1};\n"
     "for (const k in c) { const r = c[k].n - c[k].prev; c[k].prev = c[k].n;\n"
     "  out[k] = {n: c[k].n, rate: r, actif: now - c[k].last < 1500, age: Math.round((now - c[k].last)/1000), qos: qos[k] ?? '?', extrait: c[k].extrait}; }\n"
     "flow.set('compte', c);\nreturn {payload: out};", [["tpl_arch", "tpl_topics"]])
ARCH = r"""<style>
.arch{width:100%;font-family:Segoe UI,Roboto,sans-serif}.arch svg{width:100%;height:auto}
.bx rect{fill:#151b24;stroke:#2d3a4d;stroke-width:2;rx:14}.bx text{fill:#e8edf2;font-size:15px;font-weight:600;text-anchor:middle}
.bx .s{fill:#93a4b8;font-size:11.5px;font-weight:400}.ln{stroke:#2d3a4d;stroke-width:3;fill:none !important;marker-end:url(#ar)}
.ln.on{stroke:#4fa3ff;stroke-width:3;stroke-dasharray:10 7;animation:fl .6s linear infinite;fill:none !important}
.lb{fill:#9fb3c8;font-size:11px;text-anchor:middle}.lb.on{fill:#cfe4ff;font-weight:600}
.q1{fill:#ffc21a}.q0{fill:#7f8c8d}
@keyframes fl{to{stroke-dashoffset:-17}}.broker rect{fill:#13233a;stroke:#4fa3ff}
</style>
<div class="arch"><svg viewBox="0 0 1100 430">
<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="12" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto"><path d="M0,0L10,5L0,10z" fill="#4f6178"/></marker></defs>
<g class="bx"><rect x="20" y="40" width="200" height="80"/><text x="120" y="75">🎥 Caméra + YOLO</text><text class="s" x="120" y="98">Python · OpenCV</text></g>
<g class="bx"><rect x="20" y="300" width="200" height="80"/><text x="120" y="335">🤖 Contrôleur / IA</text><text class="s" x="120" y="358">Python · SUMO (TraCI)</text></g>
<g class="bx broker"><rect x="440" y="160" width="220" height="100"/><text x="550" y="200">📡 Mosquitto</text><text class="s" x="550" y="224">broker MQTT · port 1883</text></g>
<g class="bx"><rect x="880" y="40" width="200" height="80"/><text x="980" y="75">💡 ESP32</text><text class="s" x="980" y="98">LED · Wi-Fi · PubSubClient</text></g>
<g class="bx"><rect x="880" y="300" width="200" height="80"/><text x="980" y="335">📊 Node-RED</text><text class="s" x="980" y="358">tableau de bord · commandes</text></g>
<path class="ln" ng-class="{on: on('carrefour/video/comptage')}" d="M220,80 C330,80 360,180 440,190"/>
<text class="lb" ng-class="{on: on('carrefour/video/comptage')}" x="330" y="110">video/comptage · QoS 0 · {{r('carrefour/video/comptage')}}/s</text>
<path class="ln" ng-class="{on: on('carrefour/feux/etat')}" d="M220,330 C330,330 360,250 440,240"/>
<text class="lb" ng-class="{on: on('carrefour/feux/etat')}" x="320" y="300">feux/etat + stats · QoS 0 · {{r('carrefour/feux/etat')}}/s</text>
<path class="ln" ng-class="{on: on('carrefour/feux/commande')}" d="M660,185 C760,170 790,80 880,80"/>
<text class="lb" ng-class="{on: on('carrefour/feux/commande')}" x="770" y="112">feux/commande · <tspan class="q1">QoS 1</tspan> · {{r('carrefour/feux/commande')}}/s</text>
<path class="ln" ng-class="{on: on('carrefour/esp32/etat') || on('carrefour/esp32/ack')}" d="M880,100 C800,130 740,200 660,205"/>
<text class="lb" ng-class="{on: on('carrefour/esp32/etat') || on('carrefour/esp32/ack')}" x="800" y="165">esp32/ack + etat · QoS 0</text>
<path class="ln" ng-class="{on: on('carrefour/qos') || on('carrefour/feux/etat')}" d="M660,235 C760,250 790,340 880,340"/>
<text class="lb" ng-class="{on: on('carrefour/qos') || on('carrefour/feux/etat')}" x="770" y="282">tous les sujets (carrefour/#)</text>
<path class="ln" ng-class="{on: on('carrefour/cmd')}" d="M880,360 C700,410 400,410 220,360"/>
<text class="lb" ng-class="{on: on('carrefour/cmd')}" x="550" y="415">cmd (urgence, pause…) · <tspan class="q1">QoS 1</tspan></text>
<text x="550" y="140" class="lb">ESP32 : <tspan ng-style="{fill: esp()=='1' ? '#2ecc71' : '#ff6b5b'}">{{esp()=='1' ? 'en ligne' : 'hors ligne'}}</tspan> (testament MQTT)</text>
</svg></div>
<script>(function(scope){
 scope.on = function(k){ return scope.msg && scope.msg.payload && scope.msg.payload[k] && scope.msg.payload[k].actif; };
 scope.r = function(k){ return (scope.msg && scope.msg.payload && scope.msg.payload[k]) ? scope.msg.payload[k].rate : 0; };
 scope.esp = function(){ const p = scope.msg && scope.msg.payload && scope.msg.payload['carrefour/esp32/en_ligne']; return p ? p.extrait : '0'; };
})(scope);</script>"""
ui_tpl("G6", 2, 1, Y, "tpl_arch", "v3_g_arch", 1, "schéma animé", ARCH, 16, 8)
ui_tpl("G6", 2, 2, Y, "tpl_topics", "v3_g_top", 1, "tableau des sujets", """<style>.t{width:100%;font-size:12px;border-collapse:collapse}.t th{color:#9fb3c8;text-align:left;padding:3px}
.t td{padding:3px;border-top:1px solid #232e3d}.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#3a4656;margin-right:6px}.dot.on{background:#2ecc71;box-shadow:0 0 8px #2ecc71}
.ex{color:#7f8fa3;font-family:monospace;font-size:11px}</style>
<table class="t"><tr><th>sujet</th><th>QoS</th><th>reçus</th><th>msg/s</th><th>dernier message</th></tr>
<tr ng-repeat="(k, s) in msg.payload"><td><span class="dot" ng-class="{on: s.actif}"></span>{{k}}</td><td>{{s.qos}}</td><td>{{s.n}}</td><td>{{s.rate}}</td><td class="ex">{{s.extrait}}</td></tr></table>""", 10, 7)

# ---------------------------------------------------------------- groupes (cadres colorés dans l'éditeur)
STYLE = {"G1": ("① Capteur — caméra + YOLO", "#3498db"), "G2": ("② Décision — contrôleur / IA", "#9b59b6"),
         "G3": ("③ Actionneur — ESP32", "#2ecc71"), "G4": ("④ Qualité de service MQTT", "#f39c12"),
         "G5": ("⑤ Commandes Node-RED → système", "#e74c3c"), "G6": ("⑥ Moniteur d'architecture", "#1abc9c")}
by_id = {n["id"]: n for n in nodes}
for gid, ids in groups.items():
    xs = [by_id[i]["x"] for i in ids]
    ys = [by_id[i]["y"] for i in ids]
    label, col = STYLE[gid]
    nodes.append({"id": gid, "type": "group", "z": FLOW, "name": label, "nodes": ids,
                  "style": {"stroke": col, "fill": col, "fill-opacity": "0.08", "label": True, "color": col},
                  "x": min(xs) - 120, "y": min(ys) - 45, "w": max(xs) - min(xs) + 260, "h": max(ys) - min(ys) + 80})

# ---------------------------------------------------------------- onglet documentation
DOCS = [
    ("📌 Le projet en une phrase",
     "Une vidéo réelle d'un carrefour est analysée (YOLO) ; un jumeau numérique (SUMO, ou la 3D Three.js) rejoue "
     "le trafic ; un contrôleur / une IA décide les feux ; les ordres partent en MQTT vers l'ESP32 qui allume les "
     "LED ; Node-RED supervise et peut envoyer des commandes."),
    ("1️⃣ Étapes",
     "1. Analyse vidéo (Python + YOLO) → comptages par axe et piétons.\n2. Décision (contrôleur adaptatif ou IA).\n"
     "3. Publication MQTT (Mosquitto).\n4. ESP32 : reçoit l'ordre, allume les LED, accuse réception.\n"
     "5. Node-RED : tableau de bord, alertes, commandes."),
    ("📡 MQTT",
     "MQTT = Message Queuing Telemetry Transport : protocole léger publication / abonnement au-dessus de TCP.\n"
     "Le **broker** (Mosquitto) reçoit les messages publiés sur un **sujet** (topic) et les distribue aux "
     "abonnés. Personne ne se connaît : tout passe par le broker."),
    ("📶 QoS (qualité de service)",
     "QoS 0 : au plus une fois (mesures chaque seconde : une perte est remplacée par la suivante).\n"
     "QoS 1 : au moins une fois, avec accusé PUBACK (ordres de feux, commandes : ils doivent arriver ; un doublon "
     "est sans danger).\nQoS 2 : exactement une fois, 4 échanges : inutile ici, plus lent."),
    ("🪦 Testament (Last Will) et messages retenus",
     "À la connexion, l'ESP32 déclare un testament : si elle disparaît sans se déconnecter proprement, le broker "
     "publie « 0 » sur carrefour/esp32/en_ligne. Le message est **retenu** : un nouvel abonné connaît tout de "
     "suite l'état. Node-RED fait de même sur carrefour/nodered/en_ligne."),
    ("🛡️ Sécurité côté ESP32",
     "Chien de garde (TTL) : sans nouvel ordre pendant ttl_ms, la carte passe seule au rouge.\n"
     "Verrou : jamais vert sur les deux axes en même temps."),
    ("🗂️ Sujets",
     "carrefour/video/comptage (QoS 0) · carrefour/feux/etat (0) · carrefour/stats (0) · carrefour/qos (0)\n"
     "carrefour/feux/commande (1) · carrefour/esp32/ack (0) · carrefour/esp32/etat (0) · "
     "carrefour/esp32/en_ligne (1, retenu)\ncarrefour/cmd (1) · carrefour/esp32/mode (1)"),
]
for i, (name, info) in enumerate(DOCS):
    nodes.append({"id": f"doc{i}", "type": "comment", "z": DOC, "name": name, "info": info,
                  "x": 200 + (i % 2) * 420, "y": 80 + (i // 2) * 80, "wires": []})

out = Path(__file__).with_name("flows_carrefour.json")
out.write_text(json.dumps(nodes, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{out} : {len(nodes)} nœuds")
