**中文** | [English](./README_EN.md)

# 8GB 显存笔记本跑 Qwen4-35B-A3B：16.6 → 119.95 tok/s，126K，再到 1M

`RTX 4060 Laptop (8GB)` · `Ryzen 9 7945HX` · `64GB DDR5-5600` · `Windows 11 MSHybrid`

v1.65 还是从原来的提速线讲起。Strata 把 Decode 从 `16.6` 推到 `119.95 tok/s`；12/17 换到 Basalt，是在同一份 GSQ 权重上再测一套引擎。Strata 保住了 16K 峰值，Basalt 在 126K 做到 `112.40`，并把上下文继续推到 1M。

- Strata 的最终成绩：16K `119.95`、126K `110.70`、Code `99.45`、512K `82.0 tok/s`。
- Basalt + DFlash 2 + NVFP4 KV：126K `112.40`，常规代码两请求均值 `106.40`；256K / 512K / 1M 为 `99.5 / 84.0 / 69.0`。
- 1M 单针 NIAH 命中，但首字要等 `645.19` 秒，RAM 用到 `30.73 GiB`。适合集中读长材料，不适合当日常交互窗口。
- `119.95 / 110.70` 是在 2MB 大页有效时测的。`lp=False` 后，GSQ 复测降到 `101.75 / 92.10 / 91.25`。

![Strata 提速主线](./charts/v1.65/zh/fig01_evolution.png)

---

## 现在用哪套

| 场景 | 配置 | 速度 | 备注 |
| :--- | :--- | :---: | :--- |
| 16K 峰值 | Strata + GSQ-IQ3 + Q4S MTP，`expert-cache 1600`、`spec 4` | `119.95` | 先看 `lp=True`；126K 为 `110.70` |
| 日常 128K | Basalt + GSQ-IQ3 + DFlash 2 + NVFP4 KV，`w12 / res450 / kvr32k` | `112.40` | 常规 Code 均值 `106.40`；16K 为 `117.95` |
| 256K–1M | 同上，256K 用 `ple-io=direct`，512K 起改 `ram` | `99.5 / 84.0 / 69.0` | 1M 的 TTFT 是 `645.19 s` |
| 4-bit 对照 | Strata + UD-IQ4_XS，`pcie-frac 0.20`、`spec 3` | `99.70` | 16K `107.60`，Code `90.35` |

**UD、GSQ、STQ 是主模型权重；INT8、NVFP4、k8v4 是 KV Cache。** 两者包的体积和槽位不能混着算。

- `UD-IQ4_XS`：`30.92 GiB`，126K 有 `2,489` 个热槽，留作 4-bit 参照。
- `GSQ-RCO-IQ3_XXS`：`27.37 GiB`，`3,795` 槽。少掉的权重体积换成了热槽，目前综合速度最好。
- `STQ-2.500bpw-8GB`：`24.68 GiB`，槽位 `3,903–4,261`，但 DFlash 2 接受率比 GSQ 低 `21.4%`；126K 为 `109.60`，256K / 512K 为 `82.7 / 71.4`。代码题输出在 `max_tokens=2048` 截断。

NVFP4 KV 每槽约 `0.17 GiB`，int8 是 `0.27 GiB`；前者能留 `3,810` 个热槽，后者是 `3,726`，Pinned RAM 也从 `1.29 GiB` 降到 `0.70 GiB`。速度仍要看任务：`kvr32k` 的 126K 探针里 NVFP4 是 `109.6`、int8 `103.6`，但 `Code_1` 上 int8 能到 `121.5`、NVFP4 只有 `111.9`。所以 NVFP4 是长上下文默认配置，int8 留给固定 `kvr32k` 的代码专项。

`k8v4` 有 `36 MiB shared_delta`，Decode 只有 `66.55 tok/s`，已经淘汰。这里的 FP4 指 KV Cache 和 DFlash 2 投影重打包；没有测原生 NVFP4 主模型包。

---

## v1.5 的三套档位还留着

这三档是 `UD-IQ4_XS + Strata v0.2.28` 的旧配置，峰值 `83.5 tok/s`。后面升级到 0.1.79、系统调优和 GSQ 才走到 `119.95 / 110.70`。保留脚本，方便从 v1.5 一路复现。

| 档位 | 核心参数 | Decode (`cache_n=0`) | Prefill | 峰值显存 | 脚本 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| 128K 主力 | `--max-context 131072 --pool-workers 15 --kv q4_0 --expert-cache 1600` + `profile_real.bin` + `mtp-rt-q4-fixed`，845 槽 | `77.9–97.9`；126K `83.5` | `1,319–1,399` | `7,566–7,634 MiB` | [`strata-128k.bat`](./scripts/strata-128k.bat) |
| 32K 爆发 | 同上，`--max-context 32768 --expert-cache-per-layer`，1,280 槽 | `96.8–100.4` | `1,638–1,675` | `7,524–7,534 MiB` | [`strata-32k-mtp.bat`](./scripts/strata-32k-mtp.bat) |
| 256K 旧档 | 主力档改 `--max-context 262144`，自动卸 MTP，989 槽 | `56.9–63.7` | `1,280–1,318` | `7,388–7,453 MiB` | 改 `max-context` |

