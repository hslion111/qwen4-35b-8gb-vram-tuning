# Ling-3.0-tiny (7.9B-A1B) Q4 & Q8 消融实验与生产配置锁定报告

> **测试平台**：Windows 11 + RTX 4060 Laptop 8GB（`8,188 MiB`，WDDM 显存红线 `7,680 MiB`）+ AMD Ryzen 9 7945HX (16C32T, 64GB DDR5)  
> **执行分支**：**Branch B (`D:\llama.cpp`, `1.1.1-dev build 13045`, commit `330e9e899`)**（阶段一已实证 `Strata 0.1.84` 与 `Basalt-Ada v0.7.3/v0.10.0/v0.11.0` 均为 **`STRATA_BLOCKED`**，无 `bailingmoe3` 架构实现）  
> **采样口径**：性能基准使用官方推荐 `temperature=1.0, top_p=0.95, top_k=20`，每次请求注入唯一 `RUN_ID` 确保 `cache_n=0`。  
> **实验目录**：`D:\AI_Models\ling3_tiny_ablation_20261226\`（含 `results.csv`、`quality_gates.json`、`logs\*.err.log` 与本报告 `report.md`）。

---

## 1. 关于 WDDM `Shared Usage` 与红线判定的关键核验

探针与消融全程同步采集 `nvidia-smi` Dedicated VRAM 与 Windows PerfMon `\GPU Process Memory(*)\Shared Usage`：
- **Q4_K_M 全 GPU (`-ngl 99`)**：`Dedicated` 仅 `4,871–5,749 MiB`（距 `7,680 MiB` 红线留有 **`1,931–2,809 MiB`** 余量）；`Shared` 在 `8K / 32K / 128K` 下分别严格锁定为 **`92.0 / 116.0 / 212.0 MiB`**，且 **`f16` / `q8_0` / `q4_0` 三种 KV 精度完全一致**（随 `-b/-ub` 变化：`512/256 → 142 MiB`、`2048/512 → 231.3 MiB`、`4096/1024 → 352 MiB`），实证该部分是 `llama.cpp` 的 **`CUDA_Host` 固定锁页计算/传输缓冲**，而非 WDDM 显存溢出。
- **Q8_0 `-ot *=CPU` (`--load-mode none`)**：每多卸载 **1 层 `306.0 MiB` 路由专家**，`Dedicated` **精确减少 `306 MiB`**（`7,351 → 7,043 → 6,737 → 6,431 MiB`），而 `Shared` **精确增加 `306.0 MiB`**（`1,280 → 1,586 → 1,892 → 2,198 MiB`）。证明 `-ot *=CPU` 张量被注册在 `CUDA_Host` 锁页主机内存中，**全程零显存溢出分页**。
- **注**：`GATE_Q4_128K_f16` 期间 `proc_shared_peak_mib` 出现一次 `1,019.1 MiB` 瞬时峰值（`Dedicated` 仍稳在 `5,749 MiB`），而同参数 `Q4_A1_f16_128k` 为 `212.0 MiB`；建议后续监控以 `Dedicated <= 7,500 MiB` 为主判据，结合 `Shared` 是否偏离 `CUDA_Host` 理论基线判断真实溢出。

---

## 2. 最终锁定生产启动命令

### 2.1 Q4_K_M 生产锁定配置（128K 满血全 GPU，`f16` KV，最优速度与精度）
```powershell
D:\llama.cpp\llama-server.exe `
  -m "D:\AI_Models\models\Ling-3.0-tiny-GGUF-inclusionAI\Ling-3.0-tiny-Q4_K_M.gguf" `
  -ngl 99 -fa on -c 131072 -ctk f16 -ctv f16 `
  -b 2048 -ub 512 -np 1 --jinja `
  --temp 1.0 --top-p 0.95 --top-k 20 `
  --host 127.0.0.1 --port 8080
```
- 若仅需 32K 窗口（显存仅 **`5,005 MiB`**，余量 **`+2,675 MiB`**），将 `-c 131072` 改为 `-c 32768` 即可。

