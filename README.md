# 8GB 显存笔记本跑 35B 非均匀 4-bit（UD-IQ4_XS）：从 16.6 到 92.1 tok/s 的排障与 256K 长上下文手记

手里这台 8GB 显存的笔记本（RTX 4060 Laptop + Ryzen 9 7945HX + 64GB DDR5）一直处在很尴尬的位置：跑 7B/8B 小模型写点简单脚本还行，面对几万行代码库就有点力不从心；硬上 35B Q4，显存稍微越界就会触发 Windows 静默换页；退一步压到 2-bit，精度损失又肉眼可见。

一开始动念头折腾，纯粹是被对比刺激到了：之前在这台机子上跑过 Qwen3.8-Flash-Next IQ2 和 Qwen3.6-35B-A3B，速度都比刚上手的 Qwen4-35B-A3B 快一截；让 AI 帮调了几轮参数也没什么起色，偏偏网上又能看到别人优化成功的案例。心里不太服气，干脆从头拆：前前后后耗掉将近两亿 token、跑了 200+ 组对照测试，终于把速度从最初的 **16.6 tok/s** 一路拉到 **128K 满窗 61.2 tok/s**、**256K 满窗 57.9 tok/s**，**32K 外挂 Q8_0 MTP 峰值 92.1 tok/s**——真实编程与工具调用里甚至能冲破 **100 tok/s**。

这里记录的只是我在这台特定硬件上摸索出来的一套解法和踩坑账本，算不上标准答案，欢迎在 Issue 里交流不同平台的实测数据或更优思路。

> **关于数据与脱敏说明**：本仓库 `./benchmarks/raw/` 下的所有原始 CSV / JSON 压测数据与硬件监控采样**100% 原样保留、未做任何删改**；所有启动脚本、压测脚本与报告文档均已完成**脱敏处理**（个人目录、机器名、内网/Tailscale IP、网关 Key 等已统一替换为 `<PREPARED_MODEL_DIR>`、`<TEST_HOST>`、`<GATEWAY_API_KEY>` 等占位符）。

---

## 先看核心结论（以及去水分后的真实底盘）

1. **为什么之前只有 16.6 tok/s，后来能冲到 60~90+？**  
   旧版 `.strata` 走 `strata-q4-lite.exe` 时不支持 CPU 算冷专家，每生成一个 token 要通过 **PCIe 4.0 x8（实测 13.27 GB/s）** 往 GPU 硬搬 **455 MB** 权重，物理天花板直接被锁死在 ~29 tok/s；换 `llama.cpp` 绕开 PCIe 后，静态按层卸载在 128K 下 GPU 只驻留 5/40 层（12.5%），速度卡在 45~47 tok/s。直到切入满血 **Strata v0.2.28** 的全局动态热专家缓存（`--expert-cache 1600`），并把线程从 16 减半为 **8（独占单颗 CCD，避开双 CCD 跨 L3 争抢）**，才真正把 272 GB/s GDDR6 和 60+ GB/s DDR5 的异构带宽同时吃起来。
2. **别只看 92.1 tok/s 的峰值，真实底盘在 50 ~ 61 tok/s**  
   92.1 tok/s 是在结构化遥测日志 + 开启 `<think>`（MTP 接受率 75.1%）下跑出来的。剥掉结构化语料和思考链的草稿红利后，**128K 5.1% 低草稿接受率下实测 61.2 tok/s**，**关闭 `<think>` 全分位落在 50.3 ~ 60.1 tok/s**——这才是这台机器在纯高熵文本下的真实物理底盘；而 **Prefill 1,226 ~ 1,707 tok/s** 是不吃草稿红利的实打实吞吐。
3. **8GB 显存的上下文边界：256K 稳，512K 崩**  
   得益于 Qwen4 的 **3:1 混合注意力（30×GDN + 10×QSA）** + `--kv q4_0` + 外置 PLE 锁内存，**256K** 依然能塞进 8GB 显存（250K 满窗 **57.9 tok/s**，显存 **7,480 MiB**）。但拉到 **512K YaRN** 时，仅 KV Cache + 基础权重就占满 `7.58 / 8.00 GiB`，热专家缓存被迫砍到 `200`（余 70 MiB）并触发 WDDM 静默换页，128K Prefill 直接掉到 **85.8 tok/s**（单次跑了 28.8 分钟）。
4. **不关浏览器/IDE 的生产级验收**  
   - **本地 `pi` 编程器 5 轮 61.5K 长会话**：产出 678 行代理服务与单测代码，KV 复用率 `98.7% ~ 99.9%`，TTFT `325 ~ 890 ms`，Decode **P50 `85.65` / P90 `62.75 tok/s`**，1,792 次 2s 硬件采样最高显存 **`7,113 MiB`**（严格守住 7,680 MiB WDDM 红线）。
   - **跨机 API 网关混合负载（17 项）**：17/17 全部 HTTP 200 零超时，全局 Decode **P50 `69.10` / P90 `61.46` / 最差 `60.66 tok/s`**；6 轮 ReAct Agent（含报错自纠）JSON 合法率与零幻觉率 **100%**；`hard_bench_16` 拿下 `10/16 (62.5%)`、均速 **`78.02 tok/s`**（单题峰值 `104.24 tok/s`）。
   - **如实记录的短板**：64K 与 128K 多针检索均只召回 **7/8（87.5%）**，未达 90% 预期——长上下文的速度稳住不代表检索细节百发百中，关键业务仍需复核。

