# `selfopt-c16-200` Report: `v11_opt (5444344)` `C=16` Profile & Pure-Lossless Kernel Experiments

- **Target Host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`, RTX 4060 Laptop 8GB `sm_89`, Ryzen 9 7945HX, 64GB DDR5)
- **Branch / Base Commit**: `selfopt-c16-200` off `5444344` (`selfopt-r2-gdn-fp8`, `FP8 E4M3` GDN state)
- **Model**: `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`--ple-io direct --kv nvfp4 --vram-reserve-mib 256 --ram-reserve-mib 512 --spec 0 --expert-cache 4550 --pool-workers 16 --max-running 16`)
- **Sampling**: `temperature=1.0, top_p=0.95, top_k=20`, `1×` warmup discarded + `3×` P50 (`make_prompt_2k`, `lines=90`, `pp ≈ 2,820` unique tokens/req, `max_tokens=512`)

---

## 1. Key Discovery: `C=16` End-to-End Wall-Clock vs Pure Steady-State Decode

Inspecting `[server] live` and `[server] s* done` in `p2_res3_unprof_out.log`:

```text
[server] live | s1 tg=320/512 22.6t/s | ... | s16 tg=316/512 22.6t/s | total 362t/s
[server] live | s1 tg=457/512 22.6t/s | ... | s16 tg=455/512 22.6t/s | total 362t/s
[server] s1 done  pp=2818/0c 1.2s 2370t/s  tg=512 11.5t/s  ttft=1.2s  end=length  hit=100.0%  pcie=0.0%
```

- **Pure steady-state `C=16` decode is already `362 tok/s`** (`22.6 tok/s/req × 16`, `~44.45 ms` per 16-token window, `100.0%` VRAM hit rate, `0.0%` spill).
- The end-to-end wall-clock throughput (**`183.12 tok/s`** on `pp=2,820` × 16 requests; `191.44–192.37 tok/s` on earlier shorter `2K` runs) is **44% prefill + 56% decode**:
  - Prefill: `16 × ~2,820 = ~45,120` prompt tokens at `~2,340 tok/s` = **`~19.5s` TTFT**
  - Decode: `16 × 512 = 8,192` tokens at `362 tok/s` = **`~22.6–25.2s`**
  - Total wall-clock: **`44.74s`** → `8,192 / 44.74s = 183.12 tok/s`

> **Implication**: Reaching `>= 200.0 tok/s` **end-to-end wall-clock** on `C=16` requires either cutting **prefill time** (`19.5s`, 44% of wall-clock) or cutting `~4 ms/window` off GDDR6-bandwidth-saturated decode — minor tweaks to expert batch width or SM reservation cannot bridge that gap.

---

## 2. Exact `C=16` Profile Breakdown (`5444344`, `c16_base_profile.json`)

Measured over `256` steady-state windows (`hit_rate = 100.0%`, `1,307,200 / 1,307,200`, `spill = 0.0%`, `err1450 = False`, `vram_peak = 7,441 MiB`, `min_free = 516 MiB`):

| Rank | Stage | GDN (ms) | QSA (ms) | Total (ms/window) | Share |
|---:|---|---:|---:|---:|---:|
| 1 | `VRAM hits` (`IQ2_S`, `dm_glue_gu_kernel` + `native_down_multi_kernel`) | `12.31` | `4.10` | **`16.41`** | **`36.9%`** |
| 2 | `hc-read0 + hc-read1+router` | `3.94 + 4.56` | `1.10 + 1.53` | **`11.13`** | **`25.0%`** |
| 3 | `out-proj` (incl. GDN `conv+ab+z+rec`) | `7.47` | `0.57` | **`8.04`** | **`18.1%`** |
| 4 | `head` (`Q5_K`) | `3.72` | — | **`3.72`** | **`8.4%`** |
| 5 | `q8+kv-idx` + `q+q-idx` | — | `2.03 + 0.04` | `2.07` | `4.7%` |
| 6 | `shared+quant` | `1.25` | `0.42` | `1.67` | `3.8%` |
| 7 | `attention` (QSA) | — | `0.98` | `0.98` | `2.2%` |
| 8 | `copy+combine` | `0.14` | `0.05` | `0.19` | `0.4%` |
| 9 | `waitCPU / waitA / waitB / PCIe / gap` | `0.16` | `0.06` | `0.22` | `0.5%` |
| — | **Total** | — | — | **`44.45 ms`** | `100.0%` |

