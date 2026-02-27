# RGB MCU

Firmware target for deterministic LED rendering and safety fallback behavior.

Current scaffold:

- `firmware.py`: protocol decoder + command handler + watchdog fallback state machine used for bench loopback simulation.

Planned responsibilities:

- serial command parser with CRC and framing
- brightness safety limits in firmware
- watchdog-safe fallback mode when Jetson heartbeat/commands stall
- transport-level ack/error codes for diagnostics