128K 峰值离 WDDM 的 `7,680 MiB` 红线不到 50 MiB。桌面程序一抢显存就可能静默换页，可以关浏览器硬件加速，或把 `--expert-cache` 降到 `1400`。

### 四步跑通

需要 [Strata v0.2.28](https://github.com/Niko1221/Strata) 和 [`unsloth/Qwen4-35B-A3B-GGUF`](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)。下载 `UD-IQ4_XS` 和 256 专家版 `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf`，别用 512 专家 Flash-Next 的 MTP。

```powershell
# 1. 预处理 UD-IQ4_XS GGUF（约 1 分钟，占 ~21.6 GB）
python tools/qwen4_split_gguf.py "<path_to_iq4xs_00001.gguf>" "<prepared_model_dir>"
python tools/iq_pack.py "<prepared_model_dir>"

# 2. 转换 256 专家 MTP，再用仓库脚本重打包为 Q4_0
python tools/mtp_qwen4_rt.py "<path_to_mtp_256exp_q8_0.gguf>" "<prepared_model_dir>/mtp-rt-q8"
python ./scripts/repack_mtp_q4.py "<prepared_model_dir>/mtp-rt-q8" "<prepared_model_dir>/mtp-rt-q4-fixed" --strata-ctl "<strata_control_dir>"

# 3. 用混合编程/问答语料录制热度画像
# --expert-profile-save "<prepared_model_dir>/profile.bin" --expert-profile-save-every 1

# 4. 替换 profiles/strata-128k.json 和启动脚本里的路径
.\scripts\strata-128k.bat
```

三个踩坑反复出现：

1. `--mtp-q4 all` 会在 `1,946 MiB` 上再分配 `566.4 MiB`，不是原地替换。要用 [`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py) 从权重格式层重打包。
2. 16 核 CPU 不要设 `--pool-workers 16`。加 host 共 17 个线程，速度会掉到 `11.0 tok/s`；留一核给 host。
3. 128K 要关 `--expert-cache-per-layer`，让 40×256 的 `profile_real.bin` 参与全局调度。这个档位用 `--spec 3`，不是 4。

---

## 硬件前提

下面的经验值来自 v1.5，换机器时要重新算：

- `UD-IQ4_XS` 每 100 个专家槽约占 `165 MiB` 显存。粗算式是 `expert_cache ≈ (可用显存_MiB - 桌面余量_500 - 基础权重_1500 - MTP_1140 - KV与状态缓冲) / 1.65`。Linux 或 12GB/16GB 显卡可以继续往上加。
- `pool-workers` 从物理核数减一做起。7945HX 的双 CCD 可以跑 `w=15`，单 CCD 或大小核 CPU 要从更小值扫。
- 冷专家在 CPU 上算。本机 DDR5-5600 的普通分页约 `46.1 GB/s`，2MB 大页约 `48.4 GB/s`；内存容量和带宽不够，速度会一起降。
- v1.65 的 Basalt 还受 `ple-io`、KV 格式和弹性热槽影响。具体配置见报告 5.2–5.3 节。

---

## 几组结果怎么读（点击展开）

<details>
<summary><strong>Strata 的 16.6 → 119.95 是怎么来的</strong></summary>

原版 `Balanced.strata` 受 PCIe 单通路限制，只有 `16.6`。换小包体到 `46.8`；让 CPU 直接算冷专家、恢复动态热缓存后到 `66.4`；Q4S MTP 把 Q8 的 `1,946 MiB` 压下去，126K 到 `83.5`；关掉独显桌面占用、打开 2MB 大页、升级 0.1.79，到 `107.6`；最后把 UD 换成 GSQ，热槽从 `1,222` 增到 `1,832`，才到 `119.95 / 110.70`。

同一份 GSQ 换到 Basalt 后，126K 是 `112.40`，16K 为 `117.95`。Basalt 不加外部草稿器只有 `67.75`，DFlash 2 是它跑到当前速度的必要部分。把同一个草稿器塞进早期 Strata，每窗只接受 `0.049–0.138` 个 Token；草稿器要和引擎、KV、调度一起配。

</details>

<details>
<summary><strong>128K 到 1M：速度和窗口成本</strong></summary>

![v1.65 上下文伸缩](./charts/v1.65/zh/fig04_context_scaling.png)

GSQ 在 16K / 128K / 256K / 512K / 1M 的 Decode 为 `117.95 / 112.40 / 99.5 / 84.0 / 69.0 tok/s`。1M 用 `997,053` tokens 的单针 NIAH 命中，显存 `7,570 MiB`、`shared_delta=0`。代价也很直接：单窗比 126K 多 `15.14 ms`，热槽从 `3,795` 压到 `2,647`，命中率降到 `68.96%`。

GSQ 在 256K、512K 的多针 NIAH 是 `4/4`，1M 只测了单针。UD 的多针 NIAH 和两道代码题通过；STQ 的 NIAH 通过，代码正文被 2048 输出上限截断。更早的混合场景里，高密度 8 针只有 `7/8`，`tech_qa` 在 32K 是 `0/3`，原因是 256 的输出预算被思考过程吃完了。

</details>

<details>
<summary><strong>没有提速的开关和三次自编译内核</strong></summary>

![v1.65 126K 高阶开关对照](./charts/v1.65/zh/fig07_falsification.png)

在 Basalt 的 `112.40` 上，route-tail-skip 降到 `103.10`，route-prior 是 `100.80 / 99.30`，DRAFT_COST 和 `adapt-every 16` 都是 `101.10`，静态 adapt 为 `90.40`。它们省了一点局部耗时，却把接受率或路由稳定性拉低了。

三次自编译内核也一样：Stage 2 缓存补丁让 Prefill 掉 `18%–19%`；前缀早停让 Code 掉 `2.60%`；AVX-512 SIMD 在 16K / 126K / Code / 512K 分别掉 `2.00% / 2.21% / 1.51% / 4.88%`。微基准的收益没有传到端到端。

此前偶发的 `direct PLE` NIAH 未命中没有在 512K 的 direct/ram 对照里复现。这里只能记“未复现”，不能据此判定精度 Bug。

</details>

<details>
<summary><strong>这些数字的测量条件</strong></summary>

- `119.95 / 110.70` 是 `lp=True` 的历史锚点。12/17 出现 `error 1450` 后，`lp=False` 新测 GSQ 为 `101.75 / 92.10 / 91.25`，UD 为 `82.60 / 83.25 / 76.95`。换系统状态后不能直接横比。
- `106.40` 是 `Code_1 / Code_2` 两个请求的均值。`100.6 / 129.9` 来自 `RingQueue / IntervalMergeDiff` 两道 CodeIQ 验收题，不是同一组样本。
- 12/17 的 1M NIAH 是单次超长召回；v1.6 的 16 轮 Agent 长跑累计 `1,122,034` tokens，测的是连续运行。两组结果不能互换。
- 这次没有 PPL 或完整基准，三个权重包只能按已测的 NIAH、代码题和速度比较，不能写精度排名。

</details>

---

## 文档与数据

v1.65 报告：[中文 PDF](./docs/zh/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65.pdf) · [English PDF](./docs/en/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Report-v1.65-EN.pdf)

原始数据：[v1.65 CSV/JSON 合集](./benchmarks/raw/v1.65/Qwen4-35B-A3B-8GB-Laptop-Tuning-Raw-Data-v1.65.zip)（46 个文件，覆盖 12/16–12/17 的上下文、Basalt、DFlash 2、三权重、INT8/NVFP4、有损路由和 Strata 收尾）。Release 里也带同一份 zip。

- **扩展专题 · Ling-3.0-tiny (7.9B-A1B) 8GB 极限实测**：[`./docs/zh/ling3-tiny/`](./docs/zh/ling3-tiny/README.md) · 含 Windows `llama.cpp`（Q4/Q8 消融、`-bs` 并发、`bench633` 16K 无截断）与 WSL2 `SGLang 1.0.1`（`fp16` KDA 端到端 **`2,115 tok/s`** / 60s 恒定饱和 **`2,068.8 tok/s`**、`DFLASH/UBTree` 单路数学 **`503.7 tok/s`**）、[原始数据](./benchmarks/raw/ling3-tiny/)与[启动脚本](./scripts/ling3-tiny/)

- [v1.65 图表](./charts/v1.65/)：中英文各 `fig01`–`fig08`
- [v1.5 报告与专项](./docs/zh/v1.5/)：旧版 PDF、参数 A/B、1M 代码长跑和多场景评测
- [脚本](./scripts/)：Strata 启动模板、[`repack_mtp_q4.py`](./scripts/repack_mtp_q4.py)、`bench/` 压测脚本
- [v1.5 原始数据](./benchmarks/raw/v1.5/)与 [v1 原始数据](./benchmarks/raw/v1/)

[`v1.65` Release](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.65) · [`v1.5` 归档](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.5) · [`v1.0` 归档](https://github.com/hslion111/qwen4-35b-8gb-vram-tuning/releases/tag/v1.0)

<sub>报告、脚本和模板中的个人路径、主机名、内网地址与密钥均为占位符。v1.65 原始数据 zip 保留原账本内容；NIAH 数据里出现的 “secret passphrase” 是测试目标文本。</sub>
