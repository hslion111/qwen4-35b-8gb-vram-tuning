# Integrated Report: `v11_opt (5444344)` Concurrency Sprint (`C=16/20/24`) & `v0.12.0-ada.1` Reverse Cherry-Pick Probe

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`--ple-io direct --kv nvfp4 --vram-reserve-mib 256 --ram-reserve-mib 512`)
- **Sampling**: Official thinking sampling (`temp=1.0, top_p=0.95, top_k=20`), `1×` Warmup discarded + `3×` P50 (`2×` for profiled `Task 2`)
- **Binaries**:
  - `v11_opt (5444344, FP8 E4M3 GDN)`: `D:\Basalt_Eval\src\v11_opt\bin\basalt.exe` (`BASALT_ADAPT_MARGIN=4.0`, `BASALT_ADAPT_NO_ONCE=1`)
  - `v0.12.0-ada.1`: `D:\Basalt_Eval\basalt\basalt-v0.12.0-ada.1-windows-x64\bin\basalt.exe` (stock prebuilt, isolated dir)

---

## 1. Task 1 — `v11_opt (5444344)` Concurrency Ladder (`2K`, `512 tok/req`, `--spec 0`, `w=16`, `temp=1.0`)

| Arm | `C` | `--expert-cache` | Runs (`agg_tps`) | `agg_p50_tps` | `peak_tps` | `spread_pct` | `ttft_p50_s` | `vram_peak_mib` | `min_free_mib` | `hit_rate` | `spill_pct` | `err1450` |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Prior clean `C=16` (`temp=0.0`) | 16 | 4,550 | `191.84, 192.37, 192.86` | **`192.37`** | **`192.86`** | `0.53%` | `1.080` | `7,418` | `539` | — | `0.0%` | `False` |
| `t1_c16_ec4550_t1` | **16** | **4,550** | `113.64*, 191.44, 191.68` | **`191.44`** | `191.68` | `40.76%*` | **`1.087`** | `7,482` | `475` | **`100.0%`** | `0.0%` | `False` |
| `t1_c20_ec4400` | 20 | 4,400 | `183.19, 182.99, 183.55` | `183.19` | `183.55` | `0.31%` | `1.095` | `7,475` | `482` | **`100.0%`** | `0.0%` | `False` |
| `t1_c24_ec4200` | **24** | **4,200** | `191.25, 191.23, 191.41` | **`191.25`** | `191.41` | **`0.09%`** | `1.108` | `7,506` | `451` | **`100.0%`** | `0.0%` | `False` |

*\*Run `r0` of `t1_c16_ec4550_t1` hit a single transient `113.64` dip before stabilizing at `191.44 / 191.68` (matching prior `192.37` clean repro).*

### Task 1 Verdict: Did we break `200+ tok/s`?
- **No — plateaued squarely at `191.25–192.37 tok/s`** across `C=16` (`ec=4550`) and `C=24` (`ec=4200`), with **`100.0%` cache hit rate** and `0.0%` SSD spill.
- **Why**: At `hit_rate = 100.0%`, `v11_opt` is completely **GPU compute / VRAM-bandwidth bound** (zero PCIe/CPU misses to reclaim by adding more streams). `C=24` (`ec=4200`, `191.25 tok/s`, **`spread = 0.09%`**, `vram = 7,506 MiB`, `min_free = 451 MiB`) proves `FP8 E4M3` GDN (`15 MiB/slot`) fully unlocks stable `C=24` without collapsing — **and** confirms **`C=16` (`ec=4550`, `191.44–192.37 tok/s`, `TTFT 1.080–1.087s`)** remains the optimal latency/throughput sweet spot.

---

## 2. Task 2 — `v0.12.0-ada.1` vs `v11_opt (5444344)` Lightweight Whitebox Probe (`16K, ec=4800, w=14, temp=1.0`)

### 2A. Unprofiled End-to-End Throughput (`1×` warm + `3×` P50)

| Mode | `v11_opt (5444344)` `P50 / Peak` (`spr`) | `v0.12.0-ada.1` `P50 / Peak` (`spr`) | Δ (`v0.12 − v11_opt`) | `v11_opt` VRAM / free | `v0.12` VRAM / free |
|---|---:|---:|---:|---:|---:|
| **`AR (spec=0)`** | **`79.2 / 79.6 tok/s`** (`0.76%`) | `68.0 / 68.3 tok/s` (`0.88%`) | **`−11.2 tok/s (−14.1%)`** | `7,149 / 808 MiB` | `6,877 / 1,080 MiB` |
| **`MTP (spec=4)`** | **`143.2 / 149.8 tok/s`** (`4.68%`) | `111.7 / 111.9 tok/s` (`7.25%`) | **`−31.5 tok/s (−22.0%)`** | `7,253 / 704 MiB` | `7,248 / 709 MiB` |

