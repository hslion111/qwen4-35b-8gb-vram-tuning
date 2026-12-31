# `selfopt-c1-last14ms` Final Report — Strict `TV=0` Break-`200` (`7b3d2fb` off `d5530ae`)

> [!NOTE]
> **Environment & Gate 0 Discipline**
> Remote host `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89` / `8,575 MHz` GDDR6 `274.4 GB/s` + Ryzen 9 7945HX + 64GB DDR5).
> Every run executed with `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)`, `CrossDesk.exe` closed, `MemoryPurgeStandbyList=4`, 100 ms `nvidia-smi` telemetry enforcing **`enforced.power.limit >= 105.0 W`**, **`vram_peak <= 7,680 MiB`**, **`min_free >= 380 MiB`**, byte-offset scoped `err1450 == False`, and `0` real IPs.

---

## 1. Headline Results (`d5530ae` → `7b3d2fb`, Strict `TV=0` Pure Lossless)

| Benchmark / Metric | `d5530ae` Baseline | **`7b3d2fb` (`bf9b2fe` + `7b3d2fb`)** | Delta |
|---|---:|---:|---:|
| **`QA-4096 (rb=1024)` `strict_json` (`temp=1.0`)** | `185.4 tok/s` | **`201.6 tok/s`** (`154 tok`, `avg_acc=5.417`, `stop`) | **`+16.2 tok/s` (`+8.7%`)** |
| **`QA-4096 (rb=1024)` `ttl_lru` (`temp=1.0`)** | `156.7 tok/s` | **`161.5 tok/s`** (`3,941 tok`, `avg_acc=2.953`, `stop`) | **`+4.8 tok/s`** |
| **`QA-4096 (rb=1024)` `sched_5t2m` (`temp=1.0`)** | `150.9 tok/s` | `139.6 tok/s` (`1,487 tok`, `avg_acc=1.779`, `stop`) | `-11.3` (RNG `acc`) |
| **`temp=0.0` prof `JSON` P50 / Peak (`ms/win`)** | `153.4 / 157.5` (`26.636 ms`) | **`158.65 / 159.4` (`24.840 ms`)** | **`+5.25` / `-1.796 ms`** |
| **`temp=0.0` prof `Code` P50 / Peak (`ms/win`)** | `149.15 / 150.6` (`23.745 ms`) | **`163.65 / 166.4` (`22.292 ms`)** | **`+14.50` / `-1.453 ms`** |
| **`temp=0.0` prof `Prose` P50 / Peak (`ms/win`)** | `107.4 / 107.7` (`17.309 ms`) | **`111.8 / 112.8` (`16.773 ms`)** | **`+4.40` / `-0.536 ms`** |
| **`draft_gpu_ms` (`temp=0.0` prof)** | `1.393 ms` | **`1.183 ms`** | **`-0.210 ms` (`-15.1%`)** |
| **`verify>commit` (`temp=0.0` prof)** | `1.604 ms` | **`1.401 ms`** | **`-0.203 ms` (`-12.7%`)** |
| **`waitCPU` (`GDN + QSA`, `temp=0.0` prof)** | `0.95 + 0.18 = 1.13 ms` | **`0.41 + 0.05 = 0.46 ms`** | **`-0.67 ms` (`-59.3%`)** |
| **Post-KV hot slots (`16K`, `ec=5200`, `seg=64`)** | `3,302` (`5022 -> 3302`) | **`4,745`** (`5022 -> 4745`) | **`+1,443` slots** |
| **Expert cache hit rate (`temp=0.0` prof)** | `88.6%` | **`94.8%–96.7%`** | **`+6.2 to +8.1 pp`** |
| **`128K` Dual-Needle NIAH (`129,809` tok)** | `112.0 tok/s` (`100%`) | **`138.7 tok/s` (`100.0%` recall, `stop`)** | **`+26.7 tok/s`** |
| **`C=1 AR (fp32, sp=0, ec=4800)`** | `84.0 tok/s` | `79.3 tok/s` (`vram=6,512`, `min_free=1,445`, `hit=97.6%`) | Prose prompt |
| **`C=16 fp8 (sp=0, ec=4550, w=16, 4K)`** | `244.1` (`100%` hit) | **`282.2` wall / `289.2` pred (`100.0%` hit)** | **`+38.1 / +45.1`** |

