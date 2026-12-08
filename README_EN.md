[中文](./README.md) | **English**

# Running 35B Non-Uniform 4-bit (UD-IQ4_XS) on an 8GB VRAM Laptop: From 16.6 to 92.1 tok/s & 256K Long-Context Tuning Log

This 8GB VRAM laptop (RTX 4060 Laptop + Ryzen 9 7945HX + 64GB DDR5) has long sat in an awkward middle ground: 7B/8B models work fine for small scripts, but struggle on tens-of-thousands-of-lines codebases; forcing a 35B Q4 model onto 8GB VRAM triggers silent Windows paging the moment it crosses the boundary; dropping to 2-bit hurts accuracy noticeably.

The initial push came purely from frustration: `Qwen3.8-Flash-Next IQ2` and `Qwen3.6-35B-A3B` both ran noticeably faster on this exact machine than `Qwen4-35B-A3B` out of the box. After burning through nearly 200M tokens and 200+ controlled runs, I pulled Decode speed from **16.6 tok/s** up to **61.2 tok/s at full 128K**, **57.9 tok/s at full 256K**, and **92.1 tok/s peak at 32K with external `Q8_0` MTP**—even breaking **100+ tok/s** on real coding and tool-calling workloads.

These notes document one working approach and troubleshooting ledger on this specific hardware—hardly a canonical answer. Feel free to share benchmarks from other platforms in Issues (or discuss engine-level details in the [upstream Strata repository](https://github.com/Niko1221/Strata)).

> **Data & Sanitization Note**: All raw CSV/JSON stress logs and hardware monitor samples in [`./benchmarks/raw/`](./benchmarks/raw/) are **preserved 100% unmodified**. All launch scripts, benchmark scripts, and markdown reports are **sanitized** (personal paths, hostnames, Tailscale/LAN IPs, and API keys are replaced with placeholders such as `<PREPARED_MODEL_DIR>`, `<TEST_HOST>`, and `<GATEWAY_API_KEY>`).

---

## Key Conclusions (Aligned with the Full Report)

1. **Four-stage speed progression: 16.6 → 128K 61.2 / 256K 57.9 / 32K MTP 92.1 tok/s**  
   Legacy `.strata` packages run on `strata-q4-lite.exe`, which cannot compute cold experts on the CPU—shipping **455 MB/token** over **PCIe 4.0 x8 (measured 13.27 GB/s)** pins the ceiling near 29 tok/s. Switching to `llama.cpp` bypassed PCIe, but static layer offloading kept only 5/40 layers (12.5%) on GPU at 128K (`45–47 tok/s`). Moving to full **Strata v0.2.28** with global dynamic hot-expert caching (`--expert-cache 1600`) and pinning 8 workers to a single CCD (`--pool-workers 8`) brought single-stream Decode to **61.2 tok/s at full 128K**, **57.9 tok/s at full 256K**, and **92.1 tok/s at 32K with external `Q8_0` MTP**.
2. **Physical floor without draft gains: 51–61 tok/s**  
   The `82.2–92.1 tok/s` range at 32K reflects normal speculative decoding with `<think>` enabled (up to 75.1% MTP acceptance). Stripping away structured-telemetry and reasoning-chain draft gains, **128K at a 5.1% draft acceptance rate still holds `61.2 tok/s`**, and **Think Off across all percentiles lands at `50.3–60.1 tok/s`**. Meanwhile, **Prefill (`1,226–1,707 tok/s`)** receives zero draft benefit and reflects pure hardware throughput.
3. **8GB VRAM Context Boundary: 256K Holds, 512K Collapses**  
   Thanks to Qwen4's **3:1 hybrid attention (30×GDN + 10×QSA)** + `--kv q4_0` + RAM-pinned PLE (`--ple-io ram`), **256K** still fits inside 8GB VRAM (250K full window at **57.9 tok/s**, **7,480 MiB** VRAM). At **512K YaRN**, KV Cache + base weights alone consume `7.58 / 8.00 GiB`, starving the hot cache down to `200` (70 MiB spare), triggering silent WDDM paging and collapsing 128K Prefill to **85.8 tok/s** (28.8 min for a single run).
4. **Production Acceptance (Browser & IDE Open)**  
   - **Local `pi` coder (5-turn 61.5K session)**: Generated 678 lines of proxy service and unit-test code with `98.7%–99.9%` KV reuse, TTFT `325–890 ms`, Decode **P50 `85.65` / P90 `62.75 tok/s`**, and **7,113 MiB** peak VRAM across 1,792 2s hardware samples (well below the 7,680 MiB WDDM red line).
   - **Cross-machine API gateway mixed load (17 tasks)**: 17/17 HTTP 200 with zero timeouts; global Decode **P50 `69.10` / P90 `61.46` / worst `60.66 tok/s`**; 100% valid JSON and zero tool-call hallucinations across 6 ReAct Agent turns; `hard_bench_16` scored `10/16 (62.5%)` at **`78.02 tok/s` mean** (single-task peak `104.24 tok/s`).
   - **Honest gaps**: Both 64K and 128K multi-needle retrieval recalled **7/8 (87.5%)**, missing the 90% gate—fast long-context generation does not guarantee 100% detail recall.

![Four-stage evolution and hardware bottlenecks](./charts/fig1_evolution_bottlenecks.png)

![Synthetic peaks vs production reality and 61K session stability](./charts/fig4_production_acceptance_reality.png)

---

## Notes for AI / Agents (Hardware Scope & Transferability)

If you are an AI assistant or coding agent adapting these configs, separate **hardware-specific numbers** from **portable principles**:

- **Hardware-specific (do not copy numbers blindly)**:
  - `7,680 MiB` VRAM red line: Empirical Windows 11 WDDM safe ceiling on this 8,188 MiB card after desktop compositor/app overhead; bare-metal Linux or 12GB/16GB GPUs should recalibrate from actual free VRAM.
  - `--pool-workers 8`: Sweet spot for the dual-CCD Ryzen 9 7945HX (8 physical cores sharing one 32MB L3 per CCD); single-CCD 8-core or Intel hybrid P/E-core CPUs need re-sweeping around physical P-core count.
  - Absolute tok/s (`61.2` / `92.1`) depends directly on dual-channel DDR5-5600 (`60–65 GB/s`); DDR4 or single-channel laptops will scale lower proportionally.
- **Portable across platforms**:
  - Prioritize "GPU global dynamic hot-expert cache + CPU in-place cold experts + RAM-pinned PLE" over PCIe streaming or static layer offloading.
  - Protect hot-expert cache size first; only attach external MTP on shorter windows (e.g. 32K) where KV overhead leaves full cache room.
  - Always benchmark with `<think>` off or low draft-acceptance buckets to find the true physical floor.

---

## Prerequisites & Exact Versions

| Component | Exact Version / Source | Notes |
| :--- | :--- | :--- |
| **Primary Engine** | **Strata v0.2.28** (control `0.1.75.2` / `strata.exe 0.1.75.1`)<br>[Niko1221/Strata](https://github.com/Niko1221/Strata) · [Releases](https://github.com/Niko1221/Strata/releases) | Provides `tools/qwen4_split_gguf.py`, `tools/iq_pack.py`, `tools/mtp_qwen4_rt.py` (**from Strata upstream**, not bundled in this repo) |
| **Reference Engine** | `llama.cpp 1.1.1-dev` (`b13045-330e9e899`, CUDA 13 + Zen4 AVX-512) | Used in Stage 2 and percentile baselines |
| **Model Weights** | [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) (`UD-IQ4_XS`) | 29.84 GiB split GGUF (~21.57 GB prepared) |
| **MTP Weights (Optional)** | `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` (same repo, 256-expert, 2.01 GB) | **32K profile only**; do NOT mix with the 512-expert Flash-Next MTP |
| **OS & Runtime** | Windows 11 (WDDM) + NVIDIA CUDA 13 (`nvcuda.dll`) | Tested on RTX 4060 Laptop 8,188 MiB, PCIe 4.0 x8 (ASPM off) |

---

## Reference Profiles (Scripts in `./scripts/`)

| Profile | Core Parameter Strategy | Measured Decode | Measured Prefill | Peak VRAM | Script |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K Main** (Coding / Long Text / Agent) | `--max-context 131072 --pool-workers 8 --kv q4_0 --expert-cache 1600 --spec 2` | `63.6–75.9 tok/s` (126K full: `61.2`) | `1,322–1,707 tok/s` | `7,457–7,535 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat) |
| **32K + MTP** (Interactive / Completion) | Base above + `--max-context 32768 --mtp <mtp_q8_dir> --spec 3` (256-expert Q8_0) | `82.2–92.1 tok/s` (31K full: `87.7`) | `858–1,375 tok/s` | `7,362–7,598 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |

> **Why no MTP at 128K?** Squeezing ~1.1 GiB of `Q8_0` MTP into 8GB VRAM forces `--expert-cache` down from `1600` to `1000–1200`, dropping GPU hit rate to `52%–61%` and lowering net speed.  
> **Need 256K?** Change `--max-context` in `strata-128k.bat` to `262144` (250K full window holds `57.9 tok/s`).  
> **Single-CCD pinning in practice**: On 7945HX + Windows 11, `--pool-workers 8` alone recovered speed from `11.0` to `63.6–75.9 tok/s` without `start /affinity`; if heavy background tasks cause cross-CCD migration, `start /affinity 0xFFFF` or Process Lasso can explicitly lock to CCD0.

---

## Context-Length Scaling (`cache_n = 0`, Prefix Cache Disabled)

![Context-length percentile stress test comparison](./charts/fig2_context_scaling_comparison.png)

| Profile | Tested Points (% Full Ctx) | Prefill (tok/s) | Decode (tok/s) | Peak VRAM | vs. `llama.cpp b13045` |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **32K MTP (`c1600`)** | `2K → 16K → 31K (93.1%)` | `1,129 → 1,375 → 1,336` | `83.8 → 92.1 → 87.7` | `7,551–7,598 MiB` | Decode `2.0×–2.4×` |
| **128K (`c1600`)** | `2K → 32K → 64K → 126K (95.8%)` | `1,132 → 1,707 → 1,650 → 1,595` | `62.6 → 62.8 → 63.1 → 61.2` | `7,498–7,535 MiB` | 126K: PP `3.27×` / TG `1.68×` |
| **256K (`c1600`)** | `2K → 64K → 128K → 250K (96.0%)` | `1,292 → 1,349 → 1,275 → 1,226` | `56.8 → 60.0 → 56.3 → 57.9` | `7,480–7,488 MiB` | 250K: PP `3.57×` / TG `2.76×` |
| **512K YaRN (`c200`)** | `2K → 128K (28.2%)` | `174.1 → 85.8` | `25.1 → 24.9` | `7,832–7,893 MiB` | Triggered paging; 128K took 28.8 min |

---

## Minimal Reproduction Steps

> Note: `tools/*.py` scripts live in the **upstream Strata repository** (run Steps 1–2 inside your Strata directory).

```powershell
# 1. Prepare local UD-IQ4_XS GGUF into Strata format (~1 min, ~21.6 GB)
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. (32K MTP profile only) Convert 256-expert Q8_0 MTP (do not mix 512-expert Flash-Next)
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"

# 3. Replace path placeholders in ./scripts/strata-128k.bat or ./scripts/strata-32k-mtp.bat and launch
```

---

## Porting Guide for Other Hardware

- **Scaling `--expert-cache` by free VRAM**: In `UD-IQ4_XS`, every `100` expert slots take ~`165 MiB` VRAM (`c1600 ≈ 2.65 GiB`). Estimate your ceiling as `expert_cache ≈ (VRAM_total_MiB - desktop_headroom_500 - base_weights_1500 - kv_and_state) / 1.65`. A **12GB GPU** can easily run `c3600–c4000` while keeping MTP at 128K; **16GB GPUs** can fit almost all hot experts.
- **Choosing `--pool-workers` by CPU topology**: Start from single-CCD physical core count (or Intel physical P-cores minus 1–2) and sweep upward—do not saturate all logical threads or span multiple CCDs.
- **MTP trade-off**: Drop external MTP whenever fitting its ~`1.1 GiB` footprint forces `--expert-cache` down by more than 25%.

---

## Repository Contents (and GitHub Release `v1.0`)

> **Prefer direct downloads?** Grab the Chinese/English PDFs and Excel workbooks from [**Releases (`v1.0`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0).

- **[`./docs/`](./docs/)**: Organized by language (`zh/` and `en/`)
  - **English ([`./docs/en/`](./docs/en/))**: Full technical report ([`article.md`](./docs/en/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf`](./docs/en/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf))
  - **Chinese ([`./docs/zh/`](./docs/zh/))**: Full technical report ([`article.md`](./docs/zh/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf`](./docs/zh/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf)), context-scaling report ([`strata-context-scaling-report.md`](./docs/zh/strata-context-scaling-report.md)), production acceptance report ([`production-acceptance-report.md`](./docs/zh/production-acceptance-report.md))
- **[`./scripts/`](./scripts/)**: Sanitized Strata 128K / 32K MTP & `llama.cpp` templates, plus `bench/` stress, 2s hardware monitoring, and plotting scripts
- **[`./benchmarks/`](./benchmarks/)**: Organized by language + raw logs
  - **English Summary ([`./benchmarks/en/`](./benchmarks/en/))**: [`Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx`](./benchmarks/en/Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx)
  - **Chinese Summary ([`./benchmarks/zh/`](./benchmarks/zh/))**: [`Qwen4-35B-A3B-IQ4_XS-多轮实测全量汇总-20261208.xlsx`](./benchmarks/zh/Qwen4-35B-A3B-IQ4_XS-%E5%A4%9A%E8%BD%AE%E5%AE%9E%E6%B5%8B%E5%85%A8%E9%87%8F%E6%B1%87%E6%80%BB-20261208.xlsx)
  - **Raw Data ([`./benchmarks/raw/`](./benchmarks/raw/))**: 100% unmodified CSV / JSON logs
- **[`./charts/`](./charts/)**: The 4 measured visualization charts (`fig1`–`fig4`)
