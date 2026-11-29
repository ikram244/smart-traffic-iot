# Smart Traffic Digital Twin 3D

Educational portfolio prototype combining ESP32 firmware, a Three.js 3D intersection, seeded browser traffic simulation, adaptive control, HTTP/JSON communication and comparison charts. **Not certified for public-road use.**

## Prerequisites

- Node.js 20+ and npm.
- Arduino IDE 2.x or `arduino-cli` with an ESP32 board package.
- ESP32 board and current-limited low-voltage LED test circuit.
- Computer and ESP32 connected to the same Wi-Fi LAN.
- Browser with WebGL support and Internet access for Vite's Three.js module dependencies.

## Project layout

- `firmware/SmartTrafficESP32.ino` — controller and API.
- `web/src/scene/` — procedural Three.js intersection, traffic lights and vehicles.
- `web/src/simulation/` — seeded traffic simulation, scenarios and metrics.
- `web/src/controller/` — deterministic adaptive algorithm used in experiments.
- `web/src/communication/` — HTTP client for the ESP32 API.
- `web/src/ui/` — dashboard and Chart.js plots.
- `web/tests/` — Node automated tests.
- `docs/` — architecture, API, wiring and validation documentation.

## 1. Configure and flash the ESP32

1. Open `firmware/SmartTrafficESP32.ino` in Arduino IDE.
2. Replace `YOUR_WIFI_SSID` and `YOUR_WIFI_PASSWORD` with your lab Wi-Fi credentials.
3. Select the exact ESP32 board and serial port.
4. Review `docs/wiring.md` for GPIO compatibility and electrical limits before connecting LEDs.
5. Compile and upload. Open Serial Monitor at 115200 baud and find the board's DHCP address in your router or serial output. The firmware prints the assigned IP when Wi-Fi connects; if connection times out, check the router DHCP client list after the ESP32 reconnects.
6. Test `http://ESP32_IP/api/v1/status` from a device on the same LAN. Expected fields include `mode`, `phase`, `road1`, `road2`, and `remaining_ms`.

> The current firmware intentionally does not serve the large frontend bundle. It serves only the JSON API. This is a deliberate separation of concerns.

## 2. Install and start the frontend

```bash
cd web
npm install
npm test
npm run dev
```

Vite prints a local URL and a network URL. Open the network URL from a phone/computer on the same Wi-Fi. The browser calls `/api/v1/*` on the same origin by default, so configure the ESP32 base URL as a query parameter:

`http://COMPUTER_LAN_IP:5173/?esp32=http://ESP32_IP`

Replace both addresses with your actual LAN addresses. The ESP32 firmware includes CORS headers for this local lab use. Do not expose the API to the public Internet.

To create a production static bundle:

```bash
cd web
npm run build
npm run preview -- --host 0.0.0.0
```

The built files are in `web/dist/`. Host them on a local web server or LAN computer and keep the ESP32 API address in the `?esp32=` parameter. Serving the built application directly from the ESP32 is not implemented; it would require uploading static files to a filesystem partition and serving them from flash.

## 3. Use the dashboard

- Select **Adaptive**, **Fixed-time**, **All red**, or **Night flash** to command the ESP32.
- Choose a traffic scenario or change the arrival-rate sliders.
- Pause/resume and reset the virtual simulation. Reset uses the selected scenario seed.
- Watch the 3D vehicles stop at the approach stop line at red/amber signals; signal models reflect ESP32-reported logical states. Use the Emergency vehicle buttons to insert a virtual ambulance for a visual demo. This does not command real emergency priority on the ESP32.
- Run the fixed-vs-adaptive comparison. Both experiments use the same seed, demand rates and simulated duration. Results are simulated, not measured roadway outcomes.

## Controller and safety notes

The normal fixed cycle follows the classroom timing diagram: each approach receives 4 seconds green, then 2 seconds amber; the opposing approach remains red for those 6 seconds. The cycle switches directly after amber, so it does not add an extra all-red second to the specified red interval. A road waiting 45 seconds is forced to service if the other road is not also overdue. Switching from green into night mode passes through amber and all-red clearance. The ESP32 prevents conflicting greens in software. Adaptive selection uses queue count and normalized waiting time; green duration is bounded. The browser supplies virtual queue counts, waiting estimates and configured arrival rates because no physical traffic sensors are available. The controller uses a dimensionless demand score combining queue count, normalized waiting time and arrival demand.

- `all_red` holds both roads red.
- `night` flashes amber on both roads and never commands green.
- Wi-Fi loss: the lab policy is to continue the local schedule while retrying connection; dashboard commands are unavailable during the outage. This policy is not appropriate to assume safe for public-road operation.
- The ambulance buttons insert a virtual ambulance for a visual simulation only. They do not activate emergency priority in the ESP32 firmware and there is no physical ambulance detector.
- API has no authentication and is intended only for a trusted lab LAN.

## Troubleshooting

- **No connection:** check SSID/password, confirm same LAN, check the ESP32 DHCP address, then open `/api/v1/status` directly.
- **CORS/network error:** use the `?esp32=http://ESP32_IP` query parameter and confirm the firmware includes the API CORS handlers.
- **Blank 3D view:** enable WebGL, use a modern browser, and ensure the browser can reach the Three.js CDN/npm module URLs.
- **LED mapping seems wrong:** disconnect power and review the GPIO table in `docs/wiring.md`; GPIO availability differs by ESP32 board.
- **Compilation fails:** select the correct ESP32 board package and use a recent ESP32 Arduino core with `WiFi.h` and `WebServer.h`.

## Known limitations / next steps

- Browser queue estimates are synthetic; add calibrated sensors before making real traffic claims.
- The adaptive controller in firmware is deliberately compact; more advanced fairness, detector health and demand filtering can be added after bench validation.
- Comparison currently reports mean waiting time and queue history; repeated trials and confidence intervals are recommended for a portfolio-quality evaluation.
- No authentication, TLS, persistent telemetry or multi-user arbitration.
- No hardware ambulance detection and no certified conflict-monitoring hardware.
- Each of the two roads carries traffic in both directions, with one direction assigned to each half of the road; a single road signal governs both opposing approaches. The 3D scene uses procedural geometry and no external paid assets.

See `docs/testing.md` before hardware use.
