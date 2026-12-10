# Deploying 35B Non-Uniform 4-bit Quantization (UD-IQ4_XS) on an 8GB VRAM Laptop: Heterogeneous Bandwidth Bottleneck Analysis & 256K Long-Context Tuning Log

> **Hardware Baseline**: RTX 4060 Laptop (8GB) + Ryzen 9 7945HX + 64GB DDR5-5600 | **Model**: `Qwen4-35B-A3B (UD-IQ4_XS)` | **Test Scale**: 200+ Controlled Runs

Based on 200+ controlled-variable experiments, this report documents the heterogeneous inference tuning of `Qwen4-35B-A3B-UD-IQ4_XS` (non-uniform importance 4-bit quantization, rather than standard uniform Q4) on an 8GB VRAM laptop (RTX 4060 Laptop + Ryzen 9 7945HX + 64GB DDR5). Four core conclusions stand out:

1. After switching to the full **Strata v0.2.28** dynamic hot-expert cache and pinning 8 threads to a single CCD, single-stream Decode rose from an initial `16.6 tok/s` to `61.2 tok/s` at a full 128K window, `57.9 tok/s` at a full 256K window, and a speculative peak of `92.1 tok/s` at 32K with external `Q8_0` MTP;
2. Stripping away draft gains from structured telemetry and reasoning chains, the uninflated physical floor with `<think>` disabled or at a 5.1% low acceptance rate is `51 ~ 61 tok/s`;
3. **256K** is the measured upper limit balancing speed and VRAM safety on 8GB VRAM, whereas 512K YaRN collapses due to hot-cache exhaustion and WDDM paging;
4. In 61K local coding sessions and cross-machine gateway mixed-load acceptance tests, the 128K main profile achieved a Decode P50 of `69.1 ~ 85.7 tok/s` (peaking above `100 tok/s` on code and short-step tool calls, with a single-task peak of `104.2 tok/s` on `hard_bench_16`), though 64K/128K multi-needle retrieval recalled only `7/8`, showing that long-context throughput and reliability must be evaluated separately.

This 8GB VRAM laptop has long sat in an awkward middle ground: running 7B/8B small models for simple scripts works fine, but they struggle on codebases with tens of thousands of lines or complex refactors; forcing a 35B Q4 model onto 8GB VRAM triggers silent Windows paging the moment it crosses the boundary; stepping back to 2-bit introduces noticeable accuracy loss. While I had some free time, I ran over 200 controlled tests with the `UD-IQ4_XS` quant of `Qwen4-35B-A3B` and organized the troubleshooting trail, reference scripts, and raw data into this repository. What is recorded here is simply one approach and set of findings explored on this specific hardware—hardly a canonical answer—and I welcome others to share benchmarks from different platforms or better ideas in Issues.

Honestly, the initial motivation to dig into this came purely from frustration over comparisons: I had previously run `Qwen3.8-Flash-Next IQ2` and `Qwen3.6-35B-A3B` on this exact machine, and both were noticeably faster than `Qwen4-35B-A3B` out of the box. I tried having AI help tune parameters for several rounds, but the suggested configs were underwhelming, even though plenty of successful optimization cases were floating around online. Refusing to accept that, I tore the stack apart from scratch. After burning through nearly 200 million tokens and an entire morning, I finally pulled Decode speed up from `16.6 tok/s` to `61.2 tok/s` at full 128K, `92.1 tok/s` peak with 32K MTP, and over `100 tok/s` in real coding and tool-calling workloads. Watching the curve finally flatten out brought less excitement than relief—this 8GB laptop was never hardware-limited; I had just been pushing in the wrong direction.

---

## 1. Test Platform & Reference Configurations

The test machine is a ROG Strix G17 (魔霸 7P), with hardware specifications and measured link baselines as follows:

| Component | Specification & Status | Measured Key Constraints |
| :--- | :--- | :--- |
| **CPU** | AMD Ryzen 9 7945HX (16C32T, Zen4 Dual-CCD, AVX-512) | Single CCD has 8 physical cores sharing 32MB L3; cross-CCD synchronization incurs extra latency |
| **System RAM** | 64GB DDR5-5600 (63.21 GiB usable) | Dual-channel effective bandwidth ~`60 ~ 65 GB/s` |
| **GPU** | RTX 4060 Laptop (8,188 MiB GDDR6, undervolted/OC 2775 MHz / 16970 Mbps) | Empirical Windows WDDM safe ceiling ~`7,680 MiB` (fluctuates with 140 ~ 680 MiB desktop resident app usage) |
| **PCIe Link** | PCIe Gen 4 x8 (full speed, ASPM disabled) | `nvcuda.dll` measured 256 MiB×20 Pinned H2D bandwidth at `13.27 GB/s` |
| **Engine Version** | Strata v0.2.28 (control 0.1.75.2 / engine 0.1.75.1, CUDA 13) | Reference engine: `llama.cpp 1.1.1-dev` (`b13045-330e9e899`, CUDA 13 + Zen4 AVX-512) |

The model used is `Qwen4-35B-A3B-UD-IQ4_XS` (29.84 GiB GGUF, ~21.57 GB after preparation), with Strata v0.2.28 (`strata.exe 0.1.75.1`) as the primary engine. Below are two well-balanced reference profiles measured on this machine; corresponding script templates are in [`../../../scripts/`](../../../scripts/) and can be adjusted for your own desktop VRAM overhead and CPU topology:

| Reference Profile | Core Parameter Strategy | Measured Decode | Measured Prefill | Peak VRAM / Script |
| :--- | :--- | :--- | :--- | :--- |
| **128K Main Profile**<br>Coding / Long Text / Agent | `--max-context 131072 --pool-workers 8 --kv q4_0 --expert-cache 1600 --spec 2` | `63.6 ~ 75.9 tok/s`<br>(126K full: `61.2`) | `1,322 ~ 1,707 tok/s` | `7,457 ~ 7,535 MiB`<br>[`strata-128k.bat`](../../../scripts/strata-128k.bat) |
| **32K MTP Profile**<br>Short-Mid Interactive / Completion | Base above + `--max-context 32768 --mtp <mtp_q8_dir> --spec 3` (256-expert Q8_0) | `82.2 ~ 92.1 tok/s`<br>(31K full: `87.7`) | `858 ~ 1,375 tok/s` | `7,362 ~ 7,598 MiB`<br>[`strata-32k-mtp.bat`](../../../scripts/strata-32k-mtp.bat) |

> **Note**: For 256K workloads, expanding the main profile's `--max-context` to `262144` while keeping `--expert-cache 1600` still fits comfortably on this 8GB machine (250K full window at `57.9 tok/s`, VRAM `7,480 MiB`).

---

## 2. Architecture Primer: How 8GB VRAM Handles 35B + 256K

A 35B parameter model in Q4 weights typically requires 20~30 GB. Running it at 60+ tok/s with a 256K context on 8GB VRAM hinges on matching the model architecture to heterogeneous memory bandwidths across three mechanisms.

### 2.1 MoE Sparse Activation & Bandwidth Roofline

A traditional 35B dense model must sweep all 35B parameters from VRAM for every generated token. `Qwen4-35B-A3B` uses a fine-grained sparse Mixture-of-Experts (MoE) architecture: across all 40 layers, each layer contains 256 routed experts, and a single forward pass activates only Top-8 (plus a few shared experts). The fraction of routed experts actually read per layer is:

$$r_{\text{active}} = \frac{8}{256} = 3.125\%$$

Active parameters per token thus drop to roughly 3B. During autoregressive Decode at Batch Size = 1, arithmetic intensity (FLOPs / Byte) is extremely low—GPU compute is far from saturated, and the true physical bottleneck is weight-transfer bandwidth:

$$\text{Decode}_{\max} \approx \frac{\text{Effective Bandwidth}}{\text{Bytes Read per Token}}$$

