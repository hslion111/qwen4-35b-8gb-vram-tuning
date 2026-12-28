# Ling-3.0-tiny (7.9B-A1B) 极限榨干三轮终局报告（恒定饱和并发 + 原生 `UBTREE` & `draft CUDA Graph`）

- **测试平台**：Windows 11 + WSL2 Debian，RTX 4060 Laptop 8GB（Ada Lovelace `sm_89` / CC `8.9` / `8,188 MiB` 物理显存 / **`<= 7,680 MiB` WDDM 安全红线**），Ryzen 9 7945HX，64GB RAM
- **权重与基线纪律**：全程只读复用 `Ling-3.0-tiny-int4`（`5.5G`，INT4-QAT）+ `Ling-3.0-tiny-UBTree`（`0.35G`）及 `ubtree_as_dflash_shim`；原版 `/opt/sglang-env/venv`（`sglang 1.0.1`）零改动；原生 `UBTREE` 实验完全隔离在 `/opt/sglang-env/sglang_ubtree_src`。
- **原始数据**：[`ceiling_push_steady_results.csv`](../../../benchmarks/raw/ling3-tiny/ceiling_push_steady_results.csv)、[`ceiling_push_r2_ubtree_smoke.json`](../../../benchmarks/raw/ling3-tiny/ceiling_push_r2_ubtree_smoke.json)、[`ceiling_push_r3_results.csv`](../../../benchmarks/raw/ling3-tiny/ceiling_push_r3_results.csv)、[`ceiling_push_r3_results.json`](../../../benchmarks/raw/ling3-tiny/ceiling_push_r3_results.json)。

---

## 1. 终极四象限总表（RTX 4060 8GB × `Ling-3.0-tiny`）

> 明确区分 **稳定生产基线（Windows `llama.cpp` / 原版 WSL2 `sglang 1.0.1`）** 与 **隔离实验态（`AsaHIXx/sglang` `asahi/ubtree` commit `4439bb38` + 1 行阈值补丁）**。

| 象限 / 引擎与版本状态 | 典型场景与核心配置 | 核心实测吞吐 (tok/s) | 峰值显存 / 距 `7,680` 余量 | 质量与一致性门禁 | 工程定位与推荐结论 |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **象限 1：Windows `llama.cpp` (`b13045`, `Q4_K_M`, 稳定基线)** | 单路 `bs=1`（`-bs`）<br>`batched-bench B=80` / `server np=64` | 单路：**`194–200.3`**<br>批测：`1,626.66` / 服务墙钟：`1,155.57` | `~6,000` / `7,238` (`+442`) / `6,712` (`+968`) | 无损基线 | **单路通用/长上下文最稳兜底**（16K/128K 无投机回退、零 WDDM 边界风险） |
| **象限 2：WSL2 原版 `sglang 1.0.1` 恒定饱和并发（稳定基线）** | `fp16` KDA + `bf16` KV (`C=80`)<br>`fp16` KDA + `fp8_e4m3` KV (`C=96`)<br>（禁用 Prefill CG + 禁用 RadixCache） | `C=80`：`steady_stream=1,894.82` / `srv_med=2,696.69`（平滑到达 `TTFT p50=101.7 ms`）<br>`C=96`：**`steady_stream=2,068.80`** / **`srv_med=3,032.10`** (`p90=3,291.04`, `max=3,694.96`) | `C=80`：**`7,631` (`+49`)**<br>`C=96`：`7,673` (`+7`，桌面波动可越线)<br>`C=104`：`7,900` (`-220` 越线) | 16K 双针 NIAH + 5 题抽检全过 | **高并发吞吐之王**：生产推荐 **`C=80 bf16 KV`**（抗桌面波动）；`C=96 fp8` 为纯空载物理极限 |
| **象限 3：WSL2 原版 `sglang 1.0.1` + `DFLASH` 垫片（稳定基线，无草稿图）** | `bs=1`, `target=triton`, `draft=triton`, `fp8_e4m3 KV`, `ReplaySSM-spec` | `math_3413`：**`500.59–503.74`** (`al=7.42`)<br>`code_bench_512`：**`244.82–249.42`** (`al=3.52–4.06`)<br>`1K/4K thinking`：`200.97–220.96` | `7,620` (`+60`)；收紧 `bs=1`（见 Round 3 `dcg_off`）：**`7,434` (`+246`)** | **4/4 全过 + `greedy_zh` 100% 逐字节一致** | **单路极速生产推荐**：数学 `2.6×` / 代码 `1.28×` 于 `llama.cpp`，且严格无损逐字节一致 |
| **象限 4：隔离 `asahi/ubtree (4439bb38)`（实验态：原生 `UBTREE` + `draft CUDA Graph`）** | 原生 `UBTREE`：Hopper (`sm_90`) 专属 FA3+MLA 硬阻塞<br>`DFLASH + draft CUDA Graph`（1 行阈值补丁）：`bs=1` / 收紧 KV `bs=[1,2,4]` | `bs=1 dcg=ON`：`math=513.28`、`code=235.26`、`1K/4K on=226.62/215.99`、`16K on=123.54`<br>`bs=1 dcg=OFF` 对照：`math=511.81`、`code=248.44`、`4K off=146.26`<br>`bs=2/4 4K off`：`agg_dec=181.77 / 163.55`（仍倒挂于 AR `192.45 / 254.10`） | `bs=1 dcg=ON`：`7,634` (`+46`)<br>`bs=1 dcg=OFF`：`7,434` (`+246`)<br>`bs=4 tightKV dcg=ON`：`7,540` (`+140`) | `math/merge/json` 过，但 **`dcg=ON` 导致 `greedy_zh` 逐字节分叉 (`False`)**；`dcg=OFF` 为 `True` | **实验结论（不推荐替代原版生产）**：证实 `draft CG` 可在 8GB 捕获但无净提速且破坏贪心逐字节一致性 |

