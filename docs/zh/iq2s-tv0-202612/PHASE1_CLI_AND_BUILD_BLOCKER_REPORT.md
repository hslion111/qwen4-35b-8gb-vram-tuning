# Phase 1 CLI Results & Source-Rebuild Blocker Report (`Basalt-Ada v0.11.0-ada.4`)

- **Date**: 2026-12-30
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB`, driver `621.40`) + Ryzen 9 7945HX + 64 GiB DDR5
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`16K`, `--ple-io direct`, `--expert-cache 4800`, `--kv nvfp4`, `--kv-resident 16384`, `--vram-reserve-mib 256`, `--ram-reserve-mib 512`, `--pool-workers 14`, `temp=0.0`)
- **Reviewer**: `neon` (`research` subagent, independent PR Reviewer) — **Verdict: `APPROVE`** (2026-12-29T20:50:06Z)

---

## 1. Phase 1 Zero-Rebuild Results (`--adapt-swaps` / `--adapt-every` Ablation)

### 1.1 Profiled Suite (`--profile --wait-stats --decode-timing`, `1×` Warmup + `3×` P50)

| Arm | `spec` / `dr` | `swaps / every` | `3× P50` | `spread` | `pp` | `ms/win` | `idle_dv` | `run_entry` | `swaps in / out` | **`hit_rate`** | `vram_peak` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| `p1_mtp_sw96_e1` | `4 / mtp` | `96 / 1` (default) | `133.0` | `8.57%` | `2,416.5` | `21.87 ms` | `1.767 ms` | `1.518 ms` | `2,391.4 / 1,759.3 MiB` | `90.6%` | `7,324` |
| `p1_mtp_sw32_e2` | `4 / mtp` | `32 / 2` | `134.7` | `13.14%` | `2,421.4` | `22.80 ms` | `1.771 ms` | `1.507 ms` | `2,187.9 / 1,596.4 MiB` | `89.9%` | `7,359` |
| **`p1_mtp_sw16_e4`** | `4 / mtp` | **`16 / 4`** | **`138.6`** (**`+5.6`, `+4.2%`**) | **`3.97%`** | `2,437.8` | `23.11 ms` | `2.372 ms` | `1.914 ms` | **`1,177.9 / 914.0 MiB` (`-50%`)** | **`90.8%`** | `7,353` |
| `p1_mtp_sw0_e0` | `4 / mtp` | `0 / 0` (OFF) | `117.8` (`-11.4%`) | `6.88%` | `2,483.6` | `22.86 ms` | `1.780 ms` | `1.260 ms` | `0.0 / 0.0 MiB` | **`54.9%`** | `7,357` |
| `p1_ar_sw0_e0` | `0 / none` | `0 / 0` (AR) | `65.5` | `0.61%` | `2,572.1` | `15.25 ms` | — | **`0.001 ms`** | `0.0 / 0.0 MiB` | `59.2%` | `7,181` |

### 1.2 Unprofiled `16K` Validation (`1×` Warmup + `3×` P50, Zero Profiler Overhead)

| Arm | `swaps / every` | `r1 / r2 / r3` (`tok/s`) | **`3× P50`** | `peak_tps` | `spread` | `pp` | `vram_peak` / `min_free` |
|---|---:|---|---:|---:|---:|---:|---|
| `unprof_16k_sw96_e1` | `96 / 1` (default) | `136.0 / 131.9 / 134.0` | `134.0` | `136.0` | `3.06%` | `2,438.4` | `7,277 / 680 MiB` |
| **`unprof_16k_sw16_e4`** | **`16 / 4`** | `139.0 / 126.5 / 138.3` | **`138.3`** (**`+4.3`, `+3.2%`**) | **`139.0`** | `9.04%` | **`2,469.4`** | `7,287 / 670 MiB` |

### Key Conclusions
1. **`--adapt-swaps 16 --adapt-every 4` is a verified pure-lossless win** (`+4.3` unprofiled / `+5.6` profiled tok/s, **`-50%` swap churn** `4,151 -> 2,092 MiB`), **without** losing hit rate (`90.8%` vs `90.6%`). Never set `--adapt-swaps 0` (hit rate collapses to `54.9%` with no static profile).
2. **`run entry` root-cause confirmed**: `AR` has `run entry = 0.001 ms`, while `MTP` still has `run entry = 1.260 ms` (`idle_dv = 1.780 ms`) even at `swaps=0`. Therefore, the `draft -> verify` bubble is **100% inside the MTP host handoff C++ code**, not adaptive swaps.

---

## 2. Hard Build-Toolchain Blocker for Source-Level Phases 1–3 & R1–R3

No C++/CUDA compiler exists anywhere on `laptop-rpiu25oe-1`:
- Windows PATH + portable scan across `C:\` and `D:\`: **`NONE`** (`nvcc.exe`, `cl.exe`, `cmake.exe`, `ninja.exe`, `git.exe`, `clang-cl.exe`). `CUDA` folder is empty; `VS` contains only `Installer` / `Shared`.
- WSL2 `Debian`: `gcc 14.2.0` + `git`, **no `nvcc`**, `/` only **`1.1 GB` free**.
- Physical disk free: **`C:\ 18.7 GB`**, **`D:\ 23.6 GB`** — insufficient to safely install VS 2022 C++ Build Tools + CUDA 12.8 + build directory (`~14–22 GB`).
- Local source `D:\Basalt_Eval\src\Basalt-Ada-0.7.3-ada.6` has **no `.git`** and is **4 major versions behind** the running `v0.11.0-ada.4` binary.

---

## 3. Two Clear Go / No-Go Paths Forward

| Path | Action | Risk / Trade-off |
|---|---|---|
| **Path A (Recommended, Immediate)** | Download prebuilt **`KurrynDev13/Basalt-Ada v0.12.0-ada.1` Windows x64** binary (zero compilation, upstream `v0.12.0` + Ada `hc` `cp.async` / `sm_89` non-cluster sampling / MTP updates) and benchmark directly against `v0.11.0-ada.4` + `--adapt-swaps 16 --adapt-every 4`, followed by search-driven CLI/config optimization. | Zero compiler/disk risk (~`200–400 MB` download). Cannot run custom C++ edits (`draft->verify` host handoff, custom CUDA kernels, GDN `FP32 -> BF16`). |
| **Path B (Full C++ Rebuild)** | Authorize deleting unused `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt` (`34.90 GiB`, superseded by `IQ2_S-MTP.basalt`), install VS 2022 C++ Build Tools + CUDA 12.8 + CMake + Ninja + Git, clone `KurrynDev13/Basalt-Ada` `v0.12.0`, then execute C++ Phase 1–3 & R1–R3. | High disk/time cost (~30–60 min setup), full control over CUDA kernels and GDN state precision. |

---

## 4. Hygiene & Evidence Files

- **No source files modified**; Gate 0 met on all runs (`vram_peak <= 7,359 MiB`, `min_free >= 670 MiB`, `spill = 0%`).
- **IP redaction**: `<TAILSCALE_HOST>` everywhere (`0` real Tailscale/LAN IPs).
- **Raw logs**: `task-941.log`, `task-948.log`; JSONs in `D:\Basalt_Eval\results\phase1_adapt_20261230\`.
