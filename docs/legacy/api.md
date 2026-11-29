# HTTP API v1

All routes are served by the ESP32. JSON request bodies use `Content-Type: application/json`.

## `GET /`
Returns a short API availability message.

## `GET /api/v1/status`
Example response:

```json
{
  "api_version": 1,
  "mode": "adaptive",
  "phase": "green_1",
  "road1": "green",
  "road2": "red",
  "remaining_ms": 7200,
  "queue_estimate": {"road1": 4, "road2": 8},
  "waiting_estimate_ms": {"road1": 0, "road2": 0},
  "wifi_connected": true,
  "error": "",
  "decision": "Adaptive score selected Road 2",
  "transitions": 9
}
```

`road1` and `road2` are the ESP32's commanded logical LED states (`red`, `amber`, `green`). `queue_estimate` is simulation input, not a physical measurement.

## `POST /api/v1/mode`
Body: `{"mode":"fixed"}`, `{"mode":"adaptive"}`, `{"mode":"all_red"}`, or `{"mode":"night"}`. Invalid modes return HTTP 400.

## `POST /api/v1/ambulance`

Body: `{"road":1}` or `{"road":2}` queues a demo ambulance-priority request for that approach. `{"road":0}` clears a queued request. The request is applied at the next phase selection after the current phase completes. This is a prototype feature only, not a physical emergency-vehicle detector or certified pre-emption system.

## `POST /api/v1/traffic`
Body: `{"road1":4,"road2":8,"waiting1_ms":12000,"waiting2_ms":4000,"arrival1_milli":220,"arrival2_milli":200}`. Queue values must be integers in `[0,20]`; waiting estimates are optional integers in `[0,60000]` milliseconds; arrival rates are optional integers in `[0,1500]` milli-vehicles/second (e.g. `220` = `0.220` vehicles/s). Invalid values return HTTP 400. If no traffic update arrives for five seconds, the ESP32 clears stale estimates.

## CORS and deployment

The firmware adds permissive CORS headers for this educational local-network prototype. Do not expose it to the public Internet. Vite's dev server may use a different port/origin, so CORS is enabled in firmware. The API has no authentication; use only on a trusted lab LAN.

## Migration from the original routes

The earlier `/etat`, `/mode?m=...`, and `/trafic?v1=...&v2=...` routes are replaced by the versioned API. Use `GET /api/v1/status`, `POST /api/v1/mode` with a JSON `mode`, and `POST /api/v1/traffic` with JSON queue/wait/arrival fields. The old routes are intentionally not aliased so clients cannot silently mix schemas.
