# Benchmark Scripts (`IQ2_S` Strict `TV=0` Campaign, `2026-12-31`)

All scripts enforce:
- `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)` (guards against Windows Modern Standby `55 W` EC cap)
- 100 ms `nvidia-smi` telemetry (`enforced.power.limit >= 105.0 W`, `vram_peak <= 7,680 MiB`, `min_free >= 380 MiB`)
- `MemoryPurgeStandbyList=4` and byte-offset scoped `VirtualAlloc error 1450` check

Scripts:
- `last14ms_bench.py`: Dual-metric (`temp=0.0` deterministic + `temp=1.0` official) benchmark harness (`suite`, `qa`, `niah`, `ar`, `c16`) parsing exact `verify>commit`, `draft GPU`, `idle d2v`, `run entry`, `waitCPU`, and `elastic KV` shrink logs.
- `repro_and_ctx_curve.py`: `QA-4096 strict_json` 5× reproducibility + `temp=0.0` reference + true filled `16K / 64K / 128K` context decay curve (no prefix reuse).
- `kvfix_iq3cmp_bench.py`: Phase 1 (`IQ2_S` `16K / 64K / 128K` post-`24611f1`) + Phase 2 (same-engine `IQ3_XXS.basalt` + embedded `DFlash 2` on `4K / 16K / 128K`).
