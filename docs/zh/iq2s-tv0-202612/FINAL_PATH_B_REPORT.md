# Final Report — Path B: `Basalt-Ada v0.11.0-ada.4` Source Optimization & 3 Search-First Self-Opt Rounds

- **Platform**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Toolchain**: VS 2022 Build Tools (`MSVC 19.44.35230.0`) + Portable CUDA `13.0.2` (`C:\cuda13` incl. `libnvvm`) + Ninja + CMake `4.5.2`
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`35.97 GiB`, `Q8_0` `20.27 GiB` N-gram, pure lossless weights)
- **Final Binary**: `D:\Basalt_Eval\src\v11_opt\bin\basalt.exe` (branch `selfopt-r2-gdn-fp8` @ `5444344`, baseline prebuilt binary preserved untouched)
- **Exported Patch Bundle**: `D:\Basalt_Eval\path_b_final.patch` (`37,589` bytes, `main..HEAD`)

---

## 1. Full 6-Phase Evolution Table

| Stage | Branch / Commit | Key Change | `AR ms/tok` (GPU / Wall) | `AR tok/s` | `16K MTP P50 / Peak` | `128K MTP P50` | `C=16 agg_p50` (`spread`) | `128K` NIAH | `neon` PR |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| **Baseline** (Step 0) | prebuilt `v0.11.0-ada.4` | Stock binary (`FP32` GDN `60 MiB/slot`) | `15.01` | `~66.6` | `157.0 / 160.0` | `134.4` | `159.29` (`0.21%`) | `100.0%` | `APPROVE` |
| **Phase 1** | `phase1-run-entry-adapt` @ `643b72a` | Accepted-only usage flush + `BASALT_ADAPT_MARGIN=4.0, NO_ONCE=1` + `run_entry` host trace (`0.005 ms/win`) | `13.09 / 13.89` | `72.05` | `136.4*` | — | — | — | `APPROVE` |
| **Phase 2** | `phase2-hc-moe-kernels` @ `7469574` | Env-gate `BASALT_DM_VRAM` (default **`-1`** `dec_moe_glue`); reverted negative `hc_fused` 2-stage `cp.async` | `13.09 / 13.89` | `70.45–71.7` | **`155.9 / 158.3`** | — | — | — | `APPROVE` |
| **Phase 3** | `phase3-gdn-bf16` @ `992dfd5` | 30-layer GDN `S` **`FP32 → BF16`** (`30 MiB/slot`, `conv` & compute stay `FP32`) | **`12.90 / 13.48`** | **`74.4`** | — | — | **`171.82`** (`0.39%`) | **`100.0%`** | `APPROVE` |
| **Self-Opt R1** | `selfopt-r1-batch-prefetch` @ `3bdbb07` | Search-first: `memory_advise.cpp` batched prefetch verified; `BASALT_L2_PERSIST_MB` (default `0`, neutral `+0.2%` AR / `+1.4%` pp) | `12.90 / 13.48` | **`74.4`** | — | — | — | — | `APPROVE` |
| **Self-Opt R2** | `selfopt-r2-gdn-fp8` @ `5444344` | Search-first (*Minima/LeapQuant* 2026): native `sm_89` **`FP8 E4M3`** GDN `S` (`15 MiB/slot`, zero extra scales) | `12.90` | `74.4` | — | — | **`191.44`** (`0.74%`) | **`100.0%`** | `APPROVE` |
| **Self-Opt R3** (Final `3×` Repro) | `selfopt-r2-gdn-fp8` @ `5444344` | Final 3-config `3×` repro + `QA-4096 rb=1024` closure (`0.48%` cross-run delta on `C=16`!) | — | — | **`153.4 / 159.5`** (`4.37%`) | **`124.2 / 125.6`** (`2.74%`) | **`192.37 / 192.86`** (**`0.53%`**) | **`100.0%`** | **`APPROVE`** |

