[中文 (v1.5)](./README.md) | **English (v1.5)**

# Tuning Qwen4-35B-A3B on an 8GB VRAM Laptop (v1.5): Steady 80–90 tok/s at 128K Context

> **Hardware Baseline**: RTX 4060 Laptop (8GB) + Ryzen 9 7945HX + 64GB DDR5-5600 | **Model**: `Qwen4-35B-A3B (UD-IQ4_XS)` | **Engine**: Strata v0.2.28 (`0.1.75.1`) | **Scale**: 200+ runs (v1) + multi-round supplementary A/B benchmarks (v1.5)

After getting 128K full-window working at `61.2 tok/s` in v1, I went back through the engine logs and binary parameters, tested every assumption I had previously left on intuition, and added a **1M-token continuous coding marathon** plus **multi-scenario hot-switching benchmarks**. Without changing hardware or downgrading the main model quant, **128K mainline full-window Decode jumped from `61.2` to `83.5 tok/s` (+36.4%)**, **32K burst peaked at `100.4 tok/s`**, and **16 consecutive turns (>1.11M tokens) of microservice code auditing** held a steady **80–90 tok/s**.

What follows is the complete, production-deployed configuration for this 8GB laptop—not a universal textbook answer. I welcome benchmark data or better ideas from other platforms in GitHub Issues (or the [upstream Strata repository](https://github.com/Niko1221/Strata)).

> **Versioning & Sanitization Note**: This repository is archived into `v1/` (initial 200+ runs) and `v1.5/` (corrections + 1M coding + multi-scenario eval). All raw CSV/JSON logs in [`./benchmarks/raw/`](./benchmarks/raw/) are **preserved 100% unmodified**. All launch scripts, Profile JSONs, and markdown reports are **sanitized** (personal paths, hostnames, Tailscale/LAN IPs, and API keys replaced with `<PREPARED_MODEL_DIR>`, `<STRATA_ENGINE_EXE>`, `<TEST_HOST>`, etc.).

---

## Core Empirical Takeaways (v1.5)

1. **Final Speed & VRAM Control**: Switching to a repacked true `Q4_0` MTP (`mtp-rt-q4-fixed`, saving >40% MTP VRAM) + a real-workload heat profile (`profile_real.bin`) + `--pool-workers 15` lifted single-stream Decode from an initial `16.6 tok/s` to a **32K peak of `100.4 tok/s`** and a **128K mainline 126K full-window speed of `83.5 tok/s`**, while keeping peak GPU VRAM under **`7,634 MiB`** (below this machine's `7,680 MiB` WDDM safety line).
2. **Two Corrections vs. v1**: Confirmed that `w=7` is pure single-CCD0 (actually bottlenecked by GMI bandwidth at `36.3 GB/s`), `w=8` already crosses into CCD1, and `w=16` crashes solely due to `17` threads thrashing `16` physical cores—not because "cross-CCD doesn't work." Locking **`--pool-workers 15` (15 workers + 1 host = 16 cores without oversubscription)** alongside lightweight true `Q4_0` MTP unlocked the 128K MTP setup abandoned in v1, lifting 126K full-window throughput by **+36.4%** over v1's `61.2 tok/s`.
3. **Continuous Coding Battle Test & 256K Boundary**: Across 16 consecutive turns (**>1.11M cumulative tokens**) of microservice code auditing inside a 128K window, local `pi` and cross-gateway `dsh` averaged **`85.72`** and **`83.99 tok/s`** Decode respectively (**80–90 tok/s** production steady state, peak VRAM locked at `7,630–7,632 MiB`). **256K** is the practical ceiling balancing speed and VRAM safety (auto-unloading MTP, `56.9–63.7 tok/s` across four scenarios); **512K YaRN** collapses due to WDDM paging (`28.8 min` at 128K).
4. **Cross-Scenario & Hot-Cache Resilience**: Zero-restart continuous hard switching ("Code → Chinese Chat → Math → Code") caused only a slight `-2.5%` dip on the first chat turn and rebounded on the next turn. Across the 32K–256K four-scenario evaluation, all targeted 4-depth multi-needle retrieval (**`4/4`**) and 50%-depth code debugging (**`2/2`**) samples passed.

![Five-stage speed evolution path](./charts/v1.5/fig1_evolution_bottlenecks.png)

![128K mainline 16-turn >1.11M-token coding audit stability](./charts/v1.5/fig4_1m_coding_stability.png)

---

## Three Reference Profiles (Templates in `./scripts/profiles/`)

| Profile | Core Parameter Combination | Measured Decode (`cache_n=0`) | Measured Prefill | Peak VRAM / Script |
| :--- | :--- | :---: | :---: | :--- |
| **128K Mainline**<br>Coding / Long Doc / Agent | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` (no `per-layer`) + `profile_real.bin` + `mtp-rt-q4-fixed` (`--spec 3 --spec-min-p 0.5`), **845 slots** resident | Typical `77.9–97.9 tok/s`<br>(126K full: **`83.5`**; 1M real avg **`84.0–85.7`**) | `1,319–1,399 tok/s`<br>(`1,598` w/ prefix hit) | `7,566–7,634 MiB`<br>[`strata-128k.bat`](./scripts/strata-128k.bat) |
| **32K Burst**<br>Short–Med Chat / Completion | Same base + `--max-context 32768 --expert-cache-per-layer` (`min-p 0.5` or `0.35`), **1,280 slots** resident | `0.5`: `96.8–99.2`<br>`0.35` 16K single: **`100.4`** | `1,668–1,675` (`0.5`)<br>`1,638.2` (`0.35`) | `7,524–7,534 MiB`<br>[`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |
| **256K Ultra-Long**<br>Repo Audit / Huge Docs | Mainline with `--max-context 262144` (engine auto-unloads MTP & falls back to suffix draft, freeing VRAM for **989 slots**) | `56.9–63.7 tok/s`<br>(250K retrieval `60.0`, code `63.7`) | `1,280–1,318 tok/s`<br>(`1,398.4` at 4K) | `7,388–7,453 MiB`<br>Change `max-context` |

> **VRAM Margin & Hardware Caveats**: The 128K Mainline peak VRAM of `7,630–7,634 MiB` leaves less than `50 MiB` below the `7,680 MiB` red line. For daily use, close hardware-accelerated browsers/video players or lower `--expert-cache` slightly (e.g. `1400`) to prevent desktop VRAM fluctuations from triggering silent paging. Removing `--mtp` restores `1,552` slots (`--spec 2`, 4K/16K Decode `65.5 / 67.2 tok/s`).

---

## Context Scaling & Multi-Scenario Evaluation (`cache_n = 0`)

![2K to 250K full-compute context percentile comparison](./charts/v1.5/fig3_context_scaling_comparison.png)

![4x4 multi-scenario Decode throughput and accuracy](./charts/v1.5/fig6_multidomain_eval.png)

- **32K–256K Scaling**: 128K + Q4 MTP (845 slots) held **`90.7 → 95.1 → 97.9 → 83.5 tok/s`** across `4K → 16K → 64K → 126K (95.8%)`, with Prefill steady at `1,346–1,376 tok/s`; at `250.6K`, 256K delivered `60.0–63.7 tok/s`—**2.8–3.0×** faster than `llama.cpp` (`21.0 tok/s`).
- **Cross-Scenario Hot Cache**: Zero-restart `Code → Chat → Math → CodeBack` dipped only `-2.5%` on Turn 1 of high-entropy Chinese chat (`78.6 → 76.6 tok/s`) and rebounded to `79.8 tok/s` on Turn 2. Mixed-corpus `profile_real.bin` outperformed code-only `profile_code.bin` in steady state.
- **Key Pitfall**: **Avoid `--mtp-q4 all`** in `strata.exe 0.1.75.1`—it allocates an extra `566.4 MiB` duplicate on top of `1,946 MiB` (`2,512 MiB` total), slashing cache slots. Repack strictly to true `Q4_0` (`mtp-rt-q4-fixed`) and pair with `draft_vocab.bin`.

---

## Notes for AI / Agents (Hardware Scope & Transferability)

- **Hardware-specific (do not copy numbers blindly)**:
  - `7,680 MiB` WDDM ceiling is empirical for Windows 11 + RTX 4060L 8,188 MiB with desktop apps open; recalibrate on Linux or 12GB/16GB cards.
  - `--pool-workers 15` matches the 16-physical-core Ryzen 9 7945HX (15 workers + 1 host = 16 cores without oversubscription); on other CPUs, sweep upward from "single-CCD core count" or "physical P-core count minus 1–2."
  - Absolute throughput relies heavily on 64GB DDR5-5600 (`46.1 GB/s` CPU expert pool); 16/32GB or DDR4 laptops will perform lower proportionally.
- **Portable across platforms**:
  - Prioritize "GPU full-layer dynamic hot-expert cache + CPU in-place cold experts + RAM-pinned PLE."
  - Repacking MTP to true `Q4_0` (>40% VRAM savings) + `draft_vocab.bin` + `--spec 3 --spec-min-p 0.5` preserves both 128K context and 845+ hot slots on 8GB VRAM.
  - Avoid `N+1` thread oversubscription, disable `--expert-cache-per-layer` at 128K, and record a mixed-corpus `profile_real.bin`.

---

## Prerequisites & Minimal Reproduction Steps

| Component | Exact Version / Source | Notes |
| :--- | :--- | :--- |
| **Primary Engine** | **Strata v0.2.28** (control `0.1.75.2` / `strata.exe 0.1.75.1`)<br>[Niko1221/Strata](https://github.com/Niko1221/Strata) · [Releases](https://github.com/Niko1221/Strata/releases) | `tools/qwen4_split_gguf.py`, `tools/iq_pack.py`, `tools/mtp_qwen4_rt.py`, and `draft_vocab.bin` come from **upstream Strata** |
| **Reference Engine** | `llama.cpp 1.1.1-dev` (`b13045-330e9e899`, CUDA 13 + Zen4 AVX-512) | Used in Stage 2 and 250K baselines |
| **Model & MTP** | [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) (`UD-IQ4_XS` + `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`) | Use the **256-expert** MTP only; do NOT mix with 512-expert Flash-Next |

```powershell
# 1. Preprocess local UD-IQ4_XS GGUF (~1 min, ~21.6 GB; tools from upstream Strata)
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. Convert 256-expert MTP, repack to true Q4_0, and place draft_vocab.bin inside mtp-rt-q4-fixed
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python tools/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed"

# 3. Record multi-domain heat profile (save as profile.bin)
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. Replace placeholders in ./scripts/profiles/strata-128k.json (or strata-32k-mtp.json) and launch
.\scripts\strata-128k.bat
```

---

## Porting Guide for Other Hardware

- **Scaling `--expert-cache`**: In `UD-IQ4_XS`, every `100` slots take ~`165 MiB` VRAM. Estimate your ceiling as `(VRAM_MiB - desktop_500 - base_1500 - MTP_1140 - KV_and_state) / 1.65`. **12GB GPUs** can run `c3000+` with MTP at 128K; **16GB GPUs** can fit most hot experts.
- **Choosing `--pool-workers`**: Use `15` on 16-core CPUs (leaving 1 core for host); on Intel hybrid or single-CCD 8-core CPUs, start sweeping from `physical P-cores - 1`.

---

## Repository Contents (Archived by `v1/` & `v1.5/`)

> **Direct Downloads**: Grab the bilingual v1.5 PDFs and packaged bundle from [**Releases (`v1.5`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) (v1.0 archive at [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)).

- **[`./docs/`](./docs/)**:
  - **English (`v1.5` & `v1`)**:
    - v1.5 PDF Report: [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf`](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf)
    - v1 Archive ([`./docs/en/v1/`](./docs/en/v1/)): [`article.md`](./docs/en/v1/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf`](./docs/en/v1/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf)
  - **Chinese (`v1.5` & `v1`)**:
    - v1.5 ([`./docs/zh/v1.5/`](./docs/zh/v1.5/)): [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf`](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf), [`ab-optimization-report.md`](./docs/zh/v1.5/ab-optimization-report.md), [`pi-dsh-1m-coding-report.md`](./docs/zh/v1.5/pi-dsh-1m-coding-report.md), [`multidomain-context-eval-report.md`](./docs/zh/v1.5/multidomain-context-eval-report.md)
    - v1 Archive ([`./docs/zh/v1/`](./docs/zh/v1/))
- **[`./benchmarks/`](./benchmarks/)**:
  - **v1.5 Raw Data ([`./benchmarks/raw/v1.5/`](./benchmarks/raw/v1.5/))**: `qwen4_ab_optimization_20261209.csv`, `qwen4_pi_dsh_1m_coding_20261210.csv`, `qwen4_multidomain_ctx_eval_20261210.csv`, `domain_switch_test.csv`
  - **v1 Raw Data ([`./benchmarks/raw/v1/`](./benchmarks/raw/v1/))** & Excel summaries ([`zh/`](./benchmarks/zh/), [`en/`](./benchmarks/en/))
- **[`./scripts/`](./scripts/)**: Sanitized Profile JSONs ([`profiles/strata-128k.json`](./scripts/profiles/strata-128k.json), [`profiles/strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json)), launch scripts, fallback `llama.cpp` scripts, and benchmark/plotting scripts
- **[`./charts/`](./charts/)**: [`v1.5/`](./charts/v1.5/) (6 new charts `fig1`–`fig6`) and [`v1/`](./charts/v1/) (4 historical v1 charts)
