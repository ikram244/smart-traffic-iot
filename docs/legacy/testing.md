# Validation plan

## Automated tests

From `web/`, run `npm test`. Tests cover seeded RNG repeatability, deterministic simulation reset, red-light stop-line behavior, nonnegative queue estimates, pause behavior, adaptive demand selection, fairness, green-duration bounds, and deterministic decision explanations.

## Firmware/manual tests

- [ ] Check board-specific GPIO compatibility and LED resistor/driver sizing before connection.
- [ ] Power on: verify both roads begin red.
- [ ] Select fixed-time: observe Road 1 green, Road 1 amber, all red clearance, Road 2 green, Road 2 amber, all red clearance.
- [ ] Observe the outputs and verify both roads are never green simultaneously.
- [ ] Send an invalid mode; expect HTTP 400 and no mode change.
- [ ] Send queue values -1, 21, floats, missing fields and strings; expect HTTP 400.
- [ ] Submit valid queues; expect HTTP 200 and bounded values in status.
- [ ] In adaptive mode, send a high queue on Road 1, then Road 2; verify the next selection favors the larger demand while both roads continue to receive service.
- [ ] Select all-red; verify all red outputs remain asserted.
- [ ] Select night; verify both amber outputs flash and no green output is asserted.
- [ ] Disconnect browser: firmware continues its local control loop.
- [ ] Disconnect Wi-Fi: observe local schedule continues and reconnect is retried; document this lab policy.
- [ ] Refresh dashboard and confirm displayed states follow `/api/v1/status`.
- [ ] Pause simulation and verify virtual time/vehicles freeze while ESP32 polling remains active.
- [ ] Reset with the same seed and demand; confirm repeated virtual traffic results match.
- [ ] Run paired fixed/adaptive comparison with the same seed, demand and duration. Treat output as simulation evidence, not field performance.

## Known verification limits

Automated Node tests do not compile or run ESP32 firmware. Hardware checks require the actual board and LEDs. A firmware build should be performed with Arduino IDE or `arduino-cli` and the correct ESP32 board package before wiring live outputs.


## Required timing and ambulance checks

- In fixed mode, confirm each green lasts 4 s, its amber lasts 2 s, and the opposing red spans those 6 s.
- Confirm a vehicle cannot cross the stop line on red or amber, but can clear the intersection after crossing the stop line on green.
- Press each ambulance button and confirm a request is sent to `/api/v1/ambulance`; the ESP32 applies the requested road at its next phase selection. Clear the request and confirm `ambulance_road` returns to 0.
- Ambulance behavior is a software demonstration only; no physical detection hardware is included.