Comparing this laptop's three memory tiers makes the theoretical ceiling for each execution path immediately clear:
- **RTX 4060L GDDR6 VRAM bandwidth**: ~`272 GB/s` (fastest, but only 8GB capacity)
- **Dual-channel DDR5-5600 system RAM bandwidth**: ~`60 ~ 65 GB/s` (64GB capacity, enough to hold all cold experts)
- **PCIe 4.0 x8 bus bandwidth**: measured `13.27 GB/s` (narrowest link)

If large numbers of cold expert weights are shipped over PCIe to the GPU for execution, speed hits a hard wall at `13.27 GB/s`. Keeping high-frequency hot experts resident in `272 GB/s` VRAM while letting the CPU compute cache-missed cold experts in-place from `60 GB/s` DDR5—sending only a few KB of activation vectors over PCIe—bypasses the bus bottleneck.

### 2.2 Hybrid Attention Architecture (30×GDN + 10×QSA) Flattens KV Cache

A traditional 40-layer full-attention model consumes over ten GB for KV Cache alone at 256K context. `Qwen4-35B-A3B` adopts a **3:1 hybrid periodic layout** (every 3 linear-attention Gated DeltaNet / GDN layers followed by 1 full-attention QSA layer, totaling 30 GDN layers + 10 QSA layers). Linear-attention layers maintain a fixed-size Recurrent State: whether the context is 2K or 256K, all 30 GDN states stay fixed at ~`63 ~ 68 MiB` total, and only the 10 full-attention layers grow linearly with context.

Combined with `--kv q4_0` quantization, a 32K KV Cache occupies only `0.19 GiB`, leaving ample room for the GPU hot-expert cache even at 128K/256K. Because only 1/4 of the layers incur $O(L)$ Decode attention-read overhead, speed degrades very gently as context grows.

### 2.3 Offloaded PLE Table (Per-Layer Token Embedding)

Qwen4 introduces a large per-layer token embedding table (`per_layer_token_embd.weight`, occupying `10.7 ~ 20.7 GiB` in `UD-IQ4_XS` and `IQ2_M_XL`). Embedding lookups are ultra-sparse ID-indexed reads. Pinning this table in system RAM (`--ple-io ram`) so the CPU gathers rows and copies them to the GPU takes only `12.8 ~ 20.4 μs` (~0.02 ms) per token—less than 0.05% of a tens-of-milliseconds step time—reclaiming over ten GB of VRAM at virtually zero performance cost.

---

## 3. Four-Stage Evolution & Bottleneck Diagnosis

The tuning journey passed through four distinct inflection points, where almost every intuitive change expected to be "faster" first collided with an underlying hardware limit. Figure 1 summarizes the evolution path and four bottlenecks:

![Figure 1: Speed evolution path and four hardware bottlenecks for Qwen4-35B-A3B on RTX 4060 Laptop (8GB) + 7945HX](../../../charts/v1/fig1_evolution_bottlenecks.png)

*Figure 1: Speed evolution path and four hardware bottlenecks for Qwen4-35B-A3B on RTX 4060 Laptop (8GB) + 7945HX*

### 3.1 Stage 1: Official `.strata` Package & PCIe Bandwidth Wall (16.6 → 46.8 tok/s)

Starting with the official pre-packed `Balanced.strata` (21.08 GiB), default runs on a 1764-token coding prompt yielded only `16.6 tok/s` Decode and `159.3 tok/s` Prefill. I extracted all 80 `STRATA_*` environment variables from the binary for controlled ablation, lowered `--vram-reserve 250`, enabled the net-positive trio (`STRATA_Q4_PF_I8=1`, `STRATA_Q4_MOE_TC=1`, `STRATA_Q4_GRAPH=1`), and diagnosed why `q4lite-usage` heat tables weren't persisting when processes were force-killed. Switching to clean `/unload` persistence and reloading after 6-domain warmup raised VRAM-resident experts from 1,698 to 2,146 (21.0% of total experts), lifting Decode to `23.3 ~ 25.1 tok/s`.

