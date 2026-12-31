# Step 0 Whitebox Report: `Basalt-Ada` Per-Step Millisecond Profile & Source Audits A / B / C

- **Date**: 2026-12-30
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB`, driver `621.40`) + Ryzen 9 7945HX + 64 GiB DDR5
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`16K`, `--ple-io direct`, `--expert-cache 4800`, `--kv nvfp4`, `--kv-resident 16384`, `--vram-reserve-mib 256`, `--ram-reserve-mib 512`, `--pool-workers 14`)
- **Sampling**: Official thinking sampling (`temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0`)
- **Measurement method**: Built-in `Basalt-Ada v0.11.0-ada.4` flags **`--profile --wait-stats --decode-timing`** (CUDA Event stage timers captured inside the engine's real decode graphs, zero source edits; overhead disclosed: `profile read = 0.081–0.085 ms/window`, `draft prof read = 0.058–0.064 ms/window`).
- **Reviewer**: `neon` (`research` subagent, independent PR Reviewer) — **Verdict: `APPROVE`** (2026-12-29T19:49:39Z)

---

## 1. Task 1: Exact Per-Step Millisecond Breakdown (`AR spec=0` vs `MTP spec=4`)

### 1.1 Headline Metrics (Gate 0 Clean)

| Mode | Measured Slice | `avg T` | `tok/window` | `ms/window` | `decode_tps` | `prefill_tps` | `hit_rate` | `acc/win` | `vram_peak` / `min_free` | `spill` / `1450` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| **`AR (spec=0)`** | `r0`, 240 windows | 1.00 | 1.00 | **15.01 ms** (`14.05` GPU) | `66.2 tok/s` | `2,544.2` | `92.9%` | `0.000` | `7,177 / 780 MiB` | `0% / false` |
| **`MTP (spec=4)`** | `r1`, 88 windows | **3.32** | **2.93** | **22.20 ms** (`19.02` verify GPU) | `131.6 tok/s` | `2,397.0` (`r0`) | `91.8%` | `1.94` (`169/87` accepted) | `7,177 / 780 MiB` | `0% / false` |

*\*Note: `MTP` `r1` (`drafts accepted 169 of 202`, `256` tokens over `87` windows = **`1.94` accepted drafts/window**, `2.93` total tok/window).*

### 1.2 Stage-by-Stage Millisecond Accounting

| Component | `AR (spec=0)` ms/tok (% of `15.01 ms`) | `MTP (spec=4)` ms/round (% of `22.20 ms`) | Notes |
|---|---:|---:|---|
| **GPU VRAM Hot Experts (`VRAM hits`)** | `1.80 + 0.62` = **`2.42 ms` (16.1%)** | `4.31 + 1.47` = **`5.78 ms` (26.0%)** | **#1 bucket in MTP** (`2.39×` vs AR as `avg T=3.32` activates more distinct experts) |
| **Hyper-Connection reads (`hc-read0 + hc-read1+router`)** | `1.12+0.31 + 1.44+0.49` = **`3.36 ms` (22.4%)** | `1.44+0.41 + 1.76+0.60` = **`4.21 ms` (19.0%)** | **#1 bucket in AR, #2 in MTP** |
| **Dense projections (`q8+qkv/kv-idx/q-idx`)** | `2.01+0.76+0.25` = **`3.02 ms` (20.1%)** | `1.98+0.74+0.25` = **`2.97 ms` (13.4%)** | Fixed dense projection bandwidth |
| **Main `lm_head` (`Q5_K`, `349.6 MB`)** | **`1.66 ms` (11.1%)** | **`1.70 ms` (7.7%)** | **`210 GB/s`** (~82% of RTX 4060 Laptop `256 GB/s` peak) |
| **MTP Draft GPU (all draft steps)** | — | **`1.60 ms` (7.2%)** | Entire draft chain (`1.598 ms`; `r0`: `1.571 ms`), already uses `24,512`-row `draft_vocab` (`32.9 MiB`) |
| **GPU Idle Bubbles (`verify->draft` + `draft->verify`)** | — | `0.264 + 1.279` = **`1.54 ms` (7.0%)** | **`run entry = 1.052 ms`** (`r0`: `0.712 ms` idle / `0.496 ms` entry) — **huge pure overhead!** |
| **Out-proj** | `0.92+0.32` = `1.24 ms` (8.3%) | `0.96+0.32` = `1.28 ms` (5.8%) | |
| **Shared expert + quant** | `0.70+0.23` = `0.93 ms` (6.2%) | `0.71+0.23` = `0.94 ms` (4.2%) | |
| **GDN `conv + ab + z + rec`** | `0.44+0.02+0.02+0.12` = `0.60 ms` (4.0%) | `0.56+0.02+0.02+0.10` = `0.70 ms` (3.2%) | Tiny |
| **CPU Cold Experts (`waitCPU`)** | `0.20+0.08` = **`0.28 ms` (1.9%)** | `0.65+0.09` = **`0.74 ms` (3.3%)** | `dm_wait` AR: `0.213 ms/win` (`16.5` CPU entries/win); almost fully hidden by GPU |
| **QSA Attention (`kv-resolve + attn + scores+topk`)** | `0.26 ms` (1.7%) | `0.32 ms` (1.4%) | |
| **Copy + Combine** | `0.20 ms` (1.3%) | `0.30 ms` (1.4%) | |
| **Host / Launch / `waitA/B` / gap** | `~1.04 ms` (6.9%) | `~0.24 ms` (1.1%) + `commit GPU 0.50 ms` | Adaptive swaps: **`1,897.4 MiB in / 1,419.5 MiB out`** in 87 windows (`~38 MiB/win`!) |

- **Note on `cold_expert_union_size`**: Basalt-Ada logs per-window CPU entry counts (`AR`: `~16.5` entries/win; `MTP r0`: `8.99 + 5.84 + 3.88 + 2.38 + 1.60 + 1.06 + 3.52 = ~27.3` entries/win; `MTP` hit rate `91.8%` on `93,120` lookups / `88` windows = **`~87` cold lookups/window** across 40 layers).
- **Note on Verify sampling kernel**: Absorbed in `head` / `commit` (`host sample = 0.000 ms`, GPU `commit = 0.500 ms` total, including sampling + KV/GDN state commit).

---

## 2. Task 2: Targeted Source Audits (`file:line` Verified)

### Audit A: MTP Draft `lm_head` & `draft_vocab`
- **Source**: `src/models/qwen4exp/decode/mtp/forward.cpp:335-380`, `src/models/qwen4exp/decode/mtp/load.cpp:36`.
- **What actually runs**:
  - `draft_vocab` **IS ALREADY ACTIVE** in `IQ2_S-MTP.basalt` (`engine.log`: `basalt mtp: draft head over 24512 tokens (32.9 MiB)`, `draft head context rows: 512`).
  - Rows in draft matmul = **`24,512` (NOT `248,320`!)** — a **`10.1×` reduction** over full vocab!
  - Main `lm_head` is **`Q5_K` (`349.6 MB`)** (`engine.log`: `native head: Q5_K, 349634560 bytes`).
  - Draft head supports `q4_` (`forward.cpp:366-367`), `q5k_proxy_top1` (`346-348`), `q80_proxy_top1` (`349-351`), `q6k_proxy_top1` (`352-354`), and `i8p_head_rows` (`360-365`).
- **Verdict**: **LOW remaining headroom.** Entire MTP draft GPU (all steps + draft head) is only **`1.60 ms/round` (`7.2%`)**. Replacing the `32.9 MiB` draft head with Q4 saves at most **`~0.1–0.2 ms/round` (`< 1%`)** — NOT worth the risk or effort.

### Audit B: Verify Sampling Kernel + Dynamic Early-Stop + Rejected-Token Cache Pollution
1. **Verify Sampling Kernel (`src/kernels/cuda/sampler.cu:159-240`)**:
   - **ALREADY multi-SM parallel!** Splits vocabulary into `4,096`-logit blocks (`61` blocks/row for `248,320` vocab, `dim3(n_blocks, n_tokens)`):
     - `sampler_sort_kernel` (`line 232`, bitonic network for `top_k <= 32` — **active for our `top_k = 20`!**)
     - `sampler_fused_kernel<8, 16>` (`line 235`)
     - `sampler_split_part_kernel` + `sampler_split_merge_kernel` (`lines 238-240`)
   - **NOT** a single-block serial scan!
2. **Draft Dynamic Early-Stop (`include/basalt/core/draft_cum.hpp:25-95`)**:
   - **ALREADY implemented!** `spec=4` is a **ceiling**, NOT hardcoded to run 4 steps.
   - `draft_keep()` (`lines 44-48`) halts drafting when $\prod_{i \le j} \text{acc}(p_i) < \text{th}$.
   - `draft_cum_base()` (`lines 56-62`) scales threshold upward by CPU-served expert MB/slot (`kLoMb=1.1, kHiMb=3.5, kMax=1.5`), and `DraftCumAdapt` (`lines 68-94`) adapts threshold online from observed vs expected acceptance (`kDecay=0.97`).
   - Verified in `prof_mtp_sp4`: `avg T = 3.32` (not `5.0`!) — already pruning junk tails!
3. **Rejected-Token Cache Pollution**:
   - In `decode/verify/commit.cpp:37,203-217`, KV/GDN state commits strictly `n_keep` accepted tokens. However, batch/single-stream routing counts for the adaptive tier come from the verify window (`serve/serve.cpp:61`: `routing counts from every row of every slot`), and our profile shows **heavy adaptive swap churn**: **`1,897.4 MiB in / 1,419.5 MiB out` over 87 windows (`~38 MiB/win`!)**.

### Audit C: GDN Recurrent State Precision + Windows `PrefetchVirtualMemory`
1. **GDN Recurrent State (`src/models/qwen4exp/decode/session_internal.hpp:14-17`, `decode/session.cpp:54,89,140,167`)**:
   - Current dtype: **`FP32` (`float`, 4 B)**.
   - Exact geometry from `IQ2_S-MTP.basalt` metadata: `30` GDN layers (`40` total, `full_attention_interval=4`), `ssm_state_size=128`, `ssm_v_heads=32`, `ssm_conv_channels=8192`, `ssm_d_conv=4`.
   - Per layer: `128×32×128 + 8192×3 = 548,864 floats = 2.094 MiB` → **`62.81 MiB/slot` (FP32)**.
   - **Saving if compressed to `BF16`**:
     - `C = 1`: `~31.4 MiB` (~`34` slots) — **negligible for single-stream**.
     - **`C = 16`**: `1,005.0 MiB` → saves **`~502 MiB` (~`540` hot expert slots!)**
     - **`C = 24`**: `1,507.5 MiB` → saves **`~754 MiB` (~`810` hot expert slots!)**
2. **Windows Cold Expert Prefetch (`src/platform/memory_advise.cpp:32-58`, `src/core/expert_source.cpp:464`)**:
   - Batched `PrefetchVirtualMemory(GetCurrentProcess(), ...)` **IS already implemented** (`memory_advise.cpp:51,57`).
   - `src/ngram/ple_reader.cpp:525,529` uses the **batched** overload `advise_willneed(addrs, sizes, m)`.
   - `src/core/expert_source.cpp:464` still calls the **single-range** overload `advise_willneed(b, blob_bytes_at(l, e))` (1-by-1, which `memory_advise.cpp:35-36` notes serializes reads).
   - **HOWEVER**, in our resident RAM mode (`spill_pct == 0%`, `experts live in VRAM 47%, RAM 53%, file (SSD) 0%`), cold experts are already in **page-locked pinned RAM**, NOT file-backed mmap faults — so `waitCPU` is only **`0.28 ms` (AR) / `0.74 ms` (MTP)**. Low ROI for single-stream!

---

## 3. Ranked Optimization Roadmap & Top-1 First Cut

| Rank | Optimization | Target Mode | Pure Lossless Theoretical Gain | Risk | Verdict |
|---:|---|---|---:|---|---|
| **#1 (TOP 1 FIRST CUT)** | **Eliminate `idle draft->verify` bubble (`1.279 ms/win`, `run entry = 1.052 ms`) + tune/reduce adaptive swap churn (`38 MiB/win`)** | **`MTP (spec=4)`** | **`-0.8 to -1.1 ms/win` (`+3.6% to +5.2%` decode!)**; `AR`: `0–0.2 ms` (less swap churn) | **Very Low** (scheduling/sync, zero math/quant change) | **Do FIRST** |
| **#2** | **GDN recurrent state `FP32 -> BF16`** (`session.cpp`, `session_internal.hpp`) | **`C=16 / C=24` concurrency** | Saves **`~502 / ~754 MiB` (`+540 / +810` hot slots)**; `C=1`: only `+34` slots | Medium (needs 128K NIAH & precision gate) | High ROI for concurrency |
| **#3** | **Draft `lm_head` Q4 quantization** | `MTP (spec=4)` | Only **`-0.1 to -0.2 ms/win`** (`< 1%`; `draft_vocab` `24,512` already active!) | Low–Med | **Skip** |
| **#4** | **Batched `PrefetchVirtualMemory` in `expert_source.cpp:464`** | SSD-spill fallback only | `~0 ms` in resident RAM mode (`waitCPU` already `0.28–0.74 ms`) | Low | **Skip** |

---

## 4. Hygiene & Evidence Files

- **No source files modified**; `prof_ar_sp0` and `prof_mtp_sp4` used only built-in CLI flags (`--profile --wait-stats --decode-timing`).
- **Remote GPU idle**: `138 MiB used / 7,819 MiB free / 8,188 MiB total`; `LINGERING_NONE`.
- **IP redaction**: `<TAILSCALE_HOST>` everywhere (`0` real Tailscale/LAN IPs).
- **Evidence**: `D:\Basalt_Eval\results\step_profile_20261230\prof_ar_sp0_engine_slice.log`, `prof_mtp_sp4_engine_slice.log`, `task-894.log`, `task-902.log`, `steps/905/output.txt`, `steps/913/output.txt`.
