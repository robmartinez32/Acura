# Headlight MCU

Safety-critical firmware target for pop-up headlight control.

Current loopback firmware scaffold (`firmware.py`) implements:

- deterministic state machine (DOWN/MOVING_UP/UP/MOVING_DOWN/FAULT/OEM_OVERRIDE)
- movement timeout fault (`MOVE_TIMEOUT`) for stuck-motor simulation
- flash command guard (`FLASH_REQUIRES_USER`)
- OEM override priority path and ignition-off retract request handling
- configurable simulated limit-switch completion for bench/integration tests

This remains a bench-only simulation path until real MCU I/O wiring and safety validation are completed.