I then tested the 10.70 GiB `Q2 Compact.strata`, hitting `44.3 ~ 46.8 tok/s` at 32K and dropping to `41.1 tok/s` at 128K; attaching a GGUF MTP failed with `Invalid .strata magic`. Enabling `STRATA_Q4_TIMING=1` to capture per-token profiling logs exposed the root cause immediately:

```text
STAT prefetch_hit=0 h2d_mb_per_tok=455.13 ssd_mb_per_tok=0 decode_tps=16.23 prefill_tps=31.2
q4lite timing: PLE gather (host) 20.4 us per single-token forward over 63 calls
drive reads of experts: 0 (every expert was in VRAM or pinned RAM)
```

`.strata` packages run on the legacy `strata-q4-lite.exe` engine, which cannot execute cold experts on the CPU. The ~80% of cold experts missing VRAM had to transfer `455.13 MB` per token over PCIe to the GPU. Calculating the theoretical ceiling from measured PCIe 4.0 x8 bandwidth:

$$\text{Roofline}_{\text{PCIe}} = \frac{13.27\text{ GB/s}}{0.455\text{ GB/tok}} \approx 29.2\text{ tok/s}$$

After kernel launch and synchronization overhead, real speed was physically pinned at `23 ~ 25 tok/s`—no amount of environment-variable tuning could break through.

### 3.2 Stage 2: `llama.cpp` Bypasses PCIe & Hits the WDDM Paging Red Line (45.5 ~ 60.3 tok/s)

In Stage 2, switching to `llama.cpp` (`b13045`, CUDA 13 + Zen4 AVX-512) with native GGUF allowed `-ncmoe` to let the 7945HX compute cold experts directly from DDR5 (only ~`223 ~ 228 MiB` of cold expert reads per token). Adding `--load-mode none` to eliminate mmap page faults, physical-core pinning (`-C 0x55555555 --cpu-strict 1 --prio 2 --poll 100`), `-ub 512` to shrink scratch buffers, and native draft-MTP immediately doubled speed: `UD-IQ4_XS` reached `51.0 ~ 51.95 tok/s` at 32K and held steady at `45.5 ~ 47.6 tok/s` at 128K (`-ncmoe 35`); on the same platform, `IQ2_M_XL` peaked at `60.32 tok/s` with 32K reuse.

This stage exposed two hard constraints (see Fig. 3, left):
- **Windows WDDM 7,680 MiB empirical safe line**: After deducting the desktop compositor and background apps from 8,188 MiB physical VRAM, usable memory fluctuates with desktop load. Whenever inference peak VRAM exceeded `7,680 MiB` by even 100~200 MiB (e.g., pushing `IQ2_M_XL` to `-ncmoe 26` at 7,882 MiB), WDDM did not throw an error—it silently paged to shared memory, causing Turn 2 to collapse to `3.25 tok/s`. `UD-IQ4_XS` showed similar long-context jitter when crossing the line at 128K (`7,848 ~ 7,901 MiB`).
- **Ceiling of static layer-wise offloading**: To stay under `7,680 MiB` at 128K, `UD-IQ4_XS` could only use `-ncmoe 35`—keeping just 5 of 40 layers (12.5%) on the GPU while pushing 87.5% onto the CPU. Extending to 256K (`-ncmoe 36`) dropped single-stream Decode to `21.0 tok/s`.

### 3.3 Stage 3: Local `prepare` into Full `strata.exe` & Dual-CCD Thread Contention

Stage 3 used the Strata v0.2.28 toolchain to run offline `prepare` on the existing `UD-IQ4_XS` GGUF (59 seconds, generating a 21.57 GB prepared directory) and launch the full `strata.exe`. I also converted `IQ2_M_XL` in 66 seconds, but `strata.exe 0.1.75.1` aborted because GPU kernels for `IQ2_S` (ggml type 22) were unimplemented, so all subsequent work focused on `UD-IQ4_XS`.

