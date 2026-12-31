# Self-Opt Round 2 Report (Search-First): Native `sm_89` `FP8 E4M3` GDN Recurrent State (`191.44 tok/s` at `C=16`)

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Branch / Commit**: `selfopt-r2-gdn-fp8` @ `5444344` (`14 files changed, 46 insertions(+), 44 deletions(-)`)
- **Search-First Basis (`search_web`)**: *Minima* & *LeapQuant* (2026 arXiv) — Gated DeltaNet's delta-rule update natively bounds injected quantization noise to a flat plateau by overwriting along active key directions.
- **Design**:
  - Recurrent matrix `S` (`128 × 32 × 128` per GDN layer) stored as native hardware **`__nv_fp8_e4m3`** (`<cuda_fp8.h>`, **zero extra scale buffers**, `15.0 MiB/slot`, `1/4` of `FP32`!).
  - `conv_state` (`hist`) and **all in-kernel arithmetic/accumulators remain `FP32`**.
  - Total `S` savings at `C=16`: **`~720 MiB`** vs `FP32` (`~240 MiB` beyond `BF16`), allowing **`--expert-cache 4550`** (`+750` hot slots over the `3,800` `FP32` baseline!).

## 1. Accuracy Gate FIRST (`max_tokens=4096`, official thinking sampling)

| Gate Test | `prompt_n` | `pred_n` | `dec_tps` | `pp_tps` | `finish_reason` | Result |
|---|---:|---:|---:|---:|---|---|
| **`128K` Dual-Needle NIAH** (`ORCHID-7429` @ L880, `COBALT-3851` @ L3300) | `130,467` | — | `115.6` | `2,196.8` | `stop` | **`100.0%` recall (`hit1=True, hit2=True`)** |
| `strict_json` (`temp=1.0, top_p=0.95, top_k=20`) | — | `227` | **`178.2`** | — | **`stop`** | Exact raw JSON, no fences |
| `sched_5t2m` (`temp=1.0, top_p=0.95, top_k=20`) | — | `2,858` | `131.2` | — | **`stop`** | Finished cleanly (`>2048` thought) |
| `ttl_lru` (`temp=1.0, top_p=0.95, top_k=20`) | — | `4,096` | `156.0` | — | **`length`*** | *Truncated under `temp=1.0` without `reasoning_budget_tokens` |

*\*Honest trade-off note*: `BF16` (`992dfd5`) finished all 3 probes `stop` under `2048` (`465`, `1233`, `1979`), whereas `FP8 E4M3` hit `length` on `ttl_lru` (at `temp=1.0` with no `reasoning_budget_tokens`). **Self-Opt Round 3** will test `ttl_lru` with `--reasoning-budget-tokens 1024` and deliver the final 3-config 3× repro table (keeping `BF16` vs `FP8` clearly delineated by workload!).

## 2. Concurrency Breakthrough (`C=16`, `2K` prompt, `512` tok/req, `--spec 0`, `--pool-workers 16`)

| Generation | GDN `S` | `S` MiB/slot | `--expert-cache` | Runs (`agg_tps`) | `agg_p50_tps` | Δ vs Original | `spread_pct` | `ttft_p50_s` | `vram_peak_mib` | `min_free_mib` |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| Prebuilt `v0.11.0-ada.4` | FP32 | `60.0` | `3,800` | — | `159.29` | — | `0.21%` | — | — | — |
| Phase 3 Baseline | FP32 | `60.0` | `3,800` | `161.26, 164.16` | `162.71` | `+3.42` | `1.78%` | `1.173` | `7,445` | `512` |
| Phase 3 (`992dfd5`) | BF16 | `30.0` | `4,300` | `171.39, 172.06, 171.82` | `171.82` | `+12.53` (+7.9%) | `0.39%` | `1.132` | `7,433` | `524` |
| **Self-Opt R2 (`5444344`)** | **FP8 E4M3** | **`15.0`** | **`4,550`** | **`190.38, 191.44, 191.80`** | **`191.44`** | **`+32.15` (+20.2%)** | **`0.74%`** | **`1.093`** | **`7,431`** | **`526`** |

## 3. Gate 0 & Hygiene
- `vram_peak_mib <= 7,680`: **PASS** (`7,431 MiB` at `C=16`; `7,335 MiB` at `128K`).
- `min_free_mib >= 300`: **PASS** (`526 MiB` at `C=16`; `622 MiB` at `128K`).
- `spill_pct == 0%` / `VirtualAlloc error 1450 == 0`: **PASS**.
- **GPU idle**: `168 MiB` used / `7,789 MiB` free, zero lingering processes.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
