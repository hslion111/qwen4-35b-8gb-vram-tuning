# 8GB 显存笔记本部署 35B 非均匀 4-bit 量化（UD-IQ4_XS）：异构带宽瓶颈分析与 256K 长上下文调优记录

> **硬件基线**：RTX 4060 Laptop (8GB) + Ryzen 9 7945HX + 64GB DDR5-5600 | **模型**：`Qwen4-35B-A3B (UD-IQ4_XS)` | **实测规模**：200+ 组对照

本文基于 200+ 组控制变量实验，记录了在 8GB 显存笔记本（RTX 4060 Laptop + Ryzen 9 7945HX + 64GB DDR5）上运行 `Qwen4-35B-A3B-UD-IQ4_XS`（非均匀重要性 4-bit 量化，非传统均匀 Q4）的异构推理调优过程，核心结论四点：

1. 切入满血 **Strata v0.2.28** 动态热专家缓存并锁定单 CCD 8 线程后，单路 Decode 从最初 `16.6 tok/s` 提升至 128K 满窗 `61.2 tok/s`、256K 满窗 `57.9 tok/s`，32K 外挂 `Q8_0` MTP 的投机优化峰值达 `92.1 tok/s`；
2. 剥离结构化语料与思考链的草稿红利后，关 `<think>` 或 5.1% 低接受率下的真实物理底盘为 `51 ~ 61 tok/s`；
3. **256K** 是 8GB 显存兼顾速度与显存安全的实测上限，512K YaRN 会因热缓存枯竭与 WDDM 换页发生性能坍塌；
4. 在 61K 本地编程长会话与跨机网关混合负载验收中，128K 主力档 Decode P50 为 `69.1 ~ 85.7 tok/s`（代码与短步工具调用峰值可破 `100 tok/s`，`hard_bench_16` 单题最高 `104.2 tok/s`），但 64K/128K 多针检索仅召回 `7/8`，长上下文吞吐与可靠性需分开评估。

手里这台 8GB 显存笔记本一直处在比较尴尬的区间：跑 7B/8B 小模型写点简单脚本还行，面对几万行代码库或复杂重构就有些吃力；硬上 35B Q4，8GB 显存稍微越界就会触发 Windows 静默换页；退一步压到 2-bit，精度损失又比较明显。趁着有空，我拿 `Qwen4-35B-A3B` 的 `UD-IQ4_XS` 跑了 200 多组对照测试，把排查过程、参考脚本和原始数据整理进本仓库。这里记录的只是我在这套特定硬件上摸索出来的一种方案和思路，谈不上标准答案，欢迎大家在 Issue 里交流不同平台的实测数据或更优思路。

其实一开始动念头折腾，纯粹是被对比刺激到了：之前在这台机子上跑过 `Qwen3.8-Flash-Next IQ2` 和 `Qwen3.6-35B-A3B`，速度都比刚上手这个 `Qwen4-35B-A3B` 快一截；试着让 AI 帮忙调了几轮参数，给出来的方案也不太给力，偏偏网上又能查到大把别人优化成功的案例。心里不太服气，干脆自己从头拆。前前后后耗掉将近两亿 token、搭进去一整个上午，终于把速度从 `16.6 tok/s` 拉到 128K 满窗 `61.2 tok/s`、32K MTP 峰值 `92.1 tok/s`，实战编程与工具调用里甚至能冲破 `100 tok/s`。看到曲线稳下来的那一刻倒也没多激动，更多是松了口气——这台 8GB 笔记本真不是硬件不行，只是之前一直在错误的路径上使劲。

---

## 1. 测试平台与参考配置

测试机为 ROG 魔霸 7P，硬件规格与实测链路基线如下：

