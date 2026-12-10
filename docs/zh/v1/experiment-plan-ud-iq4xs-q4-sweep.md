# Qwen4-35B-A3B (UD-IQ4_XS) × Strata v0.2.28 单变量极限调优实验方案与验收规范

> **目标**：在不更换 4-bit 量化（严格保持 `UD-IQ4_XS` 精度底线）与不更换硬件（RTX 4060 Laptop 8,188 MiB + Ryzen 9 7945HX + 64GB DDR5-5600）的前提下，围绕 `strata.exe 0.1.75.1` 日志暴露出的未榨干资源（482–586 MiB 空闲显存、CPU 66.1 GB/s 满载而 `pcie_frac=0.10`、`adaptive overlap=off`、`--spec 3` 与未锁核调度），设计一套**严格控制变量**的实验计划。  
> **执行分工**：由「氢」按本方案逐组执行并回传原始 CSV + `strata` 原生日志 + `hw_monitor.csv`；完成后统一按第 4 节标准进行数据验收与红线复核。

---

## 1. 固定基线与测试口径（所有实验组必须遵守）

为避免“换了语料或开了前缀缓存导致虚高”，所有对照实验必须锁定以下统一环境与探针：

1. **模型与引擎版本**：
   - 主模型：`D:\AI_Models\strata_prepared_iq4xs`（`UD-IQ4_XS`）+ `--ple-gguf ...\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf`
   - 引擎：`strata.exe 0.1.75.1`（Strata v0.2.28, CUDA 13）
   - 32K MTP 权重：`D:\AI_Models\strata_prepared_iq4xs\mtp-rt-q8`（256 专家 `Q8_0`）
2. **两条基准线（Control Baselines）**：
   - **Baseline-128K**：`--max-context 131072 --prefill 4096 --kv q4_0 --expert-cache 1600 --expert-cache-per-layer --ple-io ram --pool-workers 8 --spec 2`
   - **Baseline-32K-MTP**：`--max-context 32768 --prefill 4096 --kv q4_0 --expert-cache 1600 --expert-cache-per-layer --ple-io ram --pool-workers 8 --mtp <mtp-rt-q8> --spec 3`
3. **固定 3 类探针（每组参数均强制 `cache_n = 0`，连续跑 2 个 Turn 以检测 WDDM 换页掉速）**：
   - **Probe-A（结构化/日志 + `<think>` 开，256 tok）**：用于对齐历史 32K `92.1 tok/s` / 128K `61.2 tok/s` 口径，观察投机上限。
   - **Probe-B（高熵中文散文 / `<think>` 关，256 tok）**：剥离草稿模板红利，专门测量**真实物理底盘**。
   - **Probe-C（16K / 31K / 126K 长上下文分位，各 1 次）**：验证长窗下 Prefill 稳定度与 KV 挤占边界。

---

## 2. 单变量控制实验矩阵（8 个独立变量组）

> **原则**：每次只改 **1 个变量**，其余参数严格保持与 Baseline 一致；若某档触发 `VRAM > 7,680 MiB` 或 Turn 2 掉速超过 15%，立即标记 `WDDM_PAGING` 并停止继续加压。

### Var 1：热专家缓存上限（`--expert-cache` & `--vram-reserve-mib`）
- **依据**：日志显示加载完成后 128K 仍余 `586 MiB`、32K MTP 仍余 `482 MiB` 空闲显存，而冷启动命中率仅 `42.2%–51.2%`。按 `100 槽位 ≈ 165 MiB` 估算，仍有约 200–300 槽位空间。
- **测试梯度**：
  - `128K` 档：`1600 (基线)` → `1700` → `1750` → `1800` → `1850`
  - `32K-MTP` 档：`1600 (基线)` → `1680` → `1720` → `1760`
  - 边界保护对照：在最高稳态槽位下补充测试 `--vram-reserve-mib 512` vs 默认。
- **核心观测**：`decode expert cache hit rate (%)`、峰值显存（MiB）、Turn 1 vs Turn 2 Decode 差值。

