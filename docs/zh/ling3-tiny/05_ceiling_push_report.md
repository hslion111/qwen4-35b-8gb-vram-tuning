# Round 1 报告：恒定饱和并发压测（Continuous Arrival）与 SSM Dtype 快检

- **任务轮次**：Round 1 / 3（极限榨干任务 `ling3_tiny_ceiling_push_20261228`）
- **测试平台**：`<REMOTE_HOST>`（`<TAILSCALE_IP>`，Windows 11 + WSL2 Debian，RTX 4060 Laptop 8GB / `sm_89` / `8,188 MiB` 总显存 / `<= 7,680 MiB` WDDM 安全红线，Ryzen 9 7945HX，64GB RAM）
- **复用基线**：只读复用 `Ling-3.0-tiny-int4`（`5.5G`，未更换任何权重）与原版 `/opt/sglang-env/venv`（`sglang 1.0.1`，`torch 2.15.0+cu132`，禁用 Prefill CUDA Graph，仅开启 Decode Full CUDA Graph + `--mamba-ssm-dtype float16`）。
- **原始数据**：`round1/steady_results.csv`（6 组实测，每组连续运行 60s 稳态窗口，剔除前 10s 爬坡与尾部收尾，总完成 `416–672` 请求，0 报错）。

---

## 1. 任务 2：2 分钟只读快检（`--mamba-ssm-dtype`）

经对 `/opt/sglang-env/venv` 中 `sglang 1.0.1` 的 `server_args.py` 与 CLI `--help` 只读核查：
- `--mamba-ssm-dtype` 仅原生支持 **`{float32, bfloat16, float16}`**，**不支持** `int8` 或 `fp8` 活跃态 SSM 状态；
- 代码中虽存在 `--enable-int8-mamba-checkpoint`，但该选项仅用于压缩 RadixCache 检查点，不降低运行中槽位（active slots）的 SSM 显存（约 `9.44 MiB/slot`）。
- 按纪律直接跳过，未修改任何 `sglang 1.0.1` 源码。

---

## 2. 任务 1：恒定队列饱和压测全量实测结果

### 2.1 三口径汇总表（vs 上轮一次性灌入 `2,115.38 tok/s`）

> **口径定义**：
> - `steady_agg_wall`：60s 中段稳态窗口内**已完结请求**的 `output_tokens / 60s`（受波次完成边界离散效应影响）。
> - `steady_stream_wall`：60s 中段稳态窗口内**逐 token 流式事件精确计数**的 `emitted_tokens / 60s`（无波次边界锯齿，最能反映真实稳态墙钟吞吐）。
> - `srv_med` / `srv_p90`：同期 SGLang 服务端日志记录的纯解码批次吞吐中位数 / P90。

| Run ID | KV Dtype | 配置 (`C` / `prompt` / 到达形态) | 稳态窗完成数 / 总完成数 | `steady_agg_wall` (tok/s) | `steady_stream_wall` (tok/s) | `srv_med` / `srv_p90` (tok/s) | `obs_B` | `TTFT p50` (ms) | 峰值显存 (MiB) | 距 `7,680` 余量 | 结论 |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **上轮基线** (`r3_fp8_B96`) | `fp8_e4m3` | 一次性灌入 `B=96`, `pt=436` | 96 / 96 | — | `2,115.38` (one-shot) | `3,037.42` / — | `96/96` | — | `7,676` | `+4` | 上轮对照基线 |
| `r1_steady_bf16_C80_uniq` | `bf16` (`auto`) | 恒定 `C=80`, `pt=435.7`, 独立前缀, `stagger=1.5s` | 480 / 560 | **2,048.00** | 1,894.82 | 2,696.69 / 3,153.89 | `80/80` | 1,680.7 | **7,631** | **`+49`** | **生产甜点（红线内最稳）** |
| `r1_steady_fp8_C96_uniq` | `fp8_e4m3` | 恒定 `C=96`, `pt=435.7`, 独立前缀, `stagger=1.5s` | 480 / 672 | **2,048.00** | **2,068.80** | **3,032.10** / **3,291.04** | `96/96` | 2,109.7 | **7,673** | **`+7`** | **极限满载（窗口流式最高）** |
| `r1_steady_fp8_C104_uniq` | `fp8_e4m3` | 恒定 `C=104`, `pt=435.6`, 独立前缀, `stagger=1.5s` | 467 / 571 | 1,992.53 | 1,720.42 | 2,457.97 / 2,748.21 | `78/104` | 2,708.9 | 7,900 | **`-220` (超红线)** | KV 99% 饱和且超红线，证实 `C=96` 为真顶 |
| `r1_steady_fp8_C80_shared` | `fp8_e4m3` | 恒定 `C=80`, `pt=427.5`, **共享前缀 (Radix=ON)** | 308 / 416 | 1,314.13 | 1,233.32 | 1,480.76 / 1,891.84 | `28/80` | 11,884.0 | 7,468 | `+212` | Mamba+Radix 强占 3× 槽位且缓存 0 命中 |
| `r1_steady_bf16_C80_p270` | `bf16` (`auto`) | 恒定 `C=80`, `pt=263.9`, 独立前缀, **`stagger=8.0s`** | 435 / 550 | 1,856.00 | 1,860.86 | 1,852.07 / 2,114.50 | `79/80` | **101.7** | **7,636** | **`+44`** | 平滑到达：`TTFT` 降 **16.5×**，无波次抖动 |
| `r1_steady_fp8_C96_p270` | `fp8_e4m3` | 恒定 `C=96`, `pt=263.9`, 独立前缀, **`stagger=8.0s`** | 467 / 576 | 1,992.53 | 1,929.40 | 1,824.74 / 2,837.19 | `95/96` | **125.8** | 7,890* | **`-210`* (见注)** | 平滑到达：`TTFT` 降 **16.8×** |