Full `strata.exe` replaces static layer-wise offloading with a global dynamic hot-expert cache. Because MoE routed-expert activations follow a strong Zipfian long-tail distribution, `--expert-cache 1600 --expert-cache-per-layer` consumes only ~`2.65 GiB` of VRAM while achieving a `65.7% ~ 73.4%` GPU hit rate across all 40 layers. Combined with fused Prefill kernels, 128K long-context Prefill surged to `1,705.2 tok/s`.

Here I hit a counterintuitive trap: carrying over the 16-physical-core rule of thumb from `llama.cpp` and setting `--pool-workers 16` caused Decode to plummet to `11.0 tok/s` (Turn 2 just `9.4 tok/s`). Tracing the Zen4 topology revealed why (see Fig. 3, right): with the GPU handling ~70% of experts, the CPU processes only scattered cold experts with tiny per-step granularity, shifting the bottleneck from compute throughput to synchronization and scheduling latency. Having 16 workers + 1 host (17 active threads) fighting over 16 physical cores—plus cross-Infinity-Fabric synchronization across the 7945HX's two CCDs—wasted all time on scheduling. Halving workers to `--pool-workers 8` on a single CCD (sharing one 32MB L3 cache) made Decode jump straight to `63.6 ~ 75.9 tok/s` (`63.8 ~ 75.9` at 1764 tokens; `63.6 ~ 65.3` at 19.8K).

### 3.4 Stage 4: External `Q8_0` MTP VRAM Trade-Off (90+ at 32K, Regression at 128K)

To measure neural draft-head (Multi-Token Prediction, MTP) gains, I downloaded the 256-expert `mtp-Qwen4-35B-A3B-Q8_0.gguf` (2.01 GB; the 512-expert Flash-Next variant is structurally incompatible, and while `UD-IQ4_XS` embeds `blk.40` as `IQ4_NL`, the conversion script currently supports `Q8_0` only) from `unsloth/Qwen4-35B-A3B-GGUF` and converted it via `tools/mtp_qwen4_rt.py` into `mtp-rt-q8` (`dense.bin` 1.07 GiB + 256 experts 816 MiB).

Under a fixed 8GB VRAM budget, net speculative-decoding speedup depends on balancing two terms:

$$\text{Speedup}_{\text{net}} = \frac{E[\text{accepted tokens / step}]}{1 + \text{overhead}_{\text{draft}}} \times \frac{v_{\text{base}}(C_{\text{after}})}{v_{\text{base}}(C_{\text{before}})}$$

Measured results diverged in opposite directions at 32K vs. 128K (see Fig. 3, right):
- **At 32K**: KV usage is tiny, so fitting `mtp-rt-q8` still preserves the full `--expert-cache 1600` ($C_{\text{after}} = C_{\text{before}}$); with `--spec 3` (acceptance rate `74.4% ~ 75.1%`), MTP pushed peak Decode to `82.2 ~ 92.1 tok/s` at `7,362 ~ 7,598 MiB` VRAM.
- **At 128K**: VRAM already hugs the red line: squeezing in ~`1.1 GiB` of MTP forced the hot cache down from 1600 to 1000~1200, dropping GPU hit rate to `52.3% ~ 61.5%` and yielding only `57.1 ~ 65.3 tok/s`—slower than running without MTP and keeping `c1600` (`63.6 ~ 75.9 tok/s`).

I therefore split the two regimes: use MTP for burst speed at 32K, and reserve all VRAM for the hot-expert cache at 128K/256K.

![Figure 3: Windows WDDM 7,680 MiB paging red line (left) vs. 7945HX thread contention / 128K MTP cache penalty (right)](../../../charts/v1/fig3_hardware_boundaries.png)

*Figure 3: Windows WDDM 7,680 MiB paging red line (left) vs. 7945HX thread contention / 128K MTP cache penalty (right)*

---

## 4. Context-Length Percentiles, 512K Collapse Boundary & Think Switch

To eliminate prefix-cache interference, all percentile stress tests forced `cache_n = 0` (independent prompt per point, full Prefill compute + 256-token Decode). Results are summarized below and in Figure 2:

