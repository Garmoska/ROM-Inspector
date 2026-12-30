# Performance (Phase 40-43)

Protocol: identical for v0.18/v0.19/v0.20; Python 3.13.14; 50-tick warm-up; S=5 samples; median/min/max recorded in `evidence/performance_report.json`.

Key medians (seconds):
- engine tick 300: v0.18 0.084618, v0.19 0.087606, v0.20 0.0892
- room 0 load: v0.18 0.124774, v0.19 0.119512, v0.20 0.123269
- render 10 frames: 0.248815 (v0.20)
- end-to-end 10 frames: 0.253182 (v0.20)
- state_hash 500: v0.19 0.060789, v0.20 0.061019

Ratios v0.20/v0.19: {"end_to_end_10_median": 0.9886, "minigame_tick_120_median": {"10": 1.0324, "11": 1.0333, "13": 1.1068, "14": 0.9639, "9": 1.0014}, "render_10_median": 1.0004, "room_load_median": {"0x00": 1.0314, "0x11": 1.0334, "0x13": 1.0387, "0x2F": 1.0509}, "state_hash_500_median": 1.0038, "tick_300_median": 1.0182}
