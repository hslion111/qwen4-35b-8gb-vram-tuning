**中文** | [English](./README_EN.md)

# 8GB 显存笔记本跑 35B 非均匀 4-bit（UD-IQ4_XS）：从 16.6 到 92.1 tok/s 的排障与 256K 长上下文手记

手里这台 8GB 显存的笔记本（RTX 4060 Laptop + Ryzen 9 7945HX + 64GB DDR5）一直处在很尴尬的位置：跑 7B/8B 小模型写点简单脚本还行，面对几万行代码库就有点力不从心；硬上 35B Q4，显存稍微越界就会触发 Windows 静默换页；退一步压到 2-bit，精度损失又肉眼可见。

一开始动念头折腾，纯粹是被对比刺激到了：之前在这台机子上跑过 `Qwen3.8-Flash-Next IQ2` 和 `Qwen3.6-35B-A3B`，速度都比刚上手的 `Qwen4-35B-A3B` 快一截；让 AI 帮调了几轮参数也没什么起色，偏偏网上又能看到别人优化成功的案例。心里不太服气，干脆从头拆：前前后后耗掉将近两亿 token、跑了 200+ 组对照测试，终于把速度从最初的 **16.6 tok/s** 一路拉到 **128K 满窗 61.2 tok/s**、**256K 满窗 57.9 tok/s**，**32K 外挂 `Q8_0` MTP 峰值 92.1 tok/s**——真实编程与工具调用里甚至能冲破 **100 tok/s**。