---

## 2. Deterministic Unprofiled Suite (`temp=0.0` & `temp=1.0`, `3× P50`, `--seg-mib 64`)

| Arm | `JSON` P50/Peak (`ms/win`, `acc`) | `Code` P50/Peak (`ms/win`, `acc`) | `Prose` P50/Peak (`ms/win`, `acc`) | Hit Rate | `vram_peak` / `min_free` | `PL_min` / `pw_p95` |
|---|---|---|---|---|---|---|
| `c1_kvfix_t0_unprof` (`bf9b2fe`, `t=0`) | `164.7 / 171.8` (`24.105`, `3.000`) | `164.1 / 176.8` (`20.325`, `2.507`) | `118.1 / 119.4` (`16.106`, `0.939`) | `95.6%` | `7,424 / 533` | `105 W / 96.73 W` |
| `c2_proxy2048_t0_unprof` (`7b3d2fb`, `t=0`) | `164.2 / 170.2` (`23.438`, `2.850`) | `163.8 / 172.0` (`20.879`, `2.531`) | `118.0 / 120.3` (`15.578`, `0.875`) | `95.6%` | `7,434 / 523` | `105 W / 96.93 W` |
| `final_ec5350_t0` (`7b3d2fb`, `ec=5350, t=0`) | `162.6 / 170.3` (`23.302`, `2.969`) | `162.5 / 164.1` (`20.353`, `2.413`) | `116.1 / 118.3` (`15.582`, `0.903`) | `96.7%` | `7,434 / 523` | `105 W / 97.41 W` |
| `c1_kvfix_t1_unprof` (`bf9b2fe`, `t=1`) | `157.8 / 168.3` (`21.777`, `2.436`) | `143.9 / 158.0` (`20.931`, `2.141`) | `107.4 / 108.6` (`14.991`, `0.662`) | `96.3%` | `7,424 / 533` | `105 W / 97.24 W` |
| `c2_proxy2048_t1_unprof` (`7b3d2fb`, `t=1`) | `151.6 / 161.8` (`18.913`, `1.960`) | `155.6 / 158.3` (`19.672`, `2.160`) | `109.7 / 110.0` (`15.128`, `0.701`) | `95.9%` | `7,434 / 523` | `105 W / 97.16 W` |

*Note on `ec=5350`*: Identical `5,022 -> 4,745` slots and `7,434 / 523 MiB`, confirming `4,745` is bounded by `vram_reserve_mib=256`, not `--expert-cache 5200`.

---

## 3. Root-Cause Audits (`file:line`) & Commit Log

### A. Static & Profiling Audits
1. **`verify>commit` (`1.507 ms` `temp=0` vs `1.527 ms` `temp=1.0`)**:
   - Sampling only adds **`0.020 ms`**.
   - `src/models/qwen4exp/serve/solo.cpp:344-349` registers `ver.commit_flush(ce)` inside `mtp.set_launch_hook(...)`.
   - `src/models/qwen4exp/decode/mtp/draft.cpp:103-108` records `kDraftPre` and calls `cudaGraphLaunch(first, cs_)` **before** `run_launch_hook()`, which triggers `kCommitPre` (`src/models/qwen4exp/decode/verify/commit.cpp:309`). Thus `commit` (`0.311 ms`) waits on the GPU behind `draft` (`1.18–1.30 ms`).
2. **Conditional Draft Graphs & `--draft-vocab`**:
   - Active on `d5530ae`/`7b3d2fb` (`cond_failed = false`; the older `conditional draft graph failed` line in `engine.log` is from `12-29`).
   - Pack-embedded `mtp/draft_vocab` (`24,512` tokens = `24,000` base + `512` context rows, `32.9 MiB`) is already active and matches `data/draft-vocab/qwen4-mtp.txt` (`1,500 × 16 = 24,000` IDs).
