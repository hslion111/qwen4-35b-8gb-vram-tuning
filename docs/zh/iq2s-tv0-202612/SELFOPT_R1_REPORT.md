# Self-Opt Round 1 Report (Search-First): `GDN BF16` Re-Profile & Ada `sm_89` L2 Cache Persistence

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Branch / Commit**: `selfopt-r1-batch-prefetch` @ `3bdbb07` (`1 file changed, 13 insertions(+)`)
- **Kept Change**: Env gate `BASALT_L2_PERSIST_MB` in `src/models/qwen4exp/decode/verify/lifecycle.cpp` (default **`0`** — neutral `+0.2%` AR / `+1.4%` prefill).

## 1. Re-Profile of `Phase 3` (`GDN BF16`) Champion
`AR (spec=0)` dropped from **`13.09 ms` GPU (`72.05 tok/s`) → `12.90 ms` GPU (`74.4 tok/s`)**:
- `conv`: **`0.42 → 0.33 ms` (−21.4%)**
- `commit GPU`: **`0.485 → 0.293 ms` (−39.6%)** (halving `S` `FP32 → BF16` directly slashed commit bandwidth!)
- Top 3 remaining GPU bottlenecks (`12.90 ms` total):
  1. `hc-read0` (`1.06 + 0.28`) + `hc-read1+router` (`1.34 + 0.45`) = **`3.13 ms` (24.3%)**
  2. `q8+qkv/q-idx` (`1.86`) + `q8+kv-idx` (`0.69`) + `q+q-idx` (`0.25`) = **`2.80 ms` (21.7%)**
  3. `VRAM hits` (`1.72 + 0.59`) = **`2.31 ms` (17.9%)**

## 2. Search-First Findings (`search_web`)
1. **Windows `PrefetchVirtualMemory` batched MoE prefetch**: Verified `src/platform/memory_advise.cpp:32-58` **already** batches `WIN32_MEMORY_RANGE_ENTRY` calls, and our RAM experts are page-locked (`0% SSD`).
2. **Ada Lovelace `sm_89` 32 MB L2 Cache Persistence (`llama.cpp` 2026)**: Discovered `lifecycle.cpp:538` already sets `read_ahead_bytes_ = l2 / 8 * 7` (`28 MB`). Tested `cudaLimitPersistingL2CacheSize` (`BASALT_L2_PERSIST_MB = 0` vs `16`).
3. **Pre-search for Round 2 (*Minima* / *LeapQuant*, 2026 arXiv)**: Confirmed GDN's delta rule natively bounds recurrent state quantization noise, making **per-row `INT8`/`FP8` GDN state (`60 → 30 → 15 MiB/slot`)** the prime Round 2 target!

## 3. Controlled A/B Results (`16K`, `temp=0.0`)

| Arm | Spec | `BASALT_L2_PERSIST_MB` | `p50_tps` | `peak_tps` | `spread_pct` | `pp_tps` | `vram_peak_mib` | `min_free_mib` | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `r1_ar_l2_0` | 0 | 0 | `74.25` | `74.4` | 0.40% | `2,675.6` | 7,205 | 752 | baseline |
| `r1_ar_l2_16` | 0 | 16 | **`74.40`** | **`74.5`** | **0.27%** | **`2,711.9`** | **7,058** | **899** | neutral `+0.2%` AR / `+1.4%` pp |
| `r1_mtp_l2_0`* | 4 | 0 | `74.20` | `74.2` | 0.40% | `2,676.6` | 7,042 | 915 | *script note below |
| `r1_mtp_l2_16`* | 4 | 16 | `74.30` | `74.5` | 0.54% | `2,708.8` | 7,058 | 899 | *script note below |

*\*Note: `r1_mtp_l2_0/16` reported `acc_w = 0.0` (stuck on AR speed `~74 tok/s`), indicating a lingering/stale `AR` server config or `stop_all()` race; will verify MTP `drafter=mtp` line directly in `engine.log` at the start of Round 2 and re-verify `MTP` cleanly in Round 3 final 3× repro.*

## 4. Gate 0 & Hygiene
- `vram_peak_mib <= 7,680`: **PASS** (max `7,205 MiB`).
- `min_free_mib >= 300`: **PASS** (min `752 MiB`).
- `spill_pct == 0%` / `VirtualAlloc error 1450 == 0`: **PASS**.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
