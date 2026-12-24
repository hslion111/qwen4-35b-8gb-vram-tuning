# Track A（Strata 0.1.79 收尾）与 Track B（Basalt-Ada + STQ-2.500bpw-8GB）双轨实测报告（2026-12-17）

- **测试平台**：`laptop-rpiu25oe-1`（RTX 4060 Laptop 8GB `sm_89` + 64GB RAM + Ryzen 9 7945HX + Windows 11，`Performance` 电源计划）
- **原始数据账本**：
  - Track A：[strata_q8ple_tail_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/strata_q8ple_tail_summary.json)、[strata_q8ple_tail_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/strata_q8ple_tail_summary.csv)
  - Track B：[basalt_stq25_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_stq25_summary.json)、[basalt_stq25_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_stq25_summary.csv)

---

## Track A：`Strata 0.1.79 + mtp-rt-1207` 收尾实测

### A0：参数与 `Q8_0 PLE` 核查结论
1. **`Q8_0 PLE` 离线导出**：`Strata 0.1.79` 及源码工具链（`tools/`）均**不支持**从 GGUF/BF16 离线导出 `Q8_0 PLE`；现有 `--ple-gguf`（`Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf`）实测体积为 **`10.73 GiB`（11.52 GB）**（已非 41 GB BF16），默认 `--ple-io direct` 不占锁页内存。
2. **`--spec-prefix-p` 与大页**：`strata.exe 0.1.79 --help` 中**不存在 `--spec-prefix-p`**，对应可用参数为 `--spec-min-p P`（默认 `0.5`）、`--conversation-cache-mib N`（`0` 为关闭）与 `--lookup-chain K`。本轮在 Windows 长时间运行后内存碎片化状态下，2MB 大页均触发 **`error 1450`（`lp = False`）**。

### A1 & A2：全量扫测对比表（`16K / 126K / Code` 各 2 次均值）

| 模型 | 组合 | `slots` | 大页 (`lp`) | `16K Dec` | `126K PP` | `126K Dec` | `Code Dec` | `acc/win (126K/Code)` | `VRAM` | `sh_d` | `RAM` |
|---|---|---:|---|---:|---:|---:|---:|---|---:|---:|---:|
| **UD-IQ4_XS** | 历史锚点 (`lp=True`) | — | True | **107.60** | — | **99.70** | **90.35** | — | — | 0.0 | — |
| `UD-IQ4_XS` | `sp05_cc0` (基线) | 1,152 | False (`e1450`) | 82.60 | 1,202.9 | 83.25 | 76.95 | 1.468 / 1.047 | 7,270 | 0.0 | 29.95 |
| `UD-IQ4_XS` | `sp05_cc11776` | 1,152 | False (`e1450`) | — | 1,200.2 | 76.65 | 80.45 | 1.440 / 1.112 | 7,270 | 0.0 | 30.03 |
| `UD-IQ4_XS` | `sp06_cc0` | 1,158 | False (`e1450`) | — | 1,194.7 | 78.95 | 80.00 | 1.381 / 1.166 | 7,280 | 0.0 | 29.97 |
| `UD-IQ4_XS` | `sp07_cc0` | 1,158 | False (`e1450`) | — | 1,195.7 | 76.35 | 75.95 | 1.094 / 0.756 | 7,280 | 0.0 | 29.97 |
| `UD-IQ4_XS` | **`sp05_lc4`** (`lookup-chain 4`) | 1,158 | False (`e1450`) | — | 1,196.0 | **86.00** | 78.05 | 1.590 / 1.100 | 7,264 | 0.0 | 29.97 |
| **IQ3_XXS** | 历史锚点 (`lp=True`) | 1,832 | True | **129.10** | — | **110.70** | **101.40** | — | 7,220 | 0.0 | — |
| `IQ3_XXS` | `sp05_cc0` (基线) | 1,832 | False (`e1450`) | 101.75 | 1,449.1 | **92.10** | 91.25 | 1.416 / 1.099 | 7,242 | 0.0 | 25.77 |
| `IQ3_XXS` | `sp06_cc0` | 1,832 | False (`e1450`) | — | 1,441.9 | 90.80 | **92.95** | 1.537 / 1.044 | 7,242 | 0.0 | 25.77 |
| `IQ3_XXS` | `sp07_cc0` | 1,832 | False (`e1450`) | — | 1,453.8 | 89.30 | 90.85 | 1.188 / 0.879 | 7,242 | 0.0 | 25.77 |
| `IQ3_XXS` | `sp06_lc4` (`lookup-chain 4`) | 1,832 | False (`e1450`) | — | 1,455.8 | 87.90 | 88.95 | 1.247 / 0.920 | 7,226 | 0.0 | 25.76 |