### 2.2 Q8_0 生产锁定配置

**A. Q8_0 128K 满窗档（卸载深层 `blk 18..23` 共 6 层路由专家，`f16` KV）**
```powershell
D:\llama.cpp\llama-server.exe `
  -m "D:\AI_Models\models\Ling-3.0-tiny-GGUF-inclusionAI\Ling-3.0-tiny-Q8_0.gguf" `
  -ngl 99 -ot "blk\.(18|19|20|21|22|23)\.ffn_.*_exps=CPU" --load-mode none `
  -fa on -c 131072 -ctk f16 -ctv f16 `
  -b 2048 -ub 512 -np 1 -t 12 -tb 12 --jinja `
  --temp 1.0 --top-p 0.95 --top-k 20 `
  --host 127.0.0.1 --port 8080
```

**B. Q8_0 32K 高速甜点档（仅卸载深层 `blk 20..23` 共 4 层路由专家，`f16` KV）**
```powershell
D:\llama.cpp\llama-server.exe `
  -m "D:\AI_Models\models\Ling-3.0-tiny-GGUF-inclusionAI\Ling-3.0-tiny-Q8_0.gguf" `
  -ngl 99 -ot "blk\.(20|21|22|23)\.ffn_.*_exps=CPU" --load-mode none `
  -fa on -c 32768 -ctk f16 -ctv f16 `
  -b 2048 -ub 512 -np 1 -t 12 -tb 12 --jinja `
  --temp 1.0 --top-p 0.95 --top-k 20 `
  --host 127.0.0.1 --port 8080
```

---

## 3. 核心指标对照表（锁定配置实测）

| 指标 | Q4_K_M 128K (`f16`) | Q8_0 32K (`deep 4L`, `f16`) | Q8_0 128K (`deep 6L`, `f16`) |
| :--- | :---: | :---: | :---: |
| **4K PP / TTFT / tg** (`think=false`) | **`4,703.7 tok/s`** / `0.855 s` / **`189.15 tok/s`** | `3,241.3 tok/s` / `1.241 s` / `115.65 tok/s` | `2,818.8 tok/s` / `1.426 s` / `100.16 tok/s` |
| **4K tg (`think=true`, 512 tok)** | `188.49 tok/s` *(32K, q8_0 基线)* | — | **`102.44 tok/s`** *(无长思考衰减)* |
| **32K PP / TTFT / tg** | **`2,290.3 tok/s`** / `13.699 s` / **`166.76 tok/s`** | `1,991.2 tok/s` / `15.757 s` / **`105.64 tok/s`** | — |
| **128K PP / TTFT / tg** | **`762.7 tok/s`** / `163.108 s` / **`113.47 tok/s`** | — | `702.8 tok/s` / `177.011 s` / **`74.72 tok/s`** |
| **Dedicated VRAM 峰值** | **`5,749 MiB`** *(32K: `5,005 MiB`)* | **`7,143 MiB`** | **`7,275 MiB`** |
| **距 `7,680 MiB` 红线余量** | **`+1,931 MiB`** *(32K: `+2,675 MiB`)* | **`+537 MiB`** | **`+405 MiB`** |
| **120K 双针 NIAH (25% / 85%)** | ✅ **2/2 PASS** | — | ✅ **2/2 PASS** |
| **`merge_intervals` (`t=0` / `t=1.0`)** | ✅ **2/2 PASS** | — | ✅ **2/2 PASS** |
| **严格 JSON (`t=0` / `t=1.0`)** | ✅ **2/2 PASS** | — | ✅ **2/2 PASS** |

*(注：对照项 `Q4_128K_q4` 同样通过 120K 双针 NIAH 2/2、Code 2/2、JSON 2/2，但 128K Decode 仅 `76.27 tok/s`，显著慢于 `f16`。)*

---

## 4. 关键消融发现与已证伪 / 负优化配置清单（避坑指南）

