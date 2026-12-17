**中文** | [English](./README_EN.md)

# 8GB 显存笔记本跑 Qwen4-35B-A3B：16.6 → 119.95 tok/s，128K 双引擎与 1M 深读

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX (16C32T, 64GB DDR5-5600)` · `UD-IQ4_XS / GSQ-RCO-IQ3_XXS / STQ-2.500bpw-8GB` · `Strata 0.1.79 / Basalt-Ada v0.7.3-ada.6`

v1.65 保留原来的提速主线：Strata 从 `16.6` 提到 `119.95 tok/s`。12/17 加入的 Basalt 是同一份 GSQ 权重的第二套引擎方案，126K 做到 `112.40 tok/s`，并把上下文继续推到 1M。

- **Strata 主线**：16K **`119.95 tok/s`**，126K **`110.70`**，代码 **`99.45`**，512K **`82.0`**。`119.95 / 110.70` 对应 2MB 大页有效的 `lp=True` 状态；`lp=False` 的 GSQ 复测为 `101.75 / 92.10 / 91.25`。
- **Basalt 同权重对照**：126K **`112.40 tok/s`**，常规代码负载 `Code_1 / Code_2` 均值 **`106.40`**；无外部草稿器时只有 `67.75`，接入 DFlash 2 后才到当前速度。16K 峰值仍由 Strata 保持。
- **上下文主线**：Basalt + GSQ + NVFP4 KV 在 256K / 512K / 1M 为 **`99.5 / 84.0 / 69.0 tok/s`**。1M 首字等待 `645.19 s`、峰值 RAM `30.73 GiB`，定位为离线深读。
- **三个权重包分开看**：GSQ 是当前综合主力；UD 是 4-bit 参照；STQ 包体更小、热槽更多，但 DFlash 2 接受率下降，速度没有超过 GSQ。本次没有 PPL 或完整基准，不能给出精度排名。

![Strata 主线的六阶段提速路径](./charts/v1.65/zh/fig01_evolution.png)

---

## v1.65 速查：两套引擎、三个权重包、两类 KV 量化

| 方案 | 核心配置 | 实测结果 | 适用判断 |
| :--- | :--- | :---: | :--- |
| **Strata + GSQ-IQ3** | Q4S MTP；`--expert-cache 1600 --pcie-frac 0.25 --spec 4 --spec-min-p 0.5 --mtp-window 32768`；2MB 大页 | 16K `119.95`；126K `110.70`；Code `99.45`；512K `82.0` | 追短上下文峰值与 Strata 长窗口时使用，先核对 `lp=True` |
| **Basalt + GSQ-IQ3** | `.basalt` 权重 + DFlash 2 + NVFP4 KV；`w12 / res450 / kvr32k`；`ple-io=direct`（256K）或 `ram`（512K–1M） | 16K `117.95`；126K `112.40`；256K `99.5`；512K `84.0`；1M `69.0` | 当前 128K 综合速度、常规代码负载与 256K 以上上下文的主力 |
| **Strata + UD-IQ4_XS** | `res200 / pcie-frac 0.20 / spec 3 / spec-min-p 0.5` | 16K `107.60`；126K `99.70`；Code `90.35` | 4-bit 对照包，保留给复现和比较 |
| **Basalt + STQ-2.500bpw** | STQ-Trellis PAIR1，内置 DFlash 2 | 126K `109.60`；256K `82.7`；512K `71.4`；Code `84.60` | 包体 `24.68 GiB`、槽位更多，但接受率与长窗速度落后；代码题在 `max_tokens=2048` 截断 |

**INT8 和 NVFP4 是 KV Cache，不是主模型权重。** NVFP4 把每槽 KV+state 从 int8 的约 `0.27 GiB` 压到 `0.17 GiB`，热槽从 `3,726` 增到 `3,810`，Pinned RAM 从 `1.29` 降到 `0.70 GiB`。省资源不等于每个请求都更快：`kvr32k` 的 `Code_1` 探针里 int8 为 `121.5`，NVFP4 为 `111.9`；126K 探针则是 NVFP4 `109.6`、int8 `103.6`。`k8v4` 出现 `36 MiB shared_delta`、仅 `66.55 tok/s`，未进入最终方案。这里的 FP4 结论覆盖 KV Cache 和 DFlash 2 投影重打包，原生 NVFP4 主模型包尚未实测。

完整配置、测量口径和证据见 [v1.65 中文报告](./docs/zh/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65.pdf)。

---

## Strata v1.5 可复现档位（历史基线）

下面三档对应 v1.5 的 `UD-IQ4_XS + Strata v0.2.28`，起步是 `83.5 tok/s`。v1.65 的大页、0.1.79 与 GSQ 已经把这条 Strata 提速线推到 `119.95 / 110.70`；Basalt 的最终方案则见报告 5.3 节。

| 档位 | 核心参数 | Decode (`cache_n=0`) | Prefill | 峰值显存 | 脚本 / 模板 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K 主力档** | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed` (`--spec 3 --spec-min-p 0.5`)，常驻 845 槽 | `77.9–97.9 tok/s`<br>126K 满窗 `83.5` | `1,319–1,399 tok/s` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat)<br>[`strata-128k.json`](./scripts/profiles/strata-128k.json) |
| **32K 爆发档** | 同上 + `--max-context 32768 --expert-cache-per-layer` (`--spec-min-p 0.35`)，常驻 1,280 槽 | `96.8–100.4 tok/s` | `1,638–1,675 tok/s` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat)<br>[`strata-32k-mtp.json`](./scripts/profiles/strata-32k-mtp.json) |
| **256K 超长档** | 主力档改 `--max-context 262144`，引擎自动卸 MTP 释放显存给 989 槽 | `56.9–63.7 tok/s` | `1,280–1,318 tok/s` | `7,388–7,453 MiB` | 改 `max-context` 即可 |

