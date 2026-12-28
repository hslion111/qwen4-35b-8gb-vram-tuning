# Ling-3.0-tiny 极限冲刺终局报告（8GB RTX 4060 Laptop）

> **归档日期**：2026-12-27  
> **目标平台**：`<REMOTE_HOST>` (`<TAILSCALE_IP>`) · Windows 11 + WSL2 `Debian` · RTX 4060 Laptop 8GB（`sm_89`, `8,188 MiB`, WDDM 红线 **`7,680 MiB`**）· Ryzen 9 7945HX · 64GB DDR5  
> **归档目录**：`D:\AI_Models\ling3_tiny_2k_ubtree_20261226\`（`round1/` ~ `round4/` 全套 CSV、JSON、日志、补丁 diff 与每轮 `pr_review_neon.md`）  
> **合规确认**：全程**未修改** `<REMOTE_HOST>` Tailscale Exit Node、`UUNetWatchdog`、`wfp_cd_guard` 或宿主机网络配置；WSL2 根分区 `/` 保持 `1.2G` 未占用（全部依赖/缓存/JIT 落盘 `/opt/sglang-env` 20G ext4 loopback）；收尾 GPU 空闲 **`56 MiB / 8,188 MiB`**。

---

## 1. 三路方案横向总表（全部实测，零外推）

| 路线 / 引擎 | 权重与状态精度 | 典型场景与并发 | 单路 / 聚合 `decode` (tok/s) | 端到端墙钟 `agg_tg_wall` | 服务端中位 `srv_med` (`max`) | 峰值显存 (WDDM 余量) | 质量门禁 / 关键结论 |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **基线：Windows `llama.cpp`** (`b13045`) | `Q4_K_M` · `fp32` KDA | `bs=1` (`2K/4K` 先前探针) | `192.4–195.1` (`-bs`: `197.8–200.3`) | — | — | `4,777–5,541` (`+2,139+`) | 16K 推理稳定；纯单路 AR 强 |
| **Round 1：Windows `llama.cpp`** (`-bs`) | `Q4_K_M` · `fp32` KDA | `llama-batched-bench B=80` (`pp=256/512`) | `1,598.2–1,626.7` | — | — | `7,238–7,362` (`+318~+442`) | 边缘 `+16` 槽仅涨 `3.2–4.4%`，触及平台天花板 |
| **Round 1：Windows `llama.cpp`** (`-bs`) | `Q4_K_M` · `fp32` KDA | `llama-server -bs np=64` (`per_slot=512`) | `sum_slot`: **`1,353.92`** | **`1,155.57`** | — | `6,712` (`+968`) | `neon R1 APPROVE` |
| **Round 3：WSL2 `SGLang 1.0.1` (AR)** | `int4` · `fp32` KDA · `bf16` KV | `B=48` (`obs_B=48`, 物理上限) | `sum_slot`: `1,741.59` | `1,489.28` (`dec`: `1,514.92`) | `1,888.19` (`2,044.18`) | `7,550` (`+130`) | `19K` 双针 NIAH + 5 题门禁 **`5/6`**\* |
| **Round 3：WSL2 `SGLang 1.0.1` (安全甜点)** | `int4` · **`fp16` KDA** · `bf16` KV | `B=64` (`obs_B=64`, `mf=0.94`) | `sum_slot`: **`2,265.49`** | **`1,882.24`** (`dec`: `1,897.33`) | **`2,527.01`** (`2,726.74`) | `7,380` (**`+300`**) | 较 `llama-server np=64` **`+67.3%`**；门禁 **`5/6`**\* |
| **Round 3：WSL2 `SGLang 1.0.1` (`bf16` 极限)** | `int4` · **`fp16` KDA** · `bf16` KV | `B=80` (`obs_B=80`, `mf=0.97`) | `sum_slot`: **`2,373.42`** | **`1,961.78`** (`dec`: `1,974.37`) | **`2,658.01`** (`3,237.14`) | `7,634` (`+46`) | 生产推荐高并发档；较 `np=64` **`+75.3%`** |
| **Round 3：WSL2 `SGLang 1.0.1` (绝对天花板)** | `int4` · **`fp16` KDA** · **`fp8_e4m3` KV** | **`B=96` (`obs_B=96`, `mf=0.97`)** | `sum_slot`: **`2,609.90`** | **`2,115.38`** (`dec`: **`2,129.76`**) | **`3,037.42`** (`3,597.70`) | **`7,676`** (`+4`) | **端到端墙钟突破 `2,000+ tok/s`！** 门禁 **`5/6`**\*† |
| **Round 4：WSL2 `SGLang` AR 基线** | `int4` · `fp16` KDA · `fp8_e4m3` KV | `bs=1` (`1K/4K/16K` · `math` / `code512`) | `128.0–136.7` | `e2e`: `72.7–134.2` | — | `6,940` (`+740`) | `bs=4 4K`: `254.10` (`e2e`: `225.56`) |
| **Round 4：WSL2 `SGLang` + `DFLASH` (全能)** | `int4` + `UBTree` 5L 骨架 · `fp8_e4m3` KV | `bs=1` (`math` / `code512` / `1K-4K on` / `16K`) | **`500.59`** / `244.82` / `201.0–214.7` / `127.1` | `code`: `238.65` · `1K on`: `204.85` | — | `7,554–7,556` (`+124`) | `math al=7.42` (**`3.66×` AR / `2.58×` `llama.cpp`**)；`greedy_zh` **逐字节一致**；支持 `16K` |
| **Round 4：WSL2 `SGLang` + `DFLASH` (`FA3` 极限)** | `int4` + `UBTree` 5L 骨架 · `bf16` KV | `bs=1` (`math` / `code512` / `1K on`) | **`503.74`** / **`249.42`** / **`220.96`** | `code`: **`243.95`** · `1K on`: **`210.64`** | — | `7,332–7,438` (`+242~+348`) | `math` **`3.68×` AR / `2.60×` `llama.cpp`**；`code` `al=4.06` (**`1.84×` AR**)；`bf16` KV 仅容 `11,854` tok（不支持 `16K`） |

- *\*注：Round 3 三组质量门禁（`pt=19,097` 双针 NIAH `25%/85%` + 数学/代码/严格 JSON）完全一致 **`5/6`**（仅 `math_arith_cot` 在 `max_tokens=200` 处截断，三组均算对中间值 `3973` 与 `816`）。*
- *†注：`kvfp8` 在 `diag_think_on_stop` 中输出略长触发 `finish=length`（`fp32`/`fp16` 为 `stop` 正常分离 `content`/`reasoning`）。*

---

## 2. 关键工程发现汇总（可复现价值极高）
1. **Prefill CUDA Graph 陷阱（Round 2）**：默认 42 桶 prefill graph 单独吃掉 **`0.84 GB` 显存 / `198.65 s` 启动**（导致 `mf=0.85` 峰值达 `7,845 MiB` 超红线 `-165 MiB`）。禁用后（`--cuda-graph-backend-prefill disabled --cuda-graph-backend-decode full`），同 `fp32` 口径省 **`1,317 MiB`** 峰值显存、省 **`207.13 s`** 启动且 decode 速度零损失。
2. **8GB 静态池精确公式与 `float16` KDA 收益（Round 3）**：权重 `5.51 GB`、加载前可用 `6.88 GB`；同 `B=48` 口径下 `fp16` KDA 较 `fp32` KDA 净提 **`+12.6% ~ +14.3%`** 且省 **`170 MiB`**，最大真并发上限从 **`48 → 80` (`bf16` KV) / `96` (`fp8_e4m3` KV)**。
3. **Hybrid KDA 与 RadixAttention 权衡（Round 3）**：开启 RadixCache (`no_buffer + disable_overlap_schedule`) 会按 `3×` 预留 Mamba 槽位（仅 `28` 路并发、`1,245 tok/s`、`cached=0`），短上下文高并发应使用 **`--disable-radix-cache`**。
4. **`--enable-mamba-cache-stochastic-rounding` 实态（Round 2/3）**：`--mamba-backend triton` 触发 SM100 PTX 硬门禁；`--mamba-backend flashinfer` 虽通过参数校验，但 KDA 层仍调度 `TritonKDAKernel`，SR 未实证生效。
5. **原生 `UBTREE` vs `DFLASH` 实态（Round 4）**：`sglang 1.0.1` 不含 `UBTREE`（PR `#44050` 未合入且 `sgl_fa3` 在 `sm_89` 不支持 `qk=192/v=128` MLA 与 `fp8_e4m3` KV）；但合入 PR `#44050` 原文 4 行 `set_dflash_layers_to_capture` 委托并开启 `--enable-linear-replayssm-spec` 后，`Ling-3.0-tiny-UBTree` 的 5 层 DFlash 骨架可原生在 8GB 上运行并跑出 **`500.6–503.7 tok/s`**（数学）与 **`244.8–249.4 tok/s`**（代码）。