| 组件 | 规格与状态 | 实测关键约束 |
| :--- | :--- | :--- |
| **CPU** | AMD Ryzen 9 7945HX（16C32T，Zen4 双 CCD，AVX-512） | 单 CCD 含 8 物理核共享 32MB L3；跨 CCD 同步存在额外延迟 |
| **系统内存** | 64GB DDR5-5600（可用 63.21 GiB） | 双通道有效带宽约 `60 ~ 65 GB/s` |
| **GPU** | RTX 4060 Laptop（8,188 MiB GDDR6，降压超频 2775 MHz / 16970 Mbps） | Windows WDDM 下经验安全线约 `7,680 MiB`（随桌面常驻应用占用 140 ~ 680 MiB 浮动） |
| **PCIe 链路** | PCIe Gen 4 x8（满速无 ASPM 降频） | `nvcuda.dll` 实测 256 MiB×20 Pinned H2D 带宽为 `13.27 GB/s` |
| **引擎版本** | Strata v0.2.28（control 0.1.75.2 / engine 0.1.75.1，CUDA 13） | 对照引擎：`llama.cpp 1.1.1-dev`（`b13045-330e9e899`，CUDA 13 + Zen4 AVX-512） |

模型选用 `Qwen4-35B-A3B-UD-IQ4_XS`（29.84 GiB GGUF，预处理后约 21.57 GB），主力引擎为 Strata v0.2.28（`strata.exe 0.1.75.1`）。下面是在我这台机器上测出来比较均衡的两套参考组合，对应脚本模板放在本仓库 [`../../../scripts/`](../../../scripts/) 目录中，可结合各自机器的桌面显存底噪和 CPU 拓扑按需调整：

| 参考档位 | 核心参数思路 | Decode 实测 | Prefill 实测 | 峰值显存 / 脚本 |
| :--- | :--- | :--- | :--- | :--- |
| **128K 主力参考**<br>编程 / 长文 / Agent | `--max-context 131072 --pool-workers 8 --kv q4_0 --expert-cache 1600 --spec 2` | `63.6 ~ 75.9 tok/s`<br>（126K 满窗 `61.2`） | `1,322 ~ 1,707 tok/s` | `7,457 ~ 7,535 MiB`<br>[`strata-128k.bat`](../../../scripts/strata-128k.bat) |
| **32K MTP 参考**<br>中短交互 / 补全 | 上述基础 + `--max-context 32768 --mtp <mtp_q8_dir> --spec 3`（256 专家 Q8_0） | `82.2 ~ 92.1 tok/s`<br>（31K 满窗 `87.7`） | `858 ~ 1,375 tok/s` | `7,362 ~ 7,598 MiB`<br>[`strata-32k-mtp.bat`](../../../scripts/strata-32k-mtp.bat) |

> **注**：256K 场景下，将主力配置的 `--max-context` 扩至 `262144` 并保留 `--expert-cache 1600`，在这台 8GB 机器上依然能放得下（250K 满窗 `57.9 tok/s`，显存 `7,480 MiB`）。

---

## 2. 架构原理科普：8GB 显存如何扛住 35B + 256K

35B 参数的 Q4 权重动辄 20~30 GB，能在 8GB 显存上跑出 60+ tok/s 且撑起 256K 上下文，核心在于模型结构与异构存储带宽的匹配，拆开来看主要涉及三个机制。

### 2.1 MoE 稀疏激活与带宽屋顶线（Roofline）

传统 35B 稠密模型每生成一个 Token，计算单元需要把全部 35B 参数从显存扫一遍。`Qwen4-35B-A3B` 则是细粒度稀疏混合专家架构（MoE）：全网 40 层里每层包含 256 个路由专家，单步推理只激活 Top-8（外加少量共享专家），单层实际读取的路由专家比例为：

$$r_{\text{active}} = \frac{8}{256} = 3.125\%$$

单 Token 活跃参数量因此降到约 3B 左右。在 Batch Size = 1 的自回归 Decode 阶段，算术强度（FLOPs / Byte）极低，GPU 算力远未打满，真正的物理瓶颈在于权重搬运带宽：

$$\text{Decode}_{\max} \approx \frac{\text{Effective Bandwidth}}{\text{Bytes Read per Token}}$$

对照这台笔记本的三级存储带宽，各路线的理论上限就非常直观：
- **RTX 4060L GDDR6 显存带宽**：约 `272 GB/s`（最快，但容量只有 8GB）
- **双通道 DDR5-5600 内存带宽**：约 `60 ~ 65 GB/s`（容量 64GB，足够放下全量冷专家）
- **PCIe 4.0 x8 总线带宽**：实测 `13.27 GB/s`（最窄的通路）

