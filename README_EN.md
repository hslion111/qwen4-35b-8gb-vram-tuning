[中文](./README.md) | **English**

# Qwen4-35B-A3B on an 8GB Laptop: 16.6 → 119.95 tok/s, 126K, and 1M

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX` · `64GB DDR5-5600` · `Windows 11 MSHybrid`

v1.65 starts with the same speed path. Strata takes Decode from `16.6` to `119.95 tok/s`. On 12/17 we then ran Basalt on the same GSQ weights to see what a second engine could do. Strata still holds the 16K peak; Basalt reaches `112.40` at 126K and carries the setup to 1M.

- Strata at the end of the path: 16K `119.95`, 126K `110.70`, Code `99.45`, and 512K `82.0 tok/s`.
- Basalt + DFlash 2 + NVFP4 KV: `112.40` at 126K, `106.40` across the two regular code requests, and `99.5 / 84.0 / 69.0` at 256K / 512K / 1M.
- A single-needle NIAH at 1M passes, but first token takes `645.19 s` and RAM peaks at `30.73 GiB`. That is a profile for loading a long document and letting it run, not for chat.
- The `119.95 / 110.70` anchors need working 2MB large pages. With `lp=False`, GSQ retests drop to `101.75 / 92.10 / 91.25`.

![Strata speed path](./charts/v1.65/en/fig01_evolution.png)

---

## Which setup to run

| Use | Setup | Decode | Notes |
| :--- | :--- | :---: | :--- |
| 16K peak | Strata + GSQ-IQ3 + Q4S MTP, `expert-cache 1600`, `spec 4` | `119.95` | Check `lp=True`; 126K reaches `110.70` |
| Regular 128K | Basalt + GSQ-IQ3 + DFlash 2 + NVFP4 KV, `w12 / res450 / kvr32k` | `112.40` | Regular Code mean `106.40`; 16K is `117.95` |
| 256K–1M | Same, with `ple-io=direct` at 256K and `ram` from 512K | `99.5 / 84.0 / 69.0` | TTFT at 1M is `645.19 s` |
| 4-bit reference | Strata + UD-IQ4_XS, `pcie-frac 0.20`, `spec 3` | `99.70` | 16K `107.60`; Code `90.35` |

**UD, GSQ, and STQ are the main-model packages. INT8, NVFP4, and k8v4 are KV Cache formats.** They change different parts of the budget.

- `UD-IQ4_XS`: `30.92 GiB`, with `2,489` hot slots at 126K. Kept as the 4-bit reference.
- `GSQ-RCO-IQ3_XXS`: `27.37 GiB`, with `3,795` slots. The smaller experts buy more hot slots and give the best overall speed so far.
- `STQ-2.500bpw-8GB`: `24.68 GiB`, with `3,903–4,261` slots. DFlash 2 acceptance is `21.4%` below GSQ, leaving 126K at `109.60` and 256K / 512K at `82.7 / 71.4`. Both code answers hit the `max_tokens=2048` limit.

NVFP4 KV uses about `0.17 GiB` per slot, against `0.27 GiB` for int8. It leaves `3,810` hot slots instead of `3,726` and cuts pinned RAM from `1.29` to `0.70 GiB`. Request speed still depends on the workload: in the `kvr32k` 126K probe NVFP4 gives `109.6` and int8 `103.6`; on `Code_1`, int8 reaches `121.5` while NVFP4 gets `111.9`. Keep NVFP4 for long context and int8 as an option for code with `kvr32k`.

`k8v4` produced `36 MiB shared_delta` and only `66.55 tok/s`, so it was dropped. The FP4 results here cover the KV Cache and DFlash 2 projection repacking. No native NVFP4 main-model package was tested.

---

## The v1.5 profiles are still here

These use `UD-IQ4_XS + Strata v0.2.28` and top out at `83.5 tok/s`. Upgrading to 0.1.79, trimming system overhead, and moving to GSQ is what took the same path to `119.95 / 110.70`. The scripts remain so the earlier results can be reproduced.

| Profile | Core settings | Decode (`cache_n=0`) | Prefill | Peak VRAM | Script |
| :--- | :--- | :---: | :---: | :---: | :--- |
| 128K main | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed`, 845 slots | `77.9–97.9`; 126K `83.5` | `1,319–1,399` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat) |
| 32K burst | Same, with `--max-context 32768 --expert-cache-per-layer`, 1,280 slots | `96.8–100.4` | `1,638–1,675` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |
| Old 256K | Main profile with `--max-context 262144`; MTP unloads automatically, 989 slots | `56.9–63.7` | `1,280–1,318` | `7,388–7,453 MiB` | Change `max-context` |