| Profile | Tested Points (% Full Ctx) | Prefill (tok/s) | Decode (tok/s) | Peak VRAM / vs. `llama.cpp` |
| :--- | :--- | :--- | :--- | :--- |
| **32K MTP** (`c1600`) | 2K → 16K → 31K (93.1%) | `1,129 → 1,375 → 1,336` | `83.8 → 92.1 → 87.7` | `7,551 ~ 7,598 MiB`<br>Decode `2.0× ~ 2.4×` |
| **128K** (`c1600`) | 2K → 32K → 64K → 126K (95.8%) | `1,132 → 1,707 → 1,650 → 1,595` | `62.6 → 62.8 → 63.1 → 61.2` | `7,498 ~ 7,535 MiB`<br>126K: PP `3.27×` / TG `1.68×` |
| **256K** (`c1600`) | 2K → 64K → 128K → 250K (96.0%) | `1,292 → 1,349 → 1,275 → 1,226` | `56.8 → 60.0 → 56.3 → 57.9` | `7,480 ~ 7,488 MiB`<br>250K: PP `3.57×` / TG `2.76×` |
| **512K YaRN** (`c200`) | 2K → 128K (28.2%) | `174.1 → 85.8` | `25.1 → 24.9` | `7,832 ~ 7,893 MiB`<br>Triggered paging; 128K took `28.8 min` |

![Figure 2: Context-length percentile stress test comparison (2K → 250K full compute, including 512K YaRN paging failure point)](../../../charts/v1/fig2_context_scaling_comparison.png)

*Figure 2: Context-length percentile stress test comparison (2K → 250K full compute, including 512K YaRN paging failure point)*

Several clear patterns emerge from the curves:
- **Prefill** follows a "ramp-up — plateau — gentle taper" shape, starting at ~`1,130 tok/s` at 2K (not yet filling the first `--prefill 4096` chunk), hitting a full-load plateau at 16K~32K (peaking at `1,707.4 tok/s`), and still holding `1,594.8 tok/s` at full 126K (a mild 6.6% dip).
- **Decode** stays nearly flat: across all 7 measured points of the 128K profile (2K/8K/16K/32K/64K/96K/126K, Decode of `62.6 / 61.2 / 64.4 / 62.8 / 63.1 / 58.7 / 61.2 tok/s`), standard deviation is just `1.83` with under `40 MiB` VRAM variance. Pushing 256K out to `251,544 tokens` still delivers `57.9 tok/s`—**2.76×** faster than `llama.cpp` at the same point (`21.0 tok/s`).
- **512K YaRN physical wall**: Testing 512K YaRN (`--max-context 524288 --rope-scaling yarn --rope-scale 2`) hit a physical wall: `q4_0` KV Cache + dense base weights (`1,500.66 MiB`) + state buffers alone consumed `7.58 / 8.00 GiB`. Every `--expert-cache 800+` config failed to launch, and cutting down to `200` barely loaded (`7,887 MiB` VRAM, only `70 MiB` spare). After triggering WDDM paging, 128K Prefill collapsed to `85.8 tok/s` and a single run took `28.8 minutes`. At least on 8GB VRAM, **256K is effectively the upper boundary for balancing speed and VRAM safety**.
- **Think Off (`reasoning_effort="off"`) comparison**: 32K MTP measured `71.1 ~ 85.2 tok/s`, 128K measured `50.9 ~ 60.1 tok/s` (126K full: `57.3`), and 256K measured `50.3 ~ 54.8 tok/s` (250K full: `50.3`). On the surface Decode drops by 3%~14% (128K full drops from `61.2` to `57.3 tok/s`, -6.4%; 256K full from `57.9` to `50.3 tok/s`, -13.1%) mainly because repetitive boilerplate phrases inside reasoning chains are absent, making draft tokens harder to guess. However, skipping long reasoning tokens and directly emitting 92~120 answer tokens actually cuts wall-clock wait time in half, raising 128K end-to-end effective throughput to `1,600.82 tok/s`.

---