---

## 2. Round 1：恒定饱和并发压测（Continuous Arrival）与 SSM Dtype 快检

- **SSM Dtype 只读快检**：`sglang 1.0.1` `--mamba-ssm-dtype` 仅原生支持 `{float32, bfloat16, float16}`（无活跃态 `int8`/`fp8`；`--enable-int8-mamba-checkpoint` 仅压缩 RadixCache 检查点，不降低运行槽位 `~9.44 MiB/slot`）。
- **60s 稳态窗口压测实测**（剔除前 10s 爬坡与尾部收尾，总完成 `416–672` 请求，0 报错）：

| Run ID | KV Dtype | 配置 (`C` / `prompt` / 到达形态) | 稳态窗 / 总完成 | `steady_agg_wall` | `steady_stream_wall` | `srv_med` / `srv_p90` | `obs_B` | `TTFT p50` (ms) | 峰值显存 (MiB) | 距 `7,680` 余量 |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `r1_steady_bf16_C80_uniq` | `bf16` | `C=80`, `pt=435.7`, 独立前缀, `stagger=1.5s` | 480 / 560 | **2,048.00** | 1,894.82 | 2,696.69 / 3,153.89 | `80/80` | 1,680.7 | **7,631** | **`+49`** |
| `r1_steady_fp8_C96_uniq` | `fp8_e4m3` | `C=96`, `pt=435.7`, 独立前缀, `stagger=1.5s` | 480 / 672 | **2,048.00** | **2,068.80** | **3,032.10** / **3,291.04** | `96/96` | 2,109.7 | **7,673** | **`+7`** |
| `r1_steady_fp8_C104_uniq` | `fp8_e4m3` | `C=104`, `pt=435.6`, 独立前缀, `stagger=1.5s` | 467 / 571 | 1,992.53 | 1,720.42 | 2,457.97 / 2,748.21 | `78/104` | 2,708.9 | 7,900 | **`-220` (越线)** |
| `r1_steady_fp8_C80_shared` | `fp8_e4m3` | `C=80`, `pt=427.5`, **共享前缀 (Radix=ON)** | 308 / 416 | 1,314.13 | 1,233.32 | 1,480.76 / 1,891.84 | `28/80` | 11,884.0 | 7,468 | `+212` |
| `r1_steady_bf16_C80_p270` | `bf16` | `C=80`, `pt=263.9`, 独立前缀, **`stagger=8.0s`** | 435 / 550 | 1,856.00 | 1,860.86 | 1,852.07 / 2,114.50 | `79/80` | **101.7** | **7,636** | **`+44`** |
| `r1_steady_fp8_C96_p270` | `fp8_e4m3` | `C=96`, `pt=263.9`, 独立前缀, **`stagger=8.0s`** | 467 / 576 | 1,992.53 | 1,929.40 | 1,824.74 / 2,837.19 | `95/96` | **125.8** | 7,890* | **`-210`* (桌面波动)** |

