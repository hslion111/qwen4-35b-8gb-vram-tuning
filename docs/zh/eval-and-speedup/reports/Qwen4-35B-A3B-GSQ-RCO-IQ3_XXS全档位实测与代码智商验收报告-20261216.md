# Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS × Strata 0.1.79 全档位实测与代码智商验收报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，RTX 4060 Laptop 8,188 MiB / Ryzen 9 7945HX / 63.21 GiB RAM，MSHybrid + 2MB 大页）
- **电源状态**：`Performance`（GUID `27fa6203-3987-4dcc-918d-74859d549ec`，无降频锁功耗）
- **隔离资产路径**：`D:\AI_Models\strata_prepared_iq3xxs`（硬链复用 `UD-IQ4_XS` 41 GB PLE 分片 2，复用 `profile_real.bin` 与 `mtp-rt-1207`）
- **测试日期**：2026-12-16
- **本地原始数据账本**：
  - Phase 1 明细：[iq3xxs_p1_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/iq3xxs_p1_summary-20261216.csv)、[iq3xxs_p1_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/iq3xxs_p1_summary-20261216.json)
  - Phase 2 明细：[iq3xxs_p2_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/iq3xxs_p2_summary-20261216.json)
  - Phase 3 代码智商对照：[iq3xxs_p3_code_iq-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/iq3xxs_p3_code_iq-20261216.json)

---

## 第一部分：Phase 0 — 混合量化张量分布与 SIMD / CUDA 内核覆盖核查

`Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf` 共含 40 层 × 3 = **120 个路由专家张量**（`ffn_{gate,up,down}_exps`）：

| 量化类型 | 张量数 (gate/up/down) | 占比 | CPU `dot_avx512.cpp` 覆盖 | CUDA `moe_fp8_mxf_tc.cu` 覆盖 |
| :--- | :---: | :---: | :--- | :--- |
| `IQ3_S` | `66` (`18/18/30`) | **55.0%** | ZMM (`ENTRY_ZMM`)，无 `_x4` | 支持 (`T_IQ3_S`) |
| `IQ3_XXS` | `10` (`3/3/4`) | **8.3%** | ZMM + `_x4` | 支持 (`T_IQ3_XXS`) |
| `Q4_K` | `3` (`1/1/1`) | **2.5%** | ZMM + `_x4` | 支持 |
| `IQ2_S` | `22` (`9/9/4`) | **18.3%** | **无 AVX-512/AVX2 -> 落入 `dot_generic.cpp` (`Isa::Scalar`)** | 支持 (`T_IQ2_S`) |
| `IQ2_XXS` | `11` (`5/5/1`) | **9.2%** | **无 AVX-512/AVX2 -> 落入 `dot_generic.cpp` (`Isa::Scalar`)** | — |
| `IQ2_XS` | `9` (`4/4/1`) | **7.5%** | **无 AVX-512/AVX2 -> 落入 `dot_generic.cpp` (`Isa::Scalar`)** | — |
| `IQ1_M` | `2` (`1/1/0`) | **1.7%** | **无 AVX-512/AVX2 -> 落入 `dot_generic.cpp` (`Isa::Scalar`)** | — |

- **结论**：虽然 **36.7%**（`44/120`）的路由专家张量在 CPU 侧回退至 `dot_generic.cpp` 标量路径，但因为单专家体积大幅缩小，显存热专家槽位从 `1,222` 暴增至 **`1,832` 槽**（命中率由 `69%` 跃升至 **`78%–82%`**），冷专家 Miss 次数大幅下降，净收益依然极其显著。

---

## 第二部分：全档位横向对比总表（`GSQ-RCO-IQ3_XXS` vs `UD-IQ4_XS`）