*\*Phase 1 `136.4` was sampled at `temp=1.0`; Phase 2/R3 `155.9 / 153.4–159.5` are `temp=0.0`.*

---

## 2. Final Round 3 `3×` Repro & `QA-4096 (rb=1024)` Closure

### 2A. 3 Production Configurations (`selfopt-r2-gdn-fp8` @ `5444344`)
1. **Config ① — Daily / Single-Stream Fast (`16K MTP sp4`, `ec=4800`, `w=14`)**
   - Runs: `159.5`, `152.8`, `153.4` → **`P50 = 153.4 tok/s`, Peak = `159.5 tok/s`**, `spread = 4.37%`, `pp = 2,589.9–2,605.2 tok/s`, `acc_w = 1.681–1.798`, `vram_peak = 7,335 MiB`, `min_free = 622 MiB`.
2. **Config ② — Long-Context (`128K MTP sp4`, `kvr=20480`, `ec=4800`, `w=14`)**
   - Runs: `125.6`, `124.2`, `122.2` → **`P50 = 124.2 tok/s`, Peak = `125.6 tok/s`**, `spread = 2.74%`, `pp = 2,240.6–2,243.8 tok/s`, `acc_w = 1.462–1.522`, `vram_peak = 6,997 MiB`, `min_free = 960 MiB`.
   - `128K` Dual-Needle NIAH (`130,467` tokens): **`recall = 100.0%`** (`ORCHID-7429` + `COBALT-3851`).
3. **Config ③ — High-Concurrency Throughput (`C=16, --spec 0, ec=4550, w=16, 2K, 512 tok/req`)**
   - Clean standalone `3×` runs: **`191.84`, `192.37`, `192.86`** → **`agg_p50 = 192.37 tok/s`, Peak = `192.86 tok/s`**, **`spread = 0.53%`**, **`TTFT = 1.080 s`**, **`vram_peak = 7,418 MiB`**, **`min_free = 539 MiB`**.
   - **Net gain vs original `159.29 tok/s` ceiling**: **`+33.08 tok/s (+20.8%)`**. Cross-run drift vs Round 2 (`191.44`): **`0.48%`** (`< 3%`).
   - *(Note: inside the combined script `r3_cfg3_c16_fp8` had collided with a lingering `6,887 MiB` `basalt.exe` from `r3_cfg2`, producing `86.52 tok/s`; caught immediately and re-run cleanly standalone with `taskkill /F /IM basalt.exe`, pre-run idle `163 MiB / 7,794 MiB free`.)*

### 2B. `QA-4096` Closure on `FP8 E4M3` (`temp=1.0, top_p=0.95, top_k=20, reasoning_budget_tokens=1024`)

| Probe | `pred_n` | `dec_tps` | `acc_w` | `finish_reason` | `content_len` | Status |
|---|---:|---:|---:|---|---:|---|
| `strict_json` | `253` | **`168.8`** | `2.203` | **`stop`** | `149` | **PASS** (exact raw JSON) |
| `sched_5t2m` | `1,746` | `132.7` | `1.259` | **`stop`** | `1,987` | **PASS** |
| `ttl_lru` | `2,635` | **`150.3`** | `1.692` | **`stop`** | **`5,739`** | **PASS** (resolved prior `4096` truncation!) |

*Note*: For workloads demanding zero thinking budget caps without any `reasoning_budget_tokens`, branch `phase3-gdn-bf16` (`992dfd5`, **`C=16 = 171.82 tok/s`**) finished all 3 probes `stop` under `2,048` tokens natively.

---

## 3. Production Launch Environment & `v2` Config Snippets