*(Both `v11_opt` and `v0.12` had `spill_pct = 0.0%` and `err1450 = False` across all 8 arms. Note `v11_opt` unprofiled `AR` reached **`79.2 tok/s` / Peak `79.6 tok/s`**!)*

### 2B. Profiled Stage Breakdown (`GDN` layers, `ms/window`, `temp=1.0`)

| Operator / Stage | `v11_opt AR` (`74.75`) | `v0.12 AR` (`64.75`) | Δ (`v12 − v11`) | `v11_opt MTP` (`134.2`) | `v0.12 MTP` (`113.65`) | Δ (`v12 − v11`) |
|---|---:|---:|---:|---:|---:|---:|
| `hc-read0` | **`1.06`** | `1.18` | `+0.12 ms` | `1.34` | `1.33` | `−0.01 ms` |
| `hc-read1+router` | `1.34` | **`1.25`** | `−0.09 ms` | **`1.58`** | `1.60` | `+0.02 ms` |
| **`hc-read` total (GDN)** | **`2.40`** | `2.43` | **`+0.03 ms`** | **`2.92`** | `2.93` | **`+0.01 ms`** |
| **`VRAM hits`** | `1.73` | `1.73` | **`0.00 ms`** | **`3.66`** | `4.05` | **`+0.39 ms`** |
| **`head`** | **`1.46`** | `1.47` | `+0.01 ms` | **`1.50`** | `1.52` | `+0.02 ms` |
| `conv + rec` | **`0.38`** (`0.28+0.10`) | `0.52` (`0.02+0.50`) | `+0.14 ms` | **`0.48`** (`0.38+0.10`) | `0.64` (`0.02+0.62`) | `+0.16 ms` |
| `waitA` | **`0.02`** | `0.20` | **`+0.18 ms` (10× worse)** | **`0.02`** | `0.28` | **`+0.26 ms` (14× worse)** |
| **`waitB`** | **`0.02`** | `0.90` | **`+0.88 ms` (45× worse)** | **`0.02`** | `2.20` | **`+2.18 ms` (110× worse)** |
| `PCIe grp` | **`0.02`** | `0.30` | **`+0.28 ms` (15× worse)** | **`0.02`** | `0.56` | **`+0.54 ms` (28× worse)** |
| `waitCPU` | `0.15` | `0.13` | `−0.02 ms` | `0.53` | `0.16` | `−0.37 ms`* |

*\*`v0.12` only shifted waiting from `waitCPU` into `waitA/waitB/PCIe grp` (net **`+2.61 ms` worse** on `MTP`!), directly explaining the `−22.0%` regression.*

### 2C. Source Diff Summary (`v0.11.0-ada.4 → v0.12.0-ada.1`)
- `hc_fused.cu`, `hc_fused_kernel.cuh`, `hc_fused_common.cuh`: **`+0 / -0`** (unchanged).
- `hc_fused_prims.cuh:465-481`: **`+13 / -13`** — inverts `cn_dot` loop to stream `x0/x1` per token (commented to prevent register spill at high `T`), **but live `hc-read` total showed `+0.03 ms` (AR) / `+0.01 ms` (MTP)** — no measurable gain.
- `dec_moe_share.cuh`: **`+0 / -345`** (deleted in `v0.12.0-ada.1`).
- `include/basalt/kernels/gdn_commit.cuh:34-143`: **`+53 / -35`** — double-buffered `CommitSmem<MAXT>` + `__ldcs`/`__stcs` streaming bypass for `l >= 1`.

### Task 2 Verdict: **`NO-GO` — Abandon `v0.12.0-ada.1` Completely**
- **Zero isolated operators** meet the **`>= 0.5 ms/step`** cherry-pick threshold (`hc-read`: `+0.03/+0.01 ms`, `VRAM hits`: `0.00/+0.39 ms`, `head`: `+0.01/+0.02 ms`, `conv+rec`: `+0.14/+0.16 ms`).
- Meanwhile `v0.12.0-ada.1` regresses **`AR` by `−14.1%` (`−11.2 tok/s`)** and **`MTP` by `−22.0%` (`−31.5 tok/s`)**, driven by **`waitB` exploding `0.02 → 2.20 ms` (110× worse)** and **`PCIe grp` `0.02 → 0.56 ms` (28× worse)**.
- **Decision**: **NO-GO** on both rebasing and cherry-picking from `v0.12.0-ada.1`. Stay on **`v11_opt (5444344)`**.

---

## 3. Gate 0 & Hygiene
- `vram_peak_mib <= 7,680`: **PASS** (max `7,506 MiB` at `C=24`; max `7,309 MiB` in Task 2).
- `min_free_mib >= 300`: **PASS** (min `451 MiB` at `C=24`).
- `spill_pct == 0.0%` / `VirtualAlloc error 1450 == False`: **PASS** across every arm.
- **GPU idle post-run**: `230 MiB` used / `7,727 MiB` free, zero lingering `basalt.exe` / `serve.server` processes.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
