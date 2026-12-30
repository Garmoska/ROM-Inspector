# Independent Holistic Audit (Phase 32-35)





## Method


Reviewed package claims against actual generated evidence files and capture manifests: static validation, playability/coverage,


T02/bank0/special-entry evidence, differential comparison, determinism, performance, preservation and tests.





## Findings


1. **No invented copy/semantics for mini-games**: 0x7C--0x7F bodies are explicitly marked classified residual; result-path dispatch matches ROM stubs/config. No outcome rules or scores were fabricated. PASS.


2. **Coverage honesty**: categories are separately reported; controlled-entry playable (49/50) is not labelled natural (8/50). Room 0x10 is excluded from playable/full coverage. PASS.


3. **Room 0x10**: evidence shows aux_pointer_2=$8001, zero T02/T13/stream/inline CHR, no incoming reference; classified unreferenced data-only/anomalous. Note: direct ROM byte comparison shows its map payload is the identity sequence 00..2F and differs from 0x2D map bytes; only aux_pointer_1/exit-list/description pointers are shared. Documentation states this accurately. PASS.


4. **Differential claims**: natural comparison has 0 mandatory gameplay mismatches; non-mandatory residuals (audio counters, hidden-star secret, OAM cursor, transient load boundary bytes) are classified. Handler7 post-trigger 88/88 exact core ticks verified against capture file. Room0x13 CHR replay windows exact. PASS.


5. **Overclaim risk**: QG-32-03, QG-32-09, QG-32-10, QG-32-15 are marked PARTIAL rather than PASS; report notes no individual emulator captures for handlers 1/4/11 or most new rooms; mini-game bodies remain residual; audio driver residual inherited. PASS (no overclaim).


6. **Preservation**: historical package manifests (Phase 15--31) and v0.13--v0.17 anchors verified; phase28 package manifest has expected post-manifest verification file exception; no historical file changed. PASS.


7. **Remaining weakness**: emulator coverage breadth is limited (3 new captures; natural route visits existing rooms only). This is documented in coverage and limitations and not hidden.





## Audit verdict


All claims in the holistic report are supported by package evidence or explicitly qualified as PARTIAL/classified residual. No mandatory unexplained gameplay discrepancy remains in available comparisons. No changes required beyond those already applied during validation (e.g., tmp.c0c1 marked ephemeral, Mesen camera injection artefact superseded by valid drag capture).


