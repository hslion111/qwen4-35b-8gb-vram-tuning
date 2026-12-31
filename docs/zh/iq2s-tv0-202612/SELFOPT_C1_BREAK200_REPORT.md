# `selfopt-c1-break200` Report — Clean Full-Power Edition (`d5530ae` off `5f01bd3`)

> [!NOTE]
> **Root Cause of Earlier `55 W` Polluted Runs (Excluded Below)**
> Windows System Event Log on `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`) confirmed the earlier `55.00 W` cap was caused by **Windows Modern Standby (`Idle Timeout`)**, unrelated to user action:
> - `10:36:46` — `ArmouryCrate.UserSessionHelper` active on `Turbo` (`138.48 W` ceiling).
> - `13:05:05` — `Microsoft-Windows-Kernel-Power` ID `506`: entered Modern Standby (`Idle Timeout`), EC lowered GPU ceiling to `55.00 W`.
> - `16:14:33` / `16:17:11` — `Kernel-Power` ID `507`: exited Modern Standby (`SetThreadExecutionState`), `ArmouryCrate` restored `138.48 W`.
>
> All runs captured between `14:14–14:30` under `55.00 W` have been **excluded** from the main results below. Every number in Sections 1–4 was re-measured fresh with `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)` active and verified **`enforced.power.limit >= 105.0 W`, `pw_p95 = 90.3–97.7 W`, `2,760–2,775 MHz` core / `8,575 MHz` mem**.

---

## 1. Clean Full-Power Three-Generation Table (`PL >= 105 W`, `2,760–2,775 MHz`)

| Generation / Commit | Config (`C=1`, `temp=1.0, top_p=0.95, top_k=20`) | `JSON` P50 / Peak | `Code` P50 / Peak | `Prose` P50 / Peak | Hit Rate | `128K` NIAH | `C=1 AR (fp32)` | `C=16 fp8` |
|---|---|---|---|---|---|---|---|---|
| `93b7057` (`selfopt-c1-decode`) | `bf16, mtp, sp=4, ec=4800` | `152.2` | — | — | `92.5%` | `133.7` (`100%`) | `79.5` | `363`\* |
| `5f01bd3` (`selfopt-c1-true200`) | `bf16, mtp, sfx=3, sp=8, ec=5200` | `178.3 / 195.9` | `135.7 / 141.1` | `115.7 / 117.6` | `87.7%` | `127.0` (`100%`) | `79.05` | `362`\* |
| `d5530ae` (`clean_s3_p8`) | `bf16, mtp, sfx=3, sp=8, ec=5200` | `165.4 / 179.3` | `142.9 / 143.3` | `111.8 / 112.5` | **`95.6%`** | — | — | — |
| `d5530ae` (`clean_s2_p8`) | `bf16, mtp, sfx=2, sp=8, ec=5200` | `167.7 / 177.9` | `147.9 / 149.9` | `119.6 / 124.7` | **`95.7%`** | — | — | — |
| **`d5530ae` (`clean_s2_p10`, best)** | **`bf16, mtp, sfx=2, sp=10, ec=5200`** | **`170.3 / 174.4`** | **`148.8 / 155.8`** | **`121.0 / 121.3`** | **`95.7%`** | **`112.0` (`100%`)** | **`84.0`** | **`244.1`**\* (`100%` hit) |

*\*Note: `C=16 fp8` in this script measures `tot_tok / max_client_pred_ms` across 16 concurrent HTTP completions (`wall` includes prefill/queuing); earlier `362–363 tok/s` used engine steady-state decode timing. Raw hit rate is identical at **`100.0%` (`1,310,385 / 1,310,400`)**.*

### Key Full-Power Gains (`d5530ae` `clean_s2_p10` vs `5f01bd3`)
- **`Code` P50 / Peak**: `135.7 / 141.1` → **`148.8 / 155.8 tok/s`** (**`+13.1 P50 / +14.7 Peak`**)
- **`Prose` P50 / Peak**: `115.7 / 117.6` → **`121.0 / 121.3 tok/s`** (**`+5.3 P50 / +3.7 Peak`**)
- **`C=1 AR (fp32)`**: `79.05` → **`84.0 / 84.0 tok/s`** (**`+4.95 tok/s`**)
- **`QA strict_json`**: **`185.4 tok/s`** (`finish=stop`)
- **`Hit Rate`**: `87.7%` → **`95.7%`** (**`+8.0 pp`**)
- **`total GPU` (`clean_s3_p8` profile)**: **`15.83 ms/window`** (`head 1.48 ms`, `VRAM hits 3.19 + 1.06 = 4.25 ms`, `hc-read 1.40 + 0.34 + 1.56 + 0.52 = 3.82 ms`, `draft GPU 1.265 ms`, `commit GPU 0.311 ms`, `waitCPU 0.39 ms`, `idle draft→verify 0.440 ms`, `verify>commit 1.498 ms`).