Shared env vars:
```powershell
set BASALT_ADAPT_MARGIN=4.0
set BASALT_ADAPT_NO_ONCE=1
```
Run via `serve.server --engine-bin D:\Basalt_Eval\src\v11_opt\bin\basalt.exe --config <cfg.json>`:
- **Daily / `16K` Fast (`153.4–159.5 tok/s`)**: `kv=nvfp4, max-context=131072, kv-resident=16384, ple-io=direct, prefill=4096, spec=4, drafter=mtp, pool-workers=14, expert-cache=4800, vram-reserve-mib=256, ram-reserve-mib=512, release-vram-commit=true, conversation-cache-mib=0, adapt-swaps=16, adapt-every=4` (+ `reasoning_budget_tokens=1024` for thinking tasks).
- **`128K` Long-Context (`124.2–125.6 tok/s`, `100%` NIAH)**: same as above with `kv-resident=20480`.
- **`C=16` High-Concurrency (`192.37 tok/s`, `TTFT 1.08s`)**: `kv=nvfp4, max-context=4096, ple-io=direct, prefill=4096, spec=0, pool-workers=16, expert-cache=4550, vram-reserve-mib=256, ram-reserve-mib=512, release-vram-commit=true, conversation-cache-mib=0, max-running=16`.

---

## 4. Kept vs Rejected/Reverted Ledger

| Item | Result | Status |
|---|---|---|
| Accepted-only adaptive usage flush (`643b72a`) | Swap churn `−23.5% in / −21.6% out`, hit rate `90.7% → 93.7%` | **KEPT** |
| `BASALT_ADAPT_MARGIN=4.0, NO_ONCE=1` (`643b72a`) | Tighter cache stability; `136.4` vs `131.8` (`temp=1.0`), `C=16` `162.71` vs `159.29` | **KEPT (env)** |
| `BASALT_DM_VRAM=0/2/3` (`7469574`) | `+1.6%–1.8%` AR, **but `−4.6%` on unprofiled MTP** (`148.8` vs `155.9`) | **REJECTED (default `-1`)** |
| `hc_fused` 2-stage `cp.async` + `__nanosleep(20)` | `−0.9%` on AR (`69.80` vs `70.45`) | **REVERTED** |
| `GDN S-matrix FP32 → BF16` (`992dfd5`) | `conv −21.4%`, `commit GPU −39.6%`, `AR 74.4 tok/s`, `C=16 171.82 tok/s`, `128K NIAH 100%`, all QA `< 2048 stop` | **KEPT** |
| `BASALT_L2_PERSIST_MB=16` (`3bdbb07`) | Neutral `+0.2%` AR / `+1.4%` prefill (`read_ahead_bytes_` already uses `28/32 MB`) | **ENV-GATED (default `0`)** |
| **`GDN S-matrix BF16 → FP8 E4M3` (`5444344`)** | **`C=16 192.37 tok/s` (`+20.8%` vs original `159.29`), `128K NIAH 100.0%`, QA `rb=1024` all `stop`** | **KEPT (Champion)** |

## 5. Git Commit Log (`main..HEAD`)
```
5444344 Self-Opt R2: native sm_89 FP8 E4M3 GDN recurrent state S (15 MiB/slot; C=16 191.44 tok/s, 128K NIAH 100%)
3bdbb07 Self-Opt R1: env-gate BASALT_L2_PERSIST_MB (default 0; +0.2% AR / +1.4% pp at 16 MB)
992dfd5 Phase 3: compress 30-layer GDN recurrent state S FP32->BF16 (conv_state & compute stay FP32)
7469574 Phase 2: env-gate BASALT_DM_VRAM (default -1 dec_moe_glue); revert negative hc_fused 2-stage patch
643b72a Phase 1: accepted-only adaptive usage, env-tunable margin/no-once, run_entry sub-timing
```

## 6. Gate 0 & Hygiene
- `vram_peak_mib <= 7,680`: **PASS** (max `7,418 MiB` at `C=16`; `7,335 MiB` at `16K`; `6,997 MiB` at `128K`).
- `min_free_mib >= 300`: **PASS** (min `539 MiB`).
- `spill_pct == 0%` / `VirtualAlloc error 1450 == 0`: **PASS**.
- **GPU idle post-run**: `242 MiB` used / `7,715 MiB` free, zero lingering processes.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