### Track A 裁决
1. **能否破 100+ / 120？**：**不能**。
   - 即使在未触发 `error 1450` 的历史最佳状态（`lp = True`），`UD-IQ4_XS 126K = 99.70`、`IQ3_XXS 126K = 110.70`；一旦 Windows 内存产生碎片触发 `e1450`（`lp = False`），`UD-IQ4_XS` 跌至 `76–86 tok/s`、`IQ3_XXS` 跌至 `88–92 tok/s`，稳定性远逊于 `Basalt-Ada`。
   - 提高 `--spec-min-p`（`0.6 / 0.7`）会显著拉低 `acc/win`（`0.756–1.188`），得不偿失；`--conversation-cache-mib 0` 相比 `11776` 可在 `UD-IQ4_XS` 上保住 `126K`（`83.25` vs `76.65`）并略微省内存（`29.95` vs `30.03 GiB`）；`--lookup-chain 4` 仅在 `UD-IQ4_XS` 重复遥测 `126K` 上小涨 `+2.75 tok/s`，在 `IQ3_XXS` 上反而倒退，不作为通用默认。
   - 因未超过历史 Strata 锚点，按门禁规则未触发 A3。

---

## Track B：`Basalt-Ada v0.7.3-ada.6 + STQ-2.500bpw-8GB.basalt`（`DFlash 2`）