---

## 两套主力参考配置（脚本在 `./scripts/`）

| 场景定位 | 核心参数思路 | Decode 实测 | Prefill 实测 | 峰值显存 | 参考脚本 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **128K 主力**（编程 / 长文 / Agent） | `--max-context 131072 --pool-workers 8 --kv q4_0 --expert-cache 1600 --spec 2` | `63.6 ~ 75.9 tok/s`（126K 满窗 `61.2`） | `1,322 ~ 1,707 tok/s` | `7,457 ~ 7,535 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat) |
| **32K + MTP**（中短交互 / 补全） | 同上 + `--max-context 32768 --mtp <mtp_q8_dir> --spec 3`（256 专家 Q8_0） | `82.2 ~ 92.1 tok/s`（31K 满窗 `87.7`） | `858 ~ 1,375 tok/s` | `7,362 ~ 7,598 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |

> **为什么 128K 不挂 MTP？** 8GB 显存下硬塞 ~1.1 GiB 的 `Q8_0` MTP 会把热专家缓存从 `1600` 挤到 `1000 ~ 1200`，GPU 命中率跌至 52%~61%，综合速度反而不如不挂 MTP；32K 下 KV 占用极小，MTP 才能吃满红利。  
> **需要 256K？** 把 `strata-128k.bat` 里的 `--max-context` 改成 `262144` 即可，实测 250K 满窗依然稳在 `57.9 tok/s`。

---

## 上下文分位与曲线（`cache_n = 0` 禁用前缀复用）

![上下文分位压测对比](./charts/fig2_context_scaling_comparison.png)

| 配置档位 | 测试分位（满窗占比） | Prefill (tok/s) | Decode (tok/s) | 峰值显存 | 对比 `llama.cpp b13045` |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **32K MTP (`c1600`)** | `2K → 16K → 31K (93.1%)` | `1,129 → 1,375 → 1,336` | `83.8 → 92.1 → 87.7` | `7,551 ~ 7,598 MiB` | Decode `2.0× ~ 2.4×` |
| **128K (`c1600`)** | `2K → 32K → 64K → 126K (95.8%)` | `1,132 → 1,707 → 1,650 → 1,595` | `62.6 → 62.8 → 63.1 → 61.2` | `7,498 ~ 7,535 MiB` | 126K：PP `3.27×` / TG `1.68×` |
| **256K (`c1600`)** | `2K → 64K → 128K → 250K (96.0%)` | `1,292 → 1,349 → 1,275 → 1,226` | `56.8 → 60.0 → 56.3 → 57.9` | `7,480 ~ 7,488 MiB` | 250K：PP `3.57×` / TG `2.76×` |
| **512K YaRN (`c200`)** | `2K → 128K (28.2%)` | `174.1 → 85.8` | `25.1 → 24.9` | `7,832 ~ 7,893 MiB` | 触发换页，128K 耗时 28.8 min |

---

## 最小复现步骤

```powershell
# 1. 把本地 UD-IQ4_XS GGUF 预处理为 Strata 格式（约 1 分钟，占 ~21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2.（仅 32K MTP 档需要）转换 256 专家 Q8_0 MTP（注意别混用 512 专家 Flash-Next 版）
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"

# 3. 替换 ./scripts/strata-128k.bat 或 ./scripts/strata-32k-mtp.bat 中的路径占位符后启动
```

---

## 仓库里有什么

- **[`./docs/`](./docs/)**：按语言分类（`zh/` 与 `en/`）
  - **中文（[`./docs/zh/`](./docs/zh/)）**：完整技术长文（[`article.md`](./docs/zh/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf`](./docs/zh/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report.pdf)）、上下文分位报告（[`strata-context-scaling-report.md`](./docs/zh/strata-context-scaling-report.md)）、生产级验收报告（[`production-acceptance-report.md`](./docs/zh/production-acceptance-report.md)）
  - **English（[`./docs/en/`](./docs/en/)）**：Full technical report（[`article.md`](./docs/en/article.md) / [`Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf`](./docs/en/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-EN.pdf)）
- **[`./scripts/`](./scripts/)**：Strata 128K / 32K MTP 与 `llama.cpp` 备用启动模板（已脱敏），以及 `bench/` 下的压测、2s 硬件监控与绘图脚本
- **[`./benchmarks/`](./benchmarks/)**：按语言分类的实测汇总 Excel 与原始数据
  - **中文汇总（[`./benchmarks/zh/`](./benchmarks/zh/)）**：[`Qwen4-35B-A3B-IQ4_XS-多轮实测全量汇总-20261208.xlsx`](./benchmarks/zh/Qwen4-35B-A3B-IQ4_XS-%E5%A4%9A%E8%BD%AE%E5%AE%9E%E6%B5%8B%E5%85%A8%E9%87%8F%E6%B1%87%E6%80%BB-20261208.xlsx)
  - **English Summary（[`./benchmarks/en/`](./benchmarks/en/)）**：[`Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx`](./benchmarks/en/Qwen4-35B-A3B-IQ4_XS-Full-Benchmark-Summary-20261208-EN.xlsx)
  - **原始数据（[`./benchmarks/raw/`](./benchmarks/raw/)）**：100% 原始未删改 CSV / JSON 数据
- **[`./charts/`](./charts/)**：长文引用的 4 张实测可视化图表（`fig1` ~ `fig4`）
