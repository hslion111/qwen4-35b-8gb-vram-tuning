# Basalt-Ada v0.7.3-ada.6 有损路由实测与质量验收报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **模型**：`D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`（含 `DFlash 2`）
- **原始账本**：[basalt_lossy_routing.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_lossy_routing.json) / [basalt_lossy_routing.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_lossy_routing.csv)

---

## 1. Phase 0 源码审计清单

1. **`--route-tail-skip [R]`**（`src/kernels/cuda/route_tail_skip.cu` + `src/model/route_flags.cpp`）：
   - 取值范围：`1..k-1`（`Qwen4-35B-A3B` 为 `top_k = 8`，即 `1..7`；裸参数默认 `k - 1 = 7`）。
   - **仅作用于冷专家**：核函数同时校验 `!held.held(e)`（未驻留显存）与权重排名 `>= R`；命中双条件的末尾冷专家直接置 `ids[tid] = -1, w[tid] = 0.0f`。
   - **不做重归一化**：剩余专家权重保持原值，不进行重新归一化。
2. **`--route-prior [LAMBDA]`**（`src/model/route_flags.cpp`）：
   - 取值范围：`(0, 16]` 浮点偏置；在 top-k 选择前对驻留显存的专家 logit 叠加 `+LAMBDA`（保留 top-k 选择后的自然归一化）。

---

## 2. Phase 1 梯度对比表（`nvfp4, kvr=32768, res=450, sp=8, w=12, direct`，全部 `shared_delta = 0.0 MiB`）

| 组别 | 参数 | 档位 (`126K` / `Code` 均值) | 命中率 | PP / Dec (`tok/s`) | 相对 `112.40` 涨幅 | `ms/win` | `sv ms` | 真实 `acc/win` (`vs 2.294`) | 峰值 VRAM (`MiB`) |
|---|---|---|---:|---|---:|---:|---:|---|---|
| **无损锚点** | 无 | `126K` / `Code (ram)` | 82.8% / 85.7% | 2,094 / **112.40** \| 1,579 / **106.40** | 锚点 | 27.96 / 24.96 | 22.41 / 19.33 | **2.294** / 1.732 | 7,570 / 7,394 |
| `ts7` | `--route-tail-skip 7` | `126K` | 84.95% | 2,081.3 / **103.10** | **`-8.27%`** | 27.55 | 21.76 | **1.910 (`-16.7%` 熔断)** | 7,570 |
| `ts7` | `--route-tail-skip 7` | `Code` | 87.56% | 1,004.4 / **109.30** | — | 26.58 | 20.88 | 1.980 | 7,394 |
| `rp025` | `--route-prior 0.25` | `126K` | 83.13% | 2,073.4 / **100.80** | **`-10.32%`** | 30.23 | 24.43 | 2.178 (`-5.1%`) | 7,570 |
| `rp025` | `--route-prior 0.25` | `Code` | 86.96% | 1,062.3 / **100.00** | — | 25.61 | 19.89 | 1.610 | 7,394 |
| `rp050` | `--route-prior 0.50` | `126K` | 83.05% | 2,075.2 / **99.30** | **`-11.65%`** | 29.05 | 23.21 | 2.022 (`-11.9%`) | 7,570 |
| `rp050` | `--route-prior 0.50` | `Code` | 86.67% | 971.4 / **98.65** | — | 26.15 | 20.41 | 1.693 | 7,394 |

- **原因分析**：`--route-tail-skip 7` 虽将 `126K` `sv ms` 微压 `0.65 ms`（`22.41 -> 21.76 ms`），但因不做权重重归一化、目标分布发生偏移，导致 `DFlash 2` 草稿接受率直接跌至 `acc/win = 1.910`（触发 `> 15%` 早停熔断），端到端反退 `-8.27%`；`--route-prior 0.25/0.50` 同样因分布偏移导致 `126K` 倒退 `-10.3% ~ -11.7%`。

---

## 3. Phase 2 质量验收与最终裁决

- **`rp025` / `rp050` 验收实况**：
  - **代码题**：`RingQueue`（`rp025: 104.5 tok/s, c=2101, r=4109`；`rp050: 104.2 tok/s, c=2101, r=4109`）与 `IntervalMergeDiff`（`rp025: 110.4 tok/s, c=1969, r=4189`；`rp050: 109.3 tok/s, c=1969, r=4189`）均完整给出 MPMC `sequence` + `alignas(64)` 与 `start >= end` 半开区间处理，语法与边界逻辑正常。
  - **长文 NIAH（`temp=0`）**：`rp025` `250K = 79.0 tok/s`（`NIAH=True`）、`500K = 81.4 tok/s`（`NIAH=True`）；`rp050` `250K = 81.3 tok/s`（`NIAH=True`）、`500K = 71.1 tok/s`（`NIAH=True`）。
- **最终裁决**：**全部有损路由开关均不可用（负优化），不予启用**。
  - 没有任何有损路由档位能突破 `120+ tok/s`，反而全数低于无损封版锚点（`112.40 tok/s`），因为省下的单窗验证毫秒数被 `DFlash 2` 接受率下跌完全反噬。
  - **生产配置继续锁定无损封版方案**（`nvfp4, kv-resident=32768, vram-reserve-mib=450, spec=8, pool-workers=12`，不加 `--route-tail-skip` / `--route-prior`）。