- **Prefill 占空比闭环机理**：连续到达下每完成 96 条请求产生 `24,576` output tokens（`3,032 tok/s` 耗时 `8.10s`）的同时必须立刻 Prefill `41,827` prompt tokens（无 Prefill CG 约 `3.80s`），理论稳态墙钟上限 `24,576 / 11.90 = 2,065.2 tok/s` 与实测 `2,068.80 tok/s` 误差仅 **`0.17%`**。共享前缀 RadixCache 在混合 Mamba 下触发 `3×` 槽位预留且 `cached_tok=0`，吞吐暴跌 `-40.4%`（相对 `C=96 fp8 uniq`）/ `-34.9%`（相对同并发 `C=80 bf16 uniq`）。

---

## 3. Round 2：原生 `UBTREE` `sm_89` 三层硬阻塞实证与 `draft CUDA Graph` 解锁

- **隔离部署**：在 `/opt/sglang-env/sglang_ubtree_src` 隔离拉取 `AsaHIXx/sglang` `asahi/ubtree`（commit `4439bb389ee31924cdbfa0f06ad75d6c60a672bc`，PR `#44050` 仍为 `open/unmerged`）；通过 `NCCL_CUMEM_ENABLE=0 NCCL_BUFFSIZE=65536 NCCL_MAX_NCHANNELS=1` 将单卡默认多 NCCL 通信组显存占用从 `2.60 GiB` 压降至 `0.074 GiB`。
- **原生 `UBTREE` 在 RTX 4060 (`sm_89`) 上的三层 Hopper (`sm_90`) 专属硬阻塞**：
  1. `ubtree_components/config.py:222`：`ValueError: UBTREE target attention requires FA3`（`UBTreeVerifyInput` 仅实现于 FA3，未实现于 `triton`/`flashinfer`）；
  2. `attention_registry.py:343`：`AssertionError: (major == 8 and (_is_sail or not runner.use_mla_backend)) or major == 9`（在 `sm_89` 上禁止 FA3+MLA）；
  3. 直接调用 `sgl_fa3.flash_attn_varlen_func` C++ 内核实测：`unabsorbed_MLA (192/128)` 报 `Only Hopper supports different V headdim`，`absorbed_MLA (576/512)` 报 `head dimension at most 256`；仅草稿 `uniform_GQA (128/128)` 通过。
- **解锁 8GB `draft CUDA Graph`**：定位 `dflash_worker_v2.py:1158` 硬编码 `if available_mem < 1.0:` 门槛（8GB 卡加载主 `5.51 GB` + 草稿 `0.40 GB` 后仅剩 `0.91–0.96 GB`），在隔离层通过 1 行环境变量开关 `SGLANG_DFLASH_DRAFT_CG_MIN_MEM_GB=0.10` 成功捕获 `draft CUDA Graph`（`triton` `6.29s / 0.02 GB`，峰值 `7,350 MiB`；`fa3` `0.82s / 0.00 GB`，峰值 `7,232 MiB`）。

---

## 4. Round 3：全量压测、`greedy_zh` A/B 根因实证与 `bs=2/4` 倒挂检验

### 4.1 单路 `1K/4K/16K (off/on)` 全矩阵（`r3_bs1_dcg_on`，峰值 `7,634 MiB`，`+46 MiB`）