---

## 3. Controlled Single-Variable Kernel Experiments

| Arm | Change (`file:line`) | End-to-End `p50_tps` (spr%) | Steady Decode | `VRAM hits` (ms) | `hc-read` (ms) | `out-proj` (ms) | `vram_peak` / `free` | `err1450` | Decision |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Baseline (`5444344`) | — | `192.37` (earlier `2K`) | `~360` | `16.41` | `11.13` | `8.04` | `7,441 / 516` | `False` | Reference |
| **Patch 1 (`p1_hc_inv` / `p2_res3_unprof`)** | `hc_fused_prims.cuh:464-481` `r`/`k` loop inversion (`float4 x0[T], x1[T]` → `w0[4], w1[4], sc[4]`, bitwise identical `fmaf` order) | **`183.12`** (`0.23%`, `pp=2820`) | **`362`** | `16.45` (`16.42` res0) | **`11.02` (`-0.11`)** | `8.02` | `7,468 / 489` | `False` | Real `-1.0%` on `hc-read`, **reverted cleanly during diagnostic** (see §4) |
| **Exp B (`p2_res0`)** | `dec_moe_glue.cuh:346` `BASALT_DM_GLUE_RESERVE_SM=0` (24 SMs vs default 21 SMs) | `182.75` (`run0`) | `362` | `16.42` (`+0.01`) | `11.04` | `8.03` | `7,464 / 493` | `False` | **Flat → Reverted** (proves `VRAM hits` is **GDDR6 BW-bound**, not SM-bound) |
| **Patch 2 (`p3_knc8`)** | `gu2.cuh:398` `kNC = KC == 160 ? 3 : 8` (was `6`) | `182.93` (`0.70%`, `pp=2820`) | **`362`** | `16.42` (`+0.01`) | `11.11` | `8.04` | `7,275 / 682` | `False` | **Flat → Reverted** (too few experts hit ≥ 7 tokens at `B=16` over 256 experts) |

All three `C=16` arms ran with `spill == 0.0%`, `hit_rate == 100.0%`, `err1450 == False`, `vram_peak <= 7,500 MiB`, `min_free >= 457 MiB`.

---

## 4. Pre-Existing `AR (spec=0, max-running=1)` Finding & Exoneration of Patch 1

During the `AR (spec=0, max-running=1, kv-resident=16384, ec=4800 / ec=4550)` check, `basalt.exe` expanded the expert cache to **`5,465 → 5,413` slots**, printed:

```text
warning: requests may stall with 164 MiB of VRAM free after loading (below the 256 MiB floor).
error: verify: layer 0 never rang (an illegal memory access was encountered); its GPU waits were released and the GPU finished
```

We ran a direct A/B check by reverting `hc_fused_prims.cuh` back to unmodified `5444344`, rebuilding, and re-running the exact same `cfg_diag_ec4550.json`:
- **Result**: Unmodified `5444344` produced the **exact same `164 MiB free` warning and `layer 0 never rang (an illegal memory access)` error**.
- **Conclusion**: Patch 1 (`hc_fused_prims.cuh`) is **100% exonerated** (and passed the engine's startup bit-for-bit check). The bug is a pre-existing `max-running=1, spec=0` allocation/floor edge case in `5444344`.
- **Working tree**: `D:\Basalt_Eval\src\v11_opt` is left completely clean at `5444344` (reverted after the diagnostic); no speculative/broken edits remain.

---

## 5. Gate 0 Status & Redaction

- **VRAM Gate**: all `C=16` arms `<= 7,500 MiB` (`<= 7,680 MiB` cap), `min_free >= 457 MiB` (`>= 300 MiB` floor).
- **Large Pages / Zero Spill**: `spill == 0.0%`, `err1450 == False` (checked strictly from per-run `engine.log` byte offset).
- **IP Redaction**: `0` real IPs (`<TAILSCALE_HOST>` only).
- **Goal Status**: Did **not** reach `200.0 tok/s` end-to-end wall-clock on `C=16` via pure-lossless decode micro-kernel edits (`kNC`, SM reserve). Steady-state `C=16` decode is already `362 tok/s` and GDDR6-bandwidth-saturated; future work targeting end-to-end `C=16` `200+ tok/s` should attack **prefill throughput** (`~19.5s`, 44% of wall-clock).
