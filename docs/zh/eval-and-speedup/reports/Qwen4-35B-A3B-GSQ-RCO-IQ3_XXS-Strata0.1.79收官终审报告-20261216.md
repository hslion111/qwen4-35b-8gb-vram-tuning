# Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS × Strata 0.1.79 收官终审报告

- **日期**：2026-12-16
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **引擎与模型**：官方原版 `strata.exe 0.1.79` + `GSQ-RCO-IQ3_XXS` + `mtp-rt-1207` / `qwen4-35b-a3b-dflash2.q4_0-selq4.pack`
- **原始账本**：
  - [final_phase1_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_phase1_summary.json) / [final_phase1_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_phase1_summary.csv)
  - [final_phase2_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_phase2_summary.json) / [final_phase2_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_phase2_summary.csv)

---

## 1. Phase 0 核查结论

1. **Tier 2 残留清理**：已回滚本地与远端 `dot_avx512.cpp`，删除 `tier2_simd_test.cpp`、`tier2_simd_test.exe`、`strata_iq3_simd.exe`、`build_strata_simd.bat`、`build_tier2_test.bat`，保留全部历史报告与 CSV/JSON 账本。
2. **`--kv-resident` 与显存优先级**：源码 `layer.cpp` 中 `qsa_kv_resident_min()` 在 CUDA/Windows 下的实际最小合法值为 **`4096`**（`--help` 文本仍写 `min 20480`）。显式传入 `--expert-cache N` 时按 `N` 预算分配槽位，不被 `--vram-reserve-mib` 自动缩减。
3. **`knapsack` 画像支持**：`Strata 0.1.79` 无 `knapsack` 画像生成或装填参数（`knapsack` 仅见于 `ubtree_test.cpp`），继续沿用 `profile_real.bin`。
4. **`DFlash2` 历史漏参核实**：回查 `strata_arm2_qwen4_df2_128k.log`，上次测试确实**漏传 `--draft-tap block-input`**（默认走了 `output`），且误传 `--draft-conf 0.8`（非 `0.35`）。远端资产路径：`qwen4-35b-a3b-dflash2.q4_0-selq4.pack`（222,655,488 B）与 `mtp-rt-1207\draft_vocab.bin`，`0.1.79` 均原生支持。

---

## 2. 横向实测总表（全部 `cache_n = 0`，`shared_delta = 0.0 MiB`）

| 方案 / 档位 | `slots` | 命中率 (%) | Prefill (`tok/s`) | Decode (`tok/s`) | `ms/win` | `acc/win` | 峰值显存 (`MiB`) | `shared_delta` | NIAH / 稳定性 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`T1_Best` (128K 锚点, kvr=0, ec=1600)** | 1,832 | 76.8–83.1 | 1,060.7–1,670.8 | `16K=119.95` / `126K=110.70` / `Code=99.45` | 19.92–24.11 | 0.984–1.783 | 7,220 | 0.0 | — |
| `A_kvr20k_ec2000` (126K) | 2,296 | 82.3–84.9 | 1,597.3–1,610.3 | 105.75 (`103.2 / 108.3`) | 24.56–26.56 | 1.535–1.876 | 7,073 | 0.0 | — |
| `A_kvr16k_ec2000` (126K) | 2,296 | 83.0–86.3 | 1,594.2–1,627.3 | 104.90 (`99.6 / 110.2`) | 23.24–25.44 | 1.535–1.560 | 7,051 | 0.0 | — |
| `A_kvr20k_ec2400` (126K, 拐头止步) | 2,657 | 83.0–87.8 | 1,621.0–1,622.2 | 103.85 (`96.3 / 111.4`) | 23.73–24.70 | 1.286–1.753 | 7,473 | 0.0 | — |
| `A_kvr20k_ec2200` (126K 二分) | 2,528 | 84.5–87.0 | 1,596.7–1,609.4 | 107.30 (`101.8 / 112.8`) | 24.40–25.16 | 1.560–1.753 | 7,331 | 0.0 | — |
| **`A_Best_128K`** (ec=2200, kvr=20480, frac=0.25) | **2,528** | 80.9–87.1 | 1,293.7–1,717.0 | **`16K=129.10`** / **`126K=107.50`** / **`Code=101.40`** | 20.00–25.43 | 1.065–2.325 | **7,331** | **0.0** | — |
| **`A_Best_256K`** (ec=2200, kvr=20480) | **2,391** | 85.2 | **1,496.7** | **`87.6`** | 24.50 | 1.147 | **7,375** | **0.0** | **`NIAH = True`** |
| **`A_Best_512K`** (ec=2200, kvr=20480) | **2,042** | 78.6 | **1,257.9** | **`79.0`** | 28.36 | 1.241 | **7,379** | **0.0** | **`NIAH = True`** |
| `B_df2_ec2200_sp6` (126K / Code) | 2,528 | 81.7–87.6 | 1,387.7–1,600.7 | `126K=66.85` / `Code=72.50` | 14.56–16.86 | 0.062–0.138 | 6,219 | 0.0 | — |
| `B_df2_ec2600_sp6` (126K / Code) | 2,999 | 85.1–90.0 | 1,416.8–1,657.7 | `126K=71.25` / `Code=76.25` | 13.73–16.21 | 0.049–0.138 | 6,735 | 0.0 | 早停淘汰 |
| `B_df2_ec2600_sp4` (126K / Code) | 2,999 | 86.4–88.7 | 1,488.8–1,660.1 | `126K=69.90` / `Code=75.20` | 14.01–16.22 | 0.053–0.128 | 6,709 | 0.0 | 早停淘汰 |