如果让大量冷专家权重经 PCIe 搬给 GPU 计算，速度会被锁死在 `13.27 GB/s` 这道墙下；如果把高频热专家留在 `272 GB/s` 的显存里，未命中的冷专家由 CPU 吃 `60 GB/s` 的 DDR5 就地算完、PCIe 只传几 KB 激活向量，就能绕开总线瓶颈。

### 2.2 混合注意力架构（30×GDN + 10×QSA）压扁 KV Cache

传统 40 层全注意力模型在 256K 上下文下，光 KV Cache 就会占掉十几 GB。`Qwen4-35B-A3B` 采用 **3:1 混合周期架构**（每 3 层线性注意力 Gated DeltaNet / GDN 接 1 层全注意力 QSA，全网共 30 层 GDN + 10 层 QSA）。线性注意力层维护的是固定尺寸的循环状态（Recurrent State），无论上下文是 2K 还是 256K，30 层 GDN 状态总占用都固定在约 `63 ~ 68 MiB`；随上下文线性增长的只有那 10 层全注意力。

叠加 `--kv q4_0` 量化后，实测 32K KV Cache 仅占 `0.19 GiB`，扩到 128K/256K 仍能给 GPU 热专家缓存留出足够空间。也因为只有 1/4 的层存在 $O(L)$ 的 Decode 注意力读取开销，上下文拉长时速度衰减很平缓。

### 2.3 外置 PLE 词表（Per-Layer Token Embedding）

Qwen4 引入了体量较大的逐层词表嵌入（`per_layer_token_embd.weight`，在 `UD-IQ4_XS` 和 `IQ2_M_XL` 中占 `10.7 ~ 20.7 GiB`）。词表查询属于极度稀疏的按 ID 索引读取，将其锁在系统内存（`--ple-io ram`）由 CPU 查表后拷入 GPU，实测单 Token 的 `PLE gather (host)` 耗时仅 `12.8 ~ 20.4 μs`（约 0.02 ms），在几十毫秒的单步总耗时里占比不到 0.05%，几乎零损耗地换回了十几 GB 显存。

---

## 3. 四次架构演进与瓶颈排查

整个调优经历了四次明显拐点，每次凭直觉以为“应该更快”的改动，基本都先撞上了某种底层硬件限制。图 1 汇总了演进轨迹与四道瓶颈：

![图 1：RTX 4060 Laptop (8GB) + 7945HX 运行 Qwen4-35B-A3B 的速度演进路径与四道硬件瓶颈](../../../charts/v1/fig1_evolution_bottlenecks.png)

*图 1：RTX 4060 Laptop (8GB) + 7945HX 运行 Qwen4-35B-A3B 的速度演进路径与四道硬件瓶颈*

### 3.1 阶段一：官方 `.strata` 压缩包与 PCIe 带宽墙（16.6 → 46.8 tok/s）

最初使用官方打包的 `Balanced.strata`（21.08 GiB），默认跑 1764-token 编码 Prompt 时 Decode 只有 `16.6 tok/s`，Prefill `159.3 tok/s`。将二进制里提取出的 80 个 `STRATA_*` 环境变量逐项做控制变量筛查，压低 `--vram-reserve 250`，开启净收益组合（`STRATA_Q4_PF_I8=1`、`STRATA_Q4_MOE_TC=1`、`STRATA_Q4_GRAPH=1`），并排查出此前强制结束进程导致 `q4lite-usage` 热度表未落盘的问题——改用正常 `/unload` 持久化并经 6 领域预热重载后，VRAM 驻留专家数从 1,698 升至 2,146（占总专家 21.0%），Decode 才拉到 `23.3 ~ 25.1 tok/s`。