The 128K peak sits less than 50 MiB below the WDDM `7,680 MiB` line. Another desktop app can push it into silent paging. Turning off browser hardware acceleration or lowering `--expert-cache` to `1400` leaves room.

### Four steps

Get [Strata v0.2.28](https://github.com/Niko1221/Strata) and [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF). Download `UD-IQ4_XS` and the 256-expert `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`. The 512-expert Flash-Next MTP is a different file.

```powershell
# 1. Prepare UD-IQ4_XS GGUF inside Strata (~1 min, ~21.6 GB)
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. Convert the 256-expert MTP, then repack it to Q4_0
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python ./scripts/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed" --strata-ctl "<strata_control_dir>"

# 3. Record a mixed coding/chat heat profile
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. Replace the paths in profiles/strata-128k.json and the launch script
.\scripts\strata-128k.bat
```

Three problems came back more than once:

1. `--mtp-q4 all` allocates another `566.4 MiB` on top of `1,946 MiB` instead of replacing `Q8_0` in place. Repack the weight format with [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py).
2. On the 16-core CPU, `--pool-workers 16` plus the host thread means 17 threads. Decode falls to `11.0 tok/s`. Leave one physical core for the host.
3. Disable `--expert-cache-per-layer` at 128K so the 40×256 `profile_real.bin` takes part in global allocation. This profile uses `--spec 3`, not 4.

---

## Porting numbers

The ranges below come from v1.5. Recalculate them for another machine:

- Each 100 `UD-IQ4_XS` expert slots take about `165 MiB` of VRAM. A rough formula is `expert_cache ≈ (available_MiB - desktop_500 - base_1500 - MTP_1140 - KV_and_state) / 1.65`. Linux or a 12GB/16GB GPU can go higher.
- Start `pool-workers` at the physical-core count minus one. `w=15` works on the dual-CCD 7945HX; single-CCD and hybrid CPUs should sweep from a smaller value.
- Cold experts run on the CPU. The 7945HX reaches about `46.1 GB/s` with normal pages and `48.4 GB/s` with 2MB pages. Less RAM or lower DDR bandwidth will reduce Decode.
- Basalt in v1.65 also depends on `ple-io`, KV format, and elastic hot-slot allocation. Report sections 5.2–5.3 list the final configs.

---

## How to read the results (expand)

<details>
<summary><strong>Where Strata's 16.6 → 119.95 came from</strong></summary>

Stock `Balanced.strata` is limited by the single PCIe path and starts at `16.6`. A smaller package reaches `46.8`. Letting the CPU compute cold experts and restoring dynamic hot caching reaches `66.4`. Q4S MTP cuts Q8's `1,946 MiB` footprint and lifts 126K to `83.5`. Removing desktop VRAM use, enabling 2MB pages, and moving to 0.1.79 brings it to `107.6`. GSQ then raises hot slots from `1,222` to `1,832` and reaches `119.95 / 110.70`.

Basalt runs the same GSQ package at `112.40` for 126K and `117.95` for 16K. Without an external drafter it drops to `67.75`; DFlash 2 is required for its current speed. The same drafter in early Strata accepted only `0.049–0.138` tokens per window. The drafter, KV layout, and scheduler have to match.

</details>

<details>
<summary><strong>128K to 1M: speed and window cost</strong></summary>

![v1.65 context scaling](./charts/v1.65/en/fig04_context_scaling.png)

GSQ runs at `117.95 / 112.40 / 99.5 / 84.0 / 69.0 tok/s` across 16K / 128K / 256K / 512K / 1M. The 1M single-needle NIAH passes over `997,053` tokens with `7,570 MiB` VRAM and `shared_delta=0`. A 1M window costs another `15.14 ms` over 126K; hot slots fall from `3,795` to `2,647` and hit rate drops to `68.96%`.

GSQ passes `4/4` multi-needle NIAH at 256K and 512K. The 1M check is single-needle only. UD passes multi-needle NIAH and both code checks. STQ passes NIAH, but its code answers are truncated at the 2048-token output limit. Earlier multi-scenario runs found two weaker cases: dense 8-needle recall at `7/8`, and `tech_qa` at 32K at `0/3`, where reasoning uses up the 256-token output budget.

</details>

<details>
<summary><strong>Switches that did not help, and three self-compiled kernels</strong></summary>

![v1.65 126K switch comparison](./charts/v1.65/en/fig07_falsification.png)

Against Basalt's `112.40`, route-tail-skip drops to `103.10`, route-prior to `100.80 / 99.30`, DRAFT_COST and `adapt-every 16` both stop at `101.10`, and static adapt reaches `90.40`. They save a little local time and lose more through acceptance or routing stability.

The self-compiled kernels followed the same pattern. The Stage 2 cache patch cut Prefill by `18%–19%`; prefix early stopping cost Code `2.60%`; AVX-512 SIMD cut 16K / 126K / Code / 512K by `2.00% / 2.21% / 1.51% / 4.88%`. Local benchmark gains did not survive the full step.

An earlier intermittent `direct PLE` NIAH miss did not reproduce in the 512K direct/ram comparison. The result is “not reproduced”. It does not establish an accuracy bug.

</details>

<details>
<summary><strong>What each number includes</strong></summary>

- `119.95 / 110.70` are historical anchors with `lp=True`. After `error 1450` on 12/17, `lp=False` retests measured GSQ at `101.75 / 92.10 / 91.25` and UD at `82.60 / 83.25 / 76.95`. Treat the system state as part of the result.
- `106.40` is the mean of `Code_1 / Code_2`. `100.6 / 129.9` come from the separate `RingQueue / IntervalMergeDiff` CodeIQ checks. They are not one sample set.
- The 12/17 1M NIAH is one long-context recall. The v1.6 Agent marathon ran 16 turns for `1,122,034` tokens and measured sustained operation. They answer different questions.
- There is no PPL or full benchmark suite here. The three weight packages are compared on the listed NIAH, code checks, and speed only, not on accuracy.

</details>

---

## Reports and data

v1.65 reports: [English PDF](./docs/en/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65-EN.pdf) · [Chinese PDF](./docs/zh/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65.pdf)

Raw data: [v1.65 CSV/JSON bundle](./benchmarks/raw/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Raw-Data-v1.65.zip) — 46 files covering the 12/16–12/17 context, Basalt, DFlash 2, weight-package, INT8/NVFP4, lossy-routing, and Strata close-out runs. The same zip is attached to the release.

- [v1.65 charts](./charts/v1.65/): Chinese and English `fig01`–`fig08`
- [v1.5 reports and sub-reports](./docs/zh/v1.5/): earlier PDFs, A/B tuning, the 1M coding run, and multi-scenario evaluation
- [Scripts](./scripts/): Strata launch templates, [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py), and `bench/` tools
- [v1.5 raw data](./benchmarks/raw/v1.5/) and [v1 raw data](./benchmarks/raw/v1/)

[`v1.65` release](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.65) · [`v1.5` archive](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) · [`v1.0` archive](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)

<sub>Personal paths, hostnames, LAN addresses, and keys in the reports, scripts, and templates are placeholders. The v1.65 raw-data zip keeps the original ledger files; “secret passphrase” strings in the NIAH data are test targets, not credentials.</sub>