> **显存余量提醒**：128K 主力档峰值距 Windows WDDM `7,680 MiB` 红线仅余 `<50 MiB`，日常使用建议关闭浏览器硬件加速，或将 `--expert-cache` 微降至 `1400` 防桌面显存波动触发静默换页。

---

## 5 分钟复现与关键避坑（v1.5 Strata 基线）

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

下列经验值来自 v1.5 的 `UD-IQ4_XS + Strata` 校准。v1.65 的 GSQ、Basalt 和 1M 档还受 `ple-io`、KV 格式与弹性热槽影响，配置以报告 5.2–5.3 节为准。

- **显存预算与 `--expert-cache` 换算**：  
  `UD-IQ4_XS` 每 `100` 个专家槽位约占 `165 MiB` VRAM，估算公式：  
  `expert_cache ≈ (可用显存_MiB - 桌面余量_500 - 基础权重_1500 - MTP_1140 - KV与状态缓冲) / 1.65`  
  - *本机前提*：`7,680 MiB` 是 Windows 11 WDDM 扣除桌面占用后的经验红线；Linux 裸机或 **12GB / 16GB 显卡**可直接把 `128K + MTP` 拉到 `c3000+` 甚至全热驻留。
- **CPU 线程数 `--pool-workers` 换算**：  
  `pool-workers = 物理大核数 - 1`（留 1 核给同样参与计算的 `host` 线程，避免 `N+1` 抢 `N` 核）；Intel 大小核或单 CCD 8 核锐龙建议从 `7` 或 `物理P核数 - 1` 起步扫描。
- **内存带宽前提**：本机稳态 `80–90 tok/s` 依赖 64GB DDR5-5600（CPU 专家池实测 `46.1 GB/s` 锁页）；16/32GB 或 DDR4 平台会同步下移。

---

## v1.65 新进展与证伪（点击展开）

<details>
<summary><strong>1. 提速主线没有改：Strata 16.6 → 119.95，Basalt 是同权重第二方案</strong></summary>

![v1.65 Strata 提速主线](./charts/v1.65/zh/fig01_evolution.png)

