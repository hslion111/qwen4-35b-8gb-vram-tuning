[中文](./README.md) | **English**

# Running Qwen4-35B-A3B on an 8GB VRAM Laptop: 16.6 → 119.95 tok/s, Two 128K Engines, and 1M Deep Reads

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX (16C32T, 64GB DDR5-5600)` · `UD-IQ4_XS / GSQ-RCO-IQ3_XXS / STQ-2.500bpw-8GB` · `Strata 0.1.79 / Basalt-Ada v0.7.3-ada.6`

v1.65 keeps the original speed mainline: Strata takes Qwen4-35B-A3B from `16.6` to `119.95 tok/s`. Basalt, added on 12/17, is a second engine running the same GSQ weights; it reaches `112.40 tok/s` at 126K and extends context to 1M.

- **Strata mainline**: 16K **`119.95 tok/s`**, 126K **`110.70`**, Code **`99.45`**, and 512K **`82.0`**. The `119.95 / 110.70` anchors require working 2MB large pages (`lp=True`); after `error 1450`, `lp=False` retests put GSQ at `101.75 / 92.10 / 91.25`.
- **Basalt on the same weights**: 126K reaches **`112.40 tok/s`**, with a **`106.40`** mean across the two regular code requests `Code_1 / Code_2`. Without an external drafter it runs at `67.75`; DFlash 2 lifts it to the current result. Strata still owns the 16K peak.
- **Context mainline**: Basalt + GSQ + NVFP4 KV delivers **`99.5 / 84.0 / 69.0 tok/s`** at 256K / 512K / 1M. The 1M run takes `645.19 s` to first token and peaks at `30.73 GiB` RAM, making it an offline deep-read profile.
- **Three weight packages**: GSQ is the current all-round choice; UD is the 4-bit reference; STQ is smaller and exposes more hot slots, but its DFlash 2 acceptance falls and it does not overtake GSQ. There is no PPL or full benchmark suite here, so no accuracy ranking is claimed.

![Six-stage Strata speed evolution](./charts/v1.65/en/fig01_evolution.png)

---

## v1.65 Quick Reference: Two Engines, Three Weight Packages, Two KV Formats

| Configuration | Key settings | Result | When to use it |
| :--- | :--- | :---: | :--- |
| **Strata + GSQ-IQ3** | Q4S MTP; `--expert-cache 1600 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5 --mtp-window 32768`; 2MB large pages | 16K `119.95`; 126K `110.70`; Code `99.45`; 512K `82.0` | Short-context peak and Strata long-window reproduction; verify `lp=True` first |
| **Basalt + GSQ-IQ3** | `.basalt` weights + DFlash 2 + NVFP4 KV; `w12 / res450 / kvr32k`; `ple-io=direct` at 256K, `ram` at 512K–1M | 16K `117.95`; 126K `112.40`; 256K `99.5`; 512K `84.0`; 1M `69.0` | Current choice for 128K all-round speed, regular code loads, and 256K+ context |
| **Strata + UD-IQ4_XS** | `res200 / pcie-frac 0.20 / spec 3 / spec-min-p 0.5` | 16K `107.60`; 126K `99.70`; Code `90.35` | 4-bit reference package |
| **Basalt + STQ-2.500bpw** | STQ-Trellis PAIR1 with built-in DFlash 2 | 126K `109.60`; 256K `82.7`; 512K `71.4`; Code `84.60` | `24.68 GiB` and more slots, but lower acceptance and long-context speed; code outputs hit `max_tokens=2048` |

**INT8 and NVFP4 are KV Cache formats, not main-model weights.** NVFP4 cuts KV+state from about `0.27 GiB` per slot under int8 to `0.17 GiB`, raises hot slots from `3,726` to `3,810`, and cuts pinned RAM from `1.29` to `0.70 GiB`. A smaller footprint does not make every request faster: in the `kvr32k` `Code_1` probe int8 reaches `121.5` against NVFP4's `111.9`; the 126K probe goes the other way, NVFP4 `109.6` versus int8 `103.6`. `k8v4` showed `36 MiB shared_delta` and only `66.55 tok/s`, so it did not enter the final configuration. The FP4 findings cover KV Cache and DFlash 2 projection repacking; a native NVFP4 main-model package was not tested.

Full configurations, measurement definitions, and evidence are in the [v1.65 English report](./docs/en/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65-EN.pdf).

---

## Strata v1.5 Reproducible Profiles (Historical Baseline)

These three profiles are the v1.5 `UD-IQ4_XS + Strata v0.2.28` setup starting at `83.5 tok/s`. v1.65's large pages, 0.1.79, and GSQ lift the same Strata path to `119.95 / 110.70`; the final Basalt configuration is in report section 5.3.

| Profile | Core Parameters | Decode (`cache_n=0`) | Prefill | Peak VRAM | Script / Template |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K Mainline** | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed` (`--spec 3 --spec-min-p 0.5`), 845 slots | `77.9–97.9 tok/s`<br>126K full: `83.5` | `1,319–1,399 tok/s` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat)<br>[`strata-128k.json`](./scripts/profiles/strata-128k.json) |
| **32K Burst** | Same base + `--max-context 32768 --expert-cache-per-layer` (`--spec-min-p 0.35`), 1,280 slots | `96.8–100.4 tok/s` | `1,638–1,675 tok/s` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat)<br>[`strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json) |
| **256K Ultra-Long** | Mainline with `--max-context 262144` (auto-unloads MTP, frees VRAM for 989 slots) | `56.9–63.7 tok/s` | `1,280–1,318 tok/s` | `7,388–7,453 MiB` | Edit `max-context` |

> **VRAM Margin Note**: 128K Mainline peaks within `<50 MiB` of Windows WDDM's `7,680 MiB` red line. Close hardware-accelerated browsers/video players for daily use, or trim `--expert-cache` to `1400` to avoid silent paging.

---

## 5-Minute Reproduction & Critical Pitfalls (v1.5 Strata Baseline)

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

These empirical ranges come from the v1.5 `UD-IQ4_XS + Strata` calibration. v1.65's GSQ, Basalt, and 1M profile also depend on `ple-io`, KV format, and elastic hot-slot allocation; use report sections 5.2–5.3 for the final configurations.

- **VRAM & `--expert-cache` Scaling**:  
  Each `100` slots in `UD-IQ4_XS` consume ~`165 MiB` VRAM:  
  `expert_cache ≈ (VRAM_MiB - desktop_500 - base_1500 - MTP_1140 - KV_and_state) / 1.65`  
  - *Baseline*: `7,680 MiB` is empirical for Windows 11 WDDM after desktop overhead; bare-metal Linux or **12GB / 16GB GPUs** can push `128K + MTP` to `c3000+`.
- **CPU Thread Formula (`--pool-workers`)**:  
  `pool-workers = physical_P_cores - 1` (reserving 1 physical core for the host thread to avoid `N+1` oversubscription). Sweep upward from `7` or `P_cores - 1` on single-CCD or Intel hybrid CPUs.
- **RAM Bandwidth Dependency**: `80–90 tok/s` relies on 64GB DDR5-5600 (`46.1 GB/s` CPU expert pool locked in RAM); 16/32GB or DDR4 platforms will scale lower proportionally.

---

## v1.65 Progress & Falsification (Expandable)

<details>
<summary><strong>1. The speed mainline stays with Strata: 16.6 → 119.95; Basalt is a second engine on the same weights</strong></summary>

![v1.65 Strata speed mainline](./charts/v1.65/en/fig01_evolution.png)

- Strata moves past PCIe rate limits, WDDM paging, hot-expert capacity, and drafter footprint in turn: stock `.strata` starts at `16.6`, Compact tuning reaches `46.8`, DDR5 cold experts plus dynamic caching reach `66.4`, Q4S MTP reaches `83.5`, system headroom and 0.1.79 reach `107.6`, and GSQ finishes at `119.95 / 110.70 / 99.45` across 16K / 126K / Code.
- Basalt runs the same GSQ package at `112.40` at 126K and `106.40` on the mean of two regular code requests; its 16K result of `117.95` stays below Strata. The engines target different windows and scheduling tradeoffs.
- Removing the external drafter drops Basalt at 126K to `67.75 tok/s`; adding DFlash 2 brings it to `112.40`. The same drafter in early Strata accepted only `0.049–0.138` tokens per window, so the drafter, KV layout, and scheduler have to match.
- Three self-compiled kernels won locally but lost end to end: the Stage 2 cache patch cut Prefill by `18%–19%`, prefix early stopping cost Code `2.60%`, and AVX-512 SIMD reduced 16K / 126K / Code / 512K by `2.00% / 2.21% / 1.51% / 4.88%`.

</details>

<details>
<summary><strong>2. Context grows from 128K to 1M, with acceptance limits recorded alongside it</strong></summary>

![v1.65 context scaling and weight versions](./charts/v1.65/en/fig04_context_scaling.png)

- Basalt + GSQ + NVFP4 KV runs at `117.95 / 112.40 / 99.5 / 84.0 / 69.0 tok/s` across 16K / 128K / 256K / 512K / 1M. The 1M run recalls a single needle buried at 50% depth in `997,053` tokens; peak VRAM is `7,570 MiB`, RAM `30.73 GiB`, `shared_delta=0`, and TTFT `645.19 s`.
- Longer context has a direct cost: a 1M speculative window takes another `15.14 ms` over 126K, hot slots fall from `3,795` to `2,647`, and hit rate drops to `68.96%`. The 128K profile is for interaction; 1M is for loading a long corpus and processing it offline.
- GSQ passes `4/4` multi-needle NIAH at 256K and 512K and hits the single needle at 1M. UD passes multi-needle NIAH at 256K / 512K plus both code checks. STQ passes NIAH, but both code outputs hit `max_tokens=2048`.
- Earlier multi-scenario checks retain two weak spots: dense 8-needle recall is `7/8`, and `tech_qa` at 32K is `0/3` because `max_tokens=256` is exhausted by reasoning. Passing regular retrieval does not imply full dense-recall coverage.

</details>

<details>
<summary><strong>3. Three weight packages and INT8 / NVFP4: separate capacity from request speed</strong></summary>

![v1.65 comparison of the three weight packages](./charts/v1.65/en/fig02_quant_models.png)

- `GSQ-RCO-IQ3_XXS` is `27.37 GiB`, exposes `3,795` hot slots at 126K, and serves as the all-round package. `UD-IQ4_XS` is `30.92 GiB` with `2,489` slots and remains the 4-bit reference. `STQ-2.500bpw-8GB` shrinks to `24.68 GiB` and reaches `3,903–4,261` slots, but acceptance is `21.4%` lower than GSQ; it runs at `109.60` at 126K and `82.7 / 71.4` at 256K / 512K.
- int8 and NVFP4 format the KV Cache. NVFP4 uses about `0.17 GiB` per slot and leaves `3,810` hot slots; int8 uses `0.27 GiB`, leaves `3,726`, and pins `1.29 GiB` instead of `0.70 GiB`.
- NVFP4 is the better default for long context and VRAM headroom, while request speed depends on workload. The `kvr32k` 126K probe gives NVFP4 `109.6` against int8 `103.6`; `Code_1` reverses that to int8 `121.5` against NVFP4 `111.9`. int8 stays a conditional option rather than a replacement for the 256K–1M NVFP4 profile.
- None of the packages has PPL or a full benchmark comparison here. The results confirm the listed NIAH and code checks only, not a precision ranking.

</details>

<details>
<summary><strong>4. Higher-order switches, system state, and measurement boundaries</strong></summary>

![v1.65 falsification of higher-order switches at 126K](./charts/v1.65/en/fig07_falsification.png)

- Against Basalt's `112.40` baseline, route-tail-skip falls to `103.10`, route-prior to `100.80 / 99.30`, DRAFT_COST and `adapt-every 16` both stop at `101.10`, and static adapt drops to `90.40`. They trim local execution time but reduce DFlash 2 acceptance or routing stability.
- `k8v4` creates `36 MiB shared_delta` and runs at `66.55 tok/s`, so its saved microseconds do not become usable throughput. An earlier intermittent `direct PLE` NIAH miss did not reproduce in the 512K direct / ram comparison; the evidence does not establish a stable accuracy bug.
- `119.95 / 110.70` are historical anchors with working 2MB large pages (`lp=True`). After `error 1450` on 12/17, `lp=False` retests measured `101.75 / 92.10 / 91.25` for GSQ and `82.60 / 83.25 / 76.95` for UD. The system state belongs with each result.
- `106.40` is the mean of `Code_1 / Code_2`; `100.6 / 129.9` are the separate `RingQueue / IntervalMergeDiff` CodeIQ checks and cannot be averaged into the former set. The 12/17 single-needle 1M NIAH and the v1.6 16-turn Agent marathon likewise measure different properties: one-shot long-context recall and sustained operation.

</details>

---

## v1.5 Reproduction Baseline & Corrections (Expandable)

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

> **Direct Downloads**: Grab the bilingual v1.65 PDFs from [**GitHub Releases (`v1.65`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.65). The v1.5 reproduction bundle remains at [`releases/tag/v1.5`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5), with the v1.0 archive at [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0).

- **[`./docs/`](./docs/)**:
  - **v1.65 Reports**: [English PDF](./docs/en/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65-EN.pdf) · [Chinese PDF](./docs/zh/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65.pdf)
  - **v1.5 Reports & Sub-Reports**: [English PDF](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf) · [Chinese PDF](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf) · [ZH Sub-Reports](./docs/zh/v1.5/)
  - **v1 Archive**: [`./docs/en/v1/`](./docs/en/v1/) & [`./docs/zh/v1/`](./docs/zh/v1/)
- **[`./scripts/`](./scripts/)**: Sanitized launch templates (`strata-*.bat`, `profiles/*.json`), [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py), fallback `llama.cpp` scripts, and `bench/` tools
- **[`./benchmarks/`](./benchmarks/)**: [`raw/v1.5/`](./benchmarks/raw/v1.5/) (4 new CSVs), [`raw/v1/`](./benchmarks/raw/v1/) (8 v1 CSV/JSON logs), and Excel summaries ([`en/`](./benchmarks/en/), [`zh/`](./benchmarks/zh/))
- **[`./charts/`](./charts/)**: [`v1.65/`](./charts/v1.65/) (Chinese and English `fig01`–`fig08`), [`v1.5/`](./charts/v1.5/) (`fig1`–`fig6`), and [`v1/`](./charts/v1/) (`fig1`–`fig4`)

<sub>**Data & Sanitization Note**: All raw CSV/JSON files in `./benchmarks/raw/` are 100% unmodified; all scripts, profiles, and reports sanitize personal paths, hostnames, LAN/Tailscale IPs, and API keys into placeholders.</sub>
