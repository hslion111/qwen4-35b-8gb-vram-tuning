# Qwen4-35B-A3B-UD-IQ4_XS × Strata 系统级优化与 Stage 2 缓存补丁全量实测报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，RTX 4060 Laptop 8,188 MiB VRAM / Ryzen 9 7945HX / 63.21 GiB RAM，Windows 11）
- **基线模型与配置**：`UD-IQ4_XS`（128K 上下文、`--kv q4_0`、`--pool-workers 15`、`profile_real.bin`、`mtp-rt-q4-fixed` / `Q2_0 S2` / `DFlash2`、`cache_n = 0`、`temperature = 0`、关闭 `<think>`）
- **测试日期**：2026-12-15
- **原始数据账本**：
  - 阶段一系统层优化：`D:\AI_Models\strata_prepared_iq4xs\ab_bench\stage1_sys_opt\stage1_summary.csv`
  - `0.1.79` 升级与 `DFlash2` 实测：`D:\AI_Models\strata_prepared_iq4xs\ab_bench\v0179_eval\v0179_summary.csv`
  - Stage 2 补丁与 Phase 6 消融：[phase6_ab_summary.csv](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/phase6_ab_summary.csv)、[phase6_ab_summary.json](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/phase6_ab_summary.json)、[stage2_cache_opt.patch](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/stage2_cache_opt.patch)

---

## 第一部分：阶段一系统层红利优化（MSHybrid 切核显 + 2MB 大页 + 显存预算放开）

### 1. 改动内容
1. **MSHybrid 混合输出切核显**：将笔记本桌面显示输出切至核显，独显空载底噪从此前 ~757 MiB 降至 **`<= 10 MiB`**。
2. **启用 Windows 2MB 大页（`SeLockMemoryPrivilege`）**：在管理员权限上下文启动 `strata.exe`，消除 `VirtualAlloc error 1314`，日志确认命中 `large pages (2097152 B)`，CPU 专家池带宽提升至 **`48.4 GB/s`**（原 ~46.1 GB/s）。
3. **显存预算优化（`--vram-reserve-mib 300`）**：释放的桌面底噪空间由 Strata 自动吸纳，128K 热专家槽位由原 844–845 槽扩展至 **`1,090` 槽**（峰值显存 `7,252–7,254 MiB <= 7,680 MiB`）。
4. **256K 上下文解锁验证**：挂载 256K + `Q2_0 S2` MTP（`1,015 MiB`），分配 `577` 个热专家槽，峰值显存 `7,202 MiB`。

### 2. 阶段一实测速度与命中率（`strata 0.1.75.1`）

| 实验组 | 配置摘要 | 槽位数 | 峰值显存 (MiB) | 负载 | Prompt (tok) | Prefill (tok/s) | Decode (tok/s) | 命中率 | 草稿接受率 |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| `arm_b1_844_lp` | 128K, 2MB 大页, 844 槽基线 | 844 | 6,901 | `16K_req0` | 15,991 | 1,412.3 | **95.6** | 57.0% | 81.1% (150/185) |
| | | 844 | 6,901 | `16K_req1` | 15,990 | 1,409.5 | **97.4** | 60.3% | 80.8% (147/182) |
| | | 844 | 6,901 | `126K_req0` | 130,356 | 1,313.8 | **80.6** | 61.2% | 80.2% (138/172) |
| | | 844 | 6,852 | `126K_req1` | 130,356 | 1,255.8 | **80.6** | 56.7% | 74.0% (134/181) |
| `arm_b2_res300` | 128K, 2MB 大页, `--vram-reserve-mib 300` | **1,090** | 7,252 | `16K_req0` | 15,990 | 1,698.6 | **93.9** | 63.7% | 75.4% (138/183) |
| | | **1,090** | 7,254 | `16K_req1` | 15,988 | 1,697.0 | **99.9** | 65.4% | 82.0% (150/183) |
| | | **1,090** | 7,254 | `126K_req0` | 127,968 | 1,600.0 | **87.6** | 63.4% | 80.2% (138/172) |
| | | **1,090** | 7,254 | `126K_req1` | 127,968 | 1,572.1 | **86.8** | 63.1% | 84.4% (141/167) |
| `arm_c_256k_q2s2` | 256K + `Q2_0 S2` MTP 冒烟 | 577 | 7,202 | `16K_smoke` | 15,992 | 1,002.6 | **87.0** | 48.8% | 76.8% (142/185) |
| | | 577 | 7,202 | `128K_smoke` | 127,973 | 901.2 | **76.3** | 47.5% | 78.5% (142/181) |

