# RTX 4060 8GB Qwen4-35B-A3B `IQ2_S` Strict `TV=0` Pure Lossless Campaign (2026-12-29 ~ 2026-12-31)

Complete archive of all 25 experiment reports, 480 sanitized raw JSON/CSV result files, 7 exported `Basalt-Ada` source patches, and 3 dual-metric benchmark scripts on **RTX 4060 Laptop 8GB (`sm_89`, `8,575 MHz` GDDR6 `274.4 GB/s`) + Ryzen 9 7945HX + 64GB DDR5** (`<TAILSCALE_HOST>`).

## Headline Results (`Basalt-Ada v0.11.0-ada.4` → `v11_opt @ 24611f1`, Strict `TV=0`)

| Scenario / Context | Metric | `IQ2_S` (`MTP`, `sp=10`, `24611f1`) | `IQ3_XXS` (`DFlash 2`, `sp=8`, `24611f1`) | `IQ2_S` Lead |
|---|---|---:|---:|---:|
| `4K strict_json` | `temp=1.0` P50 (Peak) | **`195.9`** (`213.4`) | `165.4` (`191.0`) | **`+18.4%`** |
| `4K strict_json` | `temp=0.0` ref | **`217.9`** | `161.0` | **`+35.3%`** |
| `16K` true filled (`13.7K` tok) | `JSON dec` / `QA dec` (`100%` recall) | **`169.5`** / **`168.0`** | `142.8` / `115.5` | **`+18.7%` / `+45.5%`** |
| `64K` true filled (`58.0K` tok) | `JSON dec` / `QA dec` (`100%` recall) | **`163.4`** / **`139.2`** | — | — |
| `128K` true filled (`118.9K` tok) | `JSON dec` / `QA dec` (`100%` recall) | **`158.2`** / **`174.4`** | `137.1` / `151.4` | **`+15.4%` / `+15.2%`** |
| `128K` true filled (`118.9K` tok) | `prefill_tps` (`JSON` / `QA`) | **`2,726.4`** / **`2,678.5`** | `2,529.9` / `2,480.9` | **`+7.8%` / `+8.0%`** |
| `128K` true filled (`118.9K` tok) | `actual_slots` / `hit_rate` | **`4,337`** / **`87.6%`** | `3,371` / `73.6%` | **`+966` slots / `+14.0 pp`** |
| `C=16 fp8` (`4K` non-elastic) | `client_wall` / `client_pred` agg | **`282.2`** / **`289.2 tok/s`** (`100.0%` hit) | — | — |

## Key Kept Commits (`5444344..24611f1`, Unified Patch)
- `64e0aa8`: Hard cap explicit `--expert-cache N` and deduct graph/runtime headroom.
- `4804822`: Invert `r`/`k` loop in `cn_dot` (`hc_fused_prims.cuh`, bitwise identical).
- `5deedbb` + `93b7057`: Runtime `--gdn-dtype fp32|bf16|fp8` switch (default `fp32`).
- `5f01bd3`: Remove excess `176 MiB` `rt_pad` on explicit `--expert-cache` (`BASALT_RT_PAD_MIB`).
- `d5530ae`: Skip multi-slot `kGraphHeadroom` for `max-running=1` elastic KV (`+120` hot slots).
- `bf9b2fe`: Prevent Windows WDDM stale room telemetry from over-shrinking elastic expert cache (`kv.cpp`).
- `7b3d2fb`: Enable 2-bit draft-head proxy (`q5k_proxy_top1`) for `n_in=2048` (`draft_gpu_ms -8.9%`, strict `TV=0`).
- `24611f1`: Cap elastic `head_seg` from `1 GiB` to `64 MiB` (`expert_cache.cpp:178`, **`+1,035` hot slots / `+13.5 pp` hit rate at `16K/128K`**).

## Key Reports
- [KVFIX_AND_IQ2S_VS_IQ3XXS_REPORT.md](KVFIX_AND_IQ2S_VS_IQ3XXS_REPORT.md) — `head_seg` 1 GiB cliff fix & same-engine `IQ2_S` vs `IQ3_XXS`
- [IQ2S_7B3D2FB_REPRO_AND_CTX_CURVE.md](IQ2S_7B3D2FB_REPRO_AND_CTX_CURVE.md) — `strict_json` 5× reproducibility & `4K→128K` context curve
- [SELFOPT_C1_LAST14MS_REPORT.md](SELFOPT_C1_LAST14MS_REPORT.md) — `verify>commit` audit, `bf9b2fe` + `7b3d2fb`, `QA-4096 strict_json = 201.6 tok/s`
- [SELFOPT_C1_BREAK200_REPORT.md](SELFOPT_C1_BREAK200_REPORT.md) — Clean full-power edition (`PL >= 105 W`, Modern Standby `55 W` root cause)
- [SELFOPT_C1_TRUE200_REPORT.md](SELFOPT_C1_TRUE200_REPORT.md) — `GB/s` iron table & `--suffix-draft` cascade
- [SELFOPT_C1_DECODE_REPORT.md](SELFOPT_C1_DECODE_REPORT.md) — Runtime `--gdn-dtype` & single-stream止血
- Plus 19 earlier phase/probe reports archived in this directory.

## Recommended Production Launch Arguments (`24611f1`)
- **Single-stream (`C=1`, elastic `16K / 64K / 128K`)**:
  `--gdn-dtype bf16 --drafter mtp --suffix-draft 2 --spec 10 --kv nvfp4 --kv-resident 16384 --ple-io direct --expert-cache 5200 --vram-segment-mib 64 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 14 --adapt-swaps 16 --adapt-every 4`
  *(Use `--kv-resident 20480` for `64K/128K`.)*
- **High-concurrency (`C=16`, non-elastic `4K`)**:
  `--gdn-dtype fp8 --spec 0 --kv nvfp4 --max-context 4096 --max-running 16 --kv-resident 4096 --ple-io direct --expert-cache 4550 --vram-reserve-mib 256 --ram-reserve-mib 512 --pool-workers 16`
- **Anti-standby note**: Run long Windows benchmarks with `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)` to prevent Modern Standby (`Kernel-Power ID 506`) from dropping GPU EC power limit to `55.00 W`.