### B0：资产与结构核查
- 下载 `florian862-art/Qwen4-35B-A3B-STQ-Basalt` 的 `Qwen4-35B-A3B-STQ-2.500bpw-8GB.basalt`（`24.68 GiB` / `26,504,945,146 B`）至 `D:\Basalt_Eval\`。
- 校验确认：**已内置 `dflash2` 段**（`convert.py --drafter ... --dry-run` 提示 `has a block drafter already`），`basalt doctor` 全绿通过；专家包采用 `STQ_P1_N46/N48/N54/N56`（STQ-Trellis PAIR1）。

### B1 & B2：横向总表（vs `GSQ-RCO-IQ3_XXS` 封版锚点）

| 模型 (`nvfp4, kvr=32768, res=450, sp=8, w=12`) | 档位 | `slots` | `hit%` | `PP (tok/s)` | `Dec (tok/s)` | `ms/win` | `sv (ms)` | `acc/win` | `VRAM` | `sh_d` | `RAM` | 精度/NIAH |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`GSQ-RCO-IQ3_XXS` (封版)** | `16K` (`direct`) | 3,795+ | — | ~2,090 | **117.95** | — | — | — | — | 0.0 | — | — |
| `STQ-2.500bpw-8GB` | `16K` (`direct`) | **4,261** | 79.50% | 2,075.6 | 117.55 | 27.01 | 24.18 | 2.311 | 7,566 | 0.0 | 11.00 | — |
| **`GSQ-RCO-IQ3_XXS` (封版)** | `126K` (`direct`) | 3,795 | 82.75% | ~2,092 | **112.40** | 27.96 | 22.41 | **2.294** | 7,570 | 0.0 | ~14.2 | — |
| `STQ-2.500bpw-8GB` | `126K` (`direct`) | **3,903–4,261** | **85.50%** | 2,059.6 | **109.60** (`-2.5%`) | **25.58** | 22.81 | **1.804** | 7,566 | 0.0 | 12.55 | — |
| **`GSQ-RCO-IQ3_XXS` (封版)** | `Code` (`direct/ram`) | 3,795+ | 85.72% | — | **106.40–111.70** | ~24.8 | ~19.2 | — | — | 0.0 | — | 全通过 |
| `STQ-2.500bpw-8GB` | `Code` (`direct`) | 3,903–4,261 | 65.68% | 69.2 | **84.60** (`-20%`) | 32.40 | 29.64 | 1.769 | 7,394 | 0.0 | 12.55 | 见下 |
| **`GSQ-RCO-IQ3_XXS` (封版)** | `256K` (`direct`) | 3,617 | 81.81% | 2,051.7 | **99.50** | 27.58 | 22.32 | 1.783 | 7,570 | 0.0 | 15.65 | `NIAH=True` |
| `STQ-2.500bpw-8GB` | `256K` (`direct`, `t=0`) | **3,697** | 72.19% | 2,006.7 | **82.70** (`-16.9%`) | 33.36 | 30.56 | 1.759 | 7,566 | 0.0 | 11.91 | `NIAH=True` |
| **`GSQ-RCO-IQ3_XXS` (封版)** | `512K` (`ram`) | 3,262 | 82.18% | 1,875.6 | **84.00** | 28.98 | 23.47 | 1.496 | 7,572 | 0.0 | 19.12 | `NIAH=True` |
| `STQ-2.500bpw-8GB` | `512K` (`ram`, `t=0`) | **3,277** | 69.62% | 1,818.9 | **71.40** (`-15.0%`) | 36.65 | 33.84 | 1.781 | 7,566 | 0.0 | 26.12 | `NIAH=True` |

### B2 精度实况与 Track B 裁决
1. **精度实况**：
   - **`256K` / `512K` NIAH（`temperature=0`）**：均 **精准命中** `OMEGA-4060-STQ25-7945HX`，`reasoning_content` 与 `content` 无乱码。
   - **代码双题（`RingQueue` & `IntervalMergeDiff`）**：逻辑方向正确（Vyukov MPMC 无锁队列 + `memory_order_acquire`/`release`；半开区间 `[start, end)` 规范化与合并），无低比特胡言乱语；但因思考链偏长（`r_len = 6,113` 和 `6,359` 字符，约 1,500+ tokens）叠加 `max_tokens = 2048` 上限，两题均在正文代码尾部被 `max_tokens` 截断。
2. **为什么没破 120、反而不如 `IQ3_XXS`？**：
   - `STQ-2.500bpw` 确实把显存热专家槽拉高到了 **`3,903–4,261`**（`126K` 命中率 `85.50%`，单窗耗时降到 `25.58 ms`），但 **2.50bpw 低比特导致的分布偏移使 `DFlash 2` 草稿接受率从 `2.294` 跌至 `1.804`（`-21.4%`）**，抵消了槽位红利；而在更依赖高命中和推理连贯性的 `Code / 256K / 512K` 档，`STQ-2.500bpw` 全面落后 `IQ3_XXS` `15%–20%`。
   - **结论**：**不值得替换 `GSQ-RCO-IQ3_XXS`**。

---

## 最终封板推荐（Windows 11 + RTX 4060 Laptop 8GB + 64GB RAM）

全面锁定 **`Basalt-Ada v0.7.3-ada.6 + RadixArk DFlash 2` + `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`** 为最终唯一主力生产引擎：
- **128K 主力档**：`--max-context 131072 --kv nvfp4 --kv-resident 32768 --vram-reserve-mib 450 --drafter dflash2 --spec 8 --pool-workers 12 --ple-io direct --prefill 4096 --release-vram-commit --conversation-cache-mib 0`（`16K = 117.95`, `126K = 112.40`, `Code = 106.40–111.70 tok/s`）
- **256K 长文档**：同上仅改 `--max-context 262144`（`PP = 2,051.7`, `Dec = 99.5`, `NIAH = True`）
- **512K 超长档**：同上改 `--max-context 524288 --ple-io ram`（`PP = 1,875.6`, `Dec = 84.0`, `NIAH = True`）
- **1M 离线档**：同上改 `--max-context 1048576 --ple-io ram`（`PP = 1,545.4`, `Dec = 69.0`, `NIAH = True`）

```json
{
  "version": 2,
  "models": [
    {
      "model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt",
      "alias": "qwen4-128k-prod",
      "gpu": 0,
      "kv": "nvfp4",
      "kv-resident": 32768,
      "max-context": 131072,
      "ple-io": "direct",
      "prefill": 4096,
      "drafter": "dflash2",
      "spec": 8,
      "pool-workers": 12,
      "vram-reserve-mib": 450,
      "release-vram-commit": true,
      "conversation-cache-mib": 0
    }
  ],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```
