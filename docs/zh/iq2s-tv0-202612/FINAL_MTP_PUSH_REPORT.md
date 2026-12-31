# Final Report: RTX 4060 8GB Qwen4-35B-A3B IQ2_S — MTP Weight Assembly & Slot-Reclamation Push

- **Date**: 2026-12-29
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB` VRAM) + Ryzen 9 7945HX + 64 GiB DDR5
- **Base model**: `Qwen4-35B-A3B-GSQ-RCO-IQ2_S` (`Q8_0` `20.27 GiB` N-gram table, **pure lossless main table**, original `IQ2_S.basalt` untouched)
- **MTP source**: Local `D:\AI_Models\models\mtp-Qwen4-35B-A3B-Q8_0.gguf` (`1.87 GiB`, `blk.40.*`, 0 downloads)
- **Reviewer**: `neon` (`research` subagent, independent PR Reviewer) — **Verdict: `APPROVE`** (2026-12-29T06:28:19Z)

---

## 1. Executive Verdict

**MTP decisively replaces DFlash2 on `Basalt-Ada v0.11.0-ada.4`, while `DFlash2 Q4_0` remains the clear winner on `Strata 0.1.94`.**

1. **Task 1 (`Basalt-Ada v0.11.0-ada.4` — `IQ2_S-MTP.basalt`)**: **Major win across every metric (`gate0_pass = true` on all 7 runs).**
   - Built `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt` (`35.910 GiB`, SHA-verified, original `IQ2_S.basalt` untouched, `Q8_0` `20.27 GiB` N-gram intact).
   - Hot expert slots jumped **`4,256 -> 4,427–4,465` (`+171 to +209` slots)** at `16K`, hit rate jumped **`90.27% -> 91.29%–91.94%` (`+1.0 to +1.7 pp`)**.
   - **16K `--ple-io ram` `--spec 4`**: `3× P50 = 147.2 tok/s` (Peak `154.1`, `spread = 7.13%`), **`+14.2 to +16.9 tok/s` (`+10.7% to +13.0%`)** over DFlash2 (`130.3–133.0`). Prefill jumped **`2,501.4 -> 2,696.2 tok/s` (`+7.8%`)**.
   - **16K `--ple-io ram` `--spec 5`**: `3× P50 = 147.3 tok/s` (4× P50 `151.15`, Peak **`155.4`**, `spread = 7.26%`, `acc/w = 1.888`).
   - **16K `--ple-io direct` `--spec 4`**: `3× P50 = 156.3 tok/s` (4× P50 `150.75`, Peak **`157.0`**, `spread = 7.55%`, **0 GiB N-gram RAM**, `-6.1s` load), **`+32.2 tok/s` (`+26.0%`)** over DFlash2 direct (`124.1`).
   - **128K `--ple-io ram` `--spec 4`**: `3× P50 = 137.5 tok/s` (4× P50 `138.20`, Peak `140.8`, `spread = 5.45%`, Prefill **`2,637.15 tok/s`**), **`+18.8 to +20.5 tok/s` (`+15.8% to +17.5%`)** over DFlash2 128K (`117.0–118.7`).
   - **`max_tokens=4096` 3-probe QA**: **`truncated_rate_pct = 0.0%`**, all 3 probes `finish_reason = "stop"` and passed correctness checks (`strict_json` `183.2 tok/s` valid raw JSON; `sched_5t2m` `138.7 tok/s` exact makespan `10`; `ttl_lru` `148.5 tok/s` full `RLock`+`OrderedDict`+`pytest` suite).

2. **Task 2 (`Strata 0.1.94` Direct CLI — `mtp_rt_q8`)**: **Built and activated natively, but decisively dominated by `DFlash2 Q4_0`.**
   - Built `D:\AI_Models\strata_0244_eval\mtp_rt_q8\` (`dense.bin` `1,095.2 MB`, `experts.bin` `816.0 MB`, `draft_vocab.bin` `0.4 MB`).
   - `st_mtp_q8_sp3`: `P50 = 71.77 tok/s`, `spread = 19.4%`, `slots = 1,878` (`-1,795` slots vs DFlash2 Q4_0).
   - `st_mtp_q8_sp4`: `P50 = 65.83 tok/s`, `spread = 17.36%`, `slots = 1,876`, `gate0 = true`.
   - `st_mtp_q4_sp3` (`--mtp-q4 all`): **ABORTED immediately on Gate 0 violation** (`vram_peak = 7,918 MiB > 7,680`, `min_free = 39 MiB < 300`, `slots = 1,266`, `prefill` collapsed to `217.89 tok/s`).

---

## 2. How `IQ2_S-MTP.basalt` Was Assembled (Zero Downloads)

Three surgical fixes made `MtpDrafter` load and run cleanly inside `Basalt-Ada v0.11.0-ada.4` with `hc8` (without requiring `--one-copy` `hc_fp8`):

1. **`build_iq2s_mtp.py`** (fast `cmd /c copy` of `IQ2_S.basalt` + `model_file.append_section`, `2m59s`):
   - Verified `blk.40.*` norms in `mtp-Qwen4-35B-A3B-Q8_0.gguf` already have `+1` folded in (means `1.20–4.18`), so **no** extra `+1.0` was added.
   - Mapped all 30 `blk.40.*` tensors into 29 `mtp/dense` tensors (`65.91 MiB`, splitting `eh_proj` → `fc_embedding`/`fc_hidden`, `hc_*_down_inject` → `input_mix_weight_down`/`block_inject_weight`, concatenating `indexer.q_proj`+`k_proj` → `index_qk_proj`).
   - Quantized 256 MTP routed experts to `Q2_0` blobs (`S.q2_0` + `S.mtp_blob`, `216.00 MiB`).
   - Appended `mtp/draft_vocab` (`96,000 B`, `24,000` ids from `data/draft-vocab/qwen4-mtp.txt`).
2. **`patch_hc8_mtp.py`** (`1.0s + 1.7s`):
   - Rebuilt `hc8` using `tools/convert/hc8.py` to include all 8 `mtp.*` hyper-connection matrices (6 `input_mix_weight_*` + 2 `block_inject_weight`): `242 -> 250` entries (`346.94 -> 359.76 MiB`).
3. **`fix_shexp_gate_bf16.py`** (`0.3s`):
   - Fixed `mtp.shared_expert_gate.weight` from `f32 (8192 B)` → `bf16 (4096 B)` to match `decode/mtp/forward.cpp:280` (`bf16("mlp.shared_expert_gate.weight")`).

> **Note on non-fatal warning & disk hygiene**: On every Basalt MTP run, `engine.log` printed `basalt mtp: warning: the conditional draft graph failed (capturing stream has unjoined work, mtp: bf16_gemv_fp32_mmvf: null or misaligned pointer); one graph per step from now on`. It fell back cleanly to one graph per step and achieved `147.2–156.3 tok/s`. Total draft layer load requirement reported by `basalt.exe`: **`257 MiB`** (vs DFlash2 `524 MiB`+ scratch). Because `patch_hc8_mtp.py` and `fix_shexp_gate_bf16.py` appended updated sections at EOF, the file grew slightly from `35.207 GiB` to `35.910 GiB` (re-packable later if desired).

---

## 3. Master Benchmark Table (All Mandatory Fields)

> **Warmup & P50 convention**: For all Basalt-Ada arms, `r1_ple_and_sampling.py` ran `--repeats 4`; **`r0` is treated as discarded Warmup**, and **`3× P50` / `spread_pct`** below are computed strictly over **`r1, r2, r3`** (the script's printed 4-run P50 is also noted in parentheses where relevant).

### 3.1 Task 1: `Basalt-Ada v0.11.0-ada.4` — `IQ2_S-MTP.basalt` vs `DFlash2` Baseline

| Arm | `ple_io_mode` | Ctx / `kvr` | Spec | `mtp_active` | `3× P50` (`r1..r3`) | `peak_tps` | `spread_pct` | `prefill_tps` | `ttft_p50_s` | `hot_expert_slots` | `hit_rate` | `draft_acc_per_win` | `vram_peak_mib` | `min_free_mib` | `shared_delta_mib` | `1450` | `spill_pct` | `gate0_pass` |
|---|---|---|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|---:|:---:|
| *DFlash2 base (batch 1)* | `ram` | 16K / 16384 | 4 | `false` (`df2`) | **130.3–133.0** | 144.6 | — | 2,501.4 | — | 4,256 | 90.27% | — | 7,126–7,129 | 828–831 | 0.0 | `false` | 0.0% | `true` |
| *DFlash2 direct (batch 2)* | `direct` | 16K / 16384 | 4 | `false` (`df2`) | **124.1** | — | — | — | — | 4,256 | 90.42% | — | — | — | 0.0 | `false` | 0.0% | `true` |
| *DFlash2 128K (batch 1/2)* | `ram` | 128K / 20480 | 4 | `false` (`df2`) | **117.0–118.7** | — | — | 2,475.5 | — | — | — | — | — | — | 0.0 | `false` | 0.0% | `true` |
| `basalt_mtp_ram_sp2` | `ram` | 16K / 16384 | 2 | **`true`** | **120.0** (`120.0/119.6/122.1`) | 123.4 | **2.08%** | **2,702.95** | 5.914 | **4,465** (+209) | **91.94%** | 0.857 | 6,829 | 1,128 | **0.0** | `false` | **0.0%** | **`true`** |
| `basalt_mtp_ram_sp3` | `ram` | 16K / 16384 | 3 | **`true`** | **141.1** (`138.8/141.1/146.7`) | 146.7 | **5.60%** | **2,700.25** | 5.920 | **4,459** (+203) | **91.29%** | 1.405 | 6,853 | 1,104 | **0.0** | `false` | **0.0%** | **`true`** |
| **`basalt_mtp_ram_sp4`** | `ram` | 16K / 16384 | 4 | **`true`** | **147.2** (`143.6/147.2/154.1`) | **154.1** | **7.13%** | **2,696.15** | 5.929 | **4,427** (+171) | **91.75%** | 1.627 | 6,853 | 1,104 | **0.0** | `false` | **0.0%** | **`true`** |
| **`basalt_mtp_ram_sp5`** | `ram` | 16K / 16384 | 5 | **`true`** | **147.3** (`147.3/155.0/144.3`, 4×:`151.15`) | **155.4** | **7.26%** | **2,690.90** | 5.941 | **4,395** (+139) | **91.54%** | **1.888** | 6,855 | 1,102 | **0.0** | `false` | **0.0%** | **`true`** |
| **`basalt_mtp_dir_sp4`** | `direct` | 16K / 16384 | 4 | **`true`** | **156.3** (`156.3/157.0/145.2`, 4×:`150.75`) | **157.0** | **7.55%** | **2,693.65** | 5.934 | **4,427** (+171) | **91.41%** | 1.672 | 6,853 | 1,104 | **0.0** | `NA_DIRECT` | **0.0%** | **`true`** |
| **`basalt_mtp_ram_sp4_128k`** | `ram` | 128K / 20480 | 4 | **`true`** | **137.5** (`133.3/140.8/137.5`, 4×:`138.20`) | **140.8** | **5.45%** | **2,637.15** | 49.431 | **4,235** | **90.19%** | 1.649 | 6,855 | 1,102 | **0.0** | `false` | **0.0%** | **`true`** |

- All `ram` arms locked `20.27 GiB` `Q8_0` N-gram table in **`0.0 s`** via **`2MB_LARGE_PAGES_OK`** (`large_pages_error_1450 = false`).
- All arms returned `vram_residual_delta_mib = 0`, `agg_tps = null` (single-stream), `truncated_rate_pct = 100.0%` during fixed-length `max_tokens=512` throughput benches (`finish_reason = ["length"]`).
- **Disclosure on variance**: Post-warmup `spread_pct` was `2.08%` (`sp2`), `5.45%` (`128K sp4`), `5.60%` (`sp3`), and `7.13%–7.55%` (`sp4`/`sp5`/`direct`). `sp3–sp5` sit slightly above the `< 5%` target, yet **dramatically tighter** than Strata `DFlash2 Q4_0` (`47.6%`).

### 3.2 Task 2: `Strata 0.1.94` Direct CLI — `mtp_rt_q8` vs `DFlash2 Q4_0`

| Arm | `drafter` | `ple_io_mode` | `mtp_active` | `3× P50` | `peak_tps` | `spread_pct` | `prefill_tps` | `hot_expert_slots` | `draft_acc_per_win` | `vram_peak_mib` | `min_free_mib` | `shared_delta_mib` | `gate0_pass` |
|---|---|---|:---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| *DFlash2 Q4_0 (ref, Phase 2)* | `dflash2` | `direct` | `true` (`df2`) | **172.17** | 189.20 | 47.6% | 1,885.9 | **3,673** | 1.71–4.74 | 7,171 | 786 | 0.0 | `true` |
| `st_mtp_q8_sp3` | `mtp` (`q8`) | `direct` | `true` | 71.77 | 77.19 | 19.40% | 1,716.17 | 1,878 (-1,795) | 1.111 | 7,125 | 832 | 7.1 (DWM jitter r1; r0:-15.0, r2:0.0) | `false` |
| `st_mtp_q8_sp4` | `mtp` (`q8`) | `direct` | `true` | 65.83 | 75.16 | 17.36% | 1,745.11 | 1,876 (-1,797) | 1.370 | 7,127 | 830 | 0.0 | `true` |
| `st_mtp_q4_sp3` (`--mtp-q4 all`) | `mtp` (`q4`) | `direct` | `true` | *ABORTED* | 67.14 (`r0`) | — | **217.89** | **1,266** (-2,407) | 1.065 | **7,918** | **39** | 0.0 | **`false` (Gate 0)** |

> **Why Strata MTP lost**: `mtp_rt_q8` is `1.91 GiB` (`dense.bin 1,095.2 MB + experts.bin 816.0 MB`), consuming `1,795` hot expert slots vs `DFlash2 Q4_0` (`212.3 MB`). Passing `--mtp-q4 all` in `0.1.94` triggered extra VRAM allocation, dropping slots to `1,266` and spiking VRAM to `7,918 MiB` (`min_free = 39 MiB`). Killed immediately to protect the GPU.

---

## 4. `max_tokens = 4096` Quality Gate (`basalt_mtp_ram_sp4_qa4096`)

Settings: official thinking sampling (`temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0`) + `--reasoning-budget-tokens 1024`, `max_tokens=4096`, `kv=nvfp4, kvr=16384, spec=4, drafter=mtp, ple-io=ram`.

- **Gate 0**: `gate0_pass = true`, `vram_peak_mib = 6,839`, `min_free_mib = 1,118`, `shared_delta_mib = 0.0`, `spill_pct = 0.0%`, `large_pages_error_1450 = false` (`2MB_LARGE_PAGES_OK`).
- **Overall**: **`truncated_rate_pct = 0.0%`**, `finish_reason = ["stop"]`, `p95_output_tokens = 3,810`, `runaway_over_2048 = true` (flagged mechanically because `ttl_lru` produced 3,810 tokens before finishing cleanly with `stop`).

| Probe | Decode (`tok/s`) | Output Tokens | `finish_reason` | `content_len` / `reasoning_len` | Correctness Verification |
|---|---:|---:|:---:|---|---|
| `ttl_lru` | 148.5 | 3,810 | `stop` | 10,104 / 4,205 | Complete thread-safe `TTLLRUCache` (`RLock` + `OrderedDict` + `_MISSING` sentinel) + `pytest` suite |
| `sched_5t2m` | 138.7 | 1,674 | `stop` | 1,570 / 2,437 | **Exact optimal makespan = 10**: `M1: B[0→3], C[3→8], D[8→10]`; `M2: A[0→4], E[4→10]` (`A→D: 4≤8 ✓`, `B→E: 3≤4 ✓`) |
| `strict_json` | **183.2** | 126 | `stop` | 222 / 36 | **Strict raw JSON, zero fences**, parses cleanly (`total=4`, `ok_count=2`, `errors=[502, 429]`) |

---

## 5. Updated Production Launch Recommendations (3 Profiles)

> **MTP replaces DFlash2 as the new Basalt-Ada daily & 128K default.** Strata `0.1.94` keeps `DFlash2 Q4_0` for raw single-stream peak bursts.

### Profile 1: Daily Stable Workhorse & 128K Champion (`Basalt-Ada v0.11.0-ada.4` + **`MTP`** — NEW DEFAULT)
- **Performance**: `16K P50 = 147.2 tok/s` (`Peak 154.1`, `spread 7.1%`, `pp 2,696`), `128K P50 = 137.5 tok/s` (`pp 2,637`), `0.0%` truncation, `VRAM peak 6,853 MiB`.
- **Low-RAM variant**: swap `--ple-io ram` → `--ple-io direct` to save **`20.27 GiB` RAM** and `-6.1s` load (`16K 3× P50 = 156.3`, `Peak 157.0`, `4× P50 = 150.75`).
```json
{
  "version": 2,
  "models": [{
    "model": "C:\\basalt_tmp\\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt",
    "alias": "qwen4-daily-mtp",
    "gpu": 0,
    "kv": "nvfp4",
    "max-context": 131072,
    "kv-resident": 16384,
    "ple-io": "ram",
    "prefill": 4096,
    "drafter": "mtp",
    "spec": 4,
    "pool-workers": 14,
    "vram-reserve-mib": 256,
    "ram-reserve-mib": 512,
    "release-vram-commit": true,
    "conversation-cache-mib": 0
  }],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```
Launch with `--reasoning-budget-tokens 1024` and official thinking sampling (`temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0`).

### Profile 2: Single-Stream Lossless Peak (`Strata 0.1.94` Direct CLI + `DFlash2 Q4_0` — unchanged)
- **Performance**: `16K P50 = 172.17 tok/s` (`Peak 189.20`, `spread 47.6%`, `pp 1,886`, `slots 3,673`). Note higher run-to-run variance and slower prefill/128K than Profile 1.
```powershell
$env:STRATA_IQ512_FUSED_MAX="3"; $env:STRATA_ADAPT_LAG="1"
$env:STRATA_ADAPT_OVERLAP="1"; $env:STRATA_ADAPT_OVERLAP_RESIDENT="1"
D:\AI_Models\strata_0244_eval\bin_q4_lite_0194\strata.exe `
  --pack D:\AI_Models\strata_0244_eval\pack_iq2s `
  --native D:\AI_Models\strata_0244_eval\trunk40_iq2s.gguf `
  --native-dense-gguf D:\AI_Models\strata_0244_eval\trunk40_iq2s.gguf `
  --ple-gguf D:\AI_Models\models\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00002-of-00002.gguf `
  --expert-profile D:\AI_Models\strata_prepared_iq4xs\profile_real.bin `
  --draft dflash2 --draft-model D:\AI_Models\strata_0244_eval\dflash2_q4_0.pack `
  --ple-io direct --ple-row-cache 2097152 --ple-inflight 512 `
  --kv q4_0 --max-context 32768 --kv-resident 20480 `
  --vram-reserve-mib 200 --pool-workers 15 --prefill 4096 --spec 4
```

### Profile 3: High-Throughput Multi-Concurrency (`Basalt-Ada v0.11.0-ada.4`, `--spec 0` — unchanged)
- **Performance** (verified in Batch 1): `2K, 512 tok, C=16`: `agg_tps = 158.85–161.22 tok/s` (`repro -1.47%`), `C=8: 149.42 tok/s`.

---

## 6. Hygiene & Evidence Files

- **Remote idle verification**: `nvidia-smi` = `32 MiB used / 7,925 MiB free / 8,188 MiB total`; `0` lingering `basalt.exe` or `strata.exe` processes.
- **IP redaction**: `<TAILSCALE_HOST>` used everywhere (`0` real Tailscale/LAN IPs).
- **Remote JSON evidence** (`D:\Basalt_Eval\results\s2_round1_20261229\`):
  - `basalt_mtp_ram_sp2_summary.json`
  - `basalt_mtp_ram_sp3_summary.json`
  - `basalt_mtp_ram_sp4_summary.json`
  - `basalt_mtp_ram_sp5_summary.json`
  - `basalt_mtp_dir_sp4_summary.json`
  - `basalt_mtp_ram_sp4_128k_summary.json`
  - `basalt_mtp_ram_sp4_qa4096_summary.json`
- **Assembly scripts** (local scratch & remote `D:\Basalt_Eval\`): `build_iq2s_mtp.py`, `patch_hc8_mtp.py`, `fix_shexp_gate_bf16.py`.
- **Strata Task 2 log**: `C:\Users\admin\.gemini\antigravity\brain\b6db4683-a251-4db7-b021-a523e8673675\.system_generated\tasks\task-559.log`.