---

## 3. 场景选型建议
- **高并发短文本吞吐服务（推荐 `B=64~80`）**：WSL2 `SGLang` + `fp16` KDA + `bf16` KV（`B=80`: `agg_wall=1,962`, `sum_slot=2,373`, `srv_med=2,658`, `+46 MiB` 余量；保守选 `B=64`: `+300 MiB` 余量）。极限追求 `2,115+ / 3,037+ tok/s` 可启用 `fp8_e4m3` KV + `B=96`（注意 `+4 MiB` 贴红线，建议留出监控）。
- **单路推理 / 编程 / 数学 CoT（推荐 `DFLASH`）**：WSL2 `SGLang` + `Ling-3.0-tiny-UBTree` DFlash 骨架 + `ReplaySSM-spec`（需要 `16K` 用 `fp8_e4m3` KV：`math 502.5 / code 242.9`；纯 `<=8K` 追求极致用 `fa3 + bf16 KV`：`math 503.7 / code 249.4 / 1K think=on 221.0`）。
- **长文本 `16K+` 单路或 Windows 原生零 WSL 开销**：使用纯 AR `SGLang fp16` KDA 或已上线的 Windows `llama.cpp` profile `ling3-q4-128k`（`194–200 tok/s`，`128K` 稳定）。

---