随后试了体积仅 10.70 GiB 的 `Q2 Compact.strata`，32K 下测得 `44.3 ~ 46.8 tok/s`，128K 跌到 `41.1 tok/s`；挂载 GGUF 格式的 MTP 则报 `Invalid .strata magic`。开启 `STRATA_Q4_TIMING=1` 抓单 Token 剖析日志后，根因就明确了：

```text
STAT prefetch_hit=0 h2d_mb_per_tok=455.13 ssd_mb_per_tok=0 decode_tps=16.23 prefill_tps=31.2
q4lite timing: PLE gather (host) 20.4 us per single-token forward over 63 calls
drive reads of experts: 0 (every expert was in VRAM or pinned RAM)
```

`.strata` 走的是旧引擎 `strata-q4-lite.exe`，不支持 CPU 端计算冷专家。未命中显存的 ~80% 冷专家每 Token 都要经 PCIe 搬运 `455.13 MB` 到 GPU，按实测 PCIe 4.0 x8 带宽核算理论天花板：

$$\text{Roofline}_{\text{PCIe}} = \frac{13.27\text{ GB/s}}{0.455\text{ GB/tok}} \approx 29.2\text{ tok/s}$$

扣除内核启动与同步开销，实际速度被物理限制在 `23 ~ 25 tok/s` 区间，单纯调环境变量无法突破。

### 3.2 阶段二：`llama.cpp` 绕开 PCIe 与 WDDM 换页红线（45.5 ~ 60.3 tok/s）

第二阶段切到 `llama.cpp`（`b13045`，CUDA 13 + Zen4 AVX-512）加载原生 GGUF，通过 `-ncmoe` 让 7945HX 直接吃 DDR5 算冷专家（单 Token 内存端冷专家读取量仅约 `223 ~ 228 MiB`）。配合 `--load-mode none` 消除 mmap 缺页中断、物理核绑核（`-C 0x55555555 --cpu-strict 1 --prio 2 --poll 100`）、`-ub 512` 压缩临时缓冲及原生 draft-mtp，速度立刻翻倍：`UD-IQ4_XS` 32K 达到 `51.0 ~ 51.95 tok/s`，128K（`-ncmoe 35`）稳在 `45.5 ~ 47.6 tok/s`；同平台 `IQ2_M_XL` 在 32K 复用下最高测到 `60.32 tok/s`。

这一阶段暴露出两道硬约束（详见图 3 左）：
- **Windows WDDM 7,680 MiB 经验安全线**：8,188 MiB 物理显存扣除系统合成器与后台应用占用后，实际可用空间会随桌面负载浮动；本机实测推理峰值一旦越过 `7,680 MiB` 约 100~200 MiB（例如 `IQ2_M_XL` 压到 `-ncmoe 26`，显存 7,882 MiB），WDDM 不会报错，而是静默换页到共享内存导致 Turn 2 掉速 `3.25 tok/s`；`UD-IQ4_XS` 在 128K 越界（`7,848 ~ 7,901 MiB`）时同样出现长文抖动。
- **静态按层卸载的上限**：为了守住 `7,680 MiB`，128K 下 `UD-IQ4_XS` 只能配 `-ncmoe 35`——40 层里 GPU 只常驻 5 层（12.5%），其余 87.5% 全压在 CPU 上；扩展到 256K（`-ncmoe 36`）后单路 Decode 降至 `21.0 tok/s`。

### 3.3 阶段三：本地 `prepare` 进满血 `strata.exe` 与双 CCD 线程争抢

第三阶段使用 Strata v0.2.28 工具链，对已有 `UD-IQ4_XS` GGUF 执行离线 `prepare`（耗时 59 秒，生成 21.57 GB 预处理目录），切入满血 `strata.exe`。同期也测试了 `IQ2_M_XL`，66 秒转换完成，但启动 `strata.exe 0.1.75.1` 时报错未实现 `IQ2_S` (ggml type 22) 的 GPU 内核，因此后续全线聚焦 `UD-IQ4_XS`。

满血 `strata.exe` 以全局动态热专家缓存取代了静态按层卸载。由于 MoE 路由专家的激活分布呈现明显的 Zipfian 长尾局部性，`--expert-cache 1600 --expert-cache-per-layer` 在显存中只占约 `2.65 GiB`，却跨全网 40 层拿到了 `65.7% ~ 73.4%` 的 GPU 命中率；叠加融合 Prefill 内核，128K 长文 Prefill 跃升至 `1,705.2 tok/s`。