### Var 2：CPU 单 CCD 锁核与自旋等待（`--pool-workers` / `--pool-cores` / `--pool-affinity` / `STRATA_POOL_SPIN_US`）
- **依据**：当前仅传 `--pool-workers 8`，未强制 OS 调度器锁定 CCD0；且热缓存接管大半专家后，CPU 端属于超小粒度高频唤醒，线程休眠/唤醒延迟不可忽略。
- **测试梯度（在 Baseline-128K 与 Baseline-32K-MTP 上各跑一轮）**：
  1. `--pool-workers 8`（基线）
  2. `--pool-workers 7`（留 1 物理核专职 host 主线程与 CUDA 驱动回调，避免 host 与 worker 互抢）
  3. `--pool-workers 8 --pool-cores 0-7`（配合 `--pool-affinity`，验证显式锁定 CCD0 32MB L3 是否有额外收益）
  4. `STRATA_POOL_SPIN_US=200` / `500`（测试自旋等待替代系统休眠的延迟变化；同时监控 CPU 温度）
  5. `STRATA_POOL_UMWAIT=1`（Zen4 `UMWAIT` 节能等待开关对照）

### Var 3：PCIe 冷专家异构分担比例（`--pcie-frac`）
- **依据**：日志显示系统自动将 `pcie_frac` 从 `0.20` 降至 `0.10`，导致 CPU 端 DDR5 带宽打到 `66.1 GB/s` 满载，而 `13.4 GB/s` 的 PCIe 4.0 x8 链路只分担了 10% 冷专家。
- **测试梯度**：
  - `--pcie-frac 0.00`（纯 CPU 算冷专家）
  - `--pcie-frac 0.05`
  - `--pcie-frac 0.10`（当前自动值）
  - `--pcie-frac 0.15`
  - `--pcie-frac 0.20`
  - `--pcie-frac 0.25`
- **核心观测**：CPU DDR5 压力减轻后，Decode 速度是继续上升还是因 PCIe 同步开销反而下降（寻找双路异构拐点）。

### Var 4：自适应热缓存异步重叠（`STRATA_ADAPT_*`）
- **依据**：日志明确打印 `adaptive overlap: off: not with STRATA_ADAPT_LAG / STRATA_ADAPT_NOWAIT`。
- **测试梯度（逐项单独开启，勿一锅炖）**：
  1. 默认（Baseline）
  2. `STRATA_ADAPT_NOWAIT=1`
  3. `STRATA_ADAPT_LAG=1`
  4. `STRATA_ADAPT_OVERLAP=1`
  5. `STRATA_ADAPT_NOWAIT=1` + `STRATA_ADAPT_OVERLAP=1`
- **核心观测**：长输出下的 Decode 吞吐、CUDA Graph 同步耗时与输出一致性（确认无数值异常/乱码）。

### Var 5：32K MTP 投机深度与耦合策略（`--spec` / `--spec-min-p` / `--coupled-draft` / `--mtp-q4`）
- **依据**：`strata.exe` 已预热 `1, 2, 3, 4, 5, 12` 窗口（`--lookup-max-t 12`），目前 32K 仅用到 `--spec 3`（接受率最高 75.1%）。
- **测试梯度（基于 Baseline-32K-MTP）**：
  1. `--spec 2` vs `3 (基线)` vs `4` vs `5`
  2. `--spec-min-p` 阈值微调（如 `0.0` 默认 vs `0.2` / `0.4`，过滤低概率废草稿减少验证回滚浪费）
  3. `--coupled-draft` vs `--no-coupled-draft`
  4. （若工具支持 `--mtp-q4` 在线转换或兼容读取）测试 `Q4` MTP 省出的显存能否反哺 `--expert-cache` 并在 128K 上实现正收益。

### Var 6：热专家 Profile 预热（`--expert-profile-save` / `--expert-profile`）
- **依据**：冷启动下 `decode expert cache hit rate` 仅 `42.2%–51.2%`，而稳定会话下可达 `65.7%–73.4%`。
- **测试方案**：
  - 用一组包含「中文代码 + 英文技术文档 + 数学推理」的混合语料跑完一轮后，通过 `--expert-profile-save <warm_profile.bin>` 落盘；
  - 重启服务加载 `<warm_profile.bin>`，立即跑 `cache_n = 0` 的冷启动 Probe-A/B，对比命中率与首轮速度变化。

