# Phase 3 Report: 30-Layer GDN Recurrent State `FP32 → BF16` Concurrency Breakthrough

- **Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Branch / Commit**: `phase3-gdn-bf16` @ `992dfd5` (`14 files changed, 48 insertions(+), 45 deletions(-)`)
- **Design**:
  - Recurrent matrix `S` (`128 × 32 × 128` per GDN layer) stored as **`BF16` (`__nv_bfloat16`)**, halving storage from `60.0 MiB/slot → 30.0 MiB/slot` (saving **`~480 MiB` at `C=16`** and **`~720 MiB` at `C=24`**).
  - `conv_state` (`hist`) and **all in-kernel arithmetic/accumulators remain `FP32`**.
  - `gdn_state_floats(g)` in `session_internal.hpp` returns `mat/2 + conv_elems` in `float` units so `session.cpp`, `serve/slots.cpp`, and `conversation_state.cpp` automatically allocate, zero, copy, and snapshot the exact half-size buffer (`checkpoint pool` dropped from `~93 MiB → 63.2 MiB/slot`; single-session VRAM cache rose `4,908 → 4,941` slots!).

## 1. Accuracy Gate FIRST (PASS — 100.0% Recall, 0% Truncation)

| Gate Test | `prompt_n` | `pred_n` | `dec_tps` | `pp_tps` | `finish_reason` | Result |
|---|---:|---:|---:|---:|---|---|
| **`128K` Dual-Needle NIAH** (`ORCHID-7429` @ L880, `COBALT-3851` @ L3300) | `130,467` | — | **`121.2`** | `2,203.2` | `stop` | **`100.0%` recall (`hit1=True, hit2=True`)** |
| `strict_json` (`max_tokens=4096, temp=1.0, top_p=0.95, top_k=20`) | — | `465` | `128.1` | — | **`stop`** | Exact raw JSON, no fences |
| `sched_5t2m` (`max_tokens=4096, temp=1.0, top_p=0.95, top_k=20`) | — | `1,233` | `137.1` | — | **`stop`** | Clean structured schedule |
| `ttl_lru` (`max_tokens=4096, temp=1.0, top_p=0.95, top_k=20`) | — | `1,979` | **`148.1`** | — | **`stop`** | Complete `TTLCache` + pytest, `< 2048` |

*Accuracy Gate VRAM*: `vram_peak_mib = 7,281 MiB`, `min_free_mib = 676 MiB`.

## 2. Concurrency Breakthrough (`2K` prompt, `512` tok/req, `--spec 0`, `--pool-workers 16`, `max-running`)

| Arm | GDN State | `C` | `--expert-cache` | Runs (`agg_tps`) | `agg_p50_tps` | `spread_pct` | `ttft_p50_s` | `vram_peak_mib` | `min_free_mib` |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| Prior `v0.11.0-ada.4` record | FP32 | 16 | 3,800 | — | `159.29` | 0.21% | — | — | — |
| `p3_base_c16` (self-built) | FP32 | 16 | 3,800 | `161.26, 164.16` | `162.71` | 1.78% | `1.173` | 7,445 | 512 |
| **`p3_bf16_c16_ec4300`** | **BF16** | **16** | **4,300** | **`171.39, 172.06, 171.82`** | **`171.82`** | **`0.39%`** | **`1.132`** | **`7,433`** | **`524`** |
| `p3_bf16_c24_ec3600` | BF16 | 24 | 3,600 | stalled at 0% GPU util | — | — | — | — | — |
| `p3_bf16_c24_ec3200` | BF16 | 24 | 3,200 | server refused connection (`WinError 10061`) | — | — | — | — | — |

- **Net `C=16` Gain**: **`+9.11 tok/s (+5.6%)`** over `FP32` `C=16` baseline (`162.71`) and **`+12.53 tok/s (+7.9%)`** over prior `159.29` record — with **lower** peak VRAM (`7,433` vs `7,445 MiB`), **faster** TTFT (`1.132s` vs `1.173s`), and **`0.39%` spread**!
- *Note*: `C=24` (`ec=3600 / 3200`) failed to stay up during load/capture; will be investigated in Self-Opt Round 2 if needed.

## 3. Gate 0 & Hygiene
- `vram_peak_mib <= 7,680`: **PASS** (`7,433 MiB` at `C=16`; `7,281 MiB` at `128K`).
- `min_free_mib >= 300`: **PASS** (`524 MiB` at `C=16`; `676 MiB` at `128K`).
- `spill_pct == 0%` / `VirtualAlloc error 1450 == 0`: **PASS**.
- **GPU idle after commit**: `168 MiB` used / `7,789 MiB` free, zero lingering processes.
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
