# Phase 1 Hold-up Calculation (draft)

Target hold-up: 15-30s window; assumed 20s nominal for sizing.

- Load profile and voltage window:
  - Assumed load: 25-30 W worst case (2.1-2.5 A @ 12 V) per Jetson Orin NX 16 GB MAXN guidance; idle not yet measured
  - Voltage window: Vmax 12 V, Vmin 9 V acceptable to rails during hold-up
  - VIN range to support: 9-16 V (automotive)
- Target hold-up time: 20 s nominal (within 15-30 s requirement)
- Capacitance and ESR selections (draft):
  - Supercap bank ~20 F, 16 V class (e.g., Eaton XVM-16V-15F or similar module with balancing/OV)
  - Effective ESR assumed 20 mOhm module-level
- Discharge equation/results (approx):
  - Energy needed ~ P * t: 25 W -> 500 J; 30 W -> 600 J
  - C required ~ (2 * E) / (Vmax^2 - Vmin^2):
    - 25 W: (2 * 500) / (144 - 81) ~ 15.9 F
    - 30 W: (2 * 600) / (144 - 81) ~ 19.1 F
  - Choose ~20 F module for margin until measured load is available
- Thermal considerations:
  - Supercap ripple/ESR loss modest at ~2.5 A; verify module temp rise under expected ambient; ensure airflow or mounting for dissipation
  - Buck/boost rails sized with >30% current margin; check derating at 70C ambient
- Assumptions and safety margins:
  - Replace load assumptions with measured idle/peak current and confirmed Vmin from `docs/evidence/power/20260112-load-profile/` when available
  - Add 20% energy margin for aging and temperature effects
  - Include ideal diode/hot-swap to isolate supercap and manage inrush
- Parts list and suppliers (see phase1-parts-list.md for specific PNs)