这里踩到一个很反直觉的坑：沿用 `llama.cpp` 的 16 物理核经验将 `--pool-workers 16` 时，Decode 反而暴跌到 `11.0 tok/s`（Turn 2 仅 `9.4 tok/s`）。结合 Zen4 拓扑排查原因（见图 3 右）：GPU 接管七成专家后，CPU 只处理零星冷专家，单次任务粒度极小，瓶颈从算力吞吐转成了同步与调度延迟。16 workers + 1 host 共 17 个活跃线程在 16 个物理核上互抢，外加 7945HX 双 CCD 跨 Infinity Fabric 同步开销，把时间全耗在了调度上。将线程减半改为 `--pool-workers 8` 独占单颗 CCD（共享同一块 32MB L3 缓存）后，速度直接跳到 `63.6 ~ 75.9 tok/s`（1764-tok 场景 `63.8 ~ 75.9`，19.8K 长文 `63.6 ~ 65.3`）。

### 3.4 阶段四：外挂 `Q8_0` MTP 的显存博弈（32K 破 90，128K 倒退）

为了测试神经草稿头（Multi-Token Prediction, MTP）的收益，我从 `unsloth/Qwen4-35B-A3B-GGUF` 单独获取了 256 专家版 `mtp-Qwen4-35B-A3B-Q8_0.gguf`（2.01 GB；512 专家的 Flash-Next 版结构不兼容，而 `UD-IQ4_XS` 内置 `blk.40` 为 `IQ4_NL`，当前转换脚本仅支持 `Q8_0`），通过 `tools/mtp_qwen4_rt.py` 转为 `mtp-rt-q8`（`dense.bin` 1.07 GiB + 256 专家 816 MiB）。

在固定 8GB 显存预算下，投机解码的净加速比取决于两项的权衡：

$$\text{Speedup}_{\text{net}} = \frac{E[\text{accepted tokens / step}]}{1 + \text{overhead}_{\text{draft}}} \times \frac{v_{\text{base}}(C_{\text{after}})}{v_{\text{base}}(C_{\text{before}})}$$

实测在 32K 与 128K 上走向了相反结果（见图 3 右）：
- **32K 下**：KV 占用极小，塞进 `mtp-rt-q8` 后仍能保住完整的 `--expert-cache 1600`（$C_{\text{after}} = C_{\text{before}}$），配合 `--spec 3`（接受率 `74.4% ~ 75.1%`），MTP 投机优化峰值冲上 `82.2 ~ 92.1 tok/s`，显存 `7,362 ~ 7,598 MiB`；
- **128K 下**：显存已贴近红线，硬塞 `~1.1 GiB` 的 MTP 被迫把热缓存从 1600 砍到 1000 ~ 1200，GPU 命中率跌至 `52.3% ~ 61.5%`，最终只跑出 `57.1 ~ 65.3 tok/s`，反而不如不挂 MTP、保住 `c1600` 的 `63.6 ~ 75.9 tok/s`。

因此我将两种场景拆开：32K 用 MTP 换爆发，128K/256K 把显存全留给热专家缓存。

![图 3：Windows WDDM 7,680 MiB 换页红线（左）与 7945HX 线程争抢 / 128K MTP 缓存折损对照（右）](../../../charts/v1/fig3_hardware_boundaries.png)

*图 3：Windows WDDM 7,680 MiB 换页红线（左）与 7945HX 线程争抢 / 128K MTP 缓存折损对照（右）*

---

## 4. 长上下文分位、512K 坍塌边界与 Think 开关

为排除前缀缓存干扰，全分位压测均强制 `cache_n = 0`（每档独立前缀，全量实算 Prefill + 256 tok Decode），结果汇总见下表与图 2：

