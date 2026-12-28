# Ling-3.0-tiny (7.9B-A1B) 8GB RTX 4060 Laptop 全栈实测汇总

> **硬件平台**：RTX 4060 Laptop 8GB（`8,188 MiB`，WDDM 红线 `7,680 MiB`）+ Ryzen 9 7945HX (16C32T) + 64GB DDR5-5600（Windows 11 + WSL2 Debian）  
> **模型架构**：`inclusionAI/Ling-3.0-tiny`（`bailingmoe3`，24 层 = 18 层 KDA + 6 层 MLA，128-choose-8 MoE + 1 共享专家，原生 128K 上下文）

---

## 核心成绩速览

| 方案 / 引擎 | 权重与状态精度 | 并发 / 上下文 | 实测 Decode 吞吐 | 峰值显存 (距 `7,680` 余量) | 质量门禁 / 关键结论 |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Windows `llama.cpp`** (`b13045`, `-bs`) | `Q4_K_M` · `f16` KV | 单路 `4K / 32K / 128K` | **`197.8–200.3`** / `166.8` / **`113.5 tok/s`** | `5,749 MiB` (`+1,931 MiB`) | 120K 双针 NIAH / Code / JSON **100% PASS** |
| **Windows `llama.cpp`** (`b13045`, `-bs`) | `Q4_K_M` · `f16` KV | 并发 `np=16` (`2K/4K`) / `np=64` (`512`) | `815.6` / `796.1` / **`1,353.9 tok/s`** (`batched B=80`: `1,626.7`) | `5,409–6,712 MiB` (`+968+`) | `-bs --threads-http 16` 提速 `+8.3%~+10.9%` 且 `temp=0` 逐字一致 |
| **Windows `llama.cpp`** (`b13045`, 深层卸载) | `Q8_0` · `f16` KV | 单路 `32K (4L)` / `128K (6L)` | **`105.6`** / **`74.7 tok/s`** | `7,143` / `7,275 MiB` (`+405~537`) | 120K 双针 / Code / JSON **100% PASS**；`bench633` 与 Q4 仅差 2 题 |
| **WSL2 `SGLang 1.0.1`**（高并发安全甜点） | `int4` · **`fp16` KDA** · `bf16` KV | 并发 `B=64` / `B=80`（含 60s 恒定饱和） | `sum`: `2,265.5` / **`2,373.4`**；`srv_med`: **`2,658–2,697 tok/s`** | `7,380` / `7,631 MiB` (`+49~300`) | 60s 恒定饱和稳态 `1,894.8–2,048.0 tok/s`，抗桌面显存波动 |
| **WSL2 `SGLang 1.0.1`**（并发天花板） | `int4` · **`fp16` KDA** · **`fp8_e4m3` KV** | 并发 **`B=96`**（一次性 & 60s 恒定饱和） | `agg_wall`: **`2,115.4`** / 流式稳态 **`2,068.8`** / `srv_med`: **`3,037.4 tok/s`** | `7,673–7,676 MiB` (`+4~7`) | **8GB 笔记本端到端墙钟突破 `2,000+ tok/s`！** |
| **WSL2 `SGLang` + `DFLASH`**（单路极速） | `int4` + `UBTree` 5L 骨架 · `ReplaySSM-spec` | 单路 `bs=1`（数学 CoT / 代码） | 数学 **`500.6–503.7 tok/s`** (`3.68×` AR) / 代码 **`244.8–249.4 tok/s`** | `7,332–7,556 MiB` (`+124~348`) | `fp8_e4m3` KV 支持 `16K`；`greedy_zh` 逐字节一致 |

---

## 报告与原始数据索引

- **详细专题报告（`docs/zh/ling3-tiny/`）**：
  1. [01_ablation_report.md](./01_ablation_report.md) — Q4 & Q8 张量剖析、KV 精度消融（证伪 MLA `q8_0/q4_0` KV 与 `ngram-simple`）、深层优先卸载与 120K 质量门禁
  2. [02_concurrency_and_bench633_report.md](./02_concurrency_and_bench633_report.md) — 5 轮自动实验：Q4 并发曲线与 $E(N)$ 校准、`bench633` 125 题 Q4 vs Q8 同题对照、Best-of-4 与 `llama-batched-bench` Profiling
  3. [03_backend_sampling_and_16k_report.md](./03_backend_sampling_and_16k_report.md) — `llama-server -bs --threads-http 16` A/B 提速与 `gpqa_diamond` / `logi_qa` `max_tokens=16384` 无截断补测（两项双涨 `+35 pp`）
  4. [04_sglang_2k_and_ubtree_report.md](./04_sglang_2k_and_ubtree_report.md) — Windows `B=80` 满显存摸底 + WSL2 `SGLang 1.0.1` `fp16` KDA 冲 `2,000+ tok/s` 与 `UBTree/DFLASH` 单路 `500+ tok/s`
  5. [05_ceiling_push_report.md](./05_ceiling_push_report.md) — 三轮极限榨干终局报告：60s 恒定饱和并发机理、`asahi/ubtree` 在 `sm_89` 的三层 FA3+MLA 硬阻塞实证、`draft CUDA Graph` 解锁与 `greedy_zh` A/B 根因定位、收紧 KV `bs=[1,2,4]` 倒挂检验及四象限总表
- **脱敏启动脚本（`scripts/ling3-tiny/`）**：[`start-ling3-tiny-q4-128k.bat`](../../../scripts/ling3-tiny/start-ling3-tiny-q4-128k.bat)、[`start-ling3-tiny-q4-batch.bat`](../../../scripts/ling3-tiny/start-ling3-tiny-q4-batch.bat)、[`start-ling3-tiny-q8-32k.bat`](../../../scripts/ling3-tiny/start-ling3-tiny-q8-32k.bat)、[`start-ling3-tiny-q8-128k.bat`](../../../scripts/ling3-tiny/start-ling3-tiny-q8-128k.bat)、[`start-ling3-tiny-sglang-c80.sh`](../../../scripts/ling3-tiny/start-ling3-tiny-sglang-c80.sh)、[`start-ling3-tiny-sglang-dflash-bs1.sh`](../../../scripts/ling3-tiny/start-ling3-tiny-sglang-dflash-bs1.sh)
- **原始 CSV / JSON 数据（`benchmarks/raw/ling3-tiny/`）**：共 15 份原样保留的实测 CSV 与 JSON 门禁文件（含极限冲刺 Round 1–3 全量数据）。