- Strata 依次跨过 PCIe 单通路、WDDM 换页、热专家容量和草稿器占用：官方 `.strata` 默认 `16.6`，Compact 调优到 `46.8`，DDR5 冷专家与动态热缓存到 `66.4`，Q4S MTP 瘦身到 `83.5`，系统余量与 0.1.79 到 `107.6`，GSQ 最终把 16K / 126K / Code 推到 `119.95 / 110.70 / 99.45`。
- 换到 Basalt 后，同一份 GSQ 权重在 126K 为 `112.40`、常规代码两请求均值 `106.40`；16K 的 `117.95` 没有超过 Strata。两套引擎解决的是不同窗口与调度问题。
- Basalt 去掉外部草稿器后，126K 只有 `67.75 tok/s`；接入 DFlash 2 后到 `112.40`。同期把草稿器放进早期 Strata 只得到 `0.049–0.138` 接受/窗，说明草稿器、KV 和调度必须配套。
- 三个自编译内核在微基准里有效，端到端均未带来正收益：Stage 2 缓存补丁让 Prefill 掉 `18%–19%`，前缀早停让 Code 掉 `2.60%`，AVX-512 SIMD 在 16K / 126K / Code / 512K 分别下降 `2.00% / 2.21% / 1.51% / 4.88%`。

</details>

<details>
<summary><strong>2. 上下文从 128K 扩到 1M，验收边界同步扩大</strong></summary>

![v1.65 上下文伸缩与权重版本](./charts/v1.65/zh/fig04_context_scaling.png)

- Basalt + GSQ + NVFP4 KV 在 16K / 128K / 256K / 512K / 1M 为 `117.95 / 112.40 / 99.5 / 84.0 / 69.0 tok/s`。1M 用 `997,053` tokens、`50%` 深度单针 NIAH 命中；峰值显存 `7,570 MiB`、RAM `30.73 GiB`、`shared_delta=0`，TTFT `645.19 s`。
- 长度增长不是免费延长：1M 单窗从 126K 的耗时再增加 `15.14 ms`，热专家槽位从 `3,795` 压到 `2,647`，命中率降到 `68.96%`。所以 128K 是交互档，1M 是一次装载后集中处理的离线深读档。
- GSQ 在 256K / 512K 的多针 NIAH 为 `4/4`，1M 为单针命中；UD 在 256K / 512K 的多针与两道代码验收通过；STQ 的 NIAH 通过，但两道代码题正文在 `max_tokens=2048` 截断。
- 历史多场景验收仍保留薄弱项：高密度 8 针只有 `7/8`；`tech_qa` 在 32K 为 `0/3`，根因是 `max_tokens=256` 被思考内容占满。常规检索通过不等于高密度召回全部通过。

</details>

<details>
<summary><strong>3. 三个权重包与 INT8 / NVFP4：资源账和速度账要分开</strong></summary>

![v1.65 三个权重版本对照](./charts/v1.65/zh/fig02_quant_models.png)

- `GSQ-RCO-IQ3_XXS` 包体 `27.37 GiB`，126K 有 `3,795` 槽，是当前综合主力；`UD-IQ4_XS` 包体 `30.92 GiB`、`2,489` 槽，留作 4-bit 参照；`STQ-2.500bpw-8GB` 只有 `24.68 GiB`，槽位 `3,903–4,261`，但接受率相对 GSQ 下降 `21.4%`，126K 为 `109.60`，256K / 512K 为 `82.7 / 71.4`。
- int8 与 NVFP4 量化的是 KV Cache。NVFP4 每槽约 `0.17 GiB`、热槽 `3,810`；int8 每槽约 `0.27 GiB`、热槽 `3,726`，Pinned RAM 为 `1.29` 对 `0.70 GiB`。
- NVFP4 更适合长上下文和显存余量；速度取决于请求。`kvr32k` 的 126K 探针为 NVFP4 `109.6` 对 int8 `103.6`，`Code_1` 却反转成 int8 `121.5` 对 NVFP4 `111.9`。这只是条件备选，不推翻 256K–1M 的 NVFP4 配置。
- 三包均无 PPL 或完整基准，本次只确认列出的 NIAH 与代码题，不能写成精度排名。