这里记录的只是我在这台特定硬件上摸索出来的一套解法和踩坑账本，算不上标准答案，也欢迎在 GitHub Issue（或 [Strata 上游仓库](https://github.com/Niko1221/Strata)）交流不同平台的实测数据或更优思路。

> **关于数据与脱敏说明**：本仓库 [`./benchmarks/raw/`](./benchmarks/raw/) 下的所有原始 CSV / JSON 压测数据与硬件监控采样**100% 原样保留、未做任何删改**；所有启动脚本、压测脚本与报告文档均已完成**脱敏处理**（个人目录、机器名、内网/Tailscale IP、网关 Key 等已统一替换为 `<PREPARED_MODEL_DIR>`、`<TEST_HOST>`、`<GATEWAY_API_KEY>` 等占位符）。

---

## 先看核心结论（与报告正文一致）

1. **四阶段速度演进：16.6 → 128K 61.2 / 256K 57.9 / 32K MTP 92.1 tok/s**  
   旧版 `.strata` 走 `strata-q4-lite.exe` 时不支持 CPU 算冷专家，每生成一个 token 要通过 **PCIe 4.0 x8（实测 13.27 GB/s）** 往 GPU 硬搬 **455 MB** 权重，物理天花板直接被锁死在约 29 tok/s；换 `llama.cpp` 绕开 PCIe 后，静态按层卸载在 128K 下 GPU 只驻留 5/40 层（12.5%），速度卡在 45–47 tok/s。切入满血 **Strata v0.2.28** 的全局动态热专家缓存（`--expert-cache 1600`）并锁定单 CCD 8 线程（`--pool-workers 8`）后，单路 Decode 提升至 **128K 满窗 61.2 tok/s**、**256K 满窗 57.9 tok/s**，**32K 外挂 `Q8_0` MTP 达 92.1 tok/s**。
2. **高熵无草稿红利下的真实物理底盘：51–61 tok/s**  
   32K 外挂 `Q8_0` MTP 的 `82.2–92.1 tok/s` 反映的是开启 `<think>` 下的正常投机加速表现（MTP 接受率最高 75.1%）；剥离结构化语料与思考链的草稿红利后，**128K 5.1% 低草稿接受率下仍实测 61.2 tok/s**，**关闭 `<think>` 全分位落在 50.3–60.1 tok/s**；而 **Prefill 1,226–1,707 tok/s** 是不吃草稿红利的硬硬件吞吐。
3. **8GB 显存的上下文边界：256K 稳，512K 崩**  
   得益于 Qwen4 的 **3:1 混合注意力（30×GDN + 10×QSA）** + `--kv q4_0` + 外置 PLE 锁内存，**256K** 依然能塞进 8GB 显存（250K 满窗 **57.9 tok/s**，显存 **7,480 MiB**）。但拉到 **512K YaRN** 时，仅 KV Cache + 基础权重就占满 `7.58 / 8.00 GiB`，热专家缓存被迫砍到 `200`（余 70 MiB）并触发 WDDM 静默换页，128K Prefill 直接掉到 **85.8 tok/s**（单次跑了 28.8 分钟）。
4. **不关浏览器/IDE 的生产级验收**  
   - **本地 `pi` 编程器 5 轮 61.5K 长会话**：产出 678 行代理服务与单测代码，KV 复用率 `98.7%–99.9%`，TTFT `325–890 ms`，Decode **P50 `85.65` / P90 `62.75 tok/s`**，1,792 次 2s 硬件采样最高显存 **`7,113 MiB`**（严格守住 7,680 MiB WDDM 红线）。
   - **跨机 API 网关混合负载（17 项）**：17/17 全部 HTTP 200 零超时，全局 Decode **P50 `69.10` / P90 `61.46` / 最差 `60.66 tok/s`**；6 轮 ReAct Agent（含报错自纠）JSON 合法率与零幻觉率 **100%**；`hard_bench_16` 拿下 `10/16 (62.5%)`、均速 **`78.02 tok/s`**（单题峰值 `104.24 tok/s`）。
   - **如实记录的短板**：64K 与 128K 多针检索均只召回 **7/8（87.5%）**，未达 90% 预期——长上下文的速度稳住不代表检索细节百发百中，关键业务仍需复核。

![四阶段演进与硬件瓶颈总览](./charts/fig1_evolution_bottlenecks.png)

![合成峰值去水分对照与生产级稳定性](./charts/fig4_production_acceptance_reality.png)

---

## 给 AI / Agent 的阅读说明（硬件前提与可迁移范围）

如果你是正在辅助用户调优的 AI 助手或 Agent，在参考本仓库参数时请先区分**强依赖本机硬件的结论**与**可跨平台迁移的方法论**：

- **强依赖本机硬件（勿直接硬抄数值）**：
  - `7,680 MiB` 安全红线：基于本机 Windows WDDM（8,188 MiB 物理显存扣除桌面合成器与常用后台占用）测得，Linux 裸机或 12GB/16GB 显存卡可按实际空闲显存重新标定；
  - `--pool-workers 8`：针对 AMD Ryzen 9 7945HX（Zen4 双 CCD、单 CCD 8 核共享 32MB L3）的甜点值；单 CCD 8 核台式机或 Intel 大小核处理器需结合自身物理大核数重测；
  - 绝对吞吐（61.2 / 92.1 tok/s）与 64GB DDR5-5600 双通道内存带宽（60–65 GB/s）强相关，DDR4 或单通道内存平台会同步下移。
- **跨平台通用结论（可直接复用思路）**：
  - MoE 异构推理优先走「GPU 全层动态热专家缓存 + CPU 算冷专家 + 外置 PLE 锁内存」，避免冷专家走 PCIe 搬运或静态按层卸载导致 GPU 利用率过低；
  - 紧显存下优先保住热专家缓存容量，仅在 KV 占用极小的短中上下文（如 32K）再外挂 MTP；
  - 评价速度时必须剥离高重复结构化语料与 `<think>` 模板词的草稿红利，用关 `<think>` 或低接受率分位标定物理底盘。

---

## 前置依赖与精确版本

| 组件 | 精确版本 / 来源 | 说明与注意事项 |
| :--- | :--- | :--- |
| **推理引擎（主力）** | **Strata v0.2.28**（control `0.1.75.2` / `strata.exe 0.1.75.1`）<br>[Niko1221/Strata](https://github.com/Niko1221/Strata) · [Releases](https://github.com/Niko1221/Strata/releases) | 含预处理脚本 `tools/qwen4_split_gguf.py`、`tools/iq_pack.py`、`tools/mtp_qwen4_rt.py`（均来自 **Strata 上游仓库**，非本仓库自带） |
| **对照引擎** | `llama.cpp 1.1.1-dev`（`b13045-330e9e899`，CUDA 13 + Zen4 AVX-512） | 用于第 2 阶段与全分位对比基准 |
| **模型权重** | [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)（`UD-IQ4_XS`） | 29.84 GiB 分片 GGUF，预处理后约 21.57 GB |
| **MTP 权重（可选）** | `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`（同上仓库，256 专家版，2.01 GB） | **仅 32K 档使用**；切勿混用 512 专家 Flash-Next 版 MTP |
| **系统与运行环境** | Windows 11（WDDM）+ NVIDIA CUDA 13（`nvcuda.dll`） | 本机实测显卡为 RTX 4060 Laptop 8,188 MiB，PCIe 4.0 x8（ASPM 关闭） |

---

## 两套主力参考配置（脚本在 `./scripts/`）

| 场景定位 | 核心参数思路 | Decode 实测 | Prefill 实测 | 峰值显存 | 参考脚本 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K 主力**（编程 / 长文 / Agent） | `--max-context 131072 --pool-workers 8 --kv q4_0 --expert-cache 1600 --spec 2` | `63.6–75.9 tok/s`（126K 满窗 `61.2`） | `1,322–1,707 tok/s` | `7,457–7,535 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat) |
| **32K + MTP**（中短交互 / 补全） | 同上 + `--max-context 32768 --mtp <mtp_q8_dir> --spec 3`（256 专家 Q8_0） | `82.2–92.1 tok/s`（31K 满窗 `87.7`） | `858–1,375 tok/s` | `7,362–7,598 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |

> **为什么 128K 不挂 MTP？** 8GB 显存下硬塞约 1.1 GiB 的 `Q8_0` MTP 会把热专家缓存从 `1600` 挤到 `1000–1200`，GPU 命中率跌至 `52%–61%`，综合速度反而不如不挂 MTP；32K 下 KV 占用极小，MTP 才能吃满红利。  
> **需要 256K？** 把 `strata-128k.bat` 里的 `--max-context` 改成 `262144` 即可，实测 250K 满窗依然稳在 `57.9 tok/s`。  
> **单 CCD 绑核实操说明**：在 7945HX + Windows 11 上，直接传 `--pool-workers 8` 本身就已经把速度从 16 线程的 `11.0 tok/s` 拉回 `63.6–75.9 tok/s`（无需额外 `start /affinity`）；若后台重负载导致调度跨 CCD 漂移，可用 `start /affinity 0xFFFF` 或 Process Lasso 显式锁定到 CCD0。

---

## 上下文分位与曲线（`cache_n = 0` 禁用前缀复用）

![上下文分位压测对比](./charts/fig2_context_scaling_comparison.png)

| 配置档位 | 测试分位（满窗占比） | Prefill (tok/s) | Decode (tok/s) | 峰值显存 | 对比 `llama.cpp b13045` |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **32K MTP (`c1600`)** | `2K → 16K → 31K (93.1%)` | `1,129 → 1,375 → 1,336` | `83.8 → 92.1 → 87.7` | `7,551–7,598 MiB` | Decode `2.0×–2.4×` |
| **128K (`c1600`)** | `2K → 32K → 64K → 126K (95.8%)` | `1,132 → 1,707 → 1,650 → 1,595` | `62.6 → 62.8 → 63.1 → 61.2` | `7,498–7,535 MiB` | 126K：PP `3.27×` / TG `1.68×` |
| **256K (`c1600`)** | `2K → 64K → 128K → 250K (96.0%)` | `1,292 → 1,349 → 1,275 → 1,226` | `56.8 → 60.0 → 56.3 → 57.9` | `7,480–7,488 MiB` | 250K：PP `3.57×` / TG `2.76×` |
| **512K YaRN (`c200`)** | `2K → 128K (28.2%)` | `174.1 → 85.8` | `25.1 → 24.9` | `7,832–7,893 MiB` | 触发换页，128K 耗时 28.8 min |

---

## 最小复现步骤

> 下方 `tools/*.py` 均位于 **Strata 上游仓库目录**（请在 Strata 源码/发行目录中执行第 1、2 步）。

```powershell
# 1. 在 Strata 目录将本地 UD-IQ4_XS GGUF 预处理为 Strata 格式（约 1 分钟，占约 21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2.（仅 32K MTP 档需要）转换 256 专家 Q8_0 MTP（注意别混用 512 专家 Flash-Next 版）
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"

# 3. 替换 ./scripts/strata-128k.bat 或 ./scripts/strata-32k-mtp.bat 中的路径占位符后启动
```

---

## 其他硬件迁移指南

- **`--expert-cache` 按空闲显存缩放**：实测 `UD-IQ4_XS` 每 `100` 个专家槽位约占 `165 MiB` VRAM（`c1600 ≈ 2.65 GiB`）。可按经验公式估算上限：`expert_cache ≈ (可用显存_MiB - 桌面余量_500 - 基础权重_1500 - KV_与状态缓冲) / 1.65`。例如 **12GB 显存**可轻松拉到 `c3600–c4000` 并同时在 128K 下保住 MTP；**16GB 显存**可把绝大部分高频专家吃进显存。
- **`--pool-workers` 按 CPU 拓扑定档**：从「单 CCD 物理核数」或「Intel 物理 P-core 数减 1–2」起步向上扫（如 6P 核从 4–6 试起，8 核单 CCD 直接试 8），不要盲目填满逻辑线程或跨 CCD 拉满。
- **MTP 取舍**：只要塞进约 `1.1 GiB` 的 `Q8_0` MTP 会导致 `--expert-cache` 被迫下调超过 25%，优先保热专家缓存、放弃 MTP。

---

## 仓库里有什么（含 GitHub Release 一键下载）

> **想直接下载完整 PDF 与汇总表格？** 可直接前往本仓库 [**Releases (`v1.0`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0) 下载中英文 PDF 与 Excel 汇总包。

- **[`./docs/`](./docs/)**：按语言分类（`zh/` 与 `en/`）
  - **中文（[`./docs/zh/`](./docs/zh/)）**：完整技术长文（[`article.md`](./docs/zh/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf`](./docs/zh/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf)）、上下文分位报告（[`strata-context-scaling-report.md`](./docs/zh/strata-context-scaling-report.md)）、生产级验收报告（[`production-acceptance-report.md`](./docs/zh/production-acceptance-report.md)）
  - **English（[`./docs/en/`](./docs/en/)）**：Full technical report（[`article.md`](./docs/en/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf`](./docs/en/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf)）
- **[`./scripts/`](./scripts/)**：Strata 128K / 32K MTP 与 `llama.cpp` 备用启动模板（已脱敏），以及 `bench/` 下的压测、2s 硬件监控与绘图脚本
- **[`./benchmarks/`](./benchmarks/)**：按语言分类的实测汇总 Excel 与原始数据
  - **中文汇总（[`./benchmarks/zh/`](./benchmarks/zh/)）**：[`Qwen4-35B-A3B-IQ4_XS-多轮实测全量汇总-20261208.xlsx`](./benchmarks/zh/Qwen4-35B-A3B-IQ4_XS-%E5%A4%9A%E8%BD%AE%E5%AE%9E%E6%B5%8B%E5%85%A8%E9%87%8F%E6%B1%87%E6%80%BB-20261208.xlsx)
  - **English Summary（[`./benchmarks/en/`](./benchmarks/en/)）**：[`Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx`](./benchmarks/en/Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx)
  - **原始数据（[`./benchmarks/raw/`](./benchmarks/raw/)）**：100% 原始未删改 CSV / JSON 数据
- **[`./charts/`](./charts/)**：长文引用的 4 张实测可视化图表（`fig1`–`fig4`）
