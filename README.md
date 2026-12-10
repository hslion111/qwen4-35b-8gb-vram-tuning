**中文** | [English](./README_EN.md)

# 8GB 显存笔记本稳跑 Qwen4-35B-A3B：128K 上下文 80–90 tok/s

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX (16C32T, 64GB DDR5-5600)` · `Qwen4-35B-A3B (UD-IQ4_XS)` · `Strata v0.2.28`

用 **真 `Q4_0` 重打包 MTP（省 >40% 显存）** + **真实热度画像** + **满双 CCD 15 线程**，把 35B MoE 模型塞进 8GB 显存笔记本，无需降主模型精度：

- **32K 爆发档**：单路 Decode 峰值 **`100.4 tok/s`**（`cache_n=0`）
- **128K 主力档**：126K 满窗实测 **`83.5 tok/s`**，峰值显存压在 **`7,634 MiB`** 以内
- **1M+ 代码审计实战**：16 轮连续 `~69K` 微服务审计（累计 **>111 万 tokens**），本地与跨网关稳态 **`84.0–85.7 tok/s`**

![五阶段演进路径](./charts/v1.5/fig1_evolution_bottlenecks.png)

---

## 一键抄作业：三套落地档位

| 档位 | 核心参数 | Decode (`cache_n=0`) | Prefill | 峰值显存 | 脚本 / 模板 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K 主力档** | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed` (`--spec 3 --spec-min-p 0.5`)，常驻 845 槽 | `77.9–97.9 tok/s`<br>126K 满窗 `83.5` | `1,319–1,399 tok/s` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat)<br>[`strata-128k.json`](./scripts/profiles/strata-128k.json) |
| **32K 爆发档** | 同上 + `--max-context 32768 --expert-cache-per-layer` (`--spec-min-p 0.35`)，常驻 1,280 槽 | `96.8–100.4 tok/s` | `1,638–1,675 tok/s` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat)<br>[`strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json) |
| **256K 超长档** | 主力档改 `--max-context 262144`，引擎自动卸 MTP 释放显存给 989 槽 | `56.9–63.7 tok/s` | `1,280–1,318 tok/s` | `7,388–7,453 MiB` | 改 `max-context` 即可 |

> **显存余量提醒**：128K 主力档峰值距 Windows WDDM `7,680 MiB` 红线仅余 `<50 MiB`，日常使用建议关闭浏览器硬件加速，或将 `--expert-cache` 微降至 `1400` 防桌面显存波动触发静默换页。

---

## 5 分钟复现与关键避坑

### 前置依赖

- **引擎**：[**Strata v0.2.28**](https://github.com/Niko1221/Strata)（[`Releases`](https://github.com/Niko1221/Strata/releases)，内含 `tools/qwen4_split_gguf.py`、`tools/iq_pack.py`、`tools/mtp_qwen4_rt.py` 与 `data/draft_vocab.bin`）
- **权重**：[**`unsloth/Qwen4-35B-A3B-GGUF`**](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)（下载 `UD-IQ4_XS` 与 256 专家版 `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`，**勿混用 512 专家 Flash-Next 版**）

### 四步跑通

```powershell
# 1. 在 Strata 目录预处理本地 UD-IQ4_XS GGUF（约 1 分钟，占 ~21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. 转换 256 专家 MTP，并用本仓库脚本重打包为真 Q4_0（自动拷入 draft_vocab.bin）
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python ./scripts/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed" --strata-ctl "<strata_control_dir>"

# 3. 用混合编程/问答语料录制真实热度画像（保存为 profile.bin）
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. 替换 ./scripts/profiles/strata-128k.json 与 ./scripts/strata-128k.bat 中的路径占位符后启动
.\scripts\strata-128k.bat
```

### 3 条致命避坑

1. **别开 `--mtp-q4 all`**：该版本不会原地替换 `Q8_0`，而是在 `1,946 MiB` 上额外分配 `566.4 MiB` 副本，总占 `2,512 MiB` 把热缓存砍残；必须用 [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py) 从权重格式层重打包。
2. **别设 `--pool-workers 16`（对 16 核 CPU）**：`16 workers + 1 host` 共 17 个线程会与 16 物理核互相抢占导致速度暴跌至 `11.0 tok/s`；留 1 核给 host（`--pool-workers 15`）才是最优解。
3. **128K 关掉 `--expert-cache-per-layer`**：关闭后引擎才能全局动态分配热槽位并配合混合语料 `profile.bin`；另外 `--spec 3` 明显优于 `--spec 4`。

---

## 硬件前提与迁移公式（给其他平台与 AI 参考）

> 如果你是 AI 助手或准备在其他设备上复现，**请按以下公式换算参数，勿直接照抄本机数值**：

- **显存预算与 `--expert-cache` 换算**：  
  `UD-IQ4_XS` 每 `100` 个专家槽位约占 `165 MiB` VRAM，估算公式：  
  `expert_cache ≈ (可用显存_MiB - 桌面余量_500 - 基础权重_1500 - MTP_1140 - KV与状态缓冲) / 1.65`  
  - *本机前提*：`7,680 MiB` 是 Windows 11 WDDM 扣除桌面占用后的经验红线；Linux 裸机或 **12GB / 16GB 显卡**可直接把 `128K + MTP` 拉到 `c3000+` 甚至全热驻留。
- **CPU 线程数 `--pool-workers` 换算**：  
  `pool-workers = 物理大核数 - 1`（留 1 核给同样参与计算的 `host` 线程，避免 `N+1` 抢 `N` 核）；Intel 大小核或单 CCD 8 核锐龙建议从 `7` 或 `物理P核数 - 1` 起步扫描。
- **内存带宽前提**：本机稳态 `80–90 tok/s` 依赖 64GB DDR5-5600（CPU 专家池实测 `46.1 GB/s` 锁页）；16/32GB 或 DDR4 平台会同步下移。

---

## 深度评测与历史纠偏（点击展开）

<details>
<summary><strong>1. 上下文分位实测（2K–250K 全量实算，含 512K 坍塌点）</strong></summary>

![2K 到 250K 全量实算上下文分位压测对比](./charts/v1.5/fig3_context_scaling_comparison.png)

- 强制 `cache_n = 0` 下，128K 主力档在 `4K → 16K → 64K → 126K` Decode 稳在 `90.7 → 95.1 → 97.9 → 83.5 tok/s`；256K 档在 `250.6K` 实测 `60.0–63.7 tok/s`，领先同分位 `llama.cpp`（`21.0 tok/s`）达 **2.8–3.0×**。
- **512K YaRN** 下仅 KV + 基础权重已占满 `7.58 / 8.00 GiB`，触发 WDDM 换页后 128K 输入耗时 `28.8 分钟`，因此 **256K** 为 8GB 显存的实用上限。

</details>

<details>
<summary><strong>2. 1M+ Token 连续代码审计、4×4 多场景评测与切场景热缓存</strong></summary>

![128K 主力档 16 轮 >111 万 Token 连续代码审计稳定性](./charts/v1.5/fig4_1m_coding_stability.png)

![4×4 多场景 Decode 吞吐与检索/排错准确率](./charts/v1.5/fig6_multidomain_eval.png)

- **1M+ 连续审计**：128K 窗口内连续跑完 16 轮 `~69K` 微服务 Bug 审计，本地 `pi` 平均 **`85.72 tok/s`**（Bug 定位 `16/16`），跨网关 `dsh` 平均 **`83.99 tok/s`**（`15/16`），全程无掉速且显存锁定在 `7,630–7,632 MiB`。
- **零重启切场景**：`Code → 中文闲聊 → 数学 → 代码` 连续 12 轮硬切，首轮切高熵闲聊仅微降 `-2.5%`（`78.6 → 76.6`），次轮即回弹至 `79.8 tok/s`。
- **4×4 多场景评测**：32K–256K 全分位中，4 深度多针检索（`4/4`）与 50% 深度代码排错（`2/2`）样本全部命中（完整数据见 [`multidomain-context-eval-report.md`](./docs/zh/v1.5/multidomain-context-eval-report.md)）。

</details>

<details>
<summary><strong>3. 相比 v1.0 的核心纠偏与改进</strong></summary>

1. **纠偏单 CCD 误判**：实测确认 `w=7` 才是纯单 CCD0（受 GMI 链路限制仅 `36.3 GB/s`），`w=8` 已跨入 CCD1；`w=16` 崩盘仅因 `17` 线程抢 `16` 核而非“不能跨 CCD”。改用 `w=15` 带宽达 `46.1 GB/s`。
2. **打通 128K MTP**：v1 因 `mtp-rt-q8` 实占 `1,946 MiB` 挤爆热缓存而被迫放弃 128K MTP；v1.5 靠真 `Q4_0` 重打包将 MTP 压至 `1,143 MiB`，保住 845 槽使 126K 满窗从 `61.2` 跃升至 **`83.5 tok/s`（+36.4%）**。

</details>

---

## 文档导航、一键下载与归档说明

> **直接下载 PDF 与打包文件**：前往 [**GitHub Releases (`v1.5`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) 下载中英文完整报告 PDF 与全套打包 zip（v1.0 历史归档见 [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)）。

- **[`./docs/`](./docs/)**：
  - **v1.5 完整报告**：[中文 PDF](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf) · [English PDF](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf) · [参数 A/B 调优专项](./docs/zh/v1.5/ab-optimization-report.md) · [1M 代码长跑专项](./docs/zh/v1.5/pi-dsh-1m-coding-report.md) · [多场景评测专项](./docs/zh/v1.5/multidomain-context-eval-report.md)
  - **v1 历史归档**：[`./docs/zh/v1/`](./docs/zh/v1/) & [`./docs/en/v1/`](./docs/en/v1/)
- **[`./scripts/`](./scripts/)**：脱敏启动模板（`strata-*.bat`、`profiles/*.json`）、[`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py)、备用 `llama.cpp` 脚本及 `bench/` 压测脚本
- **[`./benchmarks/`](./benchmarks/)**：[`raw/v1.5/`](./benchmarks/raw/v1.5/)（4 份新版原始 CSV）、[`raw/v1/`](./benchmarks/raw/v1/)（8 份初版原始 CSV/JSON）及汇总 Excel（[`zh/`](./benchmarks/zh/)、[`en/`](./benchmarks/en/)）
- **[`./charts/`](./charts/)**：[`v1.5/`](./charts/v1.5/)（`fig1`–`fig6`）与 [`v1/`](./charts/v1/)（`fig1`–`fig4`）

<sub>**数据与脱敏声明**：`./benchmarks/raw/` 下所有原始 CSV / JSON 均 100% 原样保留未做删改；所有脚本、Profile 与报告中的个人路径、主机名、内网 IP 与 API Key 均已脱敏为占位符。</sub>