| 配置档位 | 测试分位（满窗占比） | Prefill (tok/s) | Decode (tok/s) | 峰值显存 / 对比 `llama.cpp` |
| :--- | :--- | :--- | :--- | :--- |
| **32K MTP** (`c1600`) | 2K → 16K → 31K (93.1%) | `1,129 → 1,375 → 1,336` | `83.8 → 92.1 → 87.7` | `7,551 ~ 7,598 MiB`<br>Decode `2.0× ~ 2.4×` |
| **128K** (`c1600`) | 2K → 32K → 64K → 126K (95.8%) | `1,132 → 1,707 → 1,650 → 1,595` | `62.6 → 62.8 → 63.1 → 61.2` | `7,498 ~ 7,535 MiB`<br>126K：PP `3.27×` / TG `1.68×` |
| **256K** (`c1600`) | 2K → 64K → 128K → 250K (96.0%) | `1,292 → 1,349 → 1,275 → 1,226` | `56.8 → 60.0 → 56.3 → 57.9` | `7,480 ~ 7,488 MiB`<br>250K：PP `3.57×` / TG `2.76×` |
| **512K YaRN** (`c200`) | 2K → 128K (28.2%) | `174.1 → 85.8` | `25.1 → 24.9` | `7,832 ~ 7,893 MiB`<br>触发换页，128K 耗时 `28.8 min` |

![图 2：上下文分位压测对比（2K → 250K 全量实算，含 512K YaRN 换页失败点）](../../../charts/v1/fig2_context_scaling_comparison.png)

*图 2：上下文分位压测对比（2K → 250K 全量实算，含 512K YaRN 换页失败点）*

从曲线形态可以看到几个有意思的规律：
- **Prefill** 呈“爬坡—平台—微降”走势，2K 时因未填满首个 `--prefill 4096` 分块仅 `~1,130 tok/s`，16K~32K 进入满载平台（峰值 `1,707.4 tok/s`），到 126K 满窗仍保留 `1,594.8 tok/s`（微降 6.6%）。
- **Decode** 则近乎一条水平直线，128K 全量 7 个实测分位（2K/8K/16K/32K/64K/96K/126K，Decode 依次为 `62.6 / 61.2 / 64.4 / 62.8 / 63.1 / 58.7 / 61.2 tok/s`）的标准差仅 `1.83`，显存波动不到 `40 MiB`；256K 推到 `251,544 tokens` 依然有 `57.9 tok/s`，领先同分位 `llama.cpp`（`21.0 tok/s`）达 **2.76 倍**。
- **512K YaRN 物理墙**：测试 512K YaRN（`--max-context 524288 --rope-scaling yarn --rope-scale 2`）时碰到了物理墙：仅 `q4_0` KV Cache + 稠密基础权重（`1,500.66 MiB`）+ 状态缓冲就直接占满 `7.58 / 8.00 GiB`，`--expert-cache 800+` 全部启动失败，砍到 `200` 才勉强加载（显存 `7,887 MiB`，仅余 `70 MiB`），触发 WDDM 换页后 128K Prefill 跌至 `85.8 tok/s`，单次跑了 `28.8 分钟`。至少在 8GB 显存上，**256K 已经基本触及兼顾速度与显存安全的上限**。
- **关闭 Think（`reasoning_effort="off"`）对照**：32K MTP 为 `71.1 ~ 85.2 tok/s`，128K 为 `50.9 ~ 60.1 tok/s`（126K 满窗 `57.3`），256K 为 `50.3 ~ 54.8 tok/s`（250K 满窗 `50.3`）。表面 Decode 降幅约 3% ~ 14%（128K 满窗由 `61.2` 降至 `57.3 tok/s`，降约 6.4%；256K 满窗由 `57.9` 降至 `50.3 tok/s`，降约 13.1%），主要是少了思考链里高重复率的模板词、草稿没那么好猜；但省掉了大量推理 token，直接输出 92~120 个答案 token，实际拿到完整回复的等待时间反而缩短了一半，128K 端到端总吞吐升至 `1,600.82 tok/s`。

---

## 5. 局限性（Threats to Validity）与生产级验收