---

## 2. Code Change, Patch & Audits

### Commit 1 (`d5530ae`, kept — `D:\Basalt_Eval\v11_opt_c1_break200.patch`)
- **2 files, `+2/-2`**:
  - `src/models/qwen4exp/serve/engine.hpp:702`: `pool_headroom()` returns `0` when `o.batch == 1` (leaving `112 MiB` `kGraphHeadroom` intact for `o.batch > 1`).
  - `src/models/qwen4exp/load/cache_size.cpp:525`: `windows` guard adds `&& o.batch > 1`.
- **Note**: Under `clean_s3_p8` / `clean_s2_p10`, `kv_fit_side` printed `elastic KV: 3520-3536 cells backed (+2 MiB), the expert cache 5022-5024 -> 4407 slots`, yet `decode expert cache hit rate` jumped to **`95.6–95.7%`** (`waitCPU = 0.39 ms`) and `min_free = 597–711 MiB` (`vram_peak = 7,246–7,360 MiB`).

### Audits & Reverted Experiment
- **`verify>commit` (`1.498 ms`)**: `commit` on `cm_` is launched before `draft_begin()` (`slot_window.cpp:150-158`) and waits on the GPU for MTP draft (`1.265 ms`) to yield SMs — not a host stall.
- **`v12` `draft_finish_signal`**: `dflash2_solo.cpp:61` only (not MTP).
- **`--draft-vocab`**: embedded draft vocab already active (`mtp: draft head over 24512 tokens (32.9 MiB)`).
- **`v12 WideCopy` (REVERTED)**: `engine.hpp:711` (`wide_lookup()`) requires `!o.kv_resident`, leaving `max_T = 8`, while `lookup_adopt_allowed(sampled=true)` suppressed valid `lookup0 == draft0` adoptions. Cleanly reverted to `d5530ae`.

---

## 3. Clean Full-Power Acceptance & Gate 0 (`d5530ae`, `sfx=2, sp=10`)

| Gate / Test | Result | `vram_peak` | `min_free` | `PL_min` / `pw_p95` | `gr_max` | `err1450` | Status |
|---|---|---|---|---|---|---|---|
| `QA-4096 (rb=1024)` `strict_json` | **`185.4 tok/s`**, `170 tok`, `finish=stop` | `7,360` | `597` | `105 W` / `97.7 W` | `2,775` | `False` | PASS |
| `QA-4096 (rb=1024)` `sched_5t2m` | **`150.9 tok/s`**, `2,010 tok`, `finish=stop` | `7,360` | `597` | `105 W` / `97.7 W` | `2,775` | `False` | PASS |
| `QA-4096 (rb=1024)` `ttl_lru` | **`156.7 tok/s`**, `1,901 tok`, `finish=stop` | `7,360` | `597` | `105 W` / `97.7 W` | `2,775` | `False` | PASS |
| `128K` Dual-Needle NIAH | **`recall = 100.0%`**, `112.0 tok/s`, `finish=stop` | `7,272` | `685` | `105 W` / `96.2 W` | `2,760` | `False` | PASS |
| `C=1 AR (fp32, sp=0, ec=4800)` | **`84.0 / 84.0 tok/s`** (`[83.9, 84.0, 84.0]`) | `6,516` | `1,441` | `105 W` / `90.3 W` | `2,760` | `False` | PASS |
| `C=16 fp8 (sp=0, ec=4550, w=16)` | `244.1 tok/s`\*, **`hit=100.0%`** (`1,310,385/1,310,400`) | `7,034` | `923` | `105 W` / `90.5 W` | `2,760` | `False` | PASS |
| Idle GPU / Zero residue / IPs | `0 MiB / 7,956 MiB free`, `0` real IPs (`<TAILSCALE_HOST>`) | — | — | — | — | — | PASS |

### Recommended Production Launch Commands (`d5530ae`)
- **Single-stream daily/coding (`C=1`, elastic 16K/128K)**:
  `--gdn-dtype bf16 --drafter mtp --suffix-draft 2 --spec 10 --kv nvfp4 --kv-resident 16384 --ple-io direct --expert-cache 5200 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 14 --adapt-swaps 16 --adapt-every 4`
- **High-concurrency (`C=16`, non-elastic 4K)**:
  `--gdn-dtype fp8 --spec 0 --kv nvfp4 --max-context 4096 --max-running 16 --kv-resident 4096 --ple-io direct --expert-cache 4550 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 16`
- **Anti-standby note**: run long benchmark scripts with `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)` so Windows Modern Standby does not silently drop GPU EC ceiling to `55 W`.