| 用例 | `TTFT` (ms) | `agg_e2e_tg` | **`agg_decode_tg`** | `accept_len` | 对比纯 AR (`135/133/128`) | 对比 `llama.cpp` (`194`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `bs1_1k_off` / `bs1_1k_on` | 25,146.3* / 118.2 | 17.84* / **215.71** | 143.63 / **226.62** | 2.50 / 3.94 | `1.06×` / **`1.68×`** | `0.74×` / **`1.17×`** |
| `bs1_4k_off` / `bs1_4k_on` | 1,903.5 / 491.3 | 91.90 / **179.16** | 139.35 / **215.99** | 2.69 / 4.31 | `1.05×` / **`1.62×`** | `0.72×` / **`1.11×`** |
| `bs1_16k_off` / `bs1_16k_on` | 3,127.0 / 2,963.4 | 65.06 / 72.11 | 107.76 / 123.54 | 2.37 / 4.08 | `0.84×` / `0.97×` | `0.56×` / `0.64×` |

*\*`bs1_1k_off` 触发首请求冷 Triton 编译致 TTFT 偏高，纯解码不受影响。*

### 4.2 严格单变量 A/B 实证（`draft_cg = ON` vs `OFF`）与 4/4 质量门禁

| 指标 | `r3_bs1_dcg_on` (`draft_cg=ON`, `folded=True`) | `r3_bs1_dcg_off_parity` (`draft_cg=OFF`, `folded=False`) | A/B 净差 |
| :--- | :---: | :---: | :---: |
| **`greedy_zh` 与 AR 逐字节一致** | **`False`**（`al=6.22`） | **`True`（100% 一致，`al=6.72`）** | **归因于实验分支 `draft_cg=ON`** |
| `math_3413` / `code_bench_512` (`decode_tg`) | `513.28` (`PASS`) / `235.26` | `511.81` (`PASS`) / **`248.44`** | `+0.3%` / **`-5.3%`** |
| `bs1_4k_off` (`decode_tg` / `e2e_tg`) | `139.35` / `91.90` | **`146.26`** / **`124.74`** | **`-4.7%`** |
| `merge_intervals` / `strict_json` | `PASS` / `PASS` | `PASS` / `PASS` | 均通过 |
| 峰值显存 / 距 `7,680` 余量 | `7,634 MiB` (`+46 MiB`) | **`7,434 MiB` (`+246 MiB`)** | **`+200 MiB`** |

### 4.3 收紧 KV 的 `bs=[1,2,4]` 红线内草稿图与倒挂检验（`r3_bs4_tightkv_dcg`）

收紧 `--max-total-tokens 10240 --mem-fraction-static 0.94` 后，成功在红线内捕获 `target_verify_cg`（`0.26 GB`）与 `draft_verify_cg`（`0.06 GB`），峰值 **`7,540 MiB` (`+140 MiB`)**。但 `4K think=off` 实测三口径为：
- `bs=1`：`agg_e2e=98.10` / `agg_dec=129.38` / `sum_slot=129.38`（vs AR `133.32`，`-3.0%`）；
- `bs=2`：`agg_e2e=112.27` / `agg_dec=181.77` / `sum_slot=201.22`（vs AR `192.45`，`-5.5%`）；
- `bs=4`：`agg_e2e=150.92` / `agg_dec=163.55` / `sum_slot=379.35`（vs AR `254.10`，`-35.6%`）。

**最终生产建议**：高并发选原版 `sglang 1.0.1` `C=80 bf16 KV`（见 [`start-ling3-tiny-sglang-c80.sh`](../../../scripts/ling3-tiny/start-ling3-tiny-sglang-c80.sh)）；单路数学/代码极速选原版 `sglang 1.0.1` `DFLASH bs=1` 无草稿图（见 [`start-ling3-tiny-sglang-dflash-bs1.sh`](../../../scripts/ling3-tiny/start-ling3-tiny-sglang-dflash-bs1.sh)）；16K–128K 长上下文单路选 Windows `llama.cpp` `Q4_K_M`。
