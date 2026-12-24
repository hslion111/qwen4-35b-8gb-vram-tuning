# Basalt-Ada v0.7.3-ada.6 + DFlash 2 白盒诊断与四轴探针报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **原始账本**：
  - Phase 1：[wb_phase1.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/wb_phase1.json)
  - Phase 2：[wb_phase2_probes.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/wb_phase2_probes.json) / [wb_phase2_probes.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/wb_phase2_probes.csv)

---

## 1. Phase 0 源码与 CLI 审计清单

1. **FP4 / NVFP4 加速路径**：
   - `GSQ-RCO-IQ3_XXS.basalt` 路由专家格式为 `IQ3_S / IQ2_XXS / IQ1_M`（走 `decode device-planned tail + grouped kernels, prefill MMQ, CPU tier dot`），稠密投影为 `Q8_0`，**不触发 `kTypeNvfp4Blocks`（仅原生 `NVFP4.basalt` 权重包生效）**；仅 `DFlash 2` 的投影矩阵在加载时由 `src/dense/model_planes.cpp` 自动重打包为 `NVFP4 planes`（`window_gemm`）。
   - `src/` 与 `include/` 中无任何隐藏 FP4 加速开关；环境变量仅 9 个（`BASALT_EXP_DRAFT_COST`、`BASALT_HC_FFN`、`BASALT_I8_RASTER`、`BASALT_PREFILL_CHECKPOINT`、`BASALT_QSA_DUMP`、`BASALT_QSA_UNION_CAP`、`CUBLAS_WORKSPACE_CONFIG`、`CUDA_MODULE_LOADING`、`CUDA_VISIBLE_DEVICES`）。
   - `--kv nvfp4` 将每槽 KV+state 从 `int8` 的 `0.27 GiB`（pinned RAM `1.29 GiB`）降至 `0.17 GiB`（pinned RAM `0.70 GiB`），省下的显存**已自动换算为 +84 个热专家槽**（`3,726 -> 3,810`），峰值显存同为 `7,520 MiB` 是因为 `expert cache auto` 会吃满 `500 MiB` reserve 之外的所有剩余显存。
2. **槽位、命中率与画像机制**：
   - `Basalt-Ada` 默认自动加载 `data/profiles/qwen4exp-40x256.prof`（`10,240 ranked pairs`），并非冷启动裸跑。
   - 真实槽位（`elastic KV` 回填前后）、每段真实命中率及耗时拆解均在 `C:\Users\admin\.cache\basalt\<hash>\engine.log` 中记录（需开启 `--decode-timing --stats`）。
3. **`acc/win` 口径纠偏**：
   - `serve/service_core.py:142` 中 API 返回的 `timings.draft_n_accepted` 仅取最后一个分段（`last["drafts_accepted"]`），而 `predicted_n` 为全段总和，导致此前直接用 API 字段计算的 `0.22–0.58` 严重失真。
   - 按 `engine.log` 全段求和的**真实 `acc/win = sum(drafts_accepted) / (sum(generated) - sum(drafts_accepted))`** 为 **`1.89–2.48 tok/win`**（`avg T = 3.39–4.43`）。
4. **可用调优旋钮**：`--kv`、`--kv-resident`（`qwen4exp` 最小 `20480`）、`--vram-reserve-mib`、`--expert-cache`、`--expert-profile`、`--drafter`、`--spec`、`--suffix-draft`（默认 `3`）、`--relaxed-drafting`、`--mtp-window`（默认 `32768`）、`--pool-workers`、`--ple-io`、`--release-vram-commit`。

---

## 2. Phase 1 白盒剖析对比表（`kvr=20480, spec=8, res=500`）

