# Qwen4-35B-A3B Balanced (Q4) × Strata 0.1.75.1 深度调研与优化实测报告

- **日期**：2026-12-07
- **目标主机**：`LAPTOP-RPIU25OE`（Tailscale `laptop-rpiu25oe-1` / `<TAILSCALE_HOST_A>`）
- **硬件平台**：AMD Ryzen 9 7945HX（16 核 32 线程）、64 GB DDR5（63.2 GiB）、NVIDIA GeForce RTX 4060 Laptop GPU（8188 MiB VRAM，PCIe 4.0 x8）
- **模型与引擎**：`Qwen4-35B-A3B-Balanced-abliterated.strata`（21.08 GiB）+ `Qwen4-35B-A3B-PLE-Q4.gguf`（10.73 GiB）+ `strata-q4-lite.exe`（v0.1.75.1）

---

## 一、核心结论摘要

1. **性能突破**：在同款 1764-token 编码 Prompt 基准测试下，通过释放 WDDM 预留显存（`--vram-reserve 250`）、启用核心 Q4 性能环境变量（`STRATA_Q4_PF_I8=1`、`STRATA_Q4_MOE_TC=1`、`STRATA_Q4_GRAPH=1`）并触发真实负载 `q4lite-usage` 热专家排序持久化后：
   - **Decode 速度**：`16.6 tok/s → 23.3 tok/s`（**+40.4%**）
   - **Prefill 速度**：`159.3 tok/s → 261.9 tok/s`（**+64.4%**）
   - **TTFT（冷启动非重载场景）**：`11.10 s → 9.89 s`（**-10.9%**）
   - **VRAM 驻留专家数**：`1,698 / 10,240 (16.6%) → 2,146 / 10,240 (21.0%)`（**+448 个专家，+26.4%**）
2. **为什么无法在该引擎下达到 `llama.cpp` 的 33.5 tok/s（根因定位）**：
   - `strata-q4-lite.exe`（v0.1.75.1）**不支持 CPU 端计算冷专家**。所有未命中 VRAM 的路由专家（约 79%~82%）均驻留在 pinned host RAM 中，每生成一个 Token 必须通过 **PCIe 4.0 x8（H2D）搬运约 455.1 MB/tok** 到 GPU 计算（`prefetch_hit=0`），受限于 PCIe 4.0 x8 有效带宽（~10~12 GB/s）。
   - `llama.cpp (-ot exps=CPU)` 则是让 7945HX 直接利用双通道 DDR5（~65 GB/s 带宽）在 CPU 端计算冷专家，PCIe 仅传输数 KB activation，因此两者物理瓶颈不同。
3. **关于 `q4lite-usage` 的关键发现**：
   - `strata-q4-lite` 支持运行时按 slab 尺寸动态交换热点专家，但**仅在收到 `QUIT` 或 `POST /unload` 正常退出时**才会将学到的热度排名写入 `C:\Users\admin\.strata\q4lite-usage\Qwen4-35B-A3B-Balanced-abliterated.strata.bin`（40,984 bytes）。此前由于强制杀进程（`taskkill`），该文件从未生成。

---

## 二、Strata 0.1.75.1 参数与环境变量全量摸底

### 1. CLI 参数（`strata-q4-lite.exe --serve`）

| 参数 | 作用 | 核查与实测结论 |
| :--- | :--- | :--- |
| `--vram-reserve` | 显存预留底线（MiB）；WDDM 默认 1536 | 原配置 `450`，调至 **`250`** 最优且稳定（8188 MiB 中实测占用 ~7927 MiB） |
| `--usage-profile` | 指定外部 `STRP` 专家热度文件；默认读写 `C:\Users\admin\.strata\q4lite-usage\<model>.bin` | 正常退出落盘后重载，VRAM 专家数从 1794 升至 **2146** |
| `--max-ctx` / `--kv` | 上下文窗口与 KV 格式（`fp16/int8/fp8/k8v4/q4_0`） | Qwen4 含 30 层 GDN 固定状态（~63 MiB）+ 10 层全注意力，32K `q4_0` KV 仅占 **0.19 GiB**；`8192` 相比 `32768` 仅多出 20 个专家 |
| `--mtp` / `--spec` | 投机解码 sidecar 与步数（2..16） | 开启后 MTP 占 616 MiB 并强制提高 reserve 至 1124 MiB，挤掉 317 个 VRAM 专家，8GB 卡实测负收益 |
| `--threads` / `--conversation-cache-mib` | 线程数 / 多会话内存缓存 | 在 `strata_control/qwen4_family.py` 的 `STRATA_SERVE_IGNORED` 中，**会被 `server.py` 静默剔除** |
| `--parallel` / `--batch` / `--slots` | 连续批处理并发槽位 | 单用户低显存不建议开启 |
| `--ple-ram` / `--no-mmap` | PLE 锁内存 / 禁 mmap | 默认 PLE 已锁在 10.7 GiB RAM |

### 2. 关键 `STRATA_*` 环境变量（二进制共提取 80 个）

| 环境变量 | 作用 | 实测结论 |
| :--- | :--- | :--- |
| `STRATA_Q4_TIMING` / `STRATA_Q4_PROFILE` | 输出 `PLE gather` 微秒耗时、`usage tracking` 命中率及 `STAT h2d_mb_per_tok` | 用于完成单 Token 拆解 |
| `STRATA_Q4_GRAPH` | CUDA Graph 捕获加速 | **建议开启 (`1`)**；关闭后多轮 Decode 明显回落 |
| `STRATA_Q4_MOE_TC` | MoE Tensor Core 计算路径 | **建议开启 (`1`)** |
| `STRATA_Q4_PF_I8` | Prefill 阶段 INT8 路径 | **建议开启 (`1`)** |
| `STRATA_Q4_PF_I8_MOE` / `STRATA_Q4_PF_GDN_TC` / `STRATA_Q4_FUSED` | 其余 Q4 Prefill / 融合开关 | 全开 6 项反而比仅开前 3 项略慢（19.0 vs 20.4 tok/s） |
| `STRATA_Q4_ONE_STREAM` | 单 CUDA 流串行执行 | 开启后多轮性能下降，保持关闭 |
| `STRATA_IO_THREADS` | 磁盘 I/O 线程数（仅影响冷加载/SSD 读取） | 运行期 `drive reads of experts: 0`，无影响 |
| CPU MoE 计算开关 | — | **二进制中不存在任何 CPU 算冷专家的开关** |

---

## 三、单 Token（49ms）耗时拆解实测

开启 `STRATA_Q4_TIMING=1` 直测 `strata-q4-lite.exe` 原始输出：

```text
STAT prefetch_hit=0 h2d_mb_per_tok=455.13 ssd_mb_per_tok=0 decode_tps=16.23 prefill_tps=31.2
q4lite timing: PLE gather (host) 20.4 us per single-token forward over 63 calls
usage tracking: 2 rounds, 128 swaps, 32.9 % of the routed experts were on the card (first round 28.0 %, now 40.5 %)
drive reads of experts: 0 (every expert was in VRAM or pinned RAM)
```