| 组别 | 上下文 | 槽位数 | Prefill (tok/s) | Decode (tok/s) | ms/win | acc/win | 命中率 | 峰值显存 / 共享增量 | 相对 `UD-IQ4_XS` 涨幅 | NIAH |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`UD-IQ4_XS` 基线 (128K)** | `128K` | `1,222` | `~1,600` (`16K/126K`) | `107.60` / `99.70` / `90.35` | `23.34`/`24.81`/`21.41` | `1.51`/`1.47`/`0.93` | `66–71%` | `7,354` / `0.0` | `—` | — |
| **`IQ3_XXS` Base (`f20 sp3`)** | `128K` | `1,832` | `1634.8` / `1653.2` / `1307.5` | `117.25` / `107.00` / `97.95` | `20.70`/`21.59`/`19.19` | `1.43`/`1.31`/`0.88` | `75.5–77.2%` | `7,208` / `0.0` | `+8.97%` / `+7.32%` / `+8.41%` | — |
| **`IQ3_XXS` (`f15 sp3`)** | `128K` | `1,832` | `—` / `1640.5` / `1296.2` | `—` / `105.00` / `99.65` | `—`/`22.44`/`20.09` | `—`/`1.35`/`1.00` | `73.7–75.5%` | `7,208` / `0.0` | `—` / `+5.32%` / `+10.29%` | — |
| **`IQ3_XXS` (`f25 sp3`)** | `128K` | `1,832` | `—` / `1659.8` / `1340.1` | `—` / `108.60` / **`99.95`** | `—`/`21.74`/`19.58` | `—`/`1.36`/`0.95` | `78.9–80.2%` | `7,208` / `0.0` | `—` / `+8.93%` / **`+10.63%`** | — |
| **`IQ3_XXS` (`f25 sp4`, 最优)** | `128K` | **`1,832`** | `1658.0` / `1636.2` / `1291.5` | **`119.95`** / **`110.70`** / `99.45` | `23.06`/`23.74`/`20.57` | `1.77`/`1.63`/`1.04` | `78.9–81.6%` | `7,220` / `0.0` | **`+11.48%`** / **`+11.03%`** / `+10.07%` | — |
| `UD-IQ4_XS` 基线 (256K) | `256K` | `574` | `983.4` | `74.4–78.9` | `26.06–26.87` | `0.94–1.12` | `50.6%` | `7,296` / `0.0` | `—` | `True` |
| **`IQ3_XXS` 256K (`kvr64k`)** | `256K` | **`1,832`** | **`1,513.0`** (`166.3s`) | **`85.7`** | `26.50` | `1.271` | `75.5%` | `6,990` / `0.0` | **`+8.6%～+15.2%`** (`PP +53.9%`) | **`True`** |
| `UD-IQ4_XS` 基线 (512K) | `512K` | `1,095` | `1,040.3` (`494.3s`) | `73.4` | `30.41` | `1.232` | `61.8%` | `7,314` / `0.0` | `—` | `True` |
| **`IQ3_XXS` 512K (`kvr64k`)** | `512K` | **`1,773`** | **`1,294.2`** (`397.3s`) | **`82.0`** | `27.44` | `1.250` | `76.4%` | `7,314` / `0.0` | **`+11.72%`** (`PP +24.4%`) | **`True`** |

*(注：`16K / 126K / Code` 为 `req0/req1` 与 `Code_1/Code_2` 均值；测毕远端全部 `strata` 进程已关闭，GPU 空载回到 `0 MiB`。)*

---

## 第三部分：Phase 3 代码智商抽检结论与最终拍板

1. **代码智商抽检对照（`temp=0`，`max_tokens=1536`）**：
   - **`IQ1_LongCtx_Bug`（长上下文 C++ `RingQueue` 定位）**：`GSQ-RCO-IQ3_XXS` 与 `UD-IQ4_XS` 均准确揪出 `pop` 中非 2 的幂 `& (cap - 1)` 掩码死循环（给出 `cap=5` 反例）、`cap - 1` 实际容量、`cap == 0` 越界与缺失头文件；`IQ3_XXS` 甚至在 `1536` tok 内输出了更完整的修复代码块。
   - **`IQ2_MultiFile_Refactor`（多类 Python TTL+LRU 重构）**：`GSQ-RCO-IQ3_XXS` 结构清晰（`OrderedDict` + `threading.RLock` + `time.monotonic()`），无 API 编造或复读崩塌（而 `UD-IQ4_XS` 出现了 `def ____init__` 四下划线小笔误）。
   - **`IQ3_Boundary_Algo`（边界条件区间合并与差集）**：`GSQ-RCO-IQ3_XXS` 准确处理 `s < e` 过滤与 `start <= merged[-1][1]` 相邻区间合并。
   - **智商结论**：在抽检的三类代码任务上，**`GSQ-RCO-IQ3_XXS` 未见明显智商退化、幻觉或逻辑崩塌**。

2. **最终拍板建议**：
   - **建议主力生产切换至 `GSQ-RCO-IQ3_XXS`**（尽管 `126K` 停在 **`110.70 tok/s`（`req1 = 111.8`）**、未达到 `115–120+` 预期，因为 36.7% 专家张量无 AVX-512 内核导致冷路径无法吃满 Zen 4 算力，但三线仍稳定比 `UD-IQ4_XS` 快 **+10%～+11.5%**，且 256K/512K 配合 `--kv-resident 65536` 分别达到 **85.7** 和 **82.0 tok/s** 并 100% 通过 NIAH）。
   - **最终三档推荐启动参数**（均基于官方 `0.1.79` + `mtp-rt-1207` + `--kv q4_0 --pool-workers 15` + 2MB 大页）：
     - **128K 主力档**：`--max-context 131072 --vram-reserve-mib 200 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5`（`16K 119.95 / 126K 110.70 / Code 99.45`）
     - **256K 超长档**：`--max-context 262144 --kv-resident 65536 --vram-reserve-mib 250 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5`（`85.7 tok/s`，`TTFT 166.3s`）
     - **512K 极限档**：`--max-context 524288 --kv-resident 65536 --vram-reserve-mib 250 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5`（`82.0 tok/s`，`TTFT 397.3s`）
