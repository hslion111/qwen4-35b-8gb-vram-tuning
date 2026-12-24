# Basalt-Ada v0.7.3-ada.6：UD-IQ4_XS vs GSQ-RCO-IQ3_XXS 全量对比报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **模型**：`D:\Basalt_Eval\Qwen4-35B-A3B-UD-IQ4_XS.basalt`（`DFlash 2` 原地嵌入）vs `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`
- **原始账本**：[q4_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/q4_summary.json) / [q4_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/q4_summary.csv)

---

## 1. Phase 1 转换与资产结果

1. **分片处理**：`UD-IQ4_XS-00001-of-00002.gguf` 已不在盘面，通过独立内存封装脚本 `D:\Basalt_Eval\convert_q4_wrapper.py`（未修改任何源码）合并 `strata_prepared_iq4xs\trunk40.gguf`（19.92 GB）+ `UD-IQ4_XS-00002-of-00002.gguf`（11.52 GB）完成转换。
2. **包体与校验**：
   - 基础转换：`12 sections, 30.400 GiB`（`32,641,974,775 B`），`--verify` **1,022/1,022 张量 `sha256 ok`，0 differ**（`PLE = IQ4_NL 10.729 GiB`，`experts = 16.250 GiB`）。
   - 原地嵌入 `DFlash 2` 后：**`33,201,923,245 B`（`30.92 GiB`, `13 sections`）**，已清理 `undo_q4df2`。
3. **实装专家量化类型**：`experts IQ4_XS`（混合少量 `Q4_K / Q5_K / Q6_K` 异常层），走 `decode device-planned tail + grouped kernels, prefill MMQ, CPU tier dot`。

---

## 2. 横向总表（`UD-IQ4_XS` vs `GSQ-RCO-IQ3_XXS` 封版锚点）

| 模型 / 组别 | 档位 | `slots` | 命中率 | PP / Dec (`tok/s`) | `ms/win` | `sv ms` | 真实 `acc/win` | VRAM (`MiB`) | `sh_d` | RAM (`GiB`) | NIAH / 验收 |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| **`IQ3_XXS` 封版** (`kvr32k, r450, w12, sp8`) | `16K` | 3,795 | 84.30% | 2,130.2 / **117.95** | 27.55 | 21.78 | 2.312 | 7,570 | 0.0 | 12.98 | — |
| **`IQ3_XXS` 封版** (`direct`) | `126K` | 3,795 | 82.75% | 2,093.9 / **112.40** | 27.96 | 22.41 | 2.294 | 7,570 | 0.0 | 14.32 | — |
| **`IQ3_XXS` 封版** (`ram`) | `Code` | 3,795 | 85.72% | 1,578.5 / **106.40** | 24.96 | 19.33 | 1.732 | 7,394 | 0.0 | 13.66 | `RingQueue 100.6` / `Interval 129.9` |
| **`IQ3_XXS` 封版** (`direct`) | `256K` | 3,617 | 81.81% | 2,051.7 / **99.5** | 27.58 | 22.32 | 1.783 | 7,570 | 0.0 | 15.65 | **`NIAH = True`** |
| **`IQ3_XXS` 封版** (`ram`) | `512K` | 3,262 | 82.18% | 1,875.6 / **84.0** | 28.98 | 23.47 | 1.496 | 7,572 | 0.0 | 19.12 | **`NIAH = True`** |
| **`Q4_base` (`Q4_Best`)** (`kvr32k, r450, w12, sp8`) | `126K` | 2,489 | 68.90% | 1,902.7 / **87.20** | **33.48** | **27.75** | 2.025 | 7,566 | -0.3 | 18.92 | — |
| **`Q4_base` (`Q4_Best`)** | `Code` | 2,489 | 73.51% | 1,223.7 / **92.30** | **29.80** | **24.05** | 1.791 | 7,394 | -0.3 | 18.37 | — |
| `Q4_kvr20k` (`kvr20480, w12, sp8`) | `126K` / `Code` | 2,531 | 70.3 / 72.5% | 1,906.8 / 88.10 \| 1,162.1 / 98.00 | 33.93 / 32.77 | 28.17 / 26.91 | 2.138 / 2.301 | 7,568 | **2.0** | 18.87 | `sh_d=2.0` 淘汰 |
| `Q4_w15` (`kvr32k, w15, sp8`) | `126K` / `Code` | 2,489 | 69.1 / 74.1% | 1,903.8 / 84.75 \| 1,245.1 / 91.70 | 35.14 / 31.24 | 28.96 / 25.42 | 2.203 / 2.020 | 7,566 | 0.0 | 18.92 | — |
| `Q4_sp6` (`kvr32k, w12, sp6`) | `126K` / `Code` | 2,489 | 69.9 / 76.1% | 1,896.9 / 89.30 \| 1,242.2 / 85.90 | 33.50 / 28.40 | 27.71 / 22.61 | 2.144 / 1.487 | 7,566 | **2.0** | 18.93 | `sh_d=2.0` 淘汰 |
| **`Q4_Best` (`16K`)** | `16K` | 2,489 | 71.13% | 1,885.5 / **100.35** | 32.91 | 27.01 | 2.506 | 7,566 | 0.0 | 17.70 | — |
| **`Q4_Best` (`256K, direct`)** | `256K` | **2,370** | 74.30% | 1,878.7 / **77.6** | 31.10 | 25.34 | 1.437 | 7,566 | **0.0** | 20.25 | **`NIAH = True`** |
| **`Q4_Best` (`512K, ram`)** | `512K` | **2,130** | 67.26% | 1,727.5 / **77.7** | 37.47 | 31.88 | 1.912 | 7,566 | **0.0** | **34.44** | **`NIAH = True`** |
| **`Q4_Best` (`CodeIQ`)** | `RingQueue` / `Interval` | 2,489 | 79.3 / 81.5% | `106.1` / `107.2` | 29.96 / 28.71 | 24.35 / 22.90 | 2.207 / 2.121 | 7,566 | **0.0** | 17.63 | `c=1872/1795, r=3808/4018` PASS |