</details>

<details>
<summary><strong>4. 高阶开关的证伪、系统状态与统计口径</strong></summary>

![v1.65 126K 高阶开关证伪](./charts/v1.65/zh/fig07_falsification.png)

- 围绕 `112.40` 的 Basalt 基线上，route-tail-skip 降到 `103.10`，route-prior 为 `100.80 / 99.30`；DRAFT_COST、`adapt-every 16` 都停在 `101.10`，静态 adapt 降到 `90.40`。这些开关把执行时间压了一点，却让 DFlash 2 接受率或路由稳定性下降。
- `k8v4` 有 `36 MiB shared_delta`、Decode `66.55 tok/s`，没有省出可用吞吐。此前偶发的 `direct PLE` NIAH 未命中在 512K 的 direct / ram 对照里未复现，现有证据不足以判定为稳定精度 Bug。
- `119.95 / 110.70` 是 2MB 大页有效的 `lp=True` 历史锚点。12/17 出现 `error 1450` 后，`lp=False` 新测 GSQ 为 `101.75 / 92.10 / 91.25`、UD 为 `82.60 / 83.25 / 76.95`；两组数据必须连同系统状态比较。
- `106.40` 是 `Code_1 / Code_2` 两请求均值；`100.6 / 129.9` 是 `RingQueue / IntervalMergeDiff` 两道 CodeIQ 验收题，样本不同，不能合并求均值。12/17 的 1M 单针 NIAH 与 v1.6 的 16 轮 Agent 长跑也分别检验单次超长召回和连续运行。

</details>

---

## v1.5 复现基线与历史纠偏（点击展开）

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

> **直接下载 PDF**：前往 [**GitHub Releases (`v1.65`)**](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.65) 下载中英文完整报告（v1.5 复现资料与打包见 [`releases/tag/v1.5`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5)，v1.0 历史归档见 [`releases/tag/v1.0`](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)）。

- **[`./docs/`](./docs/)**：
  - **v1.65 完整报告**：[中文 PDF](./docs/zh/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65.pdf) · [English PDF](./docs/en/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65-EN.pdf)
  - **v1.5 历史报告与专项**：[中文 PDF](./docs/zh/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5.pdf) · [English PDF](./docs/en/v1.5/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.5-EN.pdf) · [参数 A/B 调优专项](./docs/zh/v1.5/ab-optimization-report.md) · [1M 代码长跑专项](./docs/zh/v1.5/pi-dsh-1m-coding-report.md) · [多场景评测专项](./docs/zh/v1.5/multidomain-context-eval-report.md)
  - **v1 历史归档**：[`./docs/zh/v1/`](./docs/zh/v1/) & [`./docs/en/v1/`](./docs/en/v1/)
- **[`./scripts/`](./scripts/)**：脱敏启动模板（`strata-*.bat`、`profiles/*.json`）、[`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py)、备用 `llama.cpp` 脚本及 `bench/` 压测脚本
- **[`./benchmarks/`](./benchmarks/)**：[`raw/v1.5/`](./benchmarks/raw/v1.5/)（4 份新版原始 CSV）、[`raw/v1/`](./benchmarks/raw/v1/)（8 份初版原始 CSV/JSON）及汇总 Excel（[`zh/`](./benchmarks/zh/)、[`en/`](./benchmarks/en/)）
- **[`./charts/`](./charts/)**：[`v1.65/`](./charts/v1.65/)（中文与 English 各 `fig01`–`fig08`）、[`v1.5/`](./charts/v1.5/)（`fig1`–`fig6`）与 [`v1/`](./charts/v1/)（`fig1`–`fig4`）

<sub>**数据与脱敏声明**：`./benchmarks/raw/` 下所有原始 CSV / JSON 均 100% 原样保留未做删改；所有脚本、Profile 与报告中的个人路径、主机名、内网 IP 与 API Key 均已脱敏为占位符。</sub>
