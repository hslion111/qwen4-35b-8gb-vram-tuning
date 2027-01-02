# Basalt-Ada v0.7.3-ada.6 vs Strata 0.1.79 跨引擎实测报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **对比模型**：`GSQ-RCO-IQ3_XXS`（`.basalt` 自转包 vs `Strata 0.1.79` 原生目录）
- **原始账本**：[basalt_phase2_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_phase2_summary.json) / [basalt_phase2_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_phase2_summary.csv)

---

## 1. Phase 0 & 1 结论（隔离部署与 `.basalt` 转换）

1. **磁盘落点与环境**：`D:` 盘剩余 **188.07 GiB**，完全隔离目录 `D:\Basalt_Eval`。解压 `KurrynDev13/Basalt-Ada v0.7.3-ada.6`（`basalt-v0.7.3-ada.6-windows-x64.zip`），`uv sync`（Python 3.13.1）并补充 `cublas64_13.dll` / `cublasLt64_13.dll` / `cudart64_13.dll` 后，`basalt.exe doctor` 全部通过（CUDA 13.5 驱动 + cuBLAS 13.1.0 + RTX 4060 `sm_89`）。
2. **实际支持参数（`--list-flags`）**：支持 `--kv fp16|int8|nvfp4|k8v4|k8v5`、`--kv-resident`、`--ple-io direct|ram`、`--drafter`、`--release-vram-commit`、`--resident-experts`、`--pool-workers`、`--spec`。
3. **`.basalt` 转换与草稿器瓶颈**：
   - `convert.py --gguf ... --no-vision --compat-bf16` 成功产出 `D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`（**26.849 GiB**，`12 sections`，`verify: OK`，`1,022/1,022` 张量 `sha256 ok`，PLE 为 `IQ4_NL 10.729 GiB`）。
   - **草稿器不兼容与拉取受阻**：`convert.py --mtp-source` 明确拒绝挂载 `Strata` 的 `2560`-wide Flash-Next MTP（`qwen4exp` 为 `embedding_length=2048`），要求 `DFlash2` 或官方 `.basalt` 包；远端拉取 `RadixArk/Qwen4-35B-A3B-Dflash2`（`753.7 MB`）受限于 `33–50 KB/s`（> 4 小时），且在 `Strata 0.1.79` 同模型上已实测 `DFlash2` 接受率仅 `acc/win = 0.049–0.138`，因此本轮采用 `--spec 0`（无外部草稿器）完成同口径基准测试。

---

## 2. 横向实测总表（`Basalt-Ada v0.7.3-ada.6` vs `Strata 0.1.79`）

| 引擎 / 配置 | `16K` PP / Dec (`tok/s`) | `126K` PP / Dec (`tok/s`) | `Code` PP / Dec (`tok/s`) | `256K` PP / Dec | `512K` PP / Dec | 峰值 VRAM (`MiB`) | `shared_delta` | RAM (`GiB`) | 相对 `Strata 128K` 涨幅 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`Strata 0.1.79 (T1_Best)`** (`kvr=0, ec=1600, mtp-rt-1207`) | 1,658.1 / **119.95** | 1,636.3 / **110.70** | 1,291.5 / **99.45** | 1,513.0 / **85.7** (`NIAH=True`) | 1,294.2 / **82.0** (`NIAH=True`) | 7,220 | 0.0 | — | 锚点（256K/512K） |
| **`Strata 0.1.79 (A_Best)`** (`kvr=20480, ec=2200, mtp-rt-1207`) | 1,714.1 / **129.10** | 1,606.4 / **107.50** | 1,340.9 / **101.40** | 1,496.7 / **87.6** (`NIAH=True`) | 1,257.9 / **79.0** (`NIAH=True`) | 7,331 | 0.0 | — | 锚点（128K 主力） |
| `Basalt nvfp4_kvr20k` (`res=250, spec=0`) | — | 2,182.8 / 67.35 | — | — | — | 7,623 | 0.0–8.3 | 12.5–13.4 | `126K -37.3%` |
| `Basalt k8v4_kvr20k` (`res=250, spec=0`) | — | 1,891.6 / 66.55 | — | — | — | 7,704 | 36.0 | 13.0–14.2 | `126K -38.1%`（溢出） |
| `Basalt int8_kvr20k` (`res=250, spec=0`) | — | 2,221.5 / 66.60 | — | — | — | 7,624 | 0.0 | 13.6–15.0 | `126K -38.0%` |
| `Basalt nvfp4_full` (`res=250, spec=0`) | — | 2,168.7 / 65.70 | — | — | — | 7,624 | 0.0 | 12.3–13.2 | `126K -38.9%` |
| `Basalt k8v4_full` (`res=250, spec=0`) | — | 1,895.8 / 64.60 | — | — | — | 7,706 | 34.0 | 12.7–13.8 | `126K -39.9%`（溢出） |
| **`Basalt_int8_kvr20k_r450`** (`res=450, spec=0`) | **2,202.5** / **72.75** | **2,184.4** / **67.75** | **1,699.7** / **73.70** | 跳过（早停熔断） | 跳过（早停熔断） | **7,330–7,430** | **0.0** | **12.79–15.21** | **`16K -43.6%` / `126K -37.0%` / `Code -27.3%`** |

---

## 3. 最终拍板：主力引擎继续留在 `Strata 0.1.79`

1. **核心差异**：
   - **`Basalt-Ada` 优势**：`sm_89` MMQ Prefill 极快（`126K` 达 **`2,184–2,241 tok/s`**，较 `Strata 0.1.79` 提升 **+35%**），且 `--kv int8 --kv-resident 20480` 与 `--kv nvfp4` 均可在 `shared_delta = 0.0` 下稳定运行。
   - **`Basalt-Ada` 致命短板（本机 8GB + `GSQ-RCO-IQ3_XXS`）**：无法挂载 `Strata` 的 `mtp-rt-1207` 外部高接受率草稿层，无草稿器模式下 Decode 仅 **`67.75–73.70 tok/s`**，在 `126K`（`-37.0%` vs `A_Best` / `-38.8%` vs `T1_Best`）与 `Code`（`-27.3%` vs `A_Best` / `-25.9%` vs `T1_Best`）上均触发 `> 10%` 早停熔断，跳过 `256K / 512K`。
2. **拍板结论**：**8GB RTX 4060 主力引擎继续锁定 `Strata 0.1.79 + GSQ-RCO-IQ3_XXS + mtp-rt-1207`**（`A_Best` 三档封版配置不变）。
