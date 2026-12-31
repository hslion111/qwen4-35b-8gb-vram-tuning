# Final Report: RTX 4060 8GB `IQ2_S-MTP.basalt` High-Concurrency Push & MTP Crossover Recalibration

- **Date**: 2026-12-30
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB`, driver `621.40`) + Ryzen 9 7945HX + 64 GiB DDR5
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`35.910 GiB`, `Q8_0` `20.27 GiB` N-gram, pure lossless)
- **Engine**: `Basalt-Ada v0.11.0-ada.4` (`max-context: 4096`, `kv: nvfp4`, `vram-reserve-mib: 256`, `ram-reserve-mib: 512`, `release-vram-commit: true`, `conversation-cache-mib: 0`)
- **Test contract**: Unique `2K` prompt per request (`total_reused_tokens = 0`), `>= 512` generated tokens per request (`min_pred_tokens = 512`), `1×` warmup batch discarded, true wall-clock `agg_tps = sum(pred_n) / batch_wall_s`.
- **Reviewer**: `neon` (`research` subagent, independent PR Reviewer) — **Verdict: `APPROVE`** (2026-12-29T18:18:17Z)

---

## 1. Executive Summary

1. **Task A — High-Concurrency Ceiling (`--spec 0`) & Physical Bottleneck Attribution**:
   - **Optimal concurrency: `C_opt = 16`** (`agg_tps = 156.72` at `auto`, plateau at `C=24` = `156.85`, sharp cliff at **`C=32` = `137.36`, `-12.4%`**). `C=40/48` were deliberately skipped after `C=32` dropped below `C=16`.
   - **Champion `3×` independent repro (`C=16, --spec 0, --expert-cache 3800, --pool-workers 16`, `2K`, `512 tok`)**:
     - **`--ple-io ram`**: **`P50 = 159.29 tok/s`** (`159.37 / 159.29 / 159.03`, **`spread = 0.21%`!!**), `slots = 3,934` (`3,653 MiB`), `hit = 91.03%`, `vram_peak = 7,360 MiB`, `min_free = 597 MiB`, `ttft_p50 = 1.303s`.
     - **`--ple-io direct`** (`0 GiB` N-gram RAM): **`P50 = 158.25 tok/s`** (`158.25 / 158.75 / 157.90`, **`spread = 0.54%`!!**), `slots = 3,934` (`3,653 MiB`), `hit = 91.05%`, `vram_peak = 7,338 MiB`, `min_free = 619 MiB`, `ttft_p50 = 1.302s`.
   - **Exact Physical Ceiling Attribution**:
     - **Above `C=24` → `KV + batch window` VRAM slot-cannibalization wall**: Every `+8` concurrent slots (`16 -> 24 -> 32`) consumes **`~908` hot expert slots (`~836 MiB` VRAM)** (`3,317 -> 2,405 -> 1,497`), crashing hit rate from **`85.79% -> 77.72% -> 64.27%` (`-21.5 pp`)**.
     - **At `C=16` → GPU/DRAM streaming bandwidth + compute plateau (~`158–160 tok/s`)**: CPU threads (`w=14/16/24` all within `0.3%`: `156.72 / 157.02 / 156.53`) are **NOT** the bottleneck; squeezing `--expert-cache 3800` to the `3,934` hard ceiling (`+617` slots, `hit_rate +4.45 pp` to `90.24%`) yields **`+1.39 tok/s` (`+0.9%`)**; `--ple-io ram` vs `direct` yields **`+1.04 to +1.28 tok/s` (`+0.7% to +0.8%`)**.

2. **Task B — MTP Low-Concurrency Crossover Recalibration (`C = 2 / 4 / 8`)**:
   - **Crossover shifted right from `C=4` (DFlash2) to `C ∈ [5, 7]` (MTP)!**
   - **`C=2`**: **`mtp sp4` (`ec=4800`) = `132.90 tok/s`** (`per_req_p50 = 88.65`, **`+37.1%` vs `spec=0` `96.95`**, **`+17.1%` vs old DFlash2 `113.5`**!).
   - **`C=4`**: **`mtp sp4` (`auto`) = `131.89 tok/s`** (`per_req_p50 = 42.80`, **`+3.3%` vs `spec=0 ec=4800` `127.69`**, **`+3.0%` vs old DFlash2 `128.02`**, *even with 1,172 fewer slots than `sp0 ec=4800`!*).
   - **`C=8`**: **`spec=0` (`auto`) wins = `146.35 tok/s`** vs `mtp sp4` `144.40` (`-1.3%`) and `mtp sp3` `143.55` (`-1.9%`).

---

## 2. Task A Tables (`--spec 0`, `2K` Unique Prompt, `min_pred = 512`, `reused = 0`)

### 2.1 Step A1: Concurrency Ladder (`--ple-io direct --expert-cache auto --pool-workers 14`)

| Concurrency | `agg_tps` | `per_req_p50` | `ttft_p50_s` | `hot_expert_slots` | `ecache_mib` | `hit_rate` | `vram_peak_mib` | `min_free_mib` | `sh_d_mib`* | `spill` / `1450` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`C = 16`** | **`156.72`** | **`12.45`** | **`1.337 s`** | **`3,317`** | `3,085` | **`85.79%`** | 6,868 | 1,089 | `-14.6` | 0% / `false` |
| `C = 24` | `156.85` | `8.40` | `1.380 s` | `2,405` (`-912`) | `2,250` | `77.72%` (`-8.1 pp`) | 6,775 | 1,182 | `+3.9` | 0% / `false` |
| `C = 32` | **`137.36`** (`-12.4%`) | `6.00` | `1.817 s` | `1,497` (`-1,820`) | `1,413` | `64.27%` (`-21.5 pp`) | 6,686 | 1,271 | `+7.3` | 0% / `false` |

### 2.2 Step A2: Single-Variable Ablations at `C = 16` (`--spec 0`)

| Arm | Ablated Lever | `agg_tps` | Δ vs A1 `C=16` | `per_req_p50` | `ttft_p50_s` | `slots` / `ecache_mib` | `hit_rate` | `vram_peak` / `min_free` | `sh_d_mib`* |
|---|---|---:|---:|---:|---:|---|---:|---|---:|
| `a1_sp0_c16` | baseline (`direct / auto / w=14`) | `156.72` | — | `12.45` | `1.337 s` | `3,317 / 3,085` | `85.79%` | `6,868 / 1,089` | `-14.6` |
| **`a2_c16_ec3800`** | **`--expert-cache 3800` (cap `3,934`)** | **`158.11`** | **`+1.39`** | `12.90` | **`1.296 s`** | **`3,934 / 3,653`** (`+617`) | **`90.24%`** | `7,360 / 597` | `+2.6` |
| `a2_c16_ec4100` | `--expert-cache 4100` | *LOAD_FAIL* | — | — | — | `only 3934 fit (3.82 GiB free, 256 MiB reserve)` | — | — | — |
| `a2_c16_w16` | `--pool-workers 16` | `157.02` | `+0.30` | `12.85` | `1.339 s` | `3,317 / 3,085` | `86.25%` | `6,799 / 1,158` | `-15.0` |
| `a2_c16_w24` | `--pool-workers 24` | `156.53` | `-0.19` | `12.95` | `1.337 s` | `3,317 / 3,085` | `86.29%` | `6,792 / 1,165` | `+17.9` |
| **`a2_c16_ram_w14`** | **`--ple-io ram` (`20.27 GiB`)** | **`158.00`** | **`+1.28`** | **`13.05`** | `1.341 s` | `3,317 / 3,085` | `86.23%` | `6,800 / 1,157` | `+19.9` |

### 2.3 Champion `3×` Independent Repro (`C=16, --spec 0, --expert-cache 3800, --pool-workers 16`)

| Arm | `ple_io` | `r0 / r1 / r2` (`agg_tps`) | **`3× P50`** | **`spread_pct`** | `per_req_p50` | `ttft_p50_s` | `slots` / `ecache_mib` | `hit_rate` | `vram_peak` / `min_free` | `sh_d_mib`* | `spill` / `1450` |
|---|---|---|---:|---:|---:|---:|---|---:|---|---:|---:|
| **`a_champ_c16_ec3800_w16_ram_3x`** | `ram` | `159.37 / 159.29 / 159.03` | **`159.29`** | **`0.21%`** | `12.90` | `1.303 s` | `3,934 / 3,653` | `91.03%` | `7,360 / 597` | `+3.8` | 0% / `false` |
| **`a_champ_c16_ec3800_w16_dir_3x`** | `direct` | `158.25 / 158.75 / 157.90` | **`158.25`** | **`0.54%`** | `13.00` | `1.302 s` | `3,934 / 3,653` | `91.05%` | `7,338 / 619` | `+4.3` | 0% / `false` |

*\*Honest `shared_delta_mib` note: System-wide Windows `\GPU Adapter Memory(*)\Shared Usage` fluctuates between `-17.0` and `+19.9 MiB` across runs (Windows DWM jitter, unrelated to model VRAM spill). Every single run passed `vram_peak_mib <= 7,680 MiB` (`6,686–7,480`), `min_free_mib >= 300 MiB` (`477–1,271`), `spill_pct == 0.0%`, `large_pages_error_1450 == false`, and `vram_residual_delta_mib == 0`.*

---

## 3. Task B: MTP Low-Concurrency Crossover (`2K`, `min_pred = 512`, `reused = 0`, `--ple-io direct`, `w=14`)

| `C` | Mode | `ecache` (cap if refused) | `agg_tps` | `per_req_p50` | `ttft_p50_s` | `slots` / `ecache_mib` | `hit_rate` | `acc/win` | `vram_peak` / `min_free` | `sh_d_mib`* | vs `sp0` | vs old `DFlash2` |
|---:|---|---|---:|---:|---:|---|---:|---:|---|---:|---:|---:|
| `2` | `sp0` | `4800` | `96.95` | `59.55` | `1.188 s` | `5,321 / 4,941` | `93.40%` | `0.000` | `7,222 / 735` | `+2.0` | — | — |
| `2` | `mtp sp3` | `4800` | `125.04` | `82.05` | `1.202 s` | `4,952 / 4,603` | `91.20%` | `1.188` | `7,420 / 537` | `-17.0` | `+29.0%` | `+11.54` (`+10.2%`) |
| **`2`** | **`mtp sp4`** | `4800` | **`132.90`** | **`88.65`** | `1.222 s` | `4,952 / 4,603` | `90.11%` | `1.619` | `7,480 / 477` | `+2.0` | **`+37.1%`** | **`+19.40` (`+17.1%`)** |
| `4` | `sp0` | `4800` | `127.69` | `40.45` | `1.211 s` | `5,120 / 4,757` | `94.02%` | `0.000` | `7,238 / 719` | `+2.7` | — | — |
| `4` | `mtp sp3` | `auto` (cap `4,745`) | `131.72` | `41.60` | `1.282 s` | `4,002 / 3,718` | `84.21%` | `1.151` | `6,928 / 1,029` | `+4.0` | `+3.2%` | `+3.70` (`+2.9%`) |
| **`4`** | **`mtp sp4`** | `auto` (cap `4,745`) | **`131.89`** | **`42.80`** | `1.285 s` | `3,948 / 3,667` | `84.36%` | `1.309` | `6,920 / 1,037` | `+4.0` | **`+3.3%`** | **`+3.87` (`+3.0%`)** |
| **`8`** | **`sp0`** | `auto` (cap `4,724`) | **`146.35`** | **`23.65`** | **`1.272 s`** | **`4,265 / 3,965`** | **`91.37%`** | `0.000` | `6,850 / 1,107` | `+4.4` | — | — |
| `8` | `mtp sp3` | `auto` (cap `4,326`) | `143.55` | `22.80` | `1.321 s` | `3,418 / 3,179` | `81.02%` | `1.182` | `6,960 / 997` | `+17.8` | `-1.9%` | — |
| `8` | `mtp sp4` | `auto` (cap `4,326`) | `144.40` | `23.25` | `1.317 s` | `3,417 / 3,178` | `80.31%` | `1.379` | `7,018 / 939` | `+3.3` | `-1.3%` | — |

---

## 4. Production Concurrency Launch Config (Updated)

- **Low concurrency (`C = 1..4`)**: use **`--drafter mtp --spec 4`** (`C=1: 147.2–157.0`, `C=2: 132.90`, `C=4: 131.89`).
- **High concurrency (`C = 8..16`, champion `C = 16`)**: use **`--spec 0 --expert-cache 3800 --pool-workers 16`** (`ram`: **`159.29 tok/s`, `spread 0.21%`**; low-RAM `direct`: **`158.25 tok/s`, `spread 0.54%`**). Never run `C > 24` on 8 GiB VRAM.

```json
{
  "version": 2,
  "models": [{
    "model": "C:\\basalt_tmp\\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt",
    "alias": "qwen4-c16-throughput",
    "gpu": 0,
    "kv": "nvfp4",
    "max-context": 4096,
    "max-running": 16,
    "ple-io": "ram",
    "prefill": 4096,
    "spec": 0,
    "expert-cache": 3800,
    "pool-workers": 16,
    "vram-reserve-mib": 256,
    "ram-reserve-mib": 512,
    "release-vram-commit": true,
    "conversation-cache-mib": 0
  }],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```

---

## 5. Hygiene & Evidence Files

- **Remote idle check**: `LINGERING_NONE` (`0` `basalt`/`strata` processes).
- **IP redaction**: `<TAILSCALE_HOST>` everywhere (`0` real Tailscale/LAN IPs).
- **Raw logs**: `task-826.log` (Task A1), `task-831.log` (Task A2), `task-838.log` (Task A 3× repro + Task B).
- **Remote JSONs**: `D:\Basalt_Eval\results\conc_mtp_push_20261230\`.