## 4. 一键可复现命令

```bash
# 前置：WSL2 Debian 挂载 20G ext4 镜像并配置隔离环境
mkdir -p /opt/sglang-env && mountpoint -q /opt/sglang-env || mount -o loop <WSL_BENCH_ROOT>/sglang_ext4.img /opt/sglang-env
source /opt/sglang-env/venv/bin/activate
CU=/opt/sglang-env/venv/lib/python3.13/site-packages/nvidia/cu13
export CUDA_HOME="$CU" CUDA_PATH="$CU" PATH="/opt/sglang-env/venv/bin:$CU/bin:$PATH"
export LD_LIBRARY_PATH="$CU/lib:/usr/lib/wsl/lib:${LD_LIBRARY_PATH:-}"
export TMPDIR=/opt/sglang-env/tmp XDG_CACHE_HOME=/opt/sglang-env/tmp/cache \
       TORCH_EXTENSIONS_DIR=/opt/sglang-env/tmp/torch_ext TRITON_CACHE_DIR=/opt/sglang-env/triton-cache

# 路线 B1（高并发推荐 B=80 bf16 KV；极限 B=96 改 --kv-cache-dtype fp8_e4m3 --max-running-requests 96 --max-mamba-cache-size 96 --cuda-graph-max-bs-decode 96）
python3 -m sglang.launch_server \
  --model-path <WSL_MODELS_DIR>/Ling-3.0-tiny-int4 \
  --quantization compressed-tensors --kv-cache-dtype auto \
  --context-length 1024 --mem-fraction-static 0.97 \
  --max-running-requests 80 --max-mamba-cache-size 80 --cuda-graph-max-bs-decode 80 \
  --attention-backend triton --mamba-backend triton --linear-attn-backend triton --mamba-ssm-dtype float16 \
  --disable-radix-cache --cuda-graph-backend-prefill disabled --cuda-graph-backend-decode full \
  --reasoning-parser ling3 --tool-call-parser ling3 --trust-remote-code

# 路线 B2（单路 DFLASH 投机加速，数学 502.5 tok/s / 代码 242.9 tok/s / 支持 16K）
# （需 bailing_moe_v3.py 合入 round4/bailing_moe_v3_pr44050_4line.diff）
python3 -m sglang.launch_server \
  --model-path <WSL_MODELS_DIR>/Ling-3.0-tiny-int4 \
  --quantization compressed-tensors --kv-cache-dtype fp8_e4m3 \
  --context-length 20480 --mem-fraction-static 0.95 \
  --max-running-requests 1 --max-mamba-cache-size 1 --cuda-graph-max-bs-decode 1 \
  --attention-backend triton --mamba-backend triton --linear-attn-backend triton --mamba-ssm-dtype float16 \
  --disable-radix-cache --cuda-graph-backend-prefill disabled --cuda-graph-backend-decode full \
  --speculative-algorithm DFLASH \
  --speculative-draft-model-path <WSL_BENCH_ROOT>/ling3_tiny_2k_ubtree_20261226/round4/ubtree_as_dflash_shim \
  --speculative-draft-model-quantization unquant --speculative-num-draft-tokens 16 \
  --speculative-dflash-block-size 16 --speculative-draft-attention-backend triton \
  --enable-linear-replayssm-spec --reasoning-parser ling3 --tool-call-parser ling3 --trust-remote-code
```

---

## 5. 产物与审查链
- `round1/`：`results.csv`, `report.md`, `pr_review_neon.md` (**`APPROVE`**)
- `round2/`：`env_and_smoke.json`, `report.md`, `pr_review_neon.md` (**`APPROVE`**)
- `round3/`：`results.csv`, `kda_fp16_gate.json`, `report.md`, `pr_review_neon.md` (**`APPROVE`**)
- `round4/`：`results.csv`, `bailing_moe_v3_pr44050_4line.diff`, `ubtree_as_dflash_shim/`, `report.md`, `pr_review_neon.md` (**`APPROVE`**)