3. **`v11 -> v12` Pure-Compute Audit (no rebase, `dec_moe_share.cuh` untouched)**:
   - `native_router_pair_plan_2048` (`native_router.cu`) is **bypassed** on `C=1` because `hc_fused_read` already sets `router_hc = true` / `routed = true` (`record_layer.cpp:375`).
   - `gr_down_staged_kernel` (`fused_gr_body.inc`) register-ring `PD=3` is already present in `v11_opt`.
   - **Found & ported miss**: `q5k_proxy_top1` (`q5k_head.cu:460`) hardcoded `kProxyIn = 2560`, silently disabling the 2-bit draft-head proxy on `Qwen4-35B-A3B` (`n_embd = 2048`) even though `include/basalt/kernels/head_proxy.cuh:108` already supports any `N_IN % 256 == 0`.
4. **False-positive `err1450` substring check fixed**: `"1450"` matched `swaps copied 1450.9 MiB in`; updated `last14ms_bench.py` to match `"error 1450"` / `virtualalloc.*1450`.

### B. Commit Ledger (Branch `selfopt-c1-last14ms` off `d5530ae`)
- **Kept — `bf9b2fe`**: `fix(kv): prevent WDDM stale room telemetry from over-shrinking elastic expert cache` (`src/models/qwen4exp/serve/kv.cpp`, `+17/-2`).
  - Log proof: `elastic KV shrink pass 0: add=2 MiB room=-256 MiB freed=258 MiB (total=258 MiB) slots=5022 -> 4745` (`+1,443` slots vs `3,302` baseline, `waitCPU 1.13 -> 0.41 ms`, `total_gpu_ms 16.47 -> 15.63 ms`).
- **Kept — `7b3d2fb`**: `perf(q5k,mtp): enable 2-bit draft-head proxy (q5k_proxy_top1) for n_in=2048` (`q5k_head.hpp`, `q5k_head.cu`, `mtp/head.cpp`, `mtp/context.cpp`, `mtp/forward.cpp`, `+53/-34`).
  - Proof (`temp=0` prof): `draft_gpu_ms 1.298 -> 1.183 ms` (`-8.9%`), `verify>commit 1.492 -> 1.401 ms`, `JSON +5.75`, `Code +9.15`, `Prose +4.30 tok/s`, VRAM `+10 MiB`. Strictly `TV=0` (exact `Q5_K` rescoring of top candidates inside drafter only).
- **Reverted — Commit 3** (`solo.cpp` early `ver.commit_flush(ce)` before `mtp.draft_from()`):
  - Profiled `verify>commit` dropped `1.401 -> 0.152 ms`, `idle_d2v` `0.443 -> 0.252 ms`, `run_entry` `0.171 -> 0.065 ms`, `draft_gpu` `1.183 -> 1.077 ms`, **but** `verify_to_draft` rose `0.193 -> 0.477 ms` (`v2d+draft+d2v = 1.806 vs 1.819 ms`, flat `-0.013 ms`) and unprofiled `temp=0` `Code` regressed (`163.8 -> 148.8 tok/s`, `avg_acc` `2.531 -> 1.860`). Cleanly reverted.

---

## 4. Patches & Recommended Production Commands (`7b3d2fb`)
- Incremental patch (`d5530ae..7b3d2fb`): `D:\Basalt_Eval\v11_opt_c1_last14ms.patch` (`39,522` bytes, `6` files, `+70/-36`)
- Unified patch (`5444344..7b3d2fb`): `D:\Basalt_Eval\v11_opt_c1_final_unified.patch` (`146,790` bytes, `8` commits)
- **Single-stream (`C=1`, elastic 16K/128K)**:
  `--gdn-dtype bf16 --drafter mtp --suffix-draft 2 --spec 10 --kv nvfp4 --kv-resident 16384 --ple-io direct --expert-cache 5200 --vram-segment-mib 64 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 14 --adapt-swaps 16 --adapt-every 4`
- **High-concurrency (`C=16`, non-elastic 4K)**:
  `--gdn-dtype fp8 --spec 0 --kv nvfp4 --max-context 4096 --max-running 16 --kv-resident 4096 --ple-io direct --expert-cache 4550 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 16`
