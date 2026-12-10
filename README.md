**中文 (v1.5)** | [English (v1.5)](./README_EN.md)

# 8GB 显存笔记本跑 Qwen4-35B-A3B 调优记录（v1.5）：128K 上下文稳跑 80–90 tok/s

> **硬件基线**：RTX 4060 Laptop (8GB) + Ryzen 9 7945HX + 64GB DDR5-5600 | **模型**：`Qwen4-35B-A3B (UD-IQ4_XS)` | **引擎**：Strata v0.2.28 (`0.1.75.1`) | **实测规模**：v1 初版 200+ 组 + v1.5 多轮补充对照

初版跑通了 128K 满窗 `61.2 tok/s` 后，我又把引擎日志和二进制参数翻了一遍，顺手把之前凭直觉留下的几处假设全做了对照实测，顺带把 **1M Token 代码长跑** 和 **多场景热切换** 补齐。最终在不换硬件、不降主模型精度的前提下，把 **128K 主力档满窗 Decode 从 `61.2` 拉到 `83.5 tok/s`（+36.4%）**，**32K 爆发档峰值冲上 `100.4 tok/s`**，并在 **连续 16 轮 >111 万 tokens 微服务代码审计** 中把稳态跑在了 **80–90 tok/s**。

这里记录的只是我在这台特定硬件上摸索出来的完整过程，谈不上标准答案，欢迎在 GitHub Issue（或 [Strata 上游仓库](https://github.com/Niko1221/Strata)）交流不同平台的实测数据或更优思路。

> **关于版本归档与脱敏说明**：本仓库已按 `v1/`（初版 200+ 组）与 `v1.5/`（本轮纠偏 + 1M 代码长跑 + 多场景评测）归档；[`./benchmarks/raw/`](./benchmarks/raw/) 下的所有原始 CSV / JSON 数据**100% 原样保留、未做任何删改**；所有启动脚本、Profile JSON 与报告文档均已完成**脱敏处理**（个人目录、机器名、内网/Tailscale IP、网关 Key 等已统一替换为 `<PREPARED_MODEL_DIR>`、`<STRATA_ENGINE_EXE>`、`<TEST_HOST>` 等占位符）。

---

## 核心实测结论（v1.5）

1. **最终速度与显存控制**：换用重打包的真 `Q4_0` MTP（`mtp-rt-q4-fixed`，省超 40% MTP 显存）+ 真实热度画像 `profile_real.bin` + `--pool-workers 15` 后，单路 Decode 从最初 `16.6 tok/s` 拉到 **32K 档峰值 `100.4 tok/s`**、**128K 主力档 126K 满窗 `83.5 tok/s`**，整卡峰值显存压在 **`7,634 MiB` 以内**（低于本机 `7,680 MiB` WDDM 安全线）。
2. **相对初版（v1）的两项纠偏**：确认 `w=7` 才是纯单 CCD0（反而受 GMI 链路限制仅 `36.3 GB/s`），`w=8` 早跨进 CCD1，`w=16` 崩盘仅因 `17` 线程抢 `16` 核而非“不能跨 CCD”；改用 **`--pool-workers 15`（15 workers + 1 host = 16 核满双 CCD 不超额）** 并靠轻量化真 `Q4_0` MTP 打通了初版放弃的 128K 挂载方案，整套组合让 126K 满窗较初版 `61.2 tok/s` 提升 **+36.4%**。
3. **连续代码实战与 256K 边界**：128K 窗口下连续 16 轮（累计处理 **超 111 万 tokens**）微服务代码审计中，本地 `pi` 与跨网关 `dsh` 平均 Decode 分别稳在 **`85.72`** 和 **`83.99 tok/s`**（生产稳态 **80–90 tok/s**，峰值显存锁在 `7,630–7,632 MiB`）；**256K** 是兼顾速度与显存安全的实用上限（自动卸 MTP，四场景 `56.9–63.7 tok/s`），**512K YaRN** 会因 WDDM 换页坍塌（128K 耗时 `28.8 min`）。
4. **跨场景与热缓存结论**：零重启连续硬切「代码 → 中文闲聊 → 数学 → 代码」，首轮切高熵闲聊仅微降 `-2.5%`、次轮即回弹；32K–256K 四场景评测中，指定的 4 深度多针检索（**`4/4`**）与 50% 深度代码排错（**`2/2`**）样本全部命中。

![五阶段演进路径](./charts/v1.5/fig1_evolution_bottlenecks.png)

![128K 主力档 16 轮 >111 万 Token 连续代码审计稳定性](./charts/v1.5/fig4_1m_coding_stability.png)

---

## 三套落地参考档位（模板在 `./scripts/profiles/`）

| 参考档位 | 核心参数组合 | Decode 实测 (`cache_n=0`) | Prefill 实测 | 峰值显存 / 脚本 |
| :--- | :--- | :---: | :---: | :--- |
| **128K 主力档**<br>编程 / 长文 / Agent | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600`（不加 `per-layer`）+ `profile_real.bin` + `mtp-rt-q4-fixed`（`--spec 3 --spec-min-p 0.5`），常驻 **845 槽** | 常规 `77.9–97.9 tok/s`<br>（126K 满窗 **`83.5`**；1M 实战均值 **`84.0–85.7`**） | `1,319–1,399 tok/s`<br>（含前缀命中 `1,598`） | `7,566–7,634 MiB`<br>[`strata-128k.bat`](./scripts/strata-128k.bat) |
| **32K 爆发档**<br>中短交互 / 补全 | 上述基础 + `--max-context 32768 --expert-cache-per-layer`（`min-p 0.5` 或 `0.35`），常驻 **1,280 槽** | `0.5`: `96.8–99.2`<br>`0.35` 16K 单次 **`100.4`** | `1,668–1,675` (`0.5`)<br>`1,638.2` (`0.35`) | `7,524–7,534 MiB`<br>[`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |
| **256K 超长档**<br>整库审计 / 巨量文档 | 主力档 `--max-context` 改为 `262144`（引擎自动卸载 MTP 退回后缀草稿，释放显存给 **989 槽**） | `56.9–63.7 tok/s`<br>（250K 检索 `60.0`，代码 `63.7`） | `1,280–1,318 tok/s`<br>（4K 达 `1,398.4`） | `7,388–7,453 MiB`<br>改 `max-context` 即可 |

> **显存余量与硬件前提提示**：128K 主力档峰值显存 `7,630–7,634 MiB` 距本机 `7,680 MiB` 红线仅剩不到 `50 MiB` 余量，日常建议关闭硬件加速浏览器/视频播放，或将 `--expert-cache` 略降（如 `1400`）防桌面显存波动触发静默换页。若不需要 MTP，去掉 `--mtp` 可放回 `1,552` 槽（`--spec 2` 4K/16K Decode `65.5 / 67.2 tok/s`）。

---

## 上下文分位与多场景评测（`cache_n = 0`）

![2K 到 250K 全量实算上下文分位压测对比](./charts/v1.5/fig3_context_scaling_comparison.png)

![4×4 多场景 Decode 吞吐与检索/排错准确率](./charts/v1.5/fig6_multidomain_eval.png)

- **32K–256K 全分位**：128K + Q4 MTP（845 槽）在 `4K → 16K → 64K → 126K (95.8%)` 下 Decode 稳在 **`90.7 → 95.1 → 97.9 → 83.5 tok/s`**，Prefill 维持 `1,346–1,376 tok/s`；256K 档在 `250.6K` 实测 `60.0–63.7 tok/s`，依然领先同分位 `llama.cpp`（`21.0 tok/s`）达 **2.8–3.0×**。
- **跨场景热缓存**：不重启切换 `Code → Chat → Math → CodeBack`，首轮高熵中文闲聊仅微降 `-2.5%`（`78.6 → 76.6 tok/s`），次轮回弹至 `79.8 tok/s`；混语料录制的 `profile_real.bin` 综合表现优于纯代码画像 `profile_code.bin`。
- **关键避坑**：当前引擎下**切勿开启 `--mtp-q4 all`**（不会原地替换，而是在 `1,946 MiB` 上额外再分 `566.4 MiB` 副本导致总占 `2,512 MiB`、槽位暴跌）；应从权重格式层按真 `Q4_0` 重打包（`mtp-rt-q4-fixed`）并配入 `draft_vocab.bin`。

---

## 给 AI / Agent 的阅读说明（硬件前提与可迁移范围）

- **强依赖本机硬件（勿直接硬抄数值）**：
  - `7,680 MiB` WDDM 安全线为本机 Windows 11 + RTX 4060L 8,188 MiB 扣除桌面占用后的经验值；Linux 裸机或 12GB/16GB 卡需按实际空闲显存重算；
  - `--pool-workers 15` 针对 16 物理核 Ryzen 9 7945HX（15 workers + 1 host = 16 核满双 CCD 不超额）；其他 CPU 拓扑建议从「单 CCD 核数」或「物理大核数减 1–2」起步向上扫描；
  - 绝对吞吐高度依赖 64GB DDR5-5600（CPU 专家池实测 `46.1 GB/s` 锁页内存），16/32GB 或 DDR4 平台会有明显差异。
- **跨平台通用结论（可直接复用）**：
  - MoE 异构推理优先走「GPU 全层动态热专家缓存 + CPU 算冷专家 + 外置 PLE 锁内存」；
  - 紧显存下通过真 `Q4_0` 重打包压低 MTP 体积（约省 >40% 显存）+ `draft_vocab.bin` + `--spec 3 --spec-min-p 0.5`，可在 8GB 卡上同时保住 128K 长窗与 845+ 热槽位；
  - 禁止超过物理核数的 `N+1` 线程超额抢核，且 128K 全局缓存应关闭 `--expert-cache-per-layer` 并使用混合语料录制的真实 `profile_real.bin`。

---

## 前置依赖与最小复现步骤

| 组件 | 精确版本 / 来源 | 说明 |
| :--- | :--- | :--- |
| **主力引擎** | **Strata v0.2.28**（control `0.1.75.2` / `strata.exe 0.1.75.1`）<br>[Niko1221/Strata](https://github.com/Niko1221/Strata) · [Releases](https://github.com/Niko1221/Strata/releases) | 预处理脚本 `tools/qwen4_split_gguf.py`、`tools/iq_pack.py`、`tools/mtp_qwen4_rt.py` 与 `draft_vocab.bin` 来自 **Strata 上游仓库** |
| **对照引擎** | `llama.cpp 1.1.1-dev`（`b13045-330e9e899`，CUDA 13 + Zen4 AVX-512） | 用于第 2 阶段与 250K 对比基线 |
| **模型与 MTP** | [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)（`UD-IQ4_XS` + `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`） | 仅用 **256 专家版** MTP，勿混用 512 专家 Flash-Next 版 |

```powershell
# 1. 在 Strata 目录将本地 UD-IQ4_XS GGUF 预处理为 Strata 格式（约 1 分钟，占约 21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. 转换 256 专家 MTP 并按真 Q4_0 重打包，放入 draft_vocab.bin（详见 v1.5 报告 3.4 / 5.1 节）
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python tools/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed"

# 3. 录制多域真实热度画像（保存为 profile.bin）
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. 替换 ./scripts/profiles/strata-128k.json（或 strata-32k-mtp.json）及 .bat 中占位符后启动
.\scripts\strata-128k.bat
```

---

## 其他硬件迁移指南

- **`--expert-cache` 估算**：`UD-IQ4_XS` 每 `100` 个专家槽位约占 `165 MiB` VRAM；按 `(可用显存_MiB - 桌面余量_500 - 基础权重_1500 - MTP_1140 - KV与状态缓冲) / 1.65` 估算槽位上限。**12GB 显卡**可在 128K+MTP 下直接开到 `c3000+`；**16GB 显卡**可装入绝大部分高频专家。
- **`--pool-workers` 定档**：16 核平台设为 `15`（留 1 核给 host 避免 `17` 抢 `16`）；Intel 大小核或单 CCD 8 核平台从 `物理大核数 - 1` 起步扫描。

---

## 仓库目录结构（按 `v1/` 与 `v1.5/` 归档）

> **一键下载包**：前往 [**Releases (`v1.5`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) 可直接下载 v1.5 完整报告 PDF 与全套归档打包文件（`v1.0` 归档见 [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)）。

- **[`./docs/`](./docs/)**：
  - **v1.5 中文报告与专项（[`./docs/zh/v1.5/`](./docs/zh/v1.5/)）**：
    - 完整 PDF 报告：[`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf`](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf)
    - 专项 Markdown：[`ab-optimization-report.md`](./docs/zh/v1.5/ab-optimization-report.md)、[`pi-dsh-1m-coding-report.md`](./docs/zh/v1.5/pi-dsh-1m-coding-report.md)、[`multidomain-context-eval-report.md`](./docs/zh/v1.5/multidomain-context-eval-report.md)
  - **v1.5 英文报告（[`./docs/en/v1.5/`](./docs/en/v1.5/)）**：[`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf`](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf)
  - **v1 历史归档（[`./docs/zh/v1/`](./docs/zh/v1/) & [`./docs/en/v1/`](./docs/en/v1/)）**：初版中英文长文、PDF 与分位/生产验收报告
- **[`./benchmarks/`](./benchmarks/)**：
  - **`v1.5` 原始数据（[`./benchmarks/raw/v1.5/`](./benchmarks/raw/v1.5/)）**：`qwen4_ab_optimization_20261209.csv`、`qwen4_pi_dsh_1m_coding_20261210.csv`、`qwen4_multidomain_ctx_eval_20261210.csv`、`domain_switch_test.csv`
  - **`v1` 原始数据（[`./benchmarks/raw/v1/`](./benchmarks/raw/v1/)）** 与汇总 Excel（[`zh/`](./benchmarks/zh/)、[`en/`](./benchmarks/en/)）
- **[`./scripts/`](./scripts/)**：脱敏 Profile JSON（[`profiles/strata-128k.json`](./scripts/profiles/strata-128k.json)、[`profiles/strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json)）、启动脚本、备用 `llama.cpp` 脚本及压测脚本
- **[`./charts/`](./charts/)**：[`v1.5/`](./charts/v1.5/)（6 张新版图表 `fig1`–`fig6`）与 [`v1/`](./charts/v1/)（初版 4 张历史图表）