| 类别 | 被证伪/负优化配置 | 对照基线 | 实测退化幅度 / 现象 | 结论 |
| :--- | :--- | :--- | :--- | :--- |
| **KV 量化 (Q4)** | `Q4_A1_q8_128k` (`q8_0` KV) | `Q4_A1_f16_128k` (`f16` KV) | 128K tg: `71.74` vs **`113.47 tok/s`** (**`-36.8%`**)；32K `-12.9%` | **FALSIFIED**（MLA 潜在 KV 已压缩，`f16` 无反量化开销且省显存足够） |
| **KV 量化 (Q4)** | `Q4_A1_q4_128k` (`q4_0` KV) | `Q4_A1_f16_128k` (`f16` KV) | 128K tg: `76.27` vs **`113.47 tok/s`** (**`-32.8%`**)；32K `-11.5%` | **FALSIFIED**（仅省 `492 MiB`，不值得损失 1/3 速度） |
| **KV 量化 (Q8)** | `Q8_B2_q8_128k` (`deep 5L` + `q8_0`) | `Q8_B2_f16_128k` (`deep 6L` + `f16`) | 128K tg: `56.04` vs **`74.72 tok/s`** (**`-25.0%`**) | **FALSIFIED** |
| **KV 量化 (Q8)** | `Q8_B2_q4_4L_128k` (`deep 4L` + `q4_0`) | `Q8_B2_f16_128k` (`deep 6L` + `f16`) | 128K tg: `59.52` vs **`74.72 tok/s`** (**`-20.3%`**) | **FALSIFIED**（即使少卸 2 层专家仍慢 20%+） |
| **批处理 (-b/-ub)** | `Q4_A2_b512_u256` | `Q4_A2_b2048_u512` | 4K PP `-14.3%` (`3,966.0` vs `4,626.7`)；32K PP `-6.5%` | **劣选**（仅省 `102 MiB`） |
| **批处理 (-b/-ub)** | `Q4_A2_b4096_u1024` | `Q4_A2_b2048_u512` | 4K PP `+0.5%` / 32K PP `+2.0%`，但 Dedicated **`+202 MiB`** | **低性价比** |
| **投机采样 (Q4)** | `ngram-simple` `n=4, m=16` | `Q4_A3_none` | 代码 **`-10.8%`** (`167.2` vs `187.5`)；思考链 **`-22.5%`** (`146.2` vs `188.5`) | **FALSIFIED** |
| **投机采样 (Q4)** | `ngram-simple` `n=6/8, m=16` | `Q4_A3_none` | 代码 `-0.6% / -3.3%`；思考链 **`-6.2% / -7.1%`** | **FALSIFIED** |
| **投机采样 (Q8)** | `ngram-simple` `n=6, m=16` | `Q8_B1_deep_4L` / `q8` think | 代码 **`-3.2%`** (`108.7` vs `112.3`)；思考链 **`-3.1%`** (`103.3` vs `106.6`) | **FALSIFIED** |
| **卸载顺序 (Q8)** | `Q8_B1_shal_4L` (浅层 `blk 1..4`) | `Q8_B1_deep_4L` (深层 `blk 20..23`) | 4K PP **`-16.4%`** (`2,795.3` vs `3,343.5`)；32K PP **`-12.3%`** (`1,734.8` vs `1,977.6`) | **FALSIFIED**（务必深层优先卸载） |
| **张量卸载 (Q8)** | `Q8_B1_d3L_embCPU` (`token_embd=CPU`) | `Q8_B1_deep_3L` | Dedicated **`0 MiB` 节省** (`7,351` vs `7,351`)，4K PP **`-4.8%`** | **FALSIFIED**（无需手动卸载 `token_embd`） |
| **线程数 (Q8)** | `-t 8` / `-t 16` (`deep 4L`) | `-t 12` | 4K tg: `110.5` / `112.5` vs **`114.7 tok/s`** | **次优**（推荐 `-t 12`） |