### Var 7：PLE 词表行缓存与 Prefill 参数（`--ple-row-cache` / `--prefill`）
- **测试梯度**：
  - 在 `--ple-io ram` 基础上开启 `--ple-row-cache` 对比单 token PLE gather 延迟（当前 `12.8–20.4 μs`）；
  - 128K 档对比 `--prefill 2048` vs `4096 (基线)` vs `8192`（观察 2K–16K 小分位爬坡速度与显存借用峰值变化）。

### Var 8：系统与桌面显存底噪压榨（硬件/系统环境对照）
- **测试梯度**：
  - **常规桌面底噪**（浏览器 + IDE 开启，空闲 VRAM 约 7,500–7,700 MiB）
  - **纯净模式 / 独显直连（MUX Switch）**（关闭硬件加速应用，记录开机净空闲 VRAM 与由此多换出的 `--expert-cache` 增量）

---

## 3. 执行与日志采集规范（给「氢」的操作清单）

1. **每轮只测 1 组变量**，每换一次参数必须完整重启 `strata.exe`（禁止热改参数），并等待 `/v1/models` 返回 `loaded`。
2. **每轮必须同步开启 2 秒粒度 `hw_monitor.ps1`**，记录 `vram_used_mib`、`vram_free_mib`、`gpu_temp_c`、`ram_avail_gb`。
3. **每次测试必须留存 3 份原始输出**（建议按 `exp_varX_<label>/` 分目录保存）：
   - `results.csv`：包含 `config`, `probe`, `think_mode`, `prompt_n`, `cache_n`, `prompt_tps`, `decode_tps`, `drafts_accepted`, `drafts_total`, `turn_idx`；
   - `strata_engine.log`：保留完整 `strata.exe` 控制台日志（用于提取 `decode expert cache hit rate`、`pcie_frac`、`VRAM free` 与 `window warm-up` 耗时）；
   - `hw_monitor.csv`：对应时间段的硬件采样。
4. **组合验证阶段**：Var 1–8 各自找出净收益最优值后，**禁止直接脑补叠加有效**，必须做「逐项叠加消融（Ablation）」：Baseline → +最优Var1 → +最优Var2 → ...，确认每一步叠加都带来净正收益且显存不越线。

---

## 4. 最终验收标准（由我方执行审核）

收到「氢」回传的全部原始目录后，我将按以下 **5 道硬门槛** 逐项验收：

| 验收维度 | 硬性门槛 | 不通过处理 |
| :--- | :--- | :--- |
| **1. WDDM 显存安全** | 全程 `hw_monitor.csv` 峰值 VRAM **`< 7,680 MiB`**，且 Turn 2 Decode 较 Turn 1 波动 **`< 5%`** | 判定为隐性换页风险配置，一票否决，回退至上一安全槽位 |
| **2. 口径去水分校验** | 必须同时给出 **Probe-A（`<think>` 开）** 与 **Probe-B（高熵散文 / `<think>` 关）** 实测值；核对 `strata_engine.log` 与 `results.csv` 的 `drafts_accepted` 完全一致 | 仅报告单点高草稿峰值者打回重测 |
| **3. 统计显著性** | 单组较 Baseline 提升需超过运行间噪声（Decode **`≥ +2.0 tok/s` 或 `≥ +3%`**，且至少连续 3 次采样复现） | 波动 `< 3%` 视为噪声，不纳入最终推荐配置 |
| **4. 精度与稳定性底线** | 最优组合必须在 `temperature=0` 下通过基础数学 + JSON Schema + 64K 单针一致性校验，无乱码、无截断异常 | 若发现 `STRATA_ADAPT_*` 或 `--spec` 引发输出异常，立即剔除该开关 |
| **5. 最终双档定版** | 输出最终 **128K 主力最优配置** 与 **32K MTP 极限配置**，与仓库现基线（128K `61.2` / 32K MTP `92.1` / 关 Think `50.3–60.1`）做横向对比并更新进仓库 | 生成正式验收报告与对比图表 |
