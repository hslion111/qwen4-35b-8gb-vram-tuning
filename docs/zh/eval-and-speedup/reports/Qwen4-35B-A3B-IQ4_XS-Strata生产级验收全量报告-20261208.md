# Qwen4-35B-A3B-UD-IQ4_XS × Strata v0.2.28 生产级验收全量报告

- **目标服务**：Strata v0.2.28（`0.1.75.1`）`UD-IQ4_XS` 128K 默认主力（`D:\AI_Models\strata_prepared_iq4xs\profile_128k_w8.json`）
- **笔记本节点**：`LAPTOP-RPIU25OE`（Tailscale `<TAILSCALE_HOST_A>`，RTX 4060 Laptop 8,188 MiB VRAM / Ryzen 9 7945HX / 63.21 GiB RAM）
- **测试时间**：2026-12-08
- **关联全量汇总表**：[Qwen4-35B-A3B-IQ4_XS-多轮实测全量汇总-20261208.xlsx](file:///C:/Users/admin/Documents/ai%E4%BA%A7%E7%89%A9/Gemini/Qwen4-35B-A3B-IQ4_XS-%E5%A4%9A%E8%BD%AE%E5%AE%9E%E6%B5%8B%E5%85%A8%E9%87%8F%E6%B1%87%E6%80%BB-20261208.xlsx)

---

## 第一部分：笔记本本地生产级验收（`pi` 5 轮连续实战 + 硬件监控）

### 1. 环境底噪与硬件监控
- **真实桌面底噪**：测试前未清理浏览器/IDE 等后台程序，初始桌面显存占用 **`140 MiB`**（剩余 `7,817 / 8,188 MiB`），初始可用物理内存 `50.87 GB`。
- **后台监控**：`D:\AI_Models\bench_prod\hw_monitor.csv` 每 2 秒采样一次，全程共采集 **1,792 条** 样本。

### 2. 底线正确性校验（`temperature=0`）
1. **引擎权重一致性（Strata 128K `--kv q4_0` vs `llama.cpp` b13045）**：
   - **M1（`1<=n<=2026` 中 `n^2+3n+2` 被 12 整除个数，标准答案 `675`）**：Strata `675` ｜ `llama.cpp` `675`（一致）
   - **M2（连续两次掷出 6 点期望次数，标准答案 `42`）**：Strata `42` ｜ `llama.cpp` `42`（一致）
2. **KV 量化精度 A/B（`--kv q4_0` vs `--kv int8`）**：
   - 注：Strata 引擎 8-bit KV 参数名为 `--kv int8`（空闲显存 `6,763 MiB ≤ 7,680 MiB`，顺利完成对比）。
   - **M1 / M2 / M3（标准答案 `45`）**：`q4_0` 与 `int8` 均准确输出 `675` / `42` / `45`。
   - **64K 事实检索（`64,663` tokens，第 1375 行 `K9X-4827-DELTA`）**：`q4_0` 与 `int8` 均精准召回 `K9X-4827-DELTA`。

### 3. 本地 `pi` 编程器 5 轮连续实战（`D:\tmp\bench_code`，直连 `http://127.0.0.1:8080`）
同一会话（`D:\AI_Models\bench_prod\pi_bench_session.jsonl`）不清空上下文连续执行 R1～R5，最终产出 678 行 `proxy_server.py` 与 `test_proxy_server.py`（日志：`D:\AI_Models\bench_prod\local_pi_results.csv`）：

| 轮次 | 上下文 (ctx_tokens) | 输出 (out_tokens) | 轮内交互 | TTFT (ms) | Decode (tok/s) | KV 缓存命中率 | 峰值显存 (MiB) | Wall 耗时 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **R1** | 7,923 | 6,635 | 9 | 492.1 | **96.17** | 98.7% | 6,843 | 126,867 |
| **R2** | 8,464 | 1,597 | 1 | 325.0 | **62.75** | 99.4% | 6,801 | 26,012 |
| **R3** | 42,589 | 23,978 | 26 | 776.0 | **85.65** | 99.7% | 6,835 | 415,805 |
| **R4** | 48,932 | 4,992 | 11 | 588.3 | **79.02** | 99.9% | 6,835 | 139,920 |
| **R5** | 61,470 | 11,179 | 14 | 889.8 | **88.31** | 99.9% | 6,793 | 189,462 |

### 4. 本地链路验收门槛判定

| 指标 | 实测值 | 验收门槛 | 判定 |
| :--- | :---: | :---: | :---: |
| **Decode P50** | **85.65 tok/s** | ≥ 55 tok/s | **PASS** |
| **Decode P90** | **62.75 tok/s** | ≥ 48 tok/s | **PASS** |
| **最差 Decode** | **62.75 tok/s** | — | 参考 |
| **全程最高显存 (`hw_monitor.csv`)** | **7,113 MiB** | ≤ 7,680 MiB | **PASS**（余量 567 MiB） |
| **全程最高 GPU 温度** | **79.52 °C** | — | 正常 |
| **全程最低可用内存** | **18.74 GB** | ≥ 4 GB | **PASS** |

---

## 第二部分：生产 API 转发网关混合负载验收（`:8788` → `:3020` → `:8080`）

- **测试链路**：`http://127.0.0.1:8788/v1/chat/completions`（`sk-hub-laptop`）→ `<TAILSCALE_HOST_A>:3020`（`aigw-producer`）→ 笔记本 `127.0.0.1:8080`（Strata 128K，`qwen4-35B-A3B-abliterated-Strata`）
- **采样参数**：`temperature=0.65, top_p=0.95`，`stream=true`
- **原始明细 CSV**：[dsh_prod_gateway_results-20261208.csv](file:///C:/Users/admin/Documents/ai%E4%BA%A7%E7%89%A9/Gemini/dsh_prod_gateway_results-20261208.csv)
- **注**：`:8788` 网关不透传底层 `timings.draft_n`，`draft_accept_pct` 记为 `N/A`。

### 1. 分维度汇总

| 维度 (`group`) | 请求数 | 通过率 | Decode P50 (tok/s) | Decode P90 (tok/s) | 最差 Decode (tok/s) | 平均 TTFT (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`math_think_on`** | 3 | 66.7% (2/3) | **70.35** | 63.62 | 63.62 | 774.3 |
| **`math_think_off`** | 3 | 33.3% (1/3) | **67.66** | 65.61 | 65.61 | 221.6 |
| **`text_creative`** | 1 | 100.0% (1/1) | **61.72** | 61.72 | 61.72 | 621.3 |
| **`text_needle`** (64K / 128K) | 2 | 0.0% (均 87.5% 召回) | **60.66** | 60.66 | 60.66 | 48,200.0 |
| **`agent`** (6 轮 ReAct) | 6 | 100.0% (6/6) | **69.10** | 61.55 | 61.55 | 714.1 |
| **`queue`** (2×16K 并发) | 2 | 100.0% (2/2) | **61.46** | 61.46 | 61.46 | 11,633.2 |

### 2. 逐项明细记录

| 任务组 | 测试项 | Think | HTTP | Prompt | Output | TTFT (ms) | Decode (tok/s) | 总耗时 (ms) | 判定与说明 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `math_think_on` | M1 | on | 200 | 76 | 2,000 | 914.2 | 72.19 | 28,609 | False（达 2000 tok 上限截断） |
| `math_think_on` | M2 | on | 200 | 65 | 1,865 | 863.2 | 70.35 | 27,361 | True (`ans=42`) |
| `math_think_on` | M3 | on | 200 | 80 | 484 | 545.6 | 63.62 | 8,137 | True (`ans=45`) |
| `math_think_off` | M1 | off | 200 | 76 | 1,500 | 224.7 | 69.62 | 21,753 | False（达 1500 tok 上限截断） |
| `math_think_off` | M2 | off | 200 | 65 | 1,500 | 212.8 | 67.66 | 22,369 | False（达 1500 tok 上限截断） |
| `math_think_off` | M3 | off | 200 | 80 | 560 | 227.3 | 65.61 | 8,748 | True (`ans=45`) |
| `text_creative` | chinese_essay_1200 | off | 200 | 102 | 2,000 | 621.3 | 61.72 | 33,009 | True（高熵中文约 850 字） |
| `text_needle` | needle_64k | off | 200 | 52,587 | 284 | 32,321.6 | 60.66 | 36,987 | False（7/8 = 87.5%，无超时） |
| `text_needle` | needle_128k | off | 200 | 101,787 | 514 | 64,078.4 | 69.94 | 71,414 | False（7/8 = 87.5%，无超时） |
| `agent` | react_step_1 | off | 200 | 518 | 137 | 1,442.6 | 64.29 | 3,558 | True (`query_metrics`) |
| `agent` | react_step_2 | off | 200 | 706 | 32 | 752.0 | 144.37 | 960 | True (`get_config`) |
| `agent` | react_step_3 | off | 200 | 778 | 104 | 364.1 | 69.10 | 1,855 | True (`apply_patch`，触发模拟报错) |
| `agent` | react_step_4 | off | 200 | 884 | 63 | 702.2 | 187.42 | 1,028 | True (`apply_patch`，报错后自纠成功) |
| `agent` | react_step_5 | off | 200 | 986 | 46 | 660.7 | 136.20 | 991 | True (`query_metrics`) |
| `agent` | react_final_step_6 | off | 200 | 1,071 | 211 | 362.7 | 61.55 | 3,774 | True（严格合法 JSON 报告） |
| `queue` | concurrent_16k_req1 | off | 200 | 13,046 | 357 | 8,730.8 | 61.46 | 14,523 | True（HTTP 200） |
| `queue` | concurrent_16k_req2 | off | 200 | 13,046 | 512 | 14,535.7 | 72.62 | 21,572 | True（排队 +5.8s 后正常完成） |

### 3. 生产网关验收门槛判定

| 验收门槛 | 全局实测值 | 判定 |
| :--- | :---: | :---: |
| **Decode P50 ≥ 55 tok/s** | **69.10 tok/s** | **PASS** |
| **Decode P90 ≥ 48 tok/s** | **61.46 tok/s** | **PASS** |
| **最差 Decode** | **60.66 tok/s** | 远高于 48 |
| **事实检索召回 ≥ 90%** | **87.5% (7/8)** | **FAIL**（64K/128K 精确字串均命中 7/8） |
| **JSON 合法率 ≥ 98%** | **100.0%** | **PASS** |
| **工具调用零幻觉率** | **100.0%** | **PASS** |
| **长 Prefill & 排队稳定性** | 17/17 HTTP 200（0 次 502/504） | **PASS** |

---

## 第三部分：并行会话硬核基准（`hard_bench_16_20261207`）入账记录

- **原始数据**：`D:\shared\ai-gateway\.tmp\hard_bench_qwen4_iq4xs_128k.json`（状态账本 `state_qwen4_iq4xs_128k.json`）
- **测试模型**：`qwen4-35b-a3b-iq4xs`（Strata 128K，`max_tokens=2048`）
- **总览汇总**：
  - **总通过率**：**10 / 16（62.5%）**
    - `math_level5`：`4 / 6`
    - `aime_2024`：`2 / 3`
    - `bigcodebench_hard`：`4 / 7`
  - **总 Tokens**：Prompt `4,296` + Completion `20,091`（共 `24,387` tokens，`cached_tokens = 0`）
  - **速度与耗时**：总墙钟耗时 **`286.65 s`**，平均 Decode **`78.02 tok/s`**（最低 **`67.53 tok/s`**，最高 **`104.24 tok/s`**），平均 TTFT **`0.878 s`**。
  - **对比历史**：显著优于此前 Balanced（`9/16 = 56.25%`，`avg_decode_tps = 23.28 tok/s`，耗时 `900.04 s`）。