## 5. Threats to Validity & Production Acceptance

The earlier `92.1 tok/s` benchmark has three clear limitations: the corpus consisted of structured telemetry logs, the domain was narrow, and `<think>` plus short 256-token outputs pushed MTP acceptance to `75.1%`. Stripping away draft gains, more representative baseline numbers come from three places:
1. The 8K point of the 128K profile still held `61.2 tok/s` even when draft acceptance fell to `5.1% (2/39)`;
2. Think Off across all percentiles landed at `50.3 ~ 60.1 tok/s`;
3. Prefill receives zero draft benefit, making `1,225 ~ 1,707 tok/s` pure hardware throughput.

To verify the 128K main profile under real-world conditions, I ran three production acceptance rounds with my daily browser and IDE left open in the background:

![Figure 4: Synthetic peaks vs. uninflated production workloads (left) and 5-turn 61K local coding agent stability (right)](../../../charts/v1/fig4_production_acceptance_reality.png)

*Figure 4: Synthetic peaks vs. uninflated production workloads (left) and 5-turn 61K local coding agent stability (right)*

1. **5-turn continuous session in local `pi` coder**: Rolling the same session without clearing context from `7.9K` to `61.5K` produced `48,381 total tokens` and 678 lines of proxy service and unit-test code. KV reuse was `98.7% ~ 99.9%`, TTFT `325 ~ 890 ms`, Decode **P50 `85.65 tok/s`**, and **P90 (slowest 10% floor) `62.75 tok/s`**. Note that such high KV reuse validates long-session stability and prefix-cache efficiency, and does not replace the `cache_n = 0` cold-start tests in Section 4. Across 1,792 background hardware samples taken every 2 seconds, peak VRAM was only `7,113 MiB`, peak temperature `79.52 °C`, and minimum free system RAM `18.74 GB`.
2. **Cross-machine API gateway mixed load (17 tasks)**: Forwarded through an intranet tunnel gateway (`temperature=0.65, top_p=0.95`), all 17 requests returned HTTP 200 with zero timeouts: global Decode **P50 `69.10 tok/s` / P90 `61.46 tok/s` / worst `60.66 tok/s`**. High-entropy 850-character Chinese prose ran at `61.72 tok/s`; a 6-turn ReAct Agent (with error self-correction) achieved 100% valid JSON and zero tool-call hallucinations; 2×16K concurrent queuing completed cleanly. Shortcomings were recorded honestly as well: **both 64K and 128K multi-needle retrieval recalled only `7/8 (87.5%)`**, missing the 90% target—confirming that long-context throughput and retrieval reliability must be evaluated separately. Also, math tasks M1/M2 hit truncation under a 1500~2000 output cap due to overly long reasoning chains.
3. **Hard benchmark & KV quantization consistency**: Scored **`10 / 16 (62.5%)`** on `hard_bench_16` (MATH-L5 / AIME 2024 / BigCodeBench-Hard) with a mean Decode of `78.02 tok/s` (min `67.53`, total time `286.65 s`), compared to `Balanced.strata` (`9/16`, `23.28 tok/s`, `900.04 s`). On a 16-item small sample across different quantization packages, accuracy was flat-to-slightly-higher (insufficient for statistical significance), while end-to-end runtime shrank by roughly two-thirds. Furthermore, comparing `--kv q4_0` against `--kv int8` at `temperature=0` yielded identical outputs on three math problems and 64K single-needle recall.

> **100+ tok/s peaks and subjective feel in real coding & tool calls** — In the production-oriented runs above, when handling structured code completion, short-step JSON, or tool calls, Decode repeatedly broke `100 tok/s`: a single `hard_bench_16` problem peaked at `104.24 tok/s`, short-step ReAct tool calls over the gateway (`react_step_2 / 4 / 5`) surged to `136.2 ~ 187.4 tok/s`, and the first round of 9 interactions in local `pi` coder averaged `96.17 tok/s`. These 100+ bursts stem largely from high prefix hit rates and high draft acceptance on code/JSON rather than steady-state speed on high-entropy prose. Still, in day-to-day coding inside `pi` or running remote gateway Agents, responsiveness stays snappy all the way to 60K, finally eliminating the frustration of watching characters trickle onto the screen one by one. At the same time, dropping one needle at 64K/128K is a reminder that steady speed at long context does not guarantee 100% recall on details—critical workflows still warrant verification.

