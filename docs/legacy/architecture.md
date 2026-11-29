# Architecture

## Components and authority

- **ESP32 firmware** is the source of truth for physical output states. Its finite-state machine commands paired LED outputs, enforces the no-conflicting-green interlock, and reports state through `/api/v1/status`.
- **Browser application** renders the 3D twin, runs deterministic seeded vehicle simulation, calculates simulation metrics, and submits queue estimates. These estimates are synthetic, not sensor measurements.
- **Three.js scene** consumes the simulation's vehicle list and the latest ESP32-reported signal state. It never writes GPIOs or declares a physical light state independently.
- **Adaptive controller** is a pure JavaScript module used in paired offline experiments. The ESP32 firmware also implements a compact deterministic queue/wait/arrival score for live adaptive mode. Arrival rate is expressed as vehicles per second and clamped to 0–1.5; queue length is a vehicle count; waiting time is normalized to 0–60 seconds before weighting.

## Data flow

1. Browser polls `GET /api/v1/status` once per second.
2. Simulation advances in small fixed time steps, using the last ESP32-reported road signals to stop virtual traffic at red/amber approaches.
3. Browser sends bounded queue counts with `POST /api/v1/traffic` approximately every 1.5 seconds.
4. ESP32 validates each queue as an integer in `[0,20]`; adaptive mode uses queue and waiting estimates to choose the next road and green duration.
5. The 3D scene displays returned signal states, while the dashboard labels all virtual traffic values as simulated.

## State machine

Normal cycle follows the specified classroom timing: `GREEN_1 (4 s) -> AMBER_1 (2 s) -> GREEN_2 (4 s) -> AMBER_2 (2 s) -> GREEN_1`. The opposing approach stays red during the other approach's 4-second green plus 2-second amber, giving 6 seconds of red. There is no extra all-red clearance interval in this timed cycle.
Mode changes enter an all-red clearance before resuming a normal cycle. `all_red` holds both roads red. `night` flashes amber on both roads and never commands green. In this lab policy, Wi-Fi loss does not block the loop: the last local schedule continues and reconnection is retried. This is explicitly not a certified roadway fail-safe policy.

## Deployment choice

During development, Vite hosts the static application on a development computer and the ESP32 serves only the small JSON API. This avoids fitting Three.js and dashboard assets into the ESP32 flash/filesystem. Production deployment can use a static web host on a local computer or a separate web server on the LAN. Direct ESP32 hosting would require building and uploading all generated static assets to a filesystem partition and is not implemented here.

## Limitations

No physical traffic sensors, camera, emergency-vehicle detector, vehicle-to-infrastructure radio, or certified signal controller is present. Browser-generated queues are useful for demonstrating closed-loop software behavior but should never be presented as actual traffic measurements. Browser polling is suitable for a prototype; MQTT/WebSockets may be justified for multiple clients, lower latency, or telemetry persistence.
