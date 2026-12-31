# Phase 2 Report: `sm_89` CUDA Kernel Diagnosis (`hc-read` & `VRAM hits`)

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Branch**: `phase2-hc-moe-kernels` (branched from `phase1-run-entry-adapt` @ `643b72a`)
- **Kept Diff**: **1 file** (`src/models/qwen4exp/decode/verify/expert_resources.cpp`: env gate `BASALT_DM_VRAM`, default **`-1`** preserving `dec_moe_glue`).
- **Reverted Diff**: `hc_fused_kernel.cuh` + `hc_fused_prims.cuh` (2-stage `cp.async` + `__nanosleep(20)` spin backoff measured `−0.9%` slower on `AR`, reverted cleanly).

## 1. Exact `sm_89` Dispatch Findings
1. **`VRAM hits` (`record_moe.cpp:137-151`, `expert_resources.cpp:136`)**:
   - `d->vram` is hardcoded `-1` on `sm_89`, so unprofiled `MTP` runs **`dec_moe_glue`** (`gu2` 2 rows/warp + overlapped ring fork), while profiled runs **`native_expert_grouped`**.
   - Neither uses `dec_moe_vram` (`kind=0` persistent cooperative kernel or `kind=2/3` `dm_gu_kernel`).
2. **`hc-read` (`hc_fused.cu:171,218`, `hc_fused_common.cuh:39`)**:
   - Verified in `engine.log`: `162 hyper-connection matrices held only as 8-bit copies (347 MiB; 360 MiB VRAM)`.
   - On `sm_89`, `hc_fused_read_tile` runs `hc_fused_kernel<T, false, false>` with `SMEM = 98 KB` (`1 CTA/SM`, `L.nb = 24` CTAs), `cp.async.cg.shared.global`, and `dot8ff` (FP32 FMA).
   - Roofline @ `210 GB/s` sustained: `hc-read0` (`180 MiB`) = `0.86 ms` vs actual **`1.36 ms`** (`132 GB/s`, 63%); `hc-read1+router` (`260 MiB`) = `1.24 ms` vs actual **`1.80 ms`** (`144 GB/s`, 69%).

## 2. Controlled A/B Results

### 2A. `BASALT_DM_VRAM` Sweep — `16K AR (spec=0) temp=0.0` (Profiled, `n=2`)

| `BASALT_DM_VRAM` | Kernel Path | `p50_tps` | `spread_pct` | `GDN VRAM hits` (ms) | `waitCPU` (ms) | `hc-read0` | `hc-read1+router` | `vram_peak_mib` | `min_free_mib` |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`-1` (default)** | `native_expert_grouped` | `70.45` | 1.28% | **`1.75–1.79`** | `0.17–0.20` | `1.07–1.10` | `1.37–1.42` | 7,191 | 766 |
| `0` | `dm_vram_kernel` (1-launch coop) | **`71.60`** | **0.28%** | `1.81–1.86` | `0.14–0.18` | `1.06` | `1.33–1.34` | 7,190 | 767 |
| `2` | `dm_gu_kernel<TG,1>` | **`71.70`** | **0.28%** | `1.84–1.87` | `0.14–0.17` | `1.06` | `1.34` | 7,158 | 799 |
| `3` | `dm_gu_kernel<TG,2>` | `69.70` | 0.57% | `2.05–2.09` | `0.13–0.16` | `1.07` | `1.34–1.35` | 7,193 | 764 |

### 2A. Confirmation — `16K MTP (spec=4) temp=0.0` (Unprofiled, `1×` warm + `3×` P50)

| `BASALT_DM_VRAM` | Kernel Path | `p50_tps` | `peak_tps` | `spread_pct` | `vram_peak_mib` | `min_free_mib` | Verdict |
|---:|---|---:|---:|---:|---:|---:|---|
| **`-1` (default)** | **`dec_moe_glue`** | **`155.9`** | **`158.3`** | 4.23% | 7,377 | 580 | **KEEP** |
| `0` | `dm_vram_kernel` | `148.8` | `150.6` | 2.69% | 7,049 | 908 | **REJECT (−4.6%)** |
| `2` | `dm_gu_kernel<TG,1>` | `148.7` | `150.8` | 3.97% | 7,049 | 908 | **REJECT (−4.6%)** |

### 2B. `hc_fused` 2-Stage `cp.async` + `__nanosleep(20)` (REVERTED)

| Arm | `p50_tps` | `spread_pct` | `hc-read0` (GDN) | `hc-read1+router` (GDN) | Verdict |
|---|---:|---:|---:|---:|---|
| Baseline (`-1`, no patch) | **`70.45`** | 1.28% | **`1.07–1.10`** | **`1.37–1.42`** | — |
| `p2b_ar_prof` (2-stage + sleep) | `69.80` | 0.86% | `1.10–1.13` | `1.40–1.41` | **REVERT (−0.9%)** |

*Note on `p2b_mtp_unprof`: the script's `stop_all()` did not clear the prior `AR` `basalt.exe` before launching `p2b_mtp_unprof` (confirmed by `solo GPU stages` printing despite `prof=False` and `acc_w=0.0`). Future scripts will explicitly poll port 8080 free before launching each arm. The `p2b` kernel patch was fully reverted.*

## 3. Why Neither Naive Tweak Won (Key Lesson for Search-First R1–R3)
- `dm_vram_kernel` (`0`) slightly stabilized `AR` (`+1.6%`, `spread 0.28%`) but **lost `−4.6%` on real unprofiled `MTP`** because `dec_moe_glue` uses `gu2` (2 rows/warp) and overlaps ring publication with `hc_fused`.
- Splitting `cp.async` in `cn_issue`/`cn_dot` reloaded `x0[T], x1[T]` twice and increased register/barrier overhead, slowing `hc-read` by `+0.03 ms`.
- Real `hc-read` headroom on `sm_89` requires reducing **global bytes read** or **changing the `dot8ff` inner loop / `__dp4a` int8 path** (to be researched in **Self-Opt Round 1** after **Phase 3**!).

## 4. Gate 0
- `vram_peak_mib <= 7,680`: **PASS** (max `7,377 MiB`).
- `min_free_mib >= 300`: **PASS** (min `580 MiB`).
- `spill_pct == 0%` / `VirtualAlloc error 1450 == 0`: **PASS**.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