- **阶段一小结**：切核显 + 2MB 大页 + `--vram-reserve-mib 300` 使 128K 槽位从 844 增至 **1,090 槽**，126K 满窗 Decode 从 `80.6` 提升至 **`86.8–87.6 tok/s`（+8.2%）**，Prefill 提升 **`+22%～+25%`**，并成功跑通 256K + `Q2_0 S2`（零换页）。

---

## 第二部分：引擎升级至 `strata 0.1.79` 与 `DFlash2` 对比实测

### 1. 改动内容
1. 在隔离目录 `ab_bench\v0179_eval\bin` 部署最新官方 `strata-q4-lite 0.1.79`（Release `0.2.31`）。
2. 对比 `0.1.79 + mtp-rt-q4-fixed`（128K）与 `0.1.79 + DFlash2`（`qwen4-35b-a3b-dflash2.q4_0-selq4.pack`，128K/256K）。

### 2. `0.1.79` 实测数据（`--vram-reserve-mib 300`, 2MB 大页）

| 实验组 | 配置摘要 | 槽位数 | 峰值显存 (MiB) | 负载 | Prompt (tok) | Prefill (tok/s) | Decode (tok/s) | 命中率 | 草稿接受率 |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| `arm1_0179_mtp` | `0.1.79` + `mtp-rt-q4-fixed` (128K) | 1,084 | 7,252 | `16K_req0` | 15,991 | 1,709.0 | **98.0** | 61.0% | 84.1% (143/170) |
| | | 1,084 | 7,252 | `16K_req1` | 15,991 | 1,706.7 | **99.4** | 66.7% | 80.7% (142/176) |
| | | 1,084 | 7,252 | `126K_req0` | 127,972 | 1,609.4 | **90.3** | 62.5% | 83.6% (138/165) |
| | | 1,084 | 7,252 | `126K_req1` | 127,972 | 1,595.5 | **90.0** | 60.6% | 81.6% (146/179) |
| | | 1,084 | 7,254 | `Code_1` | 3,696 | 1,347.9 | **83.1** | 59.0% | 79.5% (120/151) |
| | | 1,084 | 7,254 | `Code_2` | 4,021 | 1,627.8 | **81.3** | 60.5% | 71.8% (122/170) |
| `arm2_qwen4_df2_128k` | `0.1.79` + `DFlash2` (128K) | 1,600 | 7,252 | `16K_req0` | 15,993 | 1,736.2 | **91.4** | 69.7% | 87.6% (134/153) |
| | | 1,600 | 7,252 | `16K_req1` | 15,992 | 1,743.9 | **97.8** | 75.3% | 84.9% (135/159) |
| | | 1,600 | 7,252 | `126K_req0` | 127,976 | 1,648.7 | **81.8** | 73.7% | 89.0% (113/127) |
| | | 1,600 | 7,252 | `126K_req1` | 127,976 | 1,637.2 | **79.5** | 72.4% | 89.1% (106/119) |
| | | 1,600 | 7,252 | `Code_1` | 3,697 | 1,380.2 | **67.7** | 68.4% | 88.9% (64/72) |
| | | 1,600 | 7,252 | `Code_2` | 4,021 | 1,643.2 | **60.6** | 70.0% | 82.4% (70/85) |
| `arm2_qwen4_df2_256k` | `0.1.79` + `DFlash2` (256K) | 1,083 | 7,328 | `16K_smoke` | 15,994 | 1,717.8 | **90.7** | 59.7% | 85.7% (138/161) |
| | | 1,083 | 7,328 | `128K_smoke` | 127,976 | 1,602.2 | **77.3** | 62.4% | 83.8% (114/136) |

- **升级与 `DFlash2` 小结**：
  - 纯升级 `0.1.79` 使 126K 满窗 Decode 从 `86.8–87.6` 进一步升至 **`90.0–90.3 tok/s`**。
  - `DFlash2` 虽省出显存将 128K 槽位扩至 `1,600` 槽（命中率升至 `70%–75%`），但因每轮仅生成少量草稿（`Code_1/2` 仅 `72–85` 步），实际 Decode 吞吐（`60.6–81.8 tok/s`）显著低于 `mtp-rt-q4-fixed`（`81.3–90.3 tok/s`），因此 Stage 2 继续以 `0.1.79 + mtp-rt-q4-fixed` 为核心基线。

