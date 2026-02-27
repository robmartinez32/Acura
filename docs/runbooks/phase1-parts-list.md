# Phase 1 Power Parts List (template)

Capture selected components and derating notes.

- Fuses/RPP/TVS/LC:
  - Fuse: 15 A ATO, sized with ~2x load margin (revise after measuring load)
  - RPP: Littelfuse 88 series (pending selection)
  - TVS: SMBJ58A (evaluate vs harness surge profile)
  - LC: Input LC tuned for harness length; values TBD after EMI review
- Buck/boost rails:
  - 12 -> 5 V rail: candidate MPS MPQ4470 (check thermal at 3 A peak, enable/PG pins used)
  - 12 -> 3.3 V rail: candidate MPS MPQ8620 or TI LMR33630 (check efficiency/thermals)
  - Notes: design for ~2.5 A worst case at 12 V (30 W) with 30% margin and 70C ambient
- Hold-up caps and timer:
  - Supercap: ~20 F, 16 V module (e.g., Eaton XVM-16V-15F or larger) with balancing/OV protection
  - Ideal diode/hot-swap: LTC4359 or TPS2598x for inrush/OR-ing and OVP/ILIM
  - Timer/supervisor: TLV803 (or RC + comparator) to enforce 15-30 s window
- Connectors/wiring:
  - To be filled with harness gauge/length once power board layout is set
- Notes/risks:
  - Must validate actual load current and revise fuse/RPP/TVS and cap sizing accordingly
  - Confirm supercap inrush limiting and precharge strategy
