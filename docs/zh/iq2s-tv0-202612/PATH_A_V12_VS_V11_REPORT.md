# Path A Report: `Basalt-Ada v0.12.0-ada.1` vs `v0.11.0-ada.4` (`RTX 4060 8GB`)

- **Date**: 2026-12-30
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB`, driver `621.40`) + Ryzen 9 7945HX + 64 GiB DDR5
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`16K`, `--ple-io direct`, `--expert-cache 4800`, `--kv nvfp4`, `--kv-resident 16384`, `--vram-reserve-mib 256`, `--ram-reserve-mib 512`, `--pool-workers 14`, `temp=0.0`)
- **Deployment**: Extracted `basalt-v0.12.0-ada.1-windows-x64.zip` (`69.7 MiB`) alongside `v0.11.0-ada.4` (untouched); copied `cublas64_13.dll` + `cublasLt64_13.dll` from `v0.11.0-ada.4\bin\`.
- **Reviewer**: `neon` (`research` subagent, independent PR Reviewer) — **Verdict: `APPROVE`** (2026-12-29T21:33:27Z)

---

## 1. Executive Verdict: **REJECT `v0.12.0-ada.1` (Keep `v0.11.0-ada.4`!)**

**`v0.12.0-ada.1` is `-8.9%` slower on `AR` and `-15.3% to -18.8%` slower on `MTP` than `v0.11.0-ada.4` on RTX 4060 8GB — even while cutting `run_entry` by `-1.57 ms`!**

| Arm (`16K direct, ec=4800, 1× warmup + 3× P50`) | **`v0.11.0-ada.4`** | **`v0.12.0-ada.1`** | Δ (`v0.12.0` vs `v0.11.0`) |
|---|---:|---:|---:|
| **`AR (spec=0, prof)` `P50`** | **`66.2 tok/s`** | `60.3 tok/s` (`spr 0.33%`) | **`-5.9 tok/s` (`-8.9%`)** |
| **`AR` `ms/tok`** | **`15.01 ms`** | `16.74 ms` | **`+1.73 ms` regression** |
| **`MTP (spec=4, sw96/e1, prof)` `P50`** | **`133.0 tok/s`** | `112.6 tok/s` (`spr 5.51%`) | **`-20.4 tok/s` (`-15.3%`)** |
| **`MTP (sw96/e1)` `ms/win`** | **`21.87 ms`** | `26.21 ms` | **`+4.34 ms` regression** |
| **`MTP (sw16/e4, prof)` `P50`** | **`138.6 tok/s`** | `112.6 tok/s` (`spr 3.20%`) | **`-26.0 tok/s` (`-18.8%`)** |
| **`MTP (sw16/e4)` `ms/win`** | **`23.11 ms`** | `26.18 ms` | **`+3.07 ms` regression** |
| **`MTP (sw16/e4, unprof)` `P50`** | **`138.3 tok/s`** (`157.0` ref) | `114.7 tok/s` (`spr 3.05%`) | **`-23.6 tok/s` (`-17.1%`)** |
| **`MTP (sw16/e4)` `idle draft→verify`** | `2.372 ms` | **`0.795 ms`** | **`-1.577 ms` WIN!** |
| **`MTP (sw16/e4)` `run_entry`** | `1.914 ms` | **`0.349 ms`** | **`-1.565 ms` WIN!** |
| **`MTP (sw16/e4)` `draft GPU`** | — | `1.625 ms` | ~flat vs `v0.11.0` (`1.598 ms`) |
| **`hit_rate`** | `90.6%–90.8%` | `96.2%–97.7%` | `+5.6 to +6.9 pp` (likely changed counting or eviction) |
| **`vram_peak_mib` / `min_free_mib`** | `7,277–7,353 / 604–680` | `6,803–7,275 / 682–1,154` | All Gate 0 safe (`<= 7,680`, `>= 300`) |

- **Incomplete arms note**: `v12_mtp_128k_sw16_unprof` hit `HTTP 400 Bad Request` (`prompt_lines=5500` slightly exceeded `max-context=131072` under `v0.12.0` prompt formatting); `v12_c16` was not reached after that exception. Since `v0.12.0-ada.1` already regressed `-15.3% to -18.8%` at 16K, we did **not** waste time re-running it.
- **Gold-medal insight for Path B**: `v0.12.0-ada.1` **already solved our Phase 1 `run_entry` host bubble (`1.914 -> 0.349 ms`, `-1.565 ms`!)**, while regressing GPU verify by **`+4.65 ms`** (`+3.07 + 1.58`). In Path B, we should **base on `v0.11.0-ada.4` and cherry-pick `v0.12.0-ada.1`'s `run_entry` fix!**

---

## 2. Path B Go / No-Go Checklist

To proceed to **Path B** (source-level C++ Phase 1–3 & R1–R3):
1. **Free disk on `C:\`**: Confirm deletion of superseded non-MTP `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt` (`34.90 GiB`). *(Currently `C:\ = 18.7 GB free`, `D:\ = 23.6 GB free`.)*
2. **Install toolchain**: VS 2022 C++ Build Tools + CUDA 13.0 Toolkit (matching `cublas64_13.dll`) + CMake + Ninja + Git (`~14–22 GB`).
3. **Clone `KurrynDev13/Basalt-Ada` `v0.11.0-ada.4`** (fast GPU verify base) + diff against `v0.12.0-ada.1` to port the `-1.57 ms` `run_entry` fix first!

---

## 3. Hygiene & Evidence Files

- **Remote GPU idle**: `146 MiB used / 7,811 MiB free / 8,188 MiB total`; `LINGERING_NONE`.
- **IP redaction**: `<TAILSCALE_HOST>` everywhere (`0` real Tailscale/LAN IPs).
- **Evidence**: `task-994.log`, `D:\Basalt_Eval\results\path_a_v12_20261230\v12_*_summary.json`.