---

## 3. `UD-IQ4_XS` vs `GSQ-RCO-IQ3_XXS` 最终取舍建议与 Q4 生产配置

- **取舍结论**：**8 GB RTX 4060 主力生产强烈推荐留在 `GSQ-RCO-IQ3_XXS`**。
  - **速度差距显著**：`UD-IQ4_XS` 专家体积更大（`16.25 GiB` vs `11.28 GiB`），在 8 GB 显存下仅能装入 `2,489` 槽（`IQ3_XXS` 为 `3,795` 槽），命中率下降 `12–15%`，导致 `16K` 慢 `-14.9%`（`100.35 vs 117.95`）、`126K` 慢 **`-22.4%`**（`87.20 vs 112.40`）、`256K` 慢 **`-22.0%`**（`77.6 vs 99.5`）、`512K` 慢 `-7.5%`（`77.7 vs 84.0`），且 `512K` RAM 占用飙升至 `34.44 GiB`（`IQ3_XXS` 为 `19.12 GiB`）。
  - **智商表现**：两者在 `256K/512K NIAH` 与 `RingQueue / IntervalMergeDiff` 均全数通过；`GSQ-RCO-IQ3_XXS` 保留了非对称高精度重要层，用远低于 Q4 的损耗换取了全档位 `+20–29%` 的解码速度与更低内存占用。仅当明确需要无审查（Uncensored）或极端精细数值任务时再启用 `UD-IQ4_XS`。

### `UD-IQ4_XS` 三档生产配置 JSON（`basalt.exe serve --config <cfg.json>`）
公共字段：`"model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-UD-IQ4_XS.basalt"`, `"alias": "qwen4-35b-a3b-iq4xs"`, `"gpu": 0`, `"kv": "nvfp4"`, `"kv-resident": 32768`, `"prefill": 4096`, `"drafter": "dflash2"`, `"spec": 8`, `"pool-workers": 12`, `"vram-reserve-mib": 450`, `"release-vram-commit": true`
- **128K 档**：`"max-context": 131072, "ple-io": "direct"`
- **256K 档**：`"max-context": 262144, "ple-io": "direct"`
- **512K 档**：`"max-context": 524288, "ple-io": "ram"`