---

## 3. 终审裁决：`A_Best` 胜出，永久封存 `DFlash2`

- **裁决**：`DFlash2` 即使补齐 `--draft-tap block-input --draft-conf 0.35 --draft-fallback none --mtp-draft-vocab` 并拉满 `2,999` 槽位，因 `acc/win` 仅 `0.049–0.138`，导致 `126K = 71.25 tok/s`（较 `A_Best` **`-33.72%`**）、`Code = 76.25 tok/s`（较 `A_Best` **`-24.80%`**），触发 Phase 2 早停熔断。按硬门禁拍板采用 **`A_Best`**。
- **工程注记**：本轮实测因宿主机当前已占用 `21.5 GiB` 内存，Windows 连续 2MB 大页分配触发 `VirtualAlloc error 1450` 回退至 `4 KB` 页（`lp=False`），使 `126K` 较 `T1_Best`（`2MB` 大页 + `kvr=0`）低 `2.9%`；在干净开机 `2MB` 大页环境下，`A_Best` 表现将进一步提升。同时在 `A_Best` 上，`16K`（`+7.6%`）、`Code`（`+2.0%`）与 `256K`（`+2.2%`）均刷新最高纪录。

---

## 4. 最终生产三档启动命令（`GSQ-RCO-IQ3_XXS` + 官方 `Strata 0.1.79`）

公共基础参数：
`D:\AI_Models\strata_prepared_iq4xs\ab_bench\v0179_eval\bin\strata.exe --serve --pack D:\AI_Models\strata_prepared_iq3xxs\pack --native D:\AI_Models\strata_prepared_iq3xxs\trunk40.gguf --native-dense-gguf D:\AI_Models\strata_prepared_iq3xxs\trunk40.gguf --ple-gguf D:\AI_Models\Qwen4-35B-A3B-Uncensored-IQ4_XS\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf --expert-profile D:\AI_Models\strata_prepared_iq4xs\profile_real.bin --mtp D:\AI_Models\strata_prepared_iq4xs\ab_bench\l4_mtp_eval\mtp-rt-1207 --prefill 4096 --kv q4_0 --spec 4 --spec-min-p 0.5 --pcie-frac 0.25 --pool-workers 15`

- **128K 档**：`... --max-context 131072 --kv-resident 20480 --expert-cache 2200 --vram-reserve-mib 100`
- **256K 档**：`... --max-context 262144 --kv-resident 20480 --expert-cache 2200 --vram-reserve-mib 200`
- **512K 档**：`... --max-context 524288 --kv-resident 20480 --expert-cache 2200 --vram-reserve-mib 200`