1. **冷专家 PCIe 搬运（>90% 耗时）**：每 Token H2D 搬运 `455.10 ~ 455.13 MB`，`prefetch_hit=0`，受限于 PCIe 4.0 x8 带宽。
2. **PLE 外置词典（~0.04% 耗时）**：`PLE gather (host)` 仅 **12.8 ~ 20.4 us（0.013 ~ 0.020 ms）**，不构成瓶颈，也未破坏 CUDA Graph。
3. **动态专家交换与 KV 复用**：
   - 运行期按 5 个 slab 尺寸动态交换热点专家（`usage tracking` 可从初始 26.2%~28.0% 逐步爬升，持久化后可达更高起始命中率）。
   - `session_reuse=1` 有效（长对话连续追问可命中 97%~98% 前缀复用，TTFT 从 ~50s 降至 1.1~1.5s），但不支持多会话 `conversation_cache`，插入短请求或 assistant 在 `<think>` 中途被截断时会丢失前缀复用。

---

## 四、A/B 实测对比表

### 1. 同款 1764-token 编码 Prompt 实测（端口 8080 端到端）

| 测试组 | 配置摘要 | VRAM 专家数 | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 总耗时 (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Baseline** | `--vram-reserve 450`，无 env，无 `q4lite-usage` | 1698 | 159.3 | 16.6 | 11.10 | 26.52 |
| **MTP `--spec 2`** | 启用 `Qwen4-35B-A3B-MTP.strata` | 1381 | 163.7 | 15.5 | 10.78 | 27.34 |
| **MTP `--spec 4`** | 启用 `MTP` + `--spec 4` | 1381 | 168.6 | 11.5 | 10.47 | 32.73 |
| **C3** | `reserve 250` + 全量 6 项 Q4 env | 1794 | 178.8 | 19.0 | 9.88 | 23.38 |
| **C4** | `reserve 300` + 全量 6 项 Q4 env | 1770 | 177.0 | 19.1 | 9.98 | 23.44 |
| **C2（无持久化 STRP）** | `reserve 250` + `PF_I8/MOE_TC/GRAPH` | 1794 | 178.6 | 20.4 | 9.89 | 22.44 |
| **C2 + 真实负载 `q4lite-usage`** | **真实负载预热 + `/unload` 落盘重载** | **2146** | **261.9** | **23.3** | 25.34 *(含冷加载)* | 38.91 *(含冷加载)* |

### 2. 引擎直测极限验证（合成序列预热至 88.4%~93.0% 命中率）
- `decode_tps = 42.23 ~ 45.95 tok/s`，`prefill_tps = 199.3 tok/s`（证明一旦热点命中率拉高，RTX 4060 计算本身完全不是瓶颈）。

---

## 五、`llama.cpp` 混合推理可行性评估

- 远程机已安装 `D:\llama.cpp\llama-server.exe`（`0.6.0-dev build 11429`）。
- **`.strata` 无法直接转给 `llama.cpp`**：`tools/qwen4_strata_to_gguf.py` 仅转换稠密层供 Mac Metal 后端使用，路由专家仍留在 `.strata` 内，Windows `llama.cpp` 无法读取。
- **若需突破 28~35 tok/s**：需改用原生 GGUF（如 `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` 的 `UD-Q4_K_XL`），通过 `llama-server.exe -ot ".ffn_.*_exps.=CPU"` 让 7945HX 直接利用 DDR5 计算冷专家。

---

## 六、当前落地配置与回滚方案

- **配置文件**：`C:\Users\admin\AppData\Local\Programs\Strata\control\strata-qwen4-35b-a3b-balanced.json`
  - 核心参数：`--kv q4_0 --max-ctx 32768 --vram-reserve 250`，`drafting: "off"`，`mtp: false`
  - 环境变量：`{"STRATA_Q4_PF_I8": "1", "STRATA_Q4_MOE_TC": "1", "STRATA_Q4_GRAPH": "1"}`
- **已落盘热专家文件**：`C:\Users\admin\.strata\q4lite-usage\Qwen4-35B-A3B-Balanced-abliterated.strata.bin`（40,984 bytes）
- **备份与回滚**：原始配置已备份于 `C:\Users\admin\AppData\Local\Programs\Strata\control\strata-qwen4-35b-a3b-balanced.json.bak-20261207-preopt`，覆盖回原文件并重启服务即可回滚。


---

## 七、第二轮深层排查与 Out-of-Sample 泛化验证（2026-12-07 22:25 更新）

在严守“不降智商、不触发 WDDM OOM、不砍 32K 上下文、仅保留净收益改动”的前提下，针对 4 个深层方向完成了控制变量实测：

### 1. 方向一：`prefetch_hit=0` 根因与剩余环境变量筛查
- **`prefetch_hit=0` 根因**：`STRATA_PA_V1_PREFETCH` 仅作用于 Prompt Attention V1；`strata-q4-lite.exe`（v0.1.75.1）二进制中不存在跨层 MoE 专家异步预取开关，`STAT prefetch_hit=0` 为 Strata 多引擎共用统计字段。
- **控制变量实测结果**（仅保留净收益项，其余全部回滚）：
  - `STRATA_Q4_MOE_TC_MIN_N=1` + `STRATA_Q4_MOE_TC_MODE=1`：强制单 Token Decode 走 Tensor Core 导致降速（`21.82 → 18.34 tok/s`，-15.9%），**已回滚**。
  - `STRATA_Q4_D_PDL=1` + `STRATA_Q4_ATTN_EAGER=1`：`21.58 tok/s`，无收益，**已回滚**。
  - `STRATA_PA_V1_PREFETCH=1` + `STRATA_QSA_EARLY_EXIT=1`：`prefetch_hit` 仍为 `0`，**已回滚**。
  - `STRATA_TOPK_STREAM=1` + `STRATA_TOPK_SPLIT=1`：短测试 `22.59 tok/s`，但在未见过 2764-tok 真实编码 Prompt 上为 `22.68 vs 22.89 tok/s`，无净收益，**已回滚**。

### 2. 方向二：`--kv-init-cells` 与后台显存核查
- `--kv-init-cells 2048`（保留 `--max-ctx 32768`）：初始 KV 映射从 `0.08 GiB` 降至 `0.04 GiB`，VRAM 专家数 `2146 → 2168`（+22 个），但 `server.py`（`qwen4_kind.py`）会将未列入 `STRATA_SERVE_FLAGS` 白名单的该参数剔除，且直测 Decode 无净收益（`21.69 vs 21.82`），未写入正式配置。
- `nvidia-smi` 后台显存核查：RTX 4060 总显存 `8188 MiB`，除去 `strata-q4-lite.exe`，Windows WDDM 桌面与后台应用（`dwm.exe`、`explorer.exe`、`msedge.exe`、`WorkBuddy-app.exe`、`steamwebhelper.exe`、`QQ.exe`、`GameViewer.exe`、`NVIDIA Overlay.exe`、`ArmouryCrate.exe`、`promecefpluginhost.exe` 等）约占 `~230 MiB`。

### 3. 方向三：6 领域泛化预热 + 未见过（Out-of-Sample）2764-token 编码 Prompt 验证
- 使用 C++20 无锁队列、PostgreSQL MVCC、中文 MoE 数学推导、Go K8s Operator、Rust Pin/Unpin、FlashAttention vs GDN 共 6 个领域请求预热并通过 `QUIT` 落盘 `q4lite-usage` 后，在从未参与预热的 2764-token 异步 DAG 调度器编码 Prompt 上实测：
  - **真实热点专家命中率**：`62.9% → 70.0%`（首轮命中率 `50.0% → 61.8%`）
  - **Decode 速度**：`20.34 → 22.89 tok/s`（**+12.5%**）
  - **Prefill 速度**：`217.6 → 230.0 tok/s`（**+5.7%**）
  - 注：`STAT` 中的 `h2d_mb_per_tok`（`456.39~456.41`）不随动态命中率变化，系引擎静态口径；实际搬运节省由 `usage tracking` 命中率提升与 Decode 提速体现。

### 4. 方向四：PCIe 4.0 x8 带宽实测与多轮 `RESUME` 机制
- **PCIe 链路与真实 H2D 带宽**：`nvidia-smi` 确认链路为 **PCIe Gen 4 x8（满速，无 ASPM 降速）**；使用 `nvcuda.dll` 实测 256 MiB × 20 次 Pinned Memory → RTX 4060 H2D 真实带宽为 **`13.27 GB/s`（`12.36 GiB/s`）**。
- **多轮 `RESUME`（KV 复用）**：在 `WorkBuddy` 完整工具链中可稳定命中（此前实测 `6947`/`7702` tokens 复用，TTFT `1.11~1.50 s`）；在通用 `/v1/chat/completions` 接口下，由于模型默认开启 `<think>`，若客户端多轮历史仅拼接 `content` 而剥离了 `<think>` 推理文本，新请求会在 `<|im_start|>assistant` 处与槽位内历史 token 分叉，导致 `reused=0`。

---

## 八、第二轮完整 A/B 实测对比表

| 测试项 | 适用场景 / Prompt | VRAM 专家数 | 真实命中率 (%) | `h2d_mb_per_tok` | `prefetch_hit` | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 显存占用 (MiB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A0_BASE_C2** | 256-tok 控制变量基线 | 2146 | 29.3% | 456.41 | 0 | 185.8 | 21.82 | 1.38 | — |
| **A1_KV_INIT_2048** | 同上 + `--kv-init-cells 2048` | 2168 | 29.9% | 455.15 | 0 | 189.2 | 21.69 | 1.35 | — |
| **A2_MOE_TC_MIN1** | 同上 + `MOE_TC_MIN_N=1` | 2146 | 29.3% | 456.41 | 0 | 187.0 | **18.34** | 1.37 | — |
| **A3_TOPK_STREAM** | 同上 + `TOPK_STREAM/SPLIT=1` | 2146 | 30.0% | 456.41 | 0 | 189.2 | 22.59 | 1.35 | — |
| **A4_D_PDL_EAGER** | 同上 + `D_PDL/ATTN_EAGER=1` | 2146 | 29.3% | 456.41 | 0 | 189.6 | 21.58 | 1.35 | — |
| **A5_PA_PREFETCH** | 同上 + `PA_V1_PREFETCH=1` | 2146 | 30.0% | 456.41 | 0 | 188.4 | 22.56 | 1.36 | — |
| **B0_OOS_BEFORE_WARMUP** | **未见过 2764-tok 编码 Prompt**（泛化前） | 2146 | 62.9% | 456.41 | 0 | 217.6 | 20.34 | 12.71 | — |
| **B1_OOS_AFTER_WARMUP_C2** | **未见过 2764-tok 编码 Prompt**（泛化后 C2） | 2135 | **70.0%** | 456.39 | 0 | **230.0** | **22.89** | **12.02** | — |
| **B2_OOS_TOPK_STREAM** | 同上 + `TOPK_STREAM/SPLIT=1` | 2137 | 71.2% | 456.40 | 0 | 232.6 | 22.68 | 11.89 | — |
| **最终持久化验证 (Turn 1)** | 1724-tok 编码 Prompt（端口 8080 端到端） | 2135 | — | — | — | 224.9 | **25.1** | **7.32** | 7993.8 / 8188.0 |


---

## 九、切换 `llama.cpp` + `UD-IQ4_XS` 混合推理与原生 `draft-mtp` 优化实测（2026-12-08 00:12 更新）

为彻底绕开 `strata-q4-lite` 的 PCIe 4.0 x8 搬运墙，已将模型切换至 `D:\AI_Models\Qwen4-35B-A3B-Uncensored-IQ4_XS\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`（含 30 个原生 `blk.40.*` MTP 张量），使用 `D:\llama.cpp\llama-server.exe`（`1.1.1-dev build 13045`）执行 `--cpu-moe`（CPU 算冷专家 + GPU 稠密/注意力/热缓存）方案。

### 1. 参数矩阵与原生 `draft-mtp` 对照表（同款 `1764-token` 编码 Prompt）

统一固定：`--ctx-size 32768 -np 1 -fa on -ngl all -ub 2048 --cpu-moe --port 8080`。

| 引擎 / 组别 | 核心参数 | 草稿接受率 | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 显存占用 (MiB) | 相对 Strata (25.1) 提速 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Strata 最优基线** | `--kv q4_0 --vram-reserve 250` + `q4lite-usage` | — | 224.9 ~ 261.9 | 23.3 ~ 25.1 | 7.32 ~ 9.89 | 7993.8 / 8188 | 0% |
| **G1_t8** | `-t 8 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 0` | — | 308.87 | 32.49 | 5.71 | 4133 / 8188 | +29.4% |
| **G1_t10** | `-t 10 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 0` | — | 315.34 | 32.87 | 5.59 | 4133 / 8188 | +31.0% |
| **G1_t12** | `-t 12 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 0` | — | 322.27 | 32.54 | 5.47 | 4133 / 8188 | +29.6% |
| **G1_t16** | `-t 16 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 0` | — | 326.27 | 33.03 | 5.41 | 4133 / 8188 | +31.6% |
| **G2_q4_cache0** | `-t 16 -tb 16 -ctk q4_0 -ctv q4_0 --moe-cache-mib 0` | — | 326.95 | 32.19 | 5.40 | 3933 / 8188 | +28.2% |
| **G2_q8_cache1024** | `-t 16 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 1024` | — | 693.95 | 26.26 | 2.54 | 5150 / 8188 | +4.6% |
| **G2_q8_cache2048** | `-t 16 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 2048` | — | 703.37 | 30.96 | 2.51 | 6151 / 8188 | +23.3% |
| **G2_q8_cache3072** | `-t 16 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 3072` | — | **704.61** | 37.04 | **2.50** | 7154 / 8188 | +47.6% |
| **G2_q4_cache3072** | `-t 16 -tb 16 -ctk q4_0 -ctv q4_0 --moe-cache-mib 3072` | — | 635.32 | 36.03 | 2.78 | 7003 / 8188 | +43.5% |
| **G3_spec_ngram2** | `--moe-cache-mib 3072 --spec-type ngram-mod --spec-draft-n-max 2` | — | 697.19 | 36.28 | 2.53 | 7291 / 8188 | +44.5% |
| **无 spec 最优 (`q8_cache3584`)** | `-t 16 -tb 16 -ctk q8_0 -ctv q8_0 --moe-cache-mib 3584` | — | 697.26 | 37.36 | 2.53 | 7749 / 8188 | +48.8% |
| **M1 (`cache3072 + mtp n1`)** | `--moe-cache-mib 3072 --spec-type draft-mtp --spec-draft-n-max 1` | 120/134 (**89.6%**) | 660.49 | 40.90 | 2.67 | 7891 / 8188 *(超限)* | +62.9% |
| **M2 (`cache3072 + mtp n2`)** | `--moe-cache-mib 3072 --spec-type draft-mtp --spec-draft-n-max 2` | 145/220 (65.9%) | 656.93 | 40.88 | 2.69 | 7865 / 8188 *(超限)* | +62.9% |
| **M3 (`cache3072 + mtp n2 + ub256`)** | 同上 + `--spec-draft-n-ubatch 256` | 143/223 (64.1%) | 607.95 | 37.65 | 2.90 | 7656 / 8188 | +50.0% |
| **M4 (`cache3328 + mtp n2 + ub256`)** | `--moe-cache-mib 3328` + `n-max 2` + `ubatch 256` | 141/226 (62.4%) | 594.82 | 39.73 | 2.97 | 7846 / 8188 *(超限)* | +58.3% |
| **M5 (`cache3584 + mtp n2 + ub256`)** | `--moe-cache-mib 3584` + `n-max 2` + `ubatch 256` | 151/206 (73.3%) | 598.48 | **41.30** | 2.95 | 7834 / 8188 *(略超)* | +64.5% |
| **M6 (`cache2944 + mtp n1`)** | `--moe-cache-mib 2944 --spec-type draft-mtp --spec-draft-n-max 1` | 116/138 (84.1%) | 664.58 | 39.96 | 2.65 | **7486 / 8188** | +59.2% |
| **当前落地 M7 (`cache3328 + mtp n1 + ub256`)** | **`--moe-cache-mib 3328 --spec-type draft-mtp --spec-draft-n-max 1 --spec-draft-n-ubatch 256`** | 109/145 (75.2%) | 606.03 | **40.74** | 2.91 | **7606 / 8188** | **+62.3%** |

### 2. 多轮 KV 复用验证（`q8_cache3584` 连续 3 轮）
- **Turn 1**：`prompt=1764, cached=0, pp=697.26, dec=37.36, ttft=2.53s, vram=7749 MiB, ram=32.00 GiB`
- **Turn 2**：`prompt=25, cached=2787 (99.1%), dec=37.02, ttft=0.52s, vram=7751 MiB, ram=31.62 GiB`
- **Turn 3**：`prompt=18, cached=3323 (99.5%), dec=38.21, ttft=0.37s, vram=7751 MiB, ram=31.80 GiB`

### 3. 启动脚本
- `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat`（已配置 M7 并验证 `/health` 正常）。


---

## 十、第三轮极限压榨实测：`--load-mode none` + 物理核绑定 + `-ncmoe 33` 突破 47.89 tok/s（2026-12-08 00:16 更新）

在保持 **显存 ≤ 7800 MiB、32K 上下文不变** 的前提下，针对 CPU mmap 页错误、SMT 超线程抢占、动态缓存与静态层驻留（`-ncmoe`）进行了 10 组深层对比：

| 组别 | 核心优化参数 | 草稿接受率 | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 总耗时 (s) | 显存 (MiB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **M7 基线** | `--cpu-moe --moe-cache-mib 3328 --spec-type draft-mtp --spec-draft-n-max 1 --spec-draft-n-ubatch 256` | 75.2% | 606.03 | 40.74 | 2.91 | 9.17 | 7606 / 8188 |
| **K1_load_none** | M7 + `--load-mode none` | 79.6% | 606.59 | 41.41 | 2.91 | 9.08 | 7608 / 8188 |
| **K2_phys_cores_poll100** | M7 + `-C 0x55555555 --cpu-strict 1 --prio 2 --poll 100` | 78.9% | 615.07 | 40.78 | 2.87 | 9.14 | 7608 / 8188 |
| **K3_cache_cpu_share_0** | M7 + `--moe-cache-cpu-share 0.0` | 87.5% | 609.65 | 40.89 | 2.89 | 9.12 | 7608 / 8188 |
| **K4_cache_cpu_share_0.5** | M7 + `--moe-cache-cpu-share 0.5` | 80.1% | 609.16 | 40.14 | 2.90 | 9.27 | 7612 / 8188 |
| **K5_cache_cpu_share_1.0** | M7 + `--moe-cache-cpu-share 1.0` | 82.1% | 566.91 | 43.41 | 3.11 | 9.00 | 7683 / 8188 |
| **K6_spec_nmax_3** | M7 改为 `--spec-draft-n-max 3` | 48.7% | 610.00 | 35.81 | 2.89 | 10.02 | 7681 / 8188 |
| **K7_ncmoe_34_mtp_n1** | `-ncmoe 34`（前 6 层静态常驻 VRAM，无动态缓存） | 90.3% | 352.46 | 46.56 | 5.00 | 10.50 | **7205 / 8188** |
| **K9_ncmoe34_cache512_share1_perf** | `-ncmoe 34 --moe-cache-mib 512 --moe-cache-cpu-share 1.0` + `perf` + `mtp` | 90.3% | 763.16 | 42.70 | 2.31 | 8.31 | 7686 / 8188 |
| **K10_cmoe_cache3328_share1_perf** | `--cpu-moe --moe-cache-mib 3328 --moe-cache-cpu-share 1.0` + `perf` + `mtp` | 76.4% | 607.99 | 41.74 | 2.90 | 9.03 | 7636 / 8188 |
| **最终落地 K8_ncmoe33_perf_mtp** | **`-ncmoe 33 --load-mode none -C 0x55555555 --cpu-strict 1 --prio 2 --poll 100` + `mtp n1 ub256`** | **92.4%** | **786.03** | **47.89** | **2.24** | **7.58** | **7584 / 8188** |

- **为什么网上的 3060 (12GB) 能到 ~70 tok/s，而 4060 (8GB) 甜点在 ~48 tok/s**：
  - 3060 12GB 多出 4 GB 显存，`-ncmoe` 可压到 `~22~24`（VRAM 常驻约 16~18 层专家，且 3060 显存位宽 192-bit / 360 GB/s）；
  - 本机 RTX 4060 8GB 在保留 32K 上下文 + Q8 KV + 原生 MTP 的前提下，`-ncmoe 33`（VRAM 常驻 7 层专家，占 7584 MiB）已贴近 8GB 物理上限。
- **最终持久化启动脚本**（`D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat`）：已更新为 **K8** 并在 `http://127.0.0.1:8080` 通过 `/health` 校验（空载显存 `7390 / 8188 MiB`）。


---

## 十一、第四轮精细压榨：`O3` 突破 51.02 tok/s（2026-12-08 00:18 更新）

在 `K8`（`-ncmoe 33 --load-mode none -C 0x55555555 --cpu-strict 1 --prio 2 --poll 100`）基础上进一步排查 `n-ubatch`、`--spec-draft-n-max 2` 与单 CCD 亲和力：

| 组别 | 核心调整 | 草稿接受率 | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 总耗时 (s) | 显存 (MiB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **O1_K8_no_ub256** | 取消 `--spec-draft-n-ubatch 256` (`n-max 1`) | 92.4% | 783.05 | 49.06 | 2.25 | 7.47 | 7848 / 8188 *(超限)* |
| **O2_K8_nmax2_no_ub256** | `n-max 2`，取消 `ub256` | 71.0% | **790.78** | 50.63 | **2.23** | 7.28 | 7892 / 8188 *(超限)* |
| **O4_K8_single_ccd8** | 单 CCD 8 核 (`-t 8 -C 0x00005555`) + `n-max 1 ub256` | 91.0% | 769.45 | 48.33 | 2.29 | 7.59 | **7459 / 8188** |
| **最终落地 O3 (`n-max 2 + ub256`)** | **`--spec-draft-n-max 2 --spec-draft-n-ubatch 256`** | **72.1%** | **787.27** | **51.02** | **2.24** | **7.27** | **7462 / 8188** |

- **最终效果对比最初 Strata 基线（16.6~25.1 tok/s）**：Decode **翻倍至 51.02 tok/s（+103%~+207%）**，Prefill **787.27 tok/s（3x~4.9x）**，显存峰值仅 **7462 / 8188 MiB**（空载 **7267 MiB**），已更新至 `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat` 并通过 `http://127.0.0.1:8080/health` 校验。


---

## 十二、第五轮边界压榨：`P2`（`-ncmoe 32` + `q4_0 KV`）达 **51.95 tok/s**（2026-12-08 00:21 更新）

| 组别 | 核心调整 | 草稿接受率 | Prefill (tok/s) | Decode (tok/s) | TTFT (s) | 总耗时 (s) | 显存 (MiB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **P1_O3_nmax3** | `O3` 改为 `--spec-draft-n-max 3` | 45.2% | 761.24 | 42.44 | 2.32 | 8.33 | 7496 / 8188 |
| **P3_O3_ub4096** | `O3` 改为 `-ub 4096` | 61.4% | 786.95 | 47.42 | 2.24 | 7.62 | 7488 / 8188 |
| **最终落地 P2 (`-ncmoe 32 + q4_0 KV`)** | **`-ncmoe 32 -ctk q4_0 -ctv q4_0`（VRAM 常驻增至 8 层）** | **74.5%** | **796.21** | **51.95** | **2.22** | **7.12** | **7714 / 8188** |

- **最终全局最优参数**（已写入 `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat` 并持久化运行在 `http://127.0.0.1:8080`，空载显存 `7508 / 8188 MiB`）：
  - `--ctx-size 32768 -np 1 -fa on -ngl all -ub 2048 -ncmoe 32 --load-mode none -t 16 -tb 16 -C 0x55555555 -Cb 0x55555555 --cpu-strict 1 --prio 2 --poll 100 -ctk q4_0 -ctv q4_0 --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-ubatch 256`


---

## 十三、`IQ2_M_XL` 架构级深度调优与 `冲刺70` 实验汇总（2026-12-08 02:06 更新）

在 `D:\aimodels\Qwen4-35B-A3B-GGUF\Qwen4-35B-A3B-IQ2_M_XL.gguf`（33.33 GiB，含 30 个原生 `blk.40.*` MTP 张量与 20.75 GiB `per_layer_token_embd.weight`）上，针对 `3×GDN + 1×QSA` 混合周期、`-ub 512` 释放显存、细粒度 `-ot`、动态缓存分流、`lazy-mode` 与 `--min-p 0.01` 完成系统对照（32K 上下文、`≤ 7680 MiB` 红线）：

1. **32K 最优落地（`G4_ot_26_downCPU_ub512` + `--min-p 0.01`）**：
   - 规则：`-ot "blk\.([0-9]|1[0-9]|2[0-5])\.ffn_.*_exps\.=CPU,blk\.26\.ffn_down_exps\.=CPU" -ub 512 -ctk q4_0 -ctv q4_0 --min-p 0.01 --load-mode none -C 0x55555555 --cpu-strict 1 --prio 2 --poll 100 --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-ubatch 256`
   - 实测：单轮 `pp=655.29~663.27 tok/s`、`dec=57.30 tok/s`；Turn 2 复用 `dec=58.44~60.32 tok/s`、`TTFT=0.23s`；峰值显存 **`7593~7634 / 8188 MiB`**（彻底消除 WDDM 换页掉速）。
2. **关键负向/对照结论（均已回滚）**：
   - `E1_A`（10 个 QSA 层优先常驻）：`53.62 / 54.27 tok/s`，低于连续尾段 `G4`（跨周期 GPU/CPU 往返调度开销大）。
   - `E1_B`（前段层优先常驻）：`53.89 / 51.36 tok/s`，低于连续尾段 `G4`。
   - `D1`（`--moe-cache-mib` + `--moe-cache-cpu-share 0.3/0.5/0.8`）：`46.85 ~ 51.63 tok/s`，动态缓存调度开销大于收益。
   - `D2`（`-md mtp-q2_0.gguf --spec-draft-cpu-moe` 崩溃 `rc=3221226505`；`n-max 3` 接受率跌至 `46.7%` 降至 `47.51 tok/s`；`-b 4096` 显存升至 `7727 MiB`）。
   - `D3`（`--lazy-mode off`）：Prefill 跌至 `584.07`、Decode 跌至 `55.31 / 50.33 tok/s`（默认 `--lazy-mode on` 最优）。

---

## 十四、128K（`--ctx-size 131072`）满血上下文双模型最优档位（2026-12-08 02:23 更新）

统一基础：`-np 1 -fa on -ngl all -ub 512 -ctk q4_0 -ctv q4_0 --min-p 0.01 --load-mode none -t 16 -tb 16 -C 0x55555555 -Cb 0x55555555 --cpu-strict 1 --prio 2 --poll 100 --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-ubatch 256`

| 模型 | 128K 最优策略 | 测试场景 | Prefill (tok/s) | Decode (tok/s) | Turn2 复用 Decode | TTFT (s) | 峰值显存 (MiB) | 系统内存 (GiB) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`IQ2_M_XL`** | **`-ncmoe 31`**（9 层专家常驻 GPU） | 1764-tok 编码 + 2 轮复用 | 580.31 | **51.54** | **54.38** | 3.04 | **7676 / 8188** | 23.45 |
| **`IQ2_M_XL`** | 同上 | 14,138-tok 长文输入 | **760.17** | **49.90** | — | 18.60 | **7671 / 8188** | ~23.5+ |
| **`UD-IQ4_XS`** | **`-ncmoe 35`**（5 层专家常驻 GPU） | 1764-tok 编码 + 2 轮复用 | 394.31 | **46.25** | **48.43** | 4.47 | **7289 / 8188** | 30.04 |
| **`UD-IQ4_XS`** | 同上 | 14,138-tok 长文输入 | 505.74 | **44.47** | — | 27.95 | **7367 / 8188** | ~30.1+ |

- **128K 下 `--load-mode none` vs `mmap`**：`mmap` 在 128K 下 Prefill 跌至 `336.87` (`IQ2`) / `198.19` (`IQ4`) 且内存占用反升至 `27.88~34.20 GiB`，坚持 `--load-mode none` 最优。
- **独立启动脚本与在线服务**：
  - `D:\AI_Models\start-qwen4-35b-a3b-iq2mxl.bat`（`-ncmoe 31`，128K，**当前默认运行在 `http://127.0.0.1:8080`**）
  - `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat`（`-ncmoe 35`，128K）
- **全量数据 Excel**：`C:\Users\admin\Documents\ai产物\Gemini\Qwen4-35B-A3B优化实测全量对比表-20261208.xlsx`


---

## 十五、系统重启后 `IQ2_M_XL` 32K 干净复核与 DDR5 带宽/更小量化体定量推算（2026-12-08 02:38 更新）

### 1. 环境底噪与 `CUDA0 / Host` 张量显存分布
* **纯重启空闲态**（桌面应用尚未全开）：`nvidia-smi` `533 MiB / 8188 MiB`（空闲 `7424 MiB`）；系统内存 `Free 53.05 GiB / Total 63.21 GiB`。
* **桌面常规运行态**（Edge / Steam / NVIDIA Overlay / WPS / ArmouryCrate 等驻留）：空闲底噪升至 `~627 MiB`。
* **`G4`（32K, `-ub 512 -ctk q4_0 -ctv q4_0`）`-lv 4` 明细**：
  * `CUDA0 model buffer`：**`6234.43 MiB`**（含主干、`blk.27..39 + 26.gate/up` 专家、`blk.40` MTP、`shexp`、`token_embd`、`output.weight`）
  * `CUDA0` 主上下文：`569.56 MiB`（KV `225.00 MiB` + RS `68.13 MiB` + rotation `5.16 MiB` + compute `271.27 MiB`）
  * `CUDA0` MTP 草稿上下文：`202.83 MiB`（KV `80.00 MiB` + `h_nextn` `64.03 MiB` + compute `58.80 MiB`）
  * `llama-server` 自身总 `CUDA0` 分配：**`7006.82 MiB`**（若退回 `-ncmoe 27`，再省 `164 MiB` 至 **`~6842.82 MiB`**）
  * `CUDA_Host model buffer`（CPU 冷专家）：`G4` 下 **`7133.31 MiB`（`6.97 GiB`）**；`-ncmoe 27` 下 **`7297.31 MiB`（`7.13 GiB`）**
  * `CPU_Mapped model buffer`（`per_layer_token_embd.weight`，`lazy read enabled`）：**`20752.42 MiB`（`20.27 GiB`）**

### 2. 重启后 32K 边界对照（`1764-tok` 编码 Prompt + 2 轮复用）

| 组别 | 核心差异（`-ub 512 --min-p 0.01 --load-mode none`） | Prefill (tok/s) | T1 Decode (tok/s) | T2 复用 Decode (tok/s) | 草稿接受率 (T1 / T2) | 峰值显存 (MiB) | 结论 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`REBOOT_ncmoe27`** | `-ncmoe 27`（后 13 层专家常驻 GPU） | 648.09 | 52.14 | **57.13** | 59.2% / 68.4% | **7578** | **采纳**：桌面多应用下唯一 `≤ 7680 MiB` |
| `REBOOT_G4_ot26down` | `blk.0..25.*=CPU,26.down=CPU` | 633.99 | 52.36 | 58.63 | 60.9% / 72.9% | 7800 | 受 627 MiB 桌面底噪影响超 `7680` |
| `REBOOT_ncmoe26` | `-ncmoe 26`（完整放回 `blk.26`） | 654.19 | 55.41 | **52.16** | 66.5% / 58.5% | 7882 | 回滚：T2 触发 WDDM 换页掉速 `-3.25` |
| `REBOOT_ot25_upCPU` | `blk.0..24.*=CPU,25.(gate\|up)=CPU` | 658.43 | 54.49 | 57.54 | 61.8% / 68.7% | 7906 | 回滚：超 `7680` 红线 |

### 3. DDR5 带宽定量核算与更小量化体推算
* **单 Token 冷专家 DDR5 读取量**：`Qwen4-35B-A3B` 每层 256 专家、Top-8 激活（读取比例 `8/256 = 3.125%`）。`G4`（CPU 冷专家 `7133.31 MiB`）单目标 Token 理论读取量 **`222.92 MiB/token`**；`-ncmoe 27`（`7297.31 MiB`）为 **`228.04 MiB/token`**。
* **同源更小量化体收益推算（基于 `IQ2_M_XL` `blk.4..39` 单层专家 `246 MiB` 推断）**：
  * `IQ2_XS`（推断单层专家约降 ~10–15% 至 ~210–220 MiB/层）：同显存预算下 GPU 可多塞约 2–3 层（`-ncmoe 24~25`），推断 32K 可达 **~60–65 tok/s**、128K 可达 **~53–58 tok/s**。
  * `IQ2_XXS`（推断单层专家约降 ~18–25% 至 ~185–200 MiB/层）：GPU 可多塞约 4–5 层（`-ncmoe 22~23`），推断 32K 有望 **~65–70+ tok/s**、128K **~58–63 tok/s**（以降低量化精度为代价）。

---

## 十六、`UD-IQ4_XS` 128K 与 32K 专项终极精调（2026-12-08 02:54 更新）

在桌面空闲显存底噪 `682 / 8188 MiB`、统一基础参数下对高精度主力模型 `UD-IQ4_XS` 完成 128K（`1764-tok` + `19,809-tok` 2 轮复用）与 32K 专项调优：

### 1. 128K（`--ctx-size 131072`）实测精选

| 组别 | 核心参数 | `1764-tok` (T1 / T2) | `19,809-tok` 长文 (T1 / T2) | 长文 Prefill | 峰值显存 (MiB) | 结论 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`128K_ncmoe35_b2048_ub512_t16`** | `-ncmoe 35 -b 2048 -ub 512 -t 16` | **47.56 / 46.69** | **45.51 / 45.02** | 498.11 | **7667** | **最优落盘**：全场景稳过 `45+` 且 `≤ 7680` |
| `128K_ncmoe35_b2048_ub512_t14` | `-ncmoe 35 -b 2048 -ub 512 -t 14 -C 0x15555555` | 45.24 / 49.19 | 46.60 / 43.42 | 499.49 | 7629 | 长文 T2 略低于 45 |
| `128K_ot34_updownCPU_ub512` | `blk.0..33.*=CPU,34.(up\|down)=CPU -ub 512` | 44.60 / 45.37 | 44.66 / 45.03 | 499.38 | 7882 | 超 `7680` 红线 |
| `128K_ot34_updownCPU_t14` | 同上 + `-t 14 -C 0x15555555` | 50.28 / 47.26 | 44.05 / 44.99 | 504.50 | 7765 | 超红线 85 MiB |
| `128K_ot34_downCPU_ub384` | `blk.0..33.*=CPU,34.down=CPU -ub 384` | 47.93 / 47.69 | 44.12 / 46.67 | 390.56 | 7848 | 超 `7680` 红线 |
| `128K_ot34_downCPU_b2048_ub512` | `blk.0..33.*=CPU,34.down=CPU -b 2048 -ub 512` | 46.47 / 48.53 | 43.86 / 46.56 | 509.58 | 7901 | 超红线，长文 T1 抖动 |

### 2. 32K（`--ctx-size 32768`）实测精选

| 组别 | 核心参数 | Prefill (tok/s) | T1 Decode (tok/s) | T2 复用 Decode (tok/s) | TTFT (s) | 峰值显存 (MiB) | 结论 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`32K_ot31_downCPU_b2048_ub512`** | `blk.0..30.*=CPU,31.down=CPU -b 2048 -ub 512` | 437.30 | **51.01** | 48.65 | 4.03 | **7674** | **Decode 极限落盘**：卡位 `≤ 7680` 且 T1 破 `51` |
| **`32K_ncmoe32_b2048_ub1024`** | `-ncmoe 32 -b 2048 -ub 1024` | **601.26** | 47.20 | **50.91** | **2.93** | **7396** | **高 Prefill 备选**：Prefill 恢复 `601+`，余量充裕 |
| `32K_ncmoe32_b2048_ub512` | `-ncmoe 32 -b 2048 -ub 512` | 429.76 | 45.93 | 49.31 | 4.10 | 7330 | 留有 350 MiB 空隙 |
| `32K_ncmoe31_b2048_ub512` | `-ncmoe 31 -b 2048 -ub 512` | 441.74 | 50.04 | 52.84 | 3.99 | 7901 | 超红线 221 MiB |
| `32K_ot30_downCPU_b2048_ub512` | `blk.0..29.*=CPU,30.down=CPU -b 2048 -ub 512` | 408.82 | 46.08 | 47.39 | 4.31 | 7902 | 超红线且 WDDM 掉速 |

### 3. 最终落地脚本与在线服务
* `D:\AI_Models\start-qwen4-35b-a3b-iq2mxl.bat`：`IQ2_M_XL` 32K 安全档位（`-ncmoe 27 --ctx-size 32768 -ub 512`）
* `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat`：`UD-IQ4_XS` 128K 最优档位（`-ncmoe 35 --ctx-size 131072 -b 2048 -ub 512`，**当前默认运行于 `http://127.0.0.1:8080`**，`/health` 正常，空闲显存 `7381 / 8188 MiB`）
* `D:\AI_Models\start-qwen4-35b-a3b-iq4xs-32k.bat`：`UD-IQ4_XS` 32K 最优档位（`ot31_downCPU --ctx-size 32768 -b 2048 -ub 512`）
* Excel 全量表：[Qwen4-35B-A3B优化实测全量对比表-20261208.xlsx](file:///C:/Users/admin/Documents/ai产物/Gemini/Qwen4-35B-A3B优化实测全量对比表-20261208.xlsx)（新增 `IQ4专项终极精调` 工作表并同步追加 `IQ2_M_XL 实测` 重启复核行）。


---

## 十七、Strata v0.2.28（`0.1.75.1`）本地 GGUF 预处理 + 混合引擎横向对比实测（2026-12-08 04:56 更新）

在**零模型下载**前提下，使用 Strata v0.2.28 控制端（`0.1.75.2`）与 `q4_lite` 引擎（`0.1.75.1`）对本地 `UD-IQ4_XS` 进行 `prepare` 预处理并对比 `llama.cpp` 毕业档位（`≤ 7680 MiB` 红线）：

### 1. 本地 `prepare` 预处理与兼容性核查
* **预处理耗时与空间**：`qwen4_split_gguf.py`（`43.18s`）+ `iq_pack.py`（`13.23s`）+ `mtp_rt.py`（`2.63s`），总计 **`59.05s`**，输出至 `D:\AI_Models\strata_prepared_iq4xs\` 共占用 **`21.57 GB`（`20.09 GiB`）**。
* **MTP 兼容性结论**：本地 `D:\AI_Models\mtp\mtp-q2_0.gguf` 为 512 专家的 Flash-Next 规格（`707,788,800 B`），与 256 专家的 `Qwen4-35B-A3B`（`226,492,416 B`）不匹配；而 `UD-IQ4_XS` 内置 `blk.40` 为 `IQ4_NL`（`mtp_qwen4_rt.py` 仅支持 `Q8_0`）。因此本次实测关闭 `--mtp`，保留 Strata 原生 **`--spec 2` 提示词后缀检索草稿** + **Resident Expert Arena（`16.25 GiB` 常驻内存，`--ple-io ram`）+ GPU 热专家缓存（`--expert-profile profile.bin --expert-cache 1600 --expert-cache-per-layer`）+ `--kv q4_0`**。

### 2. Strata vs `llama.cpp` 实测横向对比（`UD-IQ4_XS`）

| 引擎与组别 | 上下文 | 测试场景 | Prefill (tok/s) | T1 Decode | T2 复用 Decode | GPU 缓存命中率 | 峰值显存 (MiB) |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| `llama.cpp` 32K 毕业 | 32K | 1764-tok 2轮 | 437.30 | 51.01 | 48.65 | 静态层驻留 | 7674 |
| **`Strata_32K_w12_spec2_c1600`** | 32K | 1764-tok 2轮 | **1291.0** | **62.9** | **73.4** | 65.7% / 70.3% | **6998** |
| `Strata_32K_w8_spec2_c1600` | 32K | 1764-tok 2轮 | **1316.8** | **67.0** | **66.3** | 71.3% / 70.3% | **7025** |
| `llama.cpp` 128K 毕业 | 128K | 1764-tok 2轮 | 391.77 | 47.56 | 46.69 | 静态 5 层 | 7667 |
| `llama.cpp` 128K 毕业 | 128K | 19.8K 长文 2轮 | 498.11 | 45.51 | 45.02 | 静态 5 层 | 7629 |
| **`Strata_128K_w8_spec2_c1600`** | 128K | 1764-tok 2轮 | **1321.9** | **63.8** | **75.9** | 67.6% / 68.5% | **7457** |
| **`Strata_128K_w8_spec2_c1600`** | 128K | 19.8K 长文 2轮 | **1705.2** | **63.6** | **65.3** | 73.4% / 67.9% | **7457** |

* **关键发现**：
  1. **全面碾压 `llama.cpp`**：即便不挂 MTP，Strata v0.2.28 凭借 GPU 热专家缓存（65%–73% 命中率）与融合 Prefill 内核，在 128K 长文下实现 **Prefill `1705.2 tok/s`（`3.42×`）**、**Decode `63.6~75.9 tok/s`（`+39.8%~+62.6%`）**，且峰值显存仅 **`7457 MiB`**；
  2. **7945HX 单 CCD 8 线程甜蜜点**：`--pool-workers 8` 恰好独占单个 CCD（同一 L3 缓存域）且避免跨 CCD 同步开销与核争抢，反超 `12` 线程；而 `16` 线程（`+1 host` 共 17 线程）会与 16 物理核严重争抢导致掉至 `11.0 / 9.4 tok/s`。
* **独立启动脚本与在线服务**：已另存 `D:\AI_Models\start-qwen4-35b-a3b-strata-iq4xs.bat`（128K + `--pool-workers 8`），原 `llama.cpp` 脚本保持不变；Excel 已新增 **`Strata_v0.2.28_GGUF实测`** 工作表。


---

## 十八、`IQ2_M_XL` 在 Strata v0.2.28（`0.1.75.1`）上的预处理与兼容性验证（2026-12-08 09:41 更新）

* **前置空间与格式检查**：D 盘可用空间 `27.74 GB`；`D:\aimodels\Qwen4-35B-A3B-GGUF\Qwen4-35B-A3B-IQ2_M_XL.gguf` 中专家张量为 **`IQ2_S`（`ggml type_id 22`）**、`per_layer_token_embd.weight` 为 `Q8_0`（`type_id 8`）。
* **本地 `prepare` 预处理**：`qwen4_split_gguf.py`（`52.16s`）+ `iq_pack.py`（`13.89s`）均成功完成，总耗时 **`66.05s`**，输出至 `D:\AI_Models\strata_prepared_iq2mxl\`（占用 **`14.36 GB` / `13.37 GiB`**，D 盘剩余 `15.42 GB`）。
* **引擎加载实测中止原因**：启动 `strata.exe (0.1.75.1)` 时引擎明确报错中止：
  > `strata generate: layer 5's experts are IQ2_S/IQ2_S (ggml types 22/22), which this engine has no GPU kernels for`
  即当前 Strata `0.1.75.1` (`q4_lite`) 尚未实现 `IQ2_S (type 22)` 的 GPU 专家内核（主要面向 `Q2_0`、`IQ2_XS`、`IQ3_XXS`、`IQ3_S`、`UD-IQ4_XS` 等量化格式）。
* **结论与服务恢复**：`IQ2_M_XL` 继续使用 `llama.cpp` 运行（32K `52.14~57.13 tok/s` / 128K `51.54~54.38 tok/s`）；端口 `8080` 已恢复为 **`UD-IQ4_XS` Strata 128K 最优服务**（`start-qwen4-35b-a3b-strata-iq4xs.bat`），`/health` 校验正常。


---

## 十九、Strata v0.2.28（`0.1.75.1`）+ 256 专家 `Q8_0` MTP 冲刺 80+ 实测（2026-12-08 09:57 更新）

从 `unsloth/Qwen4-35B-A3B-GGUF` 单独下载 256 专家专用 `mtp-Qwen4-35B-A3B-Q8_0.gguf`（`2,006,805,984 B`，耗时 `29.1s`）至 `D:\AI_Models\mtp\`，并通过 `tools/mtp_qwen4_rt.py` 零报错转换为 `D:\AI_Models\strata_prepared_iq4xs\mtp-rt-q8`（`dense.bin 1.07 GiB` + `256 × Q8_0` 专家 `816 MiB`），在 `UD-IQ4_XS`（`--pool-workers 8 --kv q4_0 --ple-io ram --expert-cache-per-layer`）上完成 32K 与 128K 实测：

| 上下文 & 组别 | 核心参数 | 测试场景 | Prefill (tok/s) | T1 Decode | T2 复用 Decode | 草稿接受率 (T1 / T2) | GPU 缓存命中率 | 峰值显存 (MiB) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`32K_mtp_c1600_spec3`** | `--mtp mtp-rt-q8 --spec 3 --expert-cache 1600` | 1764-tok 2轮 | 857.7 | **82.2** | **73.2** | 74.4% / 62.6% | 44.5% / 45.4% | **7362** |
| `32K_mtp_c1600_spec2` | `--mtp mtp-rt-q8 --spec 2 --expert-cache 1600` | 1764-tok 2轮 | 715.4 | 56.4 | 53.3 | 83.0% / 73.1% | 44.1% / 42.8% | 7378 |
| `128K_mtp_c1200_spec3` | `--mtp mtp-rt-q8 --spec 3 --expert-cache 1200` | 1764 / 19.8K | 1232.4 / 1638.0 | 58.7 / 57.1 | 57.1 / 58.1 | 30.8–69.0% | 57.2–61.5% | 7104 |
| `128K_mtp_c1100_spec3` | `--mtp mtp-rt-q8 --spec 3 --expert-cache 1100` | 1764 / 19.8K | 1185.7 / 1628.0 | 57.9 / 61.7 | 62.0 / 60.4 | 46.2–60.6% | 55.7–57.6% | 6836 |
| `128K_mtp_c1000_spec3` | `--mtp mtp-rt-q8 --spec 3 --expert-cache 1000` | 1764 / 19.8K | 1232.8 / 1378.4 | 60.2 / 59.5 | 61.8 / 65.3 | 44.7–68.2% | 52.3–56.1% | 6693 |

* **结论与脚本分工**：
  1. **32K 场景 MTP 大获全胜（突破 82.2 tok/s）**：`--spec 3` 配合 74.4% 神经草稿接受率将单步校验摊薄至 3+ Token，在 **`7362 MiB`** 安全显存内一举拿下 **T1 `82.2 tok/s` / T2 `73.2 tok/s`**（另存为独立脚本 `D:\AI_Models\start-qwen4-35b-a3b-strata-iq4xs-mtp.bat`）。
  2. **128K 场景无 MTP 更优**：挂载 `Q8_0` MTP 会挤占 ~1.1 GiB 显存并将热缓存压缩至 `1000~1200` 槽位（命中率跌至 52%–61%），综合速度（`57.1~65.3 tok/s`）不如无 MTP 的 `c1600`（`63.6~75.9 tok/s`）。因此默认 `http://127.0.0.1:8080` 常驻服务恢复为无 MTP 128K 档位 `start-qwen4-35b-a3b-strata-iq4xs.bat`。


---

## 二十、`Compact.strata` 在 Strata v0.2.28（`0.1.75.1`）上的横向实测（2026-12-08 10:14 更新）

对 `D:\AI_Models\Qwen4-35B-A3B-Compact.strata`（10.70 GiB，搭配本地 `UD-IQ4_XS-00002-of-00002.gguf` PLE 表、`--kv q4_0`）使用 `.strata` 专用引擎 `strata-q4-lite.exe (0.1.75.1)` 完成 32K 与 128K 实测：

| 组别 | 上下文 | 核心配置 | Prefill (tok/s) | T1 Decode | T2 复用 Decode | TTFT (s) | 峰值显存 (MiB) | 备注 |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `Compact_32K_nomtp_default` | 32K | `--vram-reserve 650` | 434.2 | 44.3 | 46.8 | 4.06 | 7502 | 静态 4021 专家 (40.5%) |
| `Compact_32K_nomtp_spec3` | 32K | `--vram-reserve 650 --spec 3` | 433.0 | 44.3 | 44.7 | 4.07 | 7502 | 无后缀草稿，`--spec 3` 无效 |
| `Compact_32K_mtp_gguf_spec3` | 32K | `--mtp mtp-Qwen4-35B-A3B-Q8_0.gguf` | — | — | — | — | — | 报 `Invalid .strata magic`，不兼容 GGUF MTP |
| `Compact_128K_r650` | 128K | `--vram-reserve 650` | — | — | — | — | — | 推理期缓冲显存不足 (`WinError 10054`) |
| `Compact_128K_r900` | 128K | `--vram-reserve 900` | 409.8 | 41.1 | — | 4.30 | 7260 | 远低于 `UD-IQ4_XS` 128K (`63.6~75.9`) |

* **结论**：`strata-q4-lite.exe` 运行 `.strata` 时采用静态 STRP 专家放置、无动态 GPU 热缓存、无后缀检索草稿，且不支持挂载 GGUF/rt 格式 MTP；综合速度显著落后于 `strata.exe (0.1.75.1)` + `UD-IQ4_XS` 预处理路线。因此未新增 `Compact` 启动脚本，端口 `8080` 已恢复主力 **`start-qwen4-35b-a3b-strata-iq4xs.bat`**（`UD-IQ4_XS` 128K）。