---

## 第三部分：Stage 2 C++ 缓存补丁包研发、工具链部署与门禁验收

### 1. 远端工具链与零修改基线构建
- **远端 `D:` 盘最小化构建环境**：VS 2022 BuildTools `17.14.47`（MSVC `14.44.35207` / `cl.exe 19.44.35230.0`、CMake `3.31.6`、Ninja）、`MinGit-2.56.1.2-64-bit`、CUDA Toolkit `13.0.88`（`D:\CUDA\v13.0`）。安装后远端 `C:` 剩余 `18.8 GB`，`D:` 剩余 `43.7 GB`。
- **零修改基线构建**：基于 `Niko1221/Strata` commit `bda530469671`（`sm_89-real` + `q4_lite`）210/210 目标一次编译通过，产出 `strata_baseline_build.exe`（`61,830,144 B`）。

### 2. Stage 2 补丁核心改动（`feat/stage2-cache-opt`，[stage2_cache_opt.patch](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/stage2_cache_opt.patch)，`129,289 B`，`8 files, +1,994 / -23`）
1. **P1 — 非均匀跨层热池**：
   - 新增 [layer_layout.hpp](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/Strata/engine/include/strata/core/layer_layout.hpp) / [layer_layout.cpp](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/Strata/engine/src/core/layer_layout.cpp) 及 `expert_cache.cpp` 外挂 range 钩子，提供 `--layer-slots-file` 参数；
   - 离线脚本 [gen_layer_slots.py](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/gen_layer_slots.py) 基于 `profile_real.bin` 导出 [layer_slots.txt](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/layer_slots.txt)（`1,084` 槽，每层 `10–36` 槽）。
2. **P2 — Shadow-LRU 准入过滤 + 活跃窗口瞬时 `pinned`**：
   - 新增 [stage2_runtime.hpp](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/Strata/engine/include/strata/core/stage2_runtime.hpp) / [stage2_runtime.cpp](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/Strata/engine/src/core/stage2_runtime.cpp) 并接入 `expert_source.cpp` 与 `generate.cpp`，新增 `--shadow-lru-window` 与 `--active-pin-windows` 参数；
   - 实现无锁原子表 `DispatchSlot`、零热路径堆分配、`G==2` 光标追踪、三阶段 `PlanTx`/`PatchBatch`、`SnapBuffer64` + `AsyncTx` 快照耦合、以及多分区 `lend/refill` 写屏障与 `ISOLATED` 隔离。