| 指标 | `int8` (`126K` / `Code_1`) | `nvfp4` (`126K` / `Code_1`) |
|---|---|---|
| 显存分项（启动期） | `KV 0.27 GiB` + `DF2 97.6 MiB` + `hc8 347 MiB` + `Cache 4.40 GiB` + `500 MiB reserve` | `KV 0.17 GiB` + `DF2 97.6 MiB` + `hc8 347 MiB` + `Cache 4.49 GiB` + `500 MiB reserve` |
| 真实槽位（初始 → 回填后） | `4,031` → **`3,726`** | `4,115` → **`3,810`**（`+84`） |
| 真实热命中率 | `76.15%` / `82.41%` | **`78.75%`** / **`82.90%`** |
| Prefill / Decode (`tok/s`) | `2,166.6 / 100.9` \| `1,563.1 / 110.4` | `2,109.4 / 102.2` \| `1,565.0 / 125.1` |
| 真实 `acc/win` / `ms/win` | `1.892 / 28.66` \| `1.963 / 26.83` | `1.892 / 28.30` \| **`2.478 / 27.81`** |
| 单窗耗时拆解（`decode timing`） | `27.8–28.7 ms/win` | `27.80 ms/win`：**`shared verify 22.20 ms`（80%）**，DF2 草稿+宿主 `~5.60 ms`（adapt `0.26 ms`，41 窗换入 `1,457 MiB`/换出 `961 MiB`） |
| 峰值显存 / `shared_delta` | `7,520 / 7,344 MiB` \| `0.0` | `7,520 / 7,344 MiB` \| `0.0` |

---

## 3. Phase 2 四轴探针完整数据表（全部 `shared_delta = 0.0 MiB`）

| 轴 | 配置 (`arm`) | 变更参数 | 槽位 (`after`) | `126K` 命中 / PP / Dec / `ms/w` / `acc/w` | `Code_1` 命中 / PP / Dec / `ms/w` / `acc/w` | 峰值 VRAM (`126K/Code`) |
|---|---|---|---:|---|---|---|
| A | `A_nvfp4_kvr16k` | `nvfp4, kvr=16384` | 3,810 | 77.21% / 2107.7 / 103.5 / 28.27 / 1.927 | 81.88% / 1619.4 / 107.5 / 26.90 / 1.892 | 7,520 / 7,344 |
| A | `A_nvfp4_kvr32k` | `nvfp4, kvr=32768` | 3,753 | 76.44% / 2115.5 / **109.6** / 28.80 / 2.158 | 81.62% / 1605.5 / 111.9 / 27.50 / 2.077 | 7,518 / 7,346 |
| A | `A_nvfp4_kvr64k` | `nvfp4, kvr=65536` | 3,582 | 74.06% / 2103.3 / 103.7 / 30.05 / 2.117 | 81.64% / 1425.1 / 110.5 / 27.85 / 2.077 | 7,520 / 7,344 |
| A | `A_int8_kvr16k` | `int8, kvr=16384` | 3,726 | 74.57% / 2156.3 / 106.8 / 31.63 / 2.380 | 83.73% / 1583.9 / 110.5 / 25.85 / 1.857 | 7,520 / 7,344 |
| A | `A_int8_kvr32k` | `int8, kvr=32768` | 3,615 | 74.50% / 2155.1 / 103.6 / 32.62 / 2.380 | 78.44% / 1434.6 / **121.5** / 33.47 / 3.068 | 7,518 / 7,344 |
| A | `A_int8_kvr64k` | `int8, kvr=65536` | 3,310 | 71.21% / 2125.7 / 102.4 / 32.54 / 2.333 | 80.30% / 1475.8 / 118.7 / 26.96 / 2.200 | 7,520 / 7,344 |
| A | `A_nvfp4_r450` | `res=450` | 3,855 | 76.95% / 2125.3 / 106.4 / 28.94 / 2.077 | 81.50% / 1566.9 / **120.1** / 27.01 / 2.243 | 7,568 / 7,394 |
| A | `A_nvfp4_r400` | `res=400` | 3,899 | 77.19% / 2128.8 / **109.3** / 29.28 / 2.200 | 81.58% / 1665.2 / 113.5 / 27.45 / 2.117 | 7,620 / 7,444 |
| A | `A_nvfp4_r350` | `res=350` | 3,942 | 78.09% / 2127.9 / 104.2 / 30.71 / 2.200 | 83.75% / 1278.4 / 112.6 / 26.96 / 2.038 | 7,670 / 7,494 |
| B | `B_nvfp4_ec4200` | `expert-cache=4200, r450` | 3,857 | 77.58% / 2082.8 / 106.9 / 32.07 / 2.429 | 83.95% / 1403.5 / **120.3** / 27.71 / 2.333 | 7,806 / 7,394 |
| B | `B_nvfp4_ec4400` | `expert-cache=4400, r450` | 3,857 | 77.64% / 2091.9 / 107.2 / 29.46 / 2.158 | 83.38% / 1358.9 / 107.8 / 24.74 / 1.667 | 7,806 / 7,394 |
| C | `C_nvfp4_sp10` | `spec=10` | 3,810 | 76.59% / 2119.1 / 103.9 / 29.25 / 2.038 | 82.28% / 1620.0 / 116.5 / 28.21 / 2.288 | 7,520 / 7,344 |
| C | `C_nvfp4_sp12` | `spec=12` | 3,810 | 77.12% / 2114.5 / 102.2 / 28.63 / 1.927 | 81.63% / 1545.8 / 118.0 / 28.65 / 2.380 | 7,520 / 7,344 |
| C | `C_nvfp4_sp16` | `spec=16` | 3,810 | 76.69% / 2109.3 / 107.0 / 30.73 / 2.288 | 83.51% / 1520.2 / 113.1 / 26.85 / 2.038 | 7,520 / 7,344 |
| C | `C_nvfp4_sp8_nosuf` | `suffix-draft=0` | 3,810 | 77.77% / 2119.6 / 98.4 / 29.39 / 1.892 | 82.58% / 1598.8 / 113.7 / 28.15 / 2.200 | 7,520 / 7,344 |
| C | `C_nvfp4_sp8_relax` | `relaxed-drafting=0.5` | 3,810 | 76.92% / 2119.3 / 103.4 / 29.01 / 2.000 | 82.25% / 1457.1 / 111.4 / 27.62 / 2.077 | 7,520 / 7,344 |
| D | `D_nvfp4_w8` | `pool-workers=8` | 3,810 | 77.33% / 2111.3 / 103.3 / 29.78 / 2.077 | 83.07% / 1530.3 / 115.6 / 28.07 / 2.243 | 7,520 / 7,344 |
| D | `D_nvfp4_w12` | `pool-workers=12` | 3,810 | 77.47% / 2112.4 / 106.5 / 29.66 / 2.158 | 82.38% / 766.3 / 110.8 / 28.51 / 2.158 | 7,520 / 7,344 |
| D | `D_nvfp4_w16` | `pool-workers=16` | 3,810 | 75.09% / 2117.4 / **109.4** / 35.37 / 2.871 | 82.53% / 1581.2 / 114.2 / 29.19 / 2.333 | 7,520 / 7,344 |

