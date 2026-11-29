"""Mesure de la qualité de service (QoS) des échanges MQTT.

Chaque message publié par le projet porte :
  seq : numéro de séquence (+1 à chaque message, par sujet et par émetteur) -> détecte pertes et doublons
  ts  : heure d'envoi (secondes, horloge du PC)                              -> mesure la latence
Pour chaque sujet observé on calcule : messages reçus, perdus, doublons, taux de perte, latence moyenne
et 95e centile, débit (messages/s). On mesure aussi le temps d'acquittement du broker pour les messages
QoS 1 (PUBACK) et l'aller-retour contrôleur -> ESP32 -> contrôleur (RTT) grâce aux accusés de l'ESP32.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field


def _p95(values) -> float | None:
    v = sorted(values)
    if not v:
        return None
    return v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))]


def _mean(values) -> float | None:
    v = list(values)
    return sum(v) / len(v) if v else None


@dataclass
class _TopicStats:
    qos: int | None = None
    received: int = 0
    lost: int = 0
    duplicates: int = 0
    last_seq: dict = field(default_factory=dict)          # émetteur -> dernier seq
    latencies: deque = field(default_factory=lambda: deque(maxlen=300))   # ms
    arrivals: deque = field(default_factory=lambda: deque(maxlen=300))    # instants de réception


class QosTracker:
    def __init__(self):
        self._lock = threading.Lock()
        self.topics: dict[str, _TopicStats] = {}
        self.puback_ms: deque = deque(maxlen=300)
        self.rtt_ms: deque = deque(maxlen=300)
        self.started = time.time()

    def observe(self, topic: str, payload: dict | None, qos: int | None = None, recv_ts: float | None = None) -> None:
        recv_ts = recv_ts or time.time()
        with self._lock:
            st = self.topics.setdefault(topic, _TopicStats())
            st.received += 1
            st.qos = qos if qos is not None else st.qos
            st.arrivals.append(recv_ts)
            if not isinstance(payload, dict):
                return
            seq, sender = payload.get("seq"), str(payload.get("src", "?"))
            if isinstance(seq, int):
                last = st.last_seq.get(sender)
                if last is not None:
                    if seq <= last:
                        if seq < last - 1000:          # émetteur redémarré : on repart de zéro
                            st.last_seq[sender] = seq
                        else:
                            st.duplicates += 1
                        return
                    if seq > last + 1:
                        st.lost += seq - last - 1
                st.last_seq[sender] = seq
            ts = payload.get("ts")
            if isinstance(ts, (int, float)) and ts > 1e9:
                lat = (recv_ts - ts) * 1000.0
                if -50 < lat < 60000:
                    st.latencies.append(max(lat, 0.0))

    def record_puback(self, ms: float) -> None:
        with self._lock:
            self.puback_ms.append(ms)

    def record_rtt(self, ms: float) -> None:
        with self._lock:
            self.rtt_ms.append(ms)

    def snapshot(self) -> dict:
        now = time.time()
        with self._lock:
            topics = {}
            for name, st in self.topics.items():
                window = [t for t in st.arrivals if now - t <= 10]
                expected = st.received - st.duplicates + st.lost
                topics[name] = {
                    "qos": st.qos, "recus": st.received, "perdus": st.lost, "doublons": st.duplicates,
                    "perte_pct": round(100.0 * st.lost / expected, 2) if expected else 0.0,
                    "latence_moy_ms": _r(_mean(st.latencies)), "latence_p95_ms": _r(_p95(st.latencies)),
                    "debit_msg_s": round(len(window) / 10.0, 2),
                }
            return {"ts": now, "duree_s": round(now - self.started, 1), "sujets": topics,
                    "puback_moy_ms": _r(_mean(self.puback_ms)), "puback_p95_ms": _r(_p95(self.puback_ms)),
                    "rtt_esp32_moy_ms": _r(_mean(self.rtt_ms)), "rtt_esp32_p95_ms": _r(_p95(self.rtt_ms)),
                    "rtt_esp32_n": len(self.rtt_ms)}


def _r(v):
    return None if v is None else round(v, 1)
