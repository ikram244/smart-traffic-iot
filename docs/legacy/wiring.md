# GPIO and LED wiring guide

## Logical mapping retained from the supplied project

| Logical output | PA GPIO | PB GPIO |
|---|---:|---:|
| Road 1 red | 33 | 23 |
| Road 1 amber | 25 | 22 |
| Road 1 green | 32 | 21 |
| Road 2 red | 4 | 26 |
| Road 2 amber | 18 | 27 |
| Road 2 green | 19 | 13 |

Each logical output drives two corresponding LEDs, one on each head. The two LEDs must not be connected in parallel directly to a GPIO without suitable current limiting and current-budget review. Prefer one series resistor per LED and a transistor/driver if the combined load exceeds GPIO recommendations.

## Before powering the circuit

1. Identify the exact ESP32 board and consult its pinout. GPIO availability and boot-strapping behavior vary by board.
2. GPIO 4 and some other pins can have board-specific boot or peripheral implications; verify they are suitable on the exact module.
3. Never drive an LED without a series resistor. For a simple red/amber/green LED circuit, a starting calculation is `R = (3.3 V - LED forward voltage) / target current`; select a conservative current and check the ESP32 datasheet/board limits.
4. Share ground between ESP32 and LED circuits. Do not connect external voltages to GPIO pins.
5. If the LED heads draw more than a safe GPIO current, use driver transistors/MOSFETs or a suitable driver IC.
6. Firmware initializes both roads to red. Validate the mapping with LEDs disconnected or current-limited if unsure.

This wiring is a low-voltage bench demonstration, not a design for traffic infrastructure.