---

## 6. Two Model-Selection Observations

- **`UD-IQ4_XS` vs. `Q4_K_M` on 8GB VRAM** — In daily coding and Q&A, both feel subjectively close in accuracy (no controlled PPL benchmark was run), yet `UD-IQ4_XS` (importance-matrix-based non-uniform quantization that preserves higher precision on sensitive layers, rather than uniform 4-bit) is `10% ~ 15%` smaller. On a tightly constrained 8GB card, that 10%~15% translates into a double win: the same `2.65 GiB` GPU hot cache holds more expert slots to raise hit rates, while cache-missed cold experts read fewer bytes from DDR5. Since MoE Decode is memory-bandwidth-bound rather than CPU-compute-bound, AVX-512 table-lookup dequantization overhead on the 7945HX is negligible.
- **Dynamic hot cache vs. static layer offloading** — Many desktop GUIs wrap standard `llama.cpp` under the hood. When loading an entire model onto 24GB/32GB GPUs, those frontends are effortless; when running 35B at 128K/256K on 8GB VRAM, however, static layer offloading pins GPU utilization very low (just 12.5% here). If long-context throughput is the priority, introducing a full-layer dynamic GPU hot cache is a much more promising path.

---

## 7. Reproduction Guide & Repository Structure

Below is the minimal conversion and launch workflow (with placeholder paths). Complete parameter scripts and raw logs are available in the corresponding repository directories for adaptation to your own hardware.

```bash
# 1. Prepare local UD-IQ4_XS GGUF into Strata format (~1 min, ~21.6 GB)
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. (Optional, 32K MTP profile only) Convert 256-expert Q8_0 MTP (do not mix with 512-expert Flash-Next)
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"

# 3a. 128K Main Profile (change --max-context to 262144 for 256K)
strata.exe serve "<prepared_model_dir>" \
  --max-context 131072 --prefill 4096 --kv q4_0 \
  --expert-cache 1600 --expert-cache-per-layer --ple-io ram \
  --pool-workers 8 --spec 2 --conversation-cache-mib 10496 \
  --host 127.0.0.1 --port 8080

# 3b. 32K + Q8_0 MTP Profile
strata.exe serve "<prepared_model_dir>" \
  --max-context 32768 --kv q4_0 \
  --mtp "<prepared_model_dir>/mtp-rt-q8" --spec 3 \
  --expert-cache 1600 --expert-cache-per-layer --ple-io ram \
  --pool-workers 8 --host 127.0.0.1 --port 8080
```

> **Note**: Sweet-spot thread counts vary substantially across CPU topologies (such as Intel hybrid P/E-cores or single-CCD 8-core Ryzen chips). In practice, starting from physical P-cores minus 1~2 and sweeping upward is a safe rule of thumb.

### Repository Directory Structure

- [`../../../scripts/`](../../../scripts/): Two Strata reference launch scripts (128K main / 32K MTP), plus fallback `llama.cpp` 32K/128K tuning templates.
- [`../../../benchmarks/`](../../../benchmarks/): Summary Excel workbooks (`zh/` and `en/`) of 200+ controlled runs and raw CSV/JSON data (`raw/`) for stress tests, hardware monitoring, and gateway acceptance.
- [`../../../charts/`](../../../charts/): The 4 measured visualization charts cited in this report (`fig1_evolution_bottlenecks.png` ~ `fig4_production_acceptance_reality.png`).

These notes represent only my exploratory findings on this 8GB laptop. If you discover better sweet-spot configurations or new approaches on 8GB/12GB VRAM, Intel platforms, 32GB RAM, or bare-metal Linux, feel free to open an Issue or PR to share your results.
