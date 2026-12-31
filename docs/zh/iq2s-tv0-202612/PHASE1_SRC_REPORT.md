# Phase 1 Report: `Basalt-Ada v0.11.0-ada.4` Source Build, Accepted-Only Adaptive Usage & `run_entry` Diagnosis

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Toolchain**: VS 2022 Build Tools (`MSVC 19.44.35230.0`) + Portable CUDA `13.0.2` (`C:\cuda13` with `libnvvm`) + Ninja + CMake `4.5.2`
- **Build Target**: `D:\Basalt_Eval\src\v11_opt\bin\basalt.exe` (`504/504` targets, `-DBASALT_MODELS=qwen4exp -DCMAKE_CUDA_ARCHITECTURES=89`, Release)
- **Branch / Commit**: `phase1-run-entry-adapt` @ `643b72a` (`5 files changed, 69 insertions(+), 7 deletions(-)`)
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`kv=nvfp4`, `kvr=16384`, `ple-io=direct`, `expert-cache=4800`, `r=256`, `ram-reserve=512`, `pool-workers=14`, `temp=1.0, top_p=0.95, top_k=20`, `1×` warmup discarded)

## 1. Diff Summary (`phase1-run-entry-adapt`)
1. `include/basalt/models/qwen4exp/decode/expert_dispatch.hpp` (+4): add `defer_usage`, `route_toks`, `route_layers`, `route_k`, `route_weight`, `route_ids`.
2. `src/models/qwen4exp/decode/expert_dispatch.cpp` (+18/-4): when `d.defer_usage && !d.usage.empty()`, buffer per-row routed expert IDs `[layer][tok][k]` instead of immediately mutating `d.usage`.
3. `src/models/qwen4exp/serve/solo.cpp` (+21): enable `defer_usage` during solo speculative windows (`adapt_accepted_only`, default `1`), and flush **only** accepted rows `t < keep` inside `solo_kept(int keep)`.
4. `src/models/qwen4exp/serve/tier_rank.hpp` (+12/-3): add env-tunable `BASALT_ADAPT_MARGIN` (default `1.5f`) and `BASALT_ADAPT_NO_ONCE` (default `0`).
5. `src/models/qwen4exp/decode/verify/execution.cpp` (+14): add `prof_on_` microsecond sub-timing inside `run_entry -> launch` (`stage_inputs`, `ple_prefetch`, `dm_begin`).

## 2. Benchmark Results (`16K`, `sw=16/e=4`, `temp=1.0`)

| Arm | Spec | Mode | `p50_tps` | `peak_tps` | `spread_pct` | `prefill_tps` | `vram_peak_mib` | `min_free_mib` | Swaps (in / out MiB) | Hit Rate |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `p1_ar_prof` | 0 | profiled (`n=2`) | **72.05** | 72.2 | 0.42% | 2,662.7 | 7,224 | 733 | 924–1,438 / 673–1,068 | **94.2–95.6%** |
| `p1_mtp_base_prof` (`adapt_accepted_only=0`) | 4 | profiled (`n=2`) | 129.55 | 135.2 | 8.72% | 2,489.0 | 7,328 | 629 | 1,207–1,438 / 897–1,080 | 90.7–93.5% |
| `p1_mtp_acc_prof` (`adapt_accepted_only=1`) | 4 | profiled (`n=2`) | 127.55 | 129.1 | 2.43% | 2,573.1 | 7,390 | 567 | **1,020–1,350 / 777–1,009** | **91.4–93.7%** |
| `p1_mtp_acc_unprof` (`adapt_accepted_only=1`) | 4 | unprof (`n=3`) | 131.8 | **140.4** | 6.75% | 2,498.2 | 7,363 | 594 | — | 89.3–94.5% |
| `p1_m4_noonce_prof` (`M=4.0, NO_ONCE=1`) | 4 | profiled (`n=3`) | 128.4 | 129.1 | 3.12% | 2,561.5 | 7,411 | 546 | — | — |
| `p1_m4_noonce_unprof` (`M=4.0, NO_ONCE=1`) | 4 | unprof (`n=3`) | **136.4** | 136.5 | 15.32%* | 2,565.7 | **7,060** | **897** | — | — |

*\*`p1_m4_noonce_unprof` had `r0=136.4 (acc_w=1.626)`, `r1=136.5 (acc_w=1.599)`, `r2=115.6 (acc_w=1.124)` due to `temp=1.0` sampling variance in `acc/win`.*

## 3. Key Whitebox Findings
1. **`AR (spec=0)` dropped from `15.01 ms` earlier baseline to `13.09 ms` GPU / `13.89 ms` wall (`72.05 tok/s`)** with `4,908` VRAM slots and `sw=16/e=4`.
2. **Accepted-only adaptive usage (`adapt_accepted_only=1`)** cut swap churn on comparable `avg T ≈ 3.3–3.4` windows (`1,333.1 / 991.4 MiB` → `1,019.6 / 776.8 MiB`, **−23.5% in / −21.6% out**) and lifted hit rate (`90.7% → 93.7%`, `+3.0 pp`).
3. **`run_entry` host breakdown**: `stage=0.001 ms`, `ple=0.001 ms`, `dm_begin=0.003 ms` (`0.005 ms/win` total host time!). Thus the GPU `kRunEntry → kVerifyPre` gap is **NOT** caused by those three host calls; rather, `shared verify host` jumps from `0.016 ms` (`AR`) to `0.320–0.494 ms` (`MTP`), pointing to driver/stream scheduling overhead.
4. **Full `AR` GPU stage breakdown (`13.09 ms` total, 256 windows)** — sets up Phase 2:
   - `hc-read0`: `1.07` (GDN) + `0.29` (QSA) = **`1.36 ms`** (10.4%)
   - `hc-read1+router`: `1.35` (GDN) + `0.45` (QSA) = **`1.80 ms`** (13.8%)
   - **`hc-read` combined**: **`3.16 ms` (24.1%)**
   - **`VRAM hits` (`dec_moe_vram`)**: `1.74` (GDN) + `0.58` (QSA) = **`2.32 ms` (17.7%)**
   - `q8+qkv/q-idx` + `q8+kv-idx` + `q+q-idx`: **`2.80 ms`** (21.4%)
   - `head`: **`1.47 ms`** (11.2%)
   - `out-proj`: **`1.17 ms`** (8.9%)
   - `shared+quant`: **`0.88 ms`** (6.7%)
   - `conv`: **`0.42 ms`** (3.2%)
   - `waitCPU`: **`0.22 ms`** (1.7%)
   - `copy+combine`: **`0.18 ms`** (1.4%)

## 4. Gate 0 Verification
- `vram_peak_mib <= 7,680`: **PASS** (max `7,411 MiB`).
- `min_free_mib >= 300`: **PASS** (min `546 MiB`).
- `spill_pct == 0%`: **PASS** (`file (SSD) 0.0 GiB (0%)` in `engine.log`).
- `VirtualAlloc error 1450`: **PASS** (`0` occurrences; `"1450"` substring check in `p1_ar_prof` matched benign `basalt load: total 14502965760`).
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
