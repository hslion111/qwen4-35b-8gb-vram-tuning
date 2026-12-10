[中文](./README.md) | **English**

# Running Qwen4-35B-A3B on an 8GB VRAM Laptop: Steady 80–90 tok/s at 128K Context

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX (16C32T, 64GB DDR5-5600)` · `Qwen4-35B-A3B (UD-IQ4_XS)` · `Strata v0.2.28`

By combining a **true `Q4_0` repacked MTP (>40% VRAM saved)**, a **mixed-workload heat profile**, and **15-thread full dual-CCD execution**, this setup runs a 35B MoE model inside 8GB VRAM without downgrading the main model quant:

- **32K Burst Profile**: Single-stream Decode peaks at **`100.4 tok/s`** (`cache_n=0`)
- **128K Mainline Profile**: Full 126K window holds **`83.5 tok/s`** with peak VRAM under **`7,634 MiB`**
- **1M+ Coding Audit Marathon**: 16 consecutive `~69K` microservice audits (**>1.11M cumulative tokens**) hold **`84.0–85.7 tok/s`** locally and over a cross-machine gateway

![Five-stage speed evolution path](./charts/v1.5/fig1_evolution_bottlenecks.png)

---

## Copy-and-Run Reference Profiles

| Profile | Core Parameters | Decode (`cache_n=0`) | Prefill | Peak VRAM | Script / Template |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K Mainline** | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed` (`--spec 3 --spec-min-p 0.5`), 845 slots | `77.9–97.9 tok/s`<br>126K full: `83.5` | `1,319–1,399 tok/s` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat)<br>[`strata-128k.json`](./scripts/profiles/strata-128k.json) |
| **32K Burst** | Same base + `--max-context 32768 --expert-cache-per-layer` (`--spec-min-p 0.35`), 1,280 slots | `96.8–100.4 tok/s` | `1,638–1,675 tok/s` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat)<br>[`strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json) |
| **256K Ultra-Long** | Mainline with `--max-context 262144` (auto-unloads MTP, frees VRAM for 989 slots) | `56.9–63.7 tok/s` | `1,280–1,318 tok/s` | `7,388–7,453 MiB` | Edit `max-context` |

> **VRAM Margin Note**: 128K Mainline peaks within `<50 MiB` of Windows WDDM's `7,680 MiB` red line. Close hardware-accelerated browsers/video players for daily use, or trim `--expert-cache` to `1400` to avoid silent paging.

---

## 5-Minute Reproduction & Critical Pitfalls

### Prerequisites

- **Engine**: [**Strata v0.2.28**](https://github.com/Niko1221/Strata) ([`Releases`](https://github.com/Niko1221/Strata/releases), includes `tools/qwen4_split_gguf.py`, `tools/iq_pack.py`, `tools/mtp_qwen4_rt.py`, and `data/draft_vocab.bin`)
- **Weights**: [**`unsloth/Qwen4-35B-A3B-GGUF`**](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) (`UD-IQ4_XS` + 256-expert `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` — **do NOT mix with the 512-expert Flash-Next MTP**)

### 4-Step Setup

```powershell
# 1. Preprocess local UD-IQ4_XS GGUF inside the Strata directory (~1 min, ~21.6 GB)
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. Convert 256-expert MTP and repack to true Q4_0 using this repo's script (copies draft_vocab.bin)
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python ./scripts/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed" --strata-ctl "<strata_control_dir>"

# 3. Record a mixed-workload heat profile (save as profile.bin)
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. Replace placeholders in ./scripts/profiles/strata-128k.json and ./scripts/strata-128k.bat, then launch
.\scripts\strata-128k.bat
```

### 3 Critical Pitfalls

1. **Do NOT use `--mtp-q4 all`**: In `strata.exe 0.1.75.1`, it allocates an extra `566.4 MiB` duplicate on top of `1,946 MiB` (`2,512 MiB` total) instead of replacing `Q8_0` in-place. Repack directly with [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py).
2. **Do NOT set `--pool-workers 16` on a 16-core CPU**: `16 workers + 1 host` = 17 threads thrashing 16 physical cores, collapsing Decode to `11.0 tok/s`. Leave 1 physical core for the host (`--pool-workers 15`).
3. **Disable `--expert-cache-per-layer` at 128K**: Global slot allocation + mixed-corpus `profile.bin` gives higher hit rates and throughput; `--spec 3` also beats `--spec 4`.

---

## Hardware Scope & Porting Formulas (For Other Platforms & AI Agents)

> If you are an AI assistant or porting to different hardware, **recalculate parameters with these rules rather than copying numbers blindly**:

- **VRAM & `--expert-cache` Scaling**:  
  Each `100` slots in `UD-IQ4_XS` consume ~`165 MiB` VRAM:  
  `expert_cache ≈ (VRAM_MiB - desktop_500 - base_1500 - MTP_1140 - KV_and_state) / 1.65`  
  - *Baseline*: `7,680 MiB` is empirical for Windows 11 WDDM after desktop overhead; bare-metal Linux or **12GB / 16GB GPUs** can push `128K + MTP` to `c3000+`.
- **CPU Thread Formula (`--pool-workers`)**:  
  `pool-workers = physical_P_cores - 1` (reserving 1 physical core for the host thread to avoid `N+1` oversubscription). Sweep upward from `7` or `P_cores - 1` on single-CCD or Intel hybrid CPUs.
- **RAM Bandwidth Dependency**: `80–90 tok/s` relies on 64GB DDR5-5600 (`46.1 GB/s` CPU expert pool locked in RAM); 16/32GB or DDR4 platforms will scale lower proportionally.

---

## Deep Benchmarks & v1 → v1.5 Corrections (Expandable)

<details>
<summary><strong>1. 2K–250K Context Scaling & 512K Paging Collapse</strong></summary>

![2K to 250K full-compute context percentile comparison](./charts/v1.5/fig3_context_scaling_comparison.png)

- With `cache_n = 0`, 128K Mainline held `90.7 → 95.1 → 97.9 → 83.5 tok/s` across `4K → 16K → 64K → 126K`; at `250.6K`, 256K delivered `60.0–63.7 tok/s` (**2.8–3.0×** faster than `llama.cpp`'s `21.0 tok/s`).
- **512K YaRN** consumed `7.58 / 8.00 GiB` on KV + base weights alone, triggering WDDM paging (`28.8 min` at 128K), making **256K** the practical 8GB ceiling.

</details>

<details>
<summary><strong>2. 1M+ Coding Audit, 4×4 Multi-Scenario Eval & Cross-Task Switching</strong></summary>

![128K mainline 16-turn >1.11M-token coding audit stability](./charts/v1.5/fig4_1m_coding_stability.png)

![4x4 multi-scenario Decode throughput and accuracy](./charts/v1.5/fig6_multidomain_eval.png)

- **1M+ Coding Audit**: 16 consecutive `~69K` microservice bug audits inside 128K averaged **`85.72 tok/s`** locally (`16/16` bug localization) and **`83.99 tok/s`** via cross-machine gateway (`15/16`), locking peak VRAM at `7,630–7,632 MiB`.
- **Zero-Restart Task Switching**: 12 consecutive turns (`Code → Chinese Chat → Math → Code`) dipped only `-2.5%` on Turn 1 of high-entropy Chinese chat (`78.6 → 76.6`) and rebounded to `79.8 tok/s` on Turn 2.
- **4×4 Multi-Scenario Eval**: Across 32K–256K, all 4-depth multi-needle (`4/4`) and 50%-depth code debugging (`2/2`) samples passed.

</details>

<details>
<summary><strong>3. Key Corrections from v1.0 to v1.5</strong></summary>

1. **CCD Threading Correction**: Verified `w=7` is pure single-CCD0 (GMI-limited at `36.3 GB/s`), `w=8` already crosses into CCD1, and `w=16` crashed from 17 threads thrashing 16 cores—not cross-CCD latency. Switching to `w=15` lifted bandwidth to `46.1 GB/s`.
2. **Unlocking 128K MTP**: v1 dropped 128K MTP because `mtp-rt-q8` (`1,946 MiB`) starved the hot cache. Repacking to true `Q4_0` (`1,143 MiB`) preserved 845 slots and boosted 126K full-window Decode from `61.2` to **`83.5 tok/s` (+36.4%)**.

</details>

---

## Documentation, Downloads & Sanitization

> **Direct Downloads**: Grab the bilingual v1.5 PDFs and packaged bundle from [**GitHub Releases (`v1.5`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) (v1.0 archive at [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)).

- **[`./docs/`](./docs/)**:
  - **v1.5 Reports**: [English PDF](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf) · [Chinese PDF](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf) · [ZH Sub-Reports](./docs/zh/v1.5/)
  - **v1 Archive**: [`./docs/en/v1/`](./docs/en/v1/) & [`./docs/zh/v1/`](./docs/zh/v1/)
- **[`./scripts/`](./scripts/)**: Sanitized launch templates (`strata-*.bat`, `profiles/*.json`), [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py), fallback `llama.cpp` scripts, and `bench/` tools
- **[`./benchmarks/`](./benchmarks/)**: [`raw/v1.5/`](./benchmarks/raw/v1.5/) (4 new CSVs), [`raw/v1/`](./benchmarks/raw/v1/) (8 v1 CSV/JSON logs), and Excel summaries ([`en/`](./benchmarks/en/), [`zh/`](./benchmarks/zh/))
- **[`./charts/`](./charts/)**: [`v1.5/`](./charts/v1.5/) (`fig1`–`fig6`) and [`v1/`](./charts/v1/) (`fig1`–`fig4`)

<sub>**Data & Sanitization Note**: All raw CSV/JSON files in `./benchmarks/raw/` are 100% unmodified; all scripts, profiles, and reports sanitize personal paths, hostnames, LAN/Tailscale IPs, and API keys into placeholders.</sub>