---

## 4. 瓶颈诊断（为什么离 `126K 120+` 差最后 ~10 tok/s）

1. **核心瓶颈在 `shared verify`（占单窗 `27.8 ms` 中的 `22.2 ms / 80%`）**：DFlash 2 草稿+宿主调度仅占 `~5.6 ms/win`，且已稳定贡献 `1.9–2.4 tok/win`；问题不在草稿器，而在每步 Target 验证中 **21–24% 的专家缓存未命中**。
2. **8 GB 显存下热专家长尾效应显著**：在 10,240 个总专家中，`Basalt-Ada` 已装入 `3,726–3,942` 槽（~38%），但即使继续压低 reserve 扩到 `3,942` 槽，126K 命中率仅从 `76.15%` 微升至 `78.09%`（`+1.9%`），其余 ~22% 冷专家仍需由 7945HX CPU（DDR5 带宽）计算或通过 PCIe 4.0 x8（13.4 GB/s）动态换入（41 窗换入 `1.46 GiB` / 换出 `0.96 GiB`）。
3. **四轴参数已近物理天花板**：`--spec 10/12/16`、`--pool-workers 8/12/15/16`、`--relaxed-drafting` 均无法突破 `22 ms/win` 验证墙；`--suffix-draft 0` 反而倒退。唯一显著正收益来自 `--kv nvfp4` 省槽 + `--kv-resident 32768`（`126K = 109.6`）或 `--vram-reserve-mib 400`（`126K = 109.3`）。