前面 `92.1 tok/s` 的测试集存在三个明显局限：语料为结构化遥测日志、领域单一、且开启了 `<think>` 叠加 256 tok 短输出，把 MTP 接受率推到了 `75.1%`。剥离草稿红利后，更有参考价值的底盘数据来自三处：
1. 128K 档 8K 分位在草稿接受率跌至 `5.1% (2/39)` 时仍有 `61.2 tok/s`；
2. 关 Think 全分位落在 `50.3 ~ 60.1 tok/s`；
3. Prefill 不吃草稿红利，`1,225 ~ 1,707 tok/s` 是实打实的硬件吞吐。

为检验 128K 主力档在真实环境下的表现，我在不关闭日常浏览器与 IDE 的桌面底噪下跑了三轮生产级验收：

![图 4：合成峰值与真实生产负载去水分对照（左）及本地编程代理 5 轮 61K 长会话稳定性（右）](../../../charts/v1/fig4_production_acceptance_reality.png)

*图 4：合成峰值与真实生产负载去水分对照（左）及本地编程代理 5 轮 61K 长会话稳定性（右）*

1. **本地 `pi` 编程器 5 轮连续会话**：同一会话不清空上下文从 `7.9K` 滚到 `61.5K`，累计输出 `48,381 tokens` 并产出 678 行代理服务与单测代码。KV 复用率 `98.7% ~ 99.9%`，TTFT `325 ~ 890 ms`，Decode **P50 `85.65 tok/s` / P90（最慢 10% 下限）`62.75 tok/s`**。需要说明的是，如此高的 KV 复用率验证的是长会话稳定性与前缀缓存效率，并不能替代第 4 节中 `cache_n = 0` 的独立长上下文冷启动测试。后台 1,792 条每 2 秒一次的硬件采样里，最高显存仅 `7,113 MiB`，最高温 `79.52 °C`，最低可用物理内存 `18.74 GB`。
2. **跨机 API 网关混合负载（17 项实战）**：经内网穿透网关转发（`temperature=0.65, top_p=0.95`），17 条请求全部 HTTP 200 零超时，全局 Decode **P50 `69.10 tok/s` / P90 `61.46 tok/s` / 最差 `60.66 tok/s`**。高熵 850 字中文散文 `61.72 tok/s`；6 轮 ReAct Agent（含报错自纠）JSON 合法率 100%、工具调用零幻觉；2×16K 并发排队正常完成。不足之处也如实记录：**64K 与 128K 多针检索均只召回 `7/8 (87.5%)`**，未达 90% 预期——这也说明长上下文的吞吐性能与检索可靠性必须分开评估；另 M1/M2 数学题在 1500~2000 输出上限下因思考链过长被截断。
3. **硬核题集与 KV 量化一致性**：在 `hard_bench_16`（MATH-L5 / AIME 2024 / BigCodeBench-Hard）中拿下 **`10 / 16 (62.5%)`**，平均 Decode `78.02 tok/s`（最低 `67.53`，总耗时 `286.65 s`），对比此前 `Balanced.strata`（`9/16`、`23.28 tok/s`、`900.04 s`），在 16 题小样本与跨量化包条件下正确率持平略高（不足以作显著性结论），但端到端耗时缩短了约三分之二。另在 `temperature=0` 下对照 `--kv q4_0` 与 `--kv int8`，三道数学题及 64K 单针召回结果完全一致。

> **实际编程与工具调用中的破百峰值与主观体感** — 在上面几轮偏真实生产的测试里，当模型处理结构化代码补全、短步 JSON 或工具调用时，Decode 实际多次冲破了 `100 tok/s`：`hard_bench_16` 单题峰值达到 `104.24 tok/s`，跨机网关的 ReAct 短步工具调用（`react_step_2 / 4 / 5`）实测飙到 `136.2 ~ 187.4 tok/s`，本地 `pi` 编程器首轮 9 次交互的整轮均值也有 `96.17 tok/s`。这类破百表现主要得益于高前缀命中率与代码/JSON 的高草稿接受率，不代表高熵散文的常态速度；但落实到日常在 `pi` 里连续写代码、挂远端网关跑 Agent 的体感上，上下文滚到 60K 依然很跟手，基本告别了以前那种盯着光标一个字一个字蹦的焦躁感。当然，64K/128K 多针检索掉了一针也提醒我，长上下文下速度稳住不等于细节百发百中，关键业务还是得留个复核习惯。

