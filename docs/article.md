# 8GB 显存笔记本部署 35B 非均匀 4-bit 量化（UD-IQ4_XS）：异构带宽瓶颈分析与 256K 长上下文调优记录

> **硬件基线**：RTX 4060 Laptop (8GB) + Ryzen 9 7945HX + 64GB DDR5-5600 ｜ **模型**：Qwen4-35B-A3B (`UD-IQ4_XS`) ｜ **实测规模**：200+ 组对照

本文基于 200+ 组控制变量实验，记录了在 8GB 显存笔记本上运行 `Qwen4-35B-A3B-UD-IQ4_XS`（非均匀重要性 4-bit 量化）的异构推理调优过程，核心结论四点：

1. 切入满血 **Strata v0.2.28** 动态热专家缓存并锁定单 CCD 8 线程后，单路 Decode 从最初 `16.6 tok/s` 提升至 **128K 满窗 `61.2 tok/s`**、**256K 满窗 `57.9 tok/s`**，**32K 外挂 `Q8_0` MTP** 峰值达 **`92.1 tok/s`**；
2. 剥离结构化语料与思考链的草稿红利后，关 `<think>` 或 `5.1%` 低接受率下的真实物理底盘为 **`50.3 ~ 61.2 tok/s`**；
3. **256K** 是 8GB 显存兼顾速度与显存安全的实测上限，**512K YaRN** 会因热缓存枯竭与 WDDM 换页发生性能坍塌；
4. 在 61K 本地编程长会话与跨机网关混合负载验收中，128K 主力档 Decode P50 为 `69.1 ~ 85.7 tok/s`（代码与短步工具调用峰值可破 `100 tok/s`，`hard_bench_16` 单题最高 `104.24 tok/s`），但 64K/128K 多针检索仅召回 **7/8（87.5%）**，长上下文吞吐与可靠性需分开评估。

---

## 1. 测试平台与参考配置

| 组件 | 规格与状态 | 实测关键约束 |
| :--- | :--- | :--- |
| **CPU** | AMD Ryzen 9 7945HX（16C32T，Zen4 双 CCD，AVX-512） | 单 CCD 含 8 物理核共享 32MB L3；跨 CCD 同步存在额外延迟 |
| **系统内存** | 64GB DDR5-5600（可用 63.21 GiB） | 双通道有效带宽约 `60 ~ 65 GB/s` |
| **GPU** | RTX 4060 Laptop（8,188 MiB GDDR6） | Windows WDDM 下经验安全线约 **`7,680 MiB`**（随桌面常驻应用占用 140 ~ 680 MiB 浮动） |
| **PCIe 链路** | PCIe Gen 4 x8（满速无 ASPM 降频） | 实测 Pinned H2D 带宽为 **`13.27 GB/s`** |
| **引擎版本** | Strata v0.2.28（control `0.1.75.2` / engine `0.1.75.1`，CUDA 13） | 对照引擎：`llama.cpp b13045-330e9e899`（CUDA 13 + Zen4 AVX-512） |

---

## 2. 架构原理：8GB 显存如何扛住 35B + 256K

1. **MoE 稀疏激活与带宽屋顶线**：单步仅激活 `8/256 = 3.125%` 路由专家（~3B 活跃参数）。把高频热专家留在 `272 GB/s` GDDR6 显存里，未命中冷专家由 CPU 吃 `60 ~ 65 GB/s` DDR5 就地算完、PCIe 只传几 KB 激活向量，绕开 `13.27 GB/s` 总线瓶颈。
2. **混合注意力架构（30×GDN + 10×QSA）**：30 层线性注意力循环状态固定仅占 `63 ~ 68 MiB`，随上下文线性增长的只有 10 层全注意力；叠加 `--kv q4_0` 后，32K KV Cache 仅占 `0.19 GiB`。
3. **外置 PLE 词表（`--ple-io ram`）**：单 Token 的 `PLE gather (host)` 耗时仅 `12.8 ~ 20.4 μs`（占比 `< 0.05%`），几乎零损耗换回十几 GB 显存。

---

## 3. 四次架构演进与瓶颈排查

![速度演进路径与四道硬件瓶颈](../charts/fig1_evolution_bottlenecks.png)

1. **阶段一：官方 `.strata` 压缩包与 PCIe 带宽墙（`16.6 → 46.8 tok/s`）**：`strata-q4-lite.exe` 不支持 CPU 端算冷专家，每 Token 需经 PCIe 搬运 `455.13 MB`，理论上限被锁死在 `~29.2 tok/s`。
2. **阶段二：`llama.cpp` 绕开 PCIe 与 WDDM 换页红线（`45.5 ~ 60.3 tok/s`）**：`-ncmoe` 让 CPU 直接吃 DDR5 算冷专家，但静态按层卸载在 128K 下 GPU 仅驻留 5 层（12.5%），256K 下 Decode 降至 `21.0 tok/s`。
3. **阶段三：本地 `prepare` 进满血 `strata.exe` 与双 CCD 线程争抢**：`--expert-cache 1600 --expert-cache-per-layer` 仅占 ~2.65 GiB 显存即可拿 `65.7% ~ 73.4%` GPU 命中率；将 `--pool-workers` 从 `16` 减半至 `8` 独占单 CCD 后，Decode 从 `11.0` 跳至 `63.6 ~ 75.9 tok/s`。
4. **阶段四：外挂 `Q8_0` MTP 的显存博弈**：32K 下塞入 `mtp-rt-q8` 仍可保住 `c1600`，峰值冲上 `92.1 tok/s`；128K 下会挤占热缓存至 `1000 ~ 1200`，综合速度反而倒退，因此拆分为 32K MTP 与 128K/256K 无 MTP 两套档位。

![WDDM红线与线程MTP博弈](../charts/fig3_hardware_boundaries.png)

---

## 4. 上下文分位、512K 坍塌边界与 Think 开关

![上下文分位压测对比](../charts/fig2_context_scaling_comparison.png)

- 详细数据见：[strata-context-scaling-report.md](./strata-context-scaling-report.md)

---

## 5. 局限性与生产级验收

![生产级验收实测](../charts/fig4_production_acceptance_reality.png)

- 详细验收记录见：[production-acceptance-report.md](./production-acceptance-report.md)
- 全量原始数据与汇总表见：[../benchmarks/](../benchmarks/)