*\*注：`r1_steady_fp8_C96_p270` 运行期间 Windows 宿主桌面基线显存由 `54 MiB` 浮动至 `259 MiB`（`+205 MiB`），直接将原本仅剩 `+7 MiB` 余量的 `C=96` 推至 `7,890 MiB`。这进一步印证在 WDDM 环境下，**`C=80 bf16 KV`（`+44–49 MiB` 余量）才是唯一具备抗桌面波动能力的生产稳态档位**。*

---

## 3. 核心机理分析：为何恒定饱和墙钟实测封顶 `2,068.8 tok/s` 而非 `2,600–2,800 tok/s`？

对比上轮一次性灌入 `2,115.38 tok/s`，本轮恒定饱和（`r1_steady_fp8_C96_uniq`）测得 `steady_stream_wall = 2,068.80 tok/s`（`-2.2%`，基本持平）、`steady_agg_wall = 2,048.00 tok/s`，同时服务端纯解码中位稳定在 **`3,032.10 tok/s`**（`p90 = 3,291.04`，`max = 3,694.96`）。未达 `2,600–2,800 tok/s` 目标的物理原因完全可由以下两项实证数据闭环解释：

1. **连续到达的稳态 Prefill 占空比硬上限（非一次性启动损耗）**：
   - 在 `prompt = 435.7, gen = 256` 条件下，每完成 96 条请求产生 `24,576` output tokens（按 `srv_med = 3,032 tok/s` 纯解码耗时 `8.10 s`），但同时必须立刻补发并 Prefill `96 × 435.7 = 41,827` prompt tokens（RTX 4060 无 Prefill CUDA Graph 下约 `11K tok/s`，耗时 `3.80 s`）。
   - 理论稳态墙钟上限为 `24,576 / (8.10 + 3.80) = 2,065.2 tok/s`，与实测 `steady_stream_wall = 2,068.80 tok/s` 误差仅 **`0.17%`**。
   - 换言之，一次性灌入时 Prefill 只发生一次，而连续到达时 Prefill 与 Decode 以 `436 : 256` 比例永久交替，因此连续到达虽然消除了尾部槽位衰减，但无法突破“Prefill 占空比”决定的墙钟上限（除非 `gen >> prompt`，例如 `gen = 1024+`）。
2. **平滑到达（`stagger=8.0s`）vs 波次到达（`stagger=1.5s`）的调度权衡**：
   - 将 prompt 压至区间的下界 `263.9` 并把发压平滑打散（`stagger=8.0s`）后，`TTFT p50` 骤降 **16.5×–16.8×**（`2,109.7 ms → 125.8 ms`），但 `srv_med` 反而从 `3,032` 降至 `1,825 tok/s`。
   - 原因在于：平滑到达每 `~100 ms` 就有 1–2 个请求完结并补发，频繁打断纯 Decode Full CUDA Graph 的连续执行，强制插入 eager 模式的微小 Prefill 步（因 8GB 显存必须禁用 Prefill CUDA Graph），带来显著的调度/内核切换损耗。
3. **共享前缀（RadixAttention）在混合 Mamba 8GB 场景的负收益**：
   - `r1_steady_fp8_C80_shared` 开启 RadixCache 后，SGLang 1.0.1 强制要求 `no_buffer` 模式 + `--disable-overlap-schedule`，且为保护前缀检查点强制保留 **`3×` Mamba 槽位**（`max_mamba=84` 仅允许 `obs_B = 28` 并发），同时 18 层 KDA 线性注意力在该模式下 `cached_tok = 0`，导致稳态墙钟暴跌至 `1,233.32 tok/s`（`-40.4%`）。
4. **`C=104` 探测结论**：
   - 实测峰值 `7,900 MiB`（超红线 `-220 MiB`），KV 利用率顶格 `99%` 将实际并发压回 `78`，吞吐倒退至 `1,720.42 tok/s`。确凿证明 `C=96` 为 8GB 物理上限、`C=80 bf16 KV` 为 WDDM 安全稳态上限。

---

## 4. 核验与交付清单

- [x] `round1/steady_results.csv`（6 组完整原始指标，0 报错）
- [x] `round1/logs/*.log`（全部服务端原始日志与采样明细）
- [x] `round1/report.md`（本报告）
- [x] 原版 `/opt/sglang-env/venv`（`sglang 1.0.1`）与主权重 `Ling-3.0-tiny-int4` 零修改；网络与 Tailscale 配置零触碰。
- [ ] 提交 `neon` PR 审查，获 `APPROVE` 后进入 Round 2（隔离部署原生 `UBTREE` + 解锁 `draft CUDA Graph`）。