---

## 6. 两个选型观察

- **8GB 显存下的 `UD-IQ4_XS` 与 `Q4_K_M`** — 在我的日常代码与问答使用中，两者主观体感精度接近（未做同条件 PPL 基准对照），但 `UD-IQ4_XS`（基于重要性矩阵的非均匀量化，并非标准均匀 4-bit，对敏感层保留高精度）体积小了 `10% ~ 15%`。在 8GB 显存这种紧约束环境下，这 10%~15% 会转化为双重收益：同样 `2.65 GiB` GPU 热缓存能多容纳专家槽位以拉高命中率，未命中的冷专家从 DDR5 读取的字节数也同步减少。MoE Decode 阶段主要受限于内存带宽而非 CPU 算力，7945HX 上 AVX-512 查表反量化的开销几乎可以忽略。
- **动态热缓存 vs 静态按层卸载** — 市面上不少桌面端 GUI 底层封装的是标准 `llama.cpp`。在 24GB/32GB 显存环境下全量加载进 GPU 时，这类前端非常省心；但在 8GB 显存跑 35B 长上下文时，静态按层卸载在 128K/256K 下的 GPU 利用率会被压得很低（本机仅 12.5%）。如果追求长上下文吞吐，引入 GPU 全层动态热缓存会是一条更值得尝试的路线。

---

## 7. 复现思路与仓库文件指引

下面仅列出最小化的转换与启动思路（路径均用占位符表示），完整参数脚本与原始日志可在仓库对应目录查阅，欢迎按各自硬件环境自行调整。

```bash
# 1. 将本地 UD-IQ4_XS GGUF 预处理为 Strata 格式（约 1 分钟，占 ~21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2.（可选，仅 32K MTP 档需要）转换 256 专家 Q8_0 MTP（勿混用 512 专家 Flash-Next 版）
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"

# 3a. 128K 主力参考（将 --max-context 改为 262144 即为 256K）
strata.exe serve "<prepared_model_dir>" \
  --max-context 131072 --prefill 4096 --kv q4_0 \
  --expert-cache 1600 --expert-cache-per-layer --ple-io ram \
  --pool-workers 8 --spec 2 --conversation-cache-mib 10496 \
  --host 127.0.0.1 --port 8080

# 3b. 32K + Q8_0 MTP 参考
strata.exe serve "<prepared_model_dir>" \
  --max-context 32768 --kv q4_0 \
  --mtp "<prepared_model_dir>/mtp-rt-q8" --spec 3 \
  --expert-cache 1600 --expert-cache-per-layer --ple-io ram \
  --pool-workers 8 --host 127.0.0.1 --port 8080
```

> **注**：不同 CPU 拓扑的甜点线程数差异较大（例如 Intel 大小核或单 CCD 8 核锐龙），实测中从物理大核数减 1~2 开始向上摸索通常会比较稳妥。

### 仓库目录结构

- [`../../../scripts/`](../../../scripts/)：两套 Strata 参考启动脚本（128K 主力 / 32K MTP），以及备用的 `llama.cpp` 32K/128K 调优脚本模板
- [`../../../benchmarks/`](../../../benchmarks/)：200+ 组对照测试汇总 Excel（`zh/` 与 `en/`）与各轮压测、硬件监控、网关验收的原始 CSV / JSON 数据（`raw/`）
- [`../../../charts/v1/`](../../../charts/v1/)：本文引用的 4 张实测可视化图表（`fig1_evolution_bottlenecks.png` ~ `fig4_production_acceptance_reality.png`）

以上记录仅代表我在这台 8GB 笔记本上的阶段性探索。如果各位在 8GB/12GB 显存、Intel 平台、32GB 内存或 Linux 裸机环境下测出了更有意思的甜点组合或新思路，欢迎直接提 Issue / PR 交流，权当抛砖引玉。
