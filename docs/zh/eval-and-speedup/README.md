# Qwen4-35B-A3B 8GB 笔记本：全过程调优归档与可复用评测套件（2026-12-07 ~ 2026-12-19）

本目录收录自 `llm_eval_and_speedup` 合并入仓的完整过程文档、原始数据与可复用四域基准套件，完整覆盖 **Qwen4-35B-A3B（RTX 4060 Laptop 8GB）** 从初始调优（v1.0–v1.65）到 **2026-12-19 Strata 0.1.84 三电源模式（节能 / 性能 / 增强，16K–1M）** 的全部实测留痕。

- **历史汇总仓库（subtree）**：[`references/qwen4-35b-8gb-vram-tuning/`](../../../../../../README.md)（v1.0–v1.65 精编版）
- **原始数据目录**：[`benchmarks/raw/eval-and-speedup/`](../../../benchmarks/raw/eval-and-speedup/)（59 份 JSON / CSV / 压测脚本）
- **可复用评测套件**：[`benchmarks/suites/`](../../../benchmarks/suites/README.md)（Math / Text / Coding / Agent 四域 208 题，`Simple 4×500K` + `Complex 4×1M` + `HumanEval` / `MBPP`）

---

## 阶段演进与 26 份过程报告索引

### 阶段 A：UD-IQ4_XS 基线、生产验收与 Strata 0.1.79 深度调优（2026-12-07 ~ 12-16）
- [`Qwen4-35B-A3B-Strata优化调研与实测报告-20261207.md`](./reports/Qwen4-35B-A3B-Strata优化调研与实测报告-20261207.md)
- [`Qwen4-35B-A3B-IQ4_XS-1M-Tokens压测与速度报告-20261208.md`](./reports/Qwen4-35B-A3B-IQ4_XS-1M-Tokens压测与速度报告-20261208.md)
- [`Qwen4-35B-A3B-IQ4_XS-全档位单路与并发压测报告-20261208.md`](./reports/Qwen4-35B-A3B-IQ4_XS-全档位单路与并发压测报告-20261208.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata上下文分位压测报告-20261208.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata上下文分位压测报告-20261208.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata生产级验收全量报告-20261208.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata生产级验收全量报告-20261208.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata系统级优化与Stage2缓存补丁全量实测报告-20261215.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata系统级优化与Stage2缓存补丁全量实测报告-20261215.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata0.1.79零代码无损提速与高Spec探针实测报告-20261216.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata0.1.79零代码无损提速与高Spec探针实测报告-20261216.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata0.1.79三大原生杠杆B1_B2_B3实测报告-20261216.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata0.1.79三大原生杠杆B1_B2_B3实测报告-20261216.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata--spec-prefix-p微补丁实测与独立验收报告-20261216.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata--spec-prefix-p微补丁实测与独立验收报告-20261216.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata0.1.79底层硬件余量摸底与最终封版报告-20261216.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata0.1.79底层硬件余量摸底与最终封版报告-20261216.md)
- [`Qwen4-35B-A3B-IQ4_XS-Strata0.1.79_256K与512K超长上下文调优与NIAH实测报告-20261216.md`](./reports/Qwen4-35B-A3B-IQ4_XS-Strata0.1.79_256K与512K超长上下文调优与NIAH实测报告-20261216.md)

### 阶段 B：GSQ-RCO-IQ3_XXS 冲刺与 Strata 0.1.79 收官（2026-12-16）
- [`Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS全档位实测与代码智商验收报告-20261216.md`](./reports/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS全档位实测与代码智商验收报告-20261216.md)
- [`Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS_Tier1与Tier2_SIMD冲刺实测与终审报告-20261216.md`](./reports/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS_Tier1与Tier2_SIMD冲刺实测与终审报告-20261216.md)
- [`Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-Strata0.1.79收官终审报告-20261216.md`](./reports/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-Strata0.1.79收官终审报告-20261216.md)

### 阶段 C：Basalt-Ada v0.7.3-ada.6 跨引擎对决、1M NIAH 与 STQ 双轨（2026-12-17）
- [`Basalt-Ada-v0.7.3-ada.6-vs-Strata0.1.79跨引擎实测报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6-vs-Strata0.1.79跨引擎实测报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6-DFlash2终局对决报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6-DFlash2终局对决报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6白盒诊断与四轴探针报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6白盒诊断与四轴探针报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6最终收口定型报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6最终收口定型报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6调度内耗治理与异常排雷报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6调度内耗治理与异常排雷报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6-UD-IQ4_XS对比GSQ-RCO-IQ3_XXS报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6-UD-IQ4_XS对比GSQ-RCO-IQ3_XXS报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6有损路由实测与质量验收报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6有损路由实测与质量验收报告-20261217.md)
- [`Basalt-Ada-v0.7.3-ada.6-1M上下文实测与NIAH报告-20261217.md`](./reports/Basalt-Ada-v0.7.3-ada.6-1M上下文实测与NIAH报告-20261217.md)
- [`Strata收尾与Basalt-STQ2.5bpw双轨评测报告-20261217.md`](./reports/Strata收尾与Basalt-STQ2.5bpw双轨评测报告-20261217.md)

### 阶段 D：Strata 0.1.84 三电源模式 16K–1M 续篇（2026-12-19，v1.65 之后增量）
- [`Strata0.1.84性能模式16K-1M双权重实测报告-20261219.md`](./reports/Strata0.1.84性能模式16K-1M双权重实测报告-20261219.md)
- [`Strata0.1.84性能模式vs增强模式16K-1M双权重对比报告-20261219.md`](./reports/Strata0.1.84性能模式vs增强模式16K-1M双权重对比报告-20261219.md)
- [`Strata0.1.84三电源模式节能-性能-增强16K-1M全档对比报告-20261219.md`](./reports/Strata0.1.84三电源模式节能-性能-增强16K-1M全档对比报告-20261219.md)

<sub>注：所有报告、脚本与题库中的内网 Tailscale IP 均已脱敏为占位符（`<TAILSCALE_HOST_*>`）。</sub>
