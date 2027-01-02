# Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS × Tier 1 & Tier 2 CPU SIMD 冲刺实测与终审报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，RTX 4060 Laptop 8,188 MiB / Ryzen 9 7945HX / 63.21 GiB RAM，MSHybrid + 2MB 大页，`Performance` 模式）
- **测试日期**：2026-12-16
- **本地原始数据账本**：
  - Tier 1 明细：[tier1_iq3xxs_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/tier1_iq3xxs_summary-20261216.csv)、[tier1_iq3xxs_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/tier1_iq3xxs_summary-20261216.json)
  - Tier 2 明细：[tier2_stage4_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/tier2_stage4_summary-20261216.csv)、[tier2_stage4_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/tier2_stage4_summary-20261216.json)
  - 贪心等价性核验：[tier2_equiv_check-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/tier2_equiv_check-20261216.json)

---

## 第一部分：阶段一（Tier 1 底层摸底与零代码极限）

1. **`1,832` 槽位封顶原因**：启动参数显式传入 `--expert-cache 1600`（非 `auto` 模式，`generate.cpp:L9876`），因此即使 `256K (kvr64k)` 空出 `690 MiB` 显存，槽位仍保持 `1,832`。实测改用 `--expert-cache auto --vram-reserve-mib 150` 时，因 Windows WDDM 安全余量（`STRATA_WDDM_VRAM_FLOOR`，`generate.cpp:L9926`）反而只分到 `1,668` 槽（`126K = 105.00 tok/s`）。
2. **GPU 18.3% 张量实际路径**：`IQ2_XXS`、`IQ2_XS`、`IQ2_S` 均原生支持 CUDA 内核（`kT75Formats`）；仅 `IQ1_M`（2/120 张量，1.7%）不在该列表中。
3. **`T1_Best` 零代码极限锁定**：`--pcie-frac 0.30` 在 `126K` 回落至 `102.15 tok/s` 触发止步，因此最优零代码基线锁定为：
   - **官方 `0.1.79` + `--vram-reserve-mib 200 --expert-cache 1600 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5`**
   - 成绩：**`16K = 119.95`、`126K = 110.70`、`Code = 99.45 tok/s`**，`slots = 1,832`，峰值显存 `7,220 MiB`（`shared_delta = 0.0`）；256K (`kvr64k`) **`85.7 tok/s`**、512K (`kvr64k`) **`82.0 tok/s`**（均 `NIAH = True`）。

---

## 第二部分：阶段二 & 三（Tier 2 CPU SIMD 开发、单测与 PR 审核）

- **改动文件**：`engine/src/quant/x86/dot_avx512.cpp`（`+259/-3` 行：新增 `dot_iq2_s_q8_K_zmm`、`dot_iq2_xxs_q8_K_zmm`、`dot_iq2_xs_q8_K_zmm`、`dot_iq3_s_q8_K_x4`，并注册 `IQ1_M` 至 `kTable`）+ 独立单测 `engine/src/quant/tier2_simd_test.cpp`。
- **单测与微基准（7945HX，`n=2048`）**：
  - `IQ2_S` (`avx512_iq2_s_q8_K`)：`max_diff = 0` | `scalar = 1.319 us` vs `avx512 = 0.217 us`（**6.09x**）
  - `IQ2_XXS` (`avx512_iq2_xxs_q8_K`)：`max_diff = 0` | `scalar = 1.495 us` vs `avx512 = 0.202 us`（**7.40x**）
  - `IQ2_XS` (`avx512_iq2_xs_q8_K`)：`max_diff = 0` | `scalar = 1.449 us` vs `avx512 = 0.188 us`（**7.69x**）
  - `IQ1_M` (`avx512_iq1_m_q8_K`)：`max_diff = 0` | `scalar = 0.921 us` vs `avx512 = 0.210 us`（**4.39x**）
  - `IQ3_S_x4` (`avx512_iq3_s_q8_K_x4`)：`max_diff = 0` | `4x1row = 0.832 us` vs `x4 = 0.723 us`（**1.15x**）
- **PR 审核结论（`PR Reviewer & Kernel Auditor`）**：**`PR_APPROVE`**（范围严守量化层、内存对齐与掩码无误、与 `dot_generic.cpp` 数学完全等价）。

---

## 第三部分：阶段四对比总表与最终验收裁决

| 组别 | 上下文 | 槽位数 | 16K tok/s | 126K tok/s | Code tok/s | 256K / 512K tok/s | 峰值显存 / 共享 | 相对 `T1_Best` 涨幅 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`T1_Best` (官方 0.1.79)** | 128K / 256K / 512K | `1,832` (`512K: 1,773`) | **`119.95`** | **`110.70`** | **`99.45`** | `85.7` / **`82.0`** | `7,220` / `0.0` | `—` |
| `T1_f030_sp4` | 128K | `1,832` | `—` | `102.15` | `95.60` | `—` | `7,220` / `0.0` | `-7.72%` / `-3.87%` |
| `T1_auto_r150` | 128K | `1,668` | `—` | `105.00` | `—` | `—` | `7,038` / `0.0` | `-5.15%` |
| **`T2_f025_sp4` (SIMD 最优)** | 128K | `1,832` | `117.55` | `108.25` | `97.95` | `—` | `7,228` / `0.0` | `-2.00%` / `-2.21%` / `-1.51%` |
| `T2_f015_sp4` | 128K | `1,832` | `—` | `102.45` | `98.50` | `—` | `7,222` / `0.0` | `-7.45%` / `-0.96%` |
| `T2_f020_sp4` | 128K | `1,832` | `—` | `102.95` | `99.20` | `—` | `7,222` / `0.0` | `-7.00%` / `-0.25%` |
| `T2_256K_kvr64k` / `512K` | 256K / 512K | `1,832` / `1,771` | `—` | `—` | `—` | **`86.7`** / `78.0` | `6,992` / `7,314` (`0.0`) | `+1.17%` / `-4.88%` |

- **等价性与代码抽检**：`EQ_RingQueue_Bug` 与 `EQ_Interval_Algo` 均无逻辑/代码退化（因 `STRATA_ADAPT_FETCH=2` 默认开启导致跨次运行 cache 状态非逐 bit 一致，但核心诊断与修复完全正确），`256K`/`512K` `niah_hit = True`。
- **独立终审裁决（`Final Acceptance Auditor`）：`FAIL`**
  - **原因**：虽然单核微基准提速 `4.39x–7.69x`，但在 `1,832` 槽位（`80%+` 命中率）+ `--pcie-frac 0.25` 下仅有 ~13–15% 专家落在 CPU，整窗受 **DDR5 内存带宽与 GPU 算力掩盖**，端到端未能跨过 `126K` 与 `Code` 均 `>= +3%` 的硬门槛。
- **生产落盘建议**：**不上生产 `strata_iq3_simd.exe`，主力保持官方 `0.1.79` 的 `T1_Best` 封版配置**。