3. **布局与门禁验证（[05_carbon_acceptance.md](file:///C:/Users/admin/.gemini/antigravity/scratch/stage2_patch_dev/05_carbon_acceptance.md) = `PASS`）**：
   - `static_assert` 锁定 `ExpertCache`（`264 B`）、`ExpertDispatch`（`7232 B`）、`GpuPlanSink`（`144 B`）与 `Opts` 均为 `+0 B` 增量；
   - `stage2_gate_tests.exe` 全部通过（`ALL STAGE2 GATE TESTS PASSED`），热路径延迟（40 层，`T=4`，`k=8`）：**`P50 = 0.88 us/tok`、`P99 = 1.07 us/tok`、`Max = 7.42 us/tok`**（`< 50 us/tok`）；
   - 固定 `800` 槽零漂移校验（`workers=1, cpu-order, temperature=0`）：`official_0179 == stage2_off == stage2_p2`（`32/32` Token 100% 比特一致）；
   - `--serve` 连续 2 次 `GEN 32` 完整走通 `lend -> refill -> GEN -> lend -> refill -> GEN` + `a_pick()`（`rc=0`，峰值显存 `6,680 MiB`）。

---

## 第四部分：Phase 6 消融实测（5 组对照 × 42 条全量基准）

### 1. 统一控制变量
- **参数**：`128K`、`--kv q4_0`、`--pool-workers 15`、`--vram-reserve-mib 300`、`mtp-rt-q4-fixed`、`profile_real.bin`、`cache_n = 0`、`temperature = 0`、关闭 `<think>`，`STRATA_ADAPT_FETCH` 与 `--adapt-*` 保持默认。
- **环境验收**：全部 5 组空载 `10 MiB`、`large pages (2097152 B)`（零 `error 1314`）、峰值显存 `7,050–7,260 MiB <= 7,680 MiB`，测毕独显恢复至 `10 MiB`。

### 2. Control-Official vs Control-SelfBuild（`126K` 编译器差异剥离）

| 实验组 | 槽位数 | 峰值显存 (MiB) | `126K` Prefill 均值 | `126K` Decode 均值 | `126K` 命中率 | `126K` 草稿接受率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Control-Official** (`0.1.79`) | 1,085 | 7,260 | 1,616.2 tok/s | 72.30 tok/s | 55.00% | 73.36% |
| **Control-SelfBuild** (`sm_89-real`) | 1,084 | 7,260 | 1,600.5 tok/s | **78.55 tok/s** | **56.05%** | **78.90%** |
| **差异（SelfBuild vs Official）** | -1 | 0 | -15.7 tok/s (-1.0%) | **+6.25 tok/s (+8.6%)** | **+1.05 pp** | **+5.54 pp** |

### 3. 四组核心消融对照汇总（均值）

| 负载 | 指标 | Control-Official | Arm P1 | Arm P2 (`W=32, K=2`) | Arm P1+P2 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **全局配置** | 槽位数 / 峰值显存 | 1,085 / 7,260 MiB | **956** / 7,050 MiB | 1,084 / 7,260 MiB | **956** / 7,050 MiB |
| **16K (`req0/1`)** | Prefill / Decode (tok/s) | 1,698.0 / **85.20** | 1,372.8 / 79.85 (-6.3%) | 1,681.8 / 80.75 (-5.2%) | 1,351.0 / 77.50 (-9.0%) |
| | 命中率 / 接受率 | **56.70%** / 80.49% | 54.10% / 75.03% | 54.35% / 79.27% | 50.35% / 77.88% |
| **126K (`req0/1`)** | Prefill / Decode (tok/s) | 1,616.2 / 72.30 | 1,316.5 / **75.95** (+5.0% vs Off, -3.3% vs Self) | 1,590.1 / **75.85** (+4.9% vs Off, -3.4% vs Self) | 1,316.0 / 74.70 (+3.3% vs Off, -4.9% vs Self) |
| | 命中率 / 接受率 | 55.00% / 73.36% | 55.25% / 76.02% | 55.85% / 77.92% | 52.30% / 76.25% |
| **Code (`Code_1/2`)** | Prefill / Decode (tok/s) | 1,511.6 / 82.55 | 1,261.3 / 82.50 (-0.1%) | **1,519.1 / 83.15 (+0.7%)** | 1,240.5 / 82.35 (-0.2%) |
| | 命中率 / 接受率 | 60.40% / 72.79% | **61.70%** / 68.91% | **60.50%** / **74.70%** | 58.80% / 72.74% |
| **LongCode512 (`r2–r4`)** | Prefill / Decode (tok/s) | 1,575.5 / 77.77 | 1,260.3 / **83.67 (+7.6%)** | 1,567.6 / **80.37 (+3.3%)** | 1,265.1 / **80.50 (+3.5%)** |
| | 命中率 / 接受率 | 57.47% / 80.67% | **57.70%** / 82.00% | 56.83% / 81.66% | 54.67% / **83.76%** |

### 4. 4 轮长生成（512 tok，`prompt=11,131`）逐轮明细

| 轮次 | Control-Official (tok/s / 命中率) | Arm P1 (tok/s / 命中率) | Arm P2 (tok/s / 命中率) | Arm P1+P2 (tok/s / 命中率) |
| :--- | :---: | :---: | :---: | :---: |
| `LongCode512_r1` | 76.9 / 56.9% | 81.6 / 55.4% | 75.4 / 56.5% | 77.5 / 52.5% |
| `LongCode512_r2` | 82.8 / 58.4% | 86.0 / 58.5% | 80.7 / 56.3% | 80.5 / 54.8% |
| `LongCode512_r3` | 69.6 / 56.8% | 82.5 / 56.0% | 80.1 / 58.0% | 78.8 / 54.8% |
| `LongCode512_r4` | 80.9 / 57.2% | 82.5 / 58.6% | 80.3 / 56.2% | 82.2 / 54.4% |

---

## 第五部分：综合结论与后续建议

1. **阶段一系统层优化收益确定且直接生效**：MSHybrid 切核显 + Windows 2MB 大页 + `--vram-reserve-mib 300` + 升级 `0.1.79` 已稳定落地，126K 满窗稳态从 `80.6` 提升至 `90.0–90.3 tok/s`。
2. **Stage 2 补丁工程稳定性通过，但参数尚未达到全面替换生产的最优态**：
   - **P1（非均匀槽位）**：实际仅分配 `956` 槽（少吃 `210 MiB` 显存，比均分 `1,084` 少 `128` 槽），且 Prefill 吞吐普遍下降 ~18–19%，需先修复预算吃满问题再考虑启用。
   - **P2（`W=32, K=2`）**：Prefill 零损耗，在长生成（`LongCode512 r2–r4` `+3.3%`）与 `Code`（`+0.7%`）上收敛更稳、消除了 `69.6 tok/s` 掉速毛刺；但在冷启 `16K` 上偏保守（`-5.2%`），且对比 `Control-SelfBuild`（`sm_89-real`）尚无全面反超优势。
3. **下一步建议**：可暂不启用 P1，针对自编 `sm_89-real` 基线 + P2 放宽 Shadow-LRU 窗口（如 `W=64/128, K=1`）做一轮快速对比验证后再决定是否合入生产。

---

## 第六部分：诊断收口、L4 12/7 `.strata` MTP、`--pcie-frac 0.20` 无损校准与正式配置落地

### 1. Phase 6 掉速口径核查 & 128K 单步拆解（`STRATA_DECODE_TIMING=1`）
- **掉速口径真相**：Phase 6 脚本传了 `"enable_thinking": False`，而此前 `v0179_eval` 默认开启 `<think>`；关闭 `<think>` 后 16K/126K 直接输出高熵表格，导致草稿接受率下降 ~10 pp。恢复原口径后，`Control-SelfBuild`（`--spec 3`）实测恢复至 `16K 93.6/97.3 tok/s`、`126K 88.8/83.4 tok/s`（均值 `86.10`）；而 `--spec 2` 探针因单窗产出从 `2.23` 降至 `1.78` token，净吞吐跌至 `78.70 tok/s`（`-8.6%`），确认 `--spec 3` 最优。
- **128K 单步耗时拆解**（`SelfBuild --spec 3`, 整窗均值 **`25.90 ms`**）：
  - **GPU 热专家 + 128K KV Attention**：`10.62 ms`（`41.0%`）
  - **CPU 冷专家计算与搬运**：`8.89 ms`（`34.3%`，其中纯 CPU `8.41 ms`；每层冷专家并集 `6.26` 个，PCIe 搬运 `0.22` 个）
  - **MTP 草稿生成**：`3.02 ms`（`11.7%`）
  - **同步 / 调度与其余开销**：`3.37 ms`（`13.0%`，含 `adapt wait 1.47 ms`）

### 2. L3（7945HX `Q2_0`/`Q2_K` vs `IQ4_XS`）CPU 微基准与源码锚点
- **微基准实测**（`diag_closure\q2_vs_iq4xs_bench.exe`，15 线程 + 2MB 大页，`2048 × 512`）：
  - `batch=1, nt=1`：`IQ4_XS` `68.90 us` → `Q2_0` **`20.90 us`（-69.7%）** / `Q2_K` `21.90 us`（`-68.2%`）
  - `batch=6, nt=1`：`IQ4_XS` `32.85 us` → `Q2_0` **`16.73 us`（-49.1%）** / `Q2_K` `17.93 us`（`-45.4%`）
  - `batch=8, nt=3`（128K 窗口）：`IQ4_XS` `36.42 us` → `Q2_0` `29.07 us`（`-20.2%`） / **`Q2_K` `23.66 us`（-35.0%，未撞算力墙）**
- **L3 四项源码锚点**：大页分配 `engine/src/core/pinned.cu:L265-L309`；路由分发 `engine/src/core/expert_source.cpp:L5506`；`Q2_K` 内核 `engine/include/strata/kernels/cpu/native_expert.hpp:L83-L95`；打包工具 `terminal/tools/iq_pack.py`。

### 3. L4 零代码挂载 12/7 `.strata` MTP & `--pcie-frac 0.20` 无损校准（官方 `0.1.79`）
- **12/7 `.strata` MTP 挂载**：`Qwen4-35B-A3B-MTP-ptq-e45bb9529f2e.strata`（`375,226,368 B`，`Page16K`）通过 `experts.txt`（`format q4s` + `strata_file`）**零 C++ 代码改动挂载成功**，MTP 专家显存从 `432 MiB` 降至 `308 MiB`（`-124 MiB`），主缓存槽位由 `1,085` 扩至 **`1,160` 槽（`+75` 槽）**。
- **`adapt wait` 压缩探针**：`--adapt-async 1 --adapt-swaps 4` 与 `--adapt-swaps 0` 虽消除了 `1.52 ms` 等待，但分别使 `126K` 命中率暴跌至 `30.1%–43.5%` 与 `24.6%–28.0%`（Decode 降至 `78.30` / `74.60 tok/s`），故保留默认在线替换。
- **`--pcie-frac` 与 `--spec-min-p` 扫描汇总**（`mtp-rt-1207`, `1,160` 槽, `Timing=OFF`）：

| 参数组合 | `16K` Decode (均值) | `126K` Decode (均值) | `Code_1/2` Decode (均值) | `126K` 命中率 | 峰值显存 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `Baseline (旧 MTP, auto, p=0.5, Timing=ON)` | 97.4 / 98.8 (98.10) | 85.7 / 80.2 (82.95) | 75.6 / 76.1 (75.85) | 62.0% / 63.0% | 7,262 MiB |
| `Arm L4 (1207 MTP, auto, p=0.5, Timing=OFF)` | 99.1 / 100.5 (99.80) | 92.1 / 89.0 (90.55) | 77.9 / 78.0 (77.95) | 66.6% / 66.6% | 7,262 MiB |
| **`Arm L4 + --pcie-frac 0.20, p=0.5`（最优）** | **98.8 / 102.8 (100.80)** | **89.6 / 95.9 (92.75)** | **84.1 / 83.2 (83.65, +7.3%)** | **67.5% / 69.6%** | **7,262 MiB** |
| `Arm L4 + --pcie-frac 0.30, p=0.5` | — | 86.5 / 82.3 (84.40) | — | 72.8% / 74.0% | 7,260 MiB |
| `Arm L4 + --pcie-frac 0.40, p=0.5` | — | 74.4 / 80.9 (77.65) | — | 75.8% / 78.2% | 7,260 MiB |
| `Arm L4 + --pcie-frac 0.20, p=0.6` | — | 88.1 / 90.3 (89.20) | 86.3 / 82.1 (84.20) | 67.3% / 67.6% | 7,260 MiB |
| `Arm L4 + --pcie-frac 0.20, p=0.7` | — | 87.2 / 91.2 (89.20) | 74.2 / 78.2 (76.20) | 66.1% / 68.7% | 7,262 MiB |

- **单步计时对比（`--pcie-frac 0.20` vs `auto`）**：PCIe 搬运从 `0.22` 提升至 `0.58` 个/层-窗，CPU 冷计算从 `8.41 ms` 降至 `7.26 ms`（`-13.7%`），`adapt wait` 从 `1.52 ms` 降至 `0.49 ms`，整窗耗时从 `26.46 ms` 降至 **`24.44 ms`（`-7.6%`）**。

### 4. 正式生产配置落地（`D:\AI_Models\strata_prepared_iq4xs\profile_128k_opt.json`）
已备份原配置为 `profile_128k_opt.json.bak_20261215`，并将正式配置更新为今日验证的**零代码无损最优组合**：
- **引擎**：`D:\AI_Models\strata_prepared_iq4xs\ab_bench\v0179_eval\bin\strata.exe`（官方 `0.1.79`）
- **MTP 草稿层**：`D:\AI_Models\strata_prepared_iq4xs\mtp-rt-1207`（12/7 `.strata` Q4S）
- **关键调优参数**：`--vram-reserve-mib 300`、`--pcie-frac 0.20`、`--spec 3`、`--spec-min-p 0.5`、`--kv q4_0`、`--pool-workers 15`、`--max-context 131072`（配合主机 MSHybrid 核显输出 + 2MB 大页）。

