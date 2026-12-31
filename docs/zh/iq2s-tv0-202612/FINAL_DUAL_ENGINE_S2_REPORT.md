# RTX 4060 8GB Qwen4-35B-A3B IQ2_S 词表消融、Strata 0.1.94 决战与 `neon` PR 收口终局报告

- **执行主机**：`<TAILSCALE_HOST>`（RTX 4060 Laptop 8GB `sm_89`，物理 `8,188 MiB` · Ryzen 9 7945HX `16C/32T` · `63.21 GiB` DDR5 · Windows 11 管理员 · `Turbo`）
- **双引擎版本**：
  - **`Basalt-Ada v0.11.0-ada.4`（`771dd3bb19`）**
  - **`Strata q4-lite 0.1.94`**（官方 `v0.2.44` `strata-feed.json` 中 Windows CUDA 13 最新 Qwen4 引擎；`0.1.96` 为 control/nemochonk）— *经 `--help` 核验：`0.1.94` 支持 `fp16|int8|q4_0|fp8|k8v4`，**不包含** `--kv turbo3`*。
- **核心模型口径**：`Qwen4-35B-A3B-GSQ-RCO-IQ2_S`（`experts = 9.387 GiB`，**`Q8_0` N-gram `20.27 GiB`**, `ggml_type=8`）。*严禁将历史 `IQ3_XXS`（`IQ4_NL`）混入无损主表。*
- **独立 PR Reviewer**：**`neon`**（`Gemini Neon`）

---

## 一、双引擎终局对决总表（`IQ2_S` + `Q8_0` `20.27 GiB` 词表）

| 引擎 & 运行模式 | 草稿状态 | `ple_io` (`ram_ng`) | `16K p50_tps` | `16K peak_tps` | `16K prefill` | `128K decode` | `128K NIAH` | `hot_slots` | `vram_peak` | `min_free` | `sh_d` | `spill` | `2MB LP / e1450` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Strata 0.1.94` Direct CLI** (`sp4`, **3× P50**) | **真 `DFlash2 Q4_0`** (`376 MiB`, `raw prompt`) | `direct` (`0.0 G`) | **`145.85`** *(波动 `20.4%`, 单峰 `161.0`)* | **`151.66`** *(单轮 `161.0`)* | `1,914.8` | — | — | `3,673` | `7,142` | `815` | **`0.0`** | `0.0%` | `NA_DIRECT` / `false` |
| **`Basalt-Ada v0.11.0-ada.4`** HTTP (`sp4`, 3× P50) | **`DFlash2` 原生** (`chat template`) | **`ram`** (`20.27 G`) | **`130.3`** *(复测 `131.8–133.0`, `<2.1%`)* | `134.9–144.6` | **`2,515.9`** | **`117.0`** | **`100.0%`** | **`4,256`** | `7,126` | `831` | **`0.0`** | `0.0%` | **`2MB OK` / `false`** |
| **`Basalt-Ada v0.11.0-ada.4`** HTTP (`sp4`, 3× P50) | **`DFlash2` 原生** (`chat template`) | **`direct`** (`0.0 G`) | **`124.1`** (`-4.8%`) | `124.2` | **`2,503.1`** | **`115.6`** (`-1.2%`) | — | **`4,256`** | `7,118` | `839` | **`0.0`** | `0.0%` | `NA_DIRECT` / `false` |
| `Strata 0.1.94` `serve.server` *(旧控制层剥离)* | *仅 `AR + suffix drafts` (无 DF2)* | `direct` (`0.0 G`) | `81.8` | `83.6` | `1,883.7` | `72.8` | **`100.0%`** | `4,139` | `7,246` | `711` | `0.0` | `0.0%` | `NA_DIRECT` / `false` |
| *隔离附录（有损，不入主榜）* `Strata` `EXP_MISS_PRUNE=1` | *仅 `AR + suffix`* | `direct` (`0.0 G`) | `89.7` (`trunc=33.3%`) | `94.9` | `310.0` (QA) | — | — | `4,139` | `7,200` | `757` | `0.0` | `0.0%` | `NA_DIRECT` / `false` |

### 关键发现与透明口径披露
1. **抓出 `Strata` 旧版 `serve.server` 静默剥离 `DFlash2` 的致命 bug**：`12/07` 控制层打印 `[strata] Drafting: MTP (DFlash2 is for Qwen3.8-Flash-Next only)` 并将 `--draft dflash2` 剥离，导致 HTTP 跑出的 `81.8 tok/s` 实际只是 `AR + suffix drafts`；绕过控制层直接调用 `strata.exe 0.1.94` 后 `DFlash2 Q4_0` 真实激活（`376 MiB VRAM`、`slots: 4139 → 3673`），3× 独立 P50 跃升至 **`145.85 tok/s`（单轮峰值 `161.00 tok/s`）**。
2. **双引擎口径差异披露**：
   - `Strata` direct CLI 为 **raw prompt (`--tokens-file`)** + `max_ctx=32768 (kvr=20480)` + `kv=q4_0` + `ADAPT_OVERLAP=1`（覆盖默认 `ADAPT_FETCH=2`）；
   - `Basalt-Ada` HTTP 为 **chat template 封装** + `max_ctx=131072 (kvr=16384)` + `kv=nvfp4`。
   - **Prefill** 上 **`Basalt-Ada`（`2,503–2,516`）仍大幅领先 `Strata`（`1,915–1,950`，`+28.4% ~ +31.4%`）**；**单路稳定度**上 `Basalt-Ada` 波动 **`< 2.1%`**，显著稳于 `Strata` direct（`ADAPT_OVERLAP=1` + `Q4_0` DFlash2 波动 **`20.4%`**）。
3. **词表消融（`--ple-io direct` vs `ram`）**：`direct` 在 `Basalt-Ada` 上**节省 `20.27 GiB` 物理内存并缩短加载 `6.1s`（`25.4s → 19.3s`）**，代价仅 **`16K -4.8%` / `128K -1.2%`**，对 32GB 内存机器极度友好。
4. **2-bit 无限思考根治验证（`max_tokens=4096`，官方思考采样 `temp=1.0, top_p=0.95, top_k=20, min_p=0.0, presence=0.0, rep=1.0`）**：
   - **无预算 + 官方采样**：`truncated = 0.0%`（`ttl_lru=3309 stop`, `sched_5t2m=1653 stop makespan=10`, `strict_json=135 stop`, **`gate0=true, sh_d=0.0`**）——仅对齐官方采样即可打破 greedy 下的 `4096` 截断死循环。
   - **`--reasoning-budget-tokens 1024` + 官方采样**：`truncated = 0.0%`，首次将 `p95` 压到 **`1887`**（`runaway_over_2048 = false`），峰值 `154.4–157.1 tok/s`（*注：该两次 QA 运行系统级 `Shared Usage` 出现 `2.0 MiB` DWM 抖动，原始 `gate0_pass=false` 如实留痕*）。

---

## 二、3 套最终生产推荐配置

1. **① 日常稳态主力（HTTP API · 16K–128K · 防无限思考）**
   - 引擎：`Basalt-Ada v0.11.0-ada.4`
   - 参数：`model=Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt`, `kv=nvfp4`, `max-context=131072`, `kv-resident=16384`（128K 用 `20480`）, `drafter=dflash2`, `spec=4`, `vram-reserve-mib=256`, `pool-workers=14`, `ram-reserve-mib=512`, `ple-io=ram`（32GB 内存改 `direct` 仅慢 `1.2%–4.8%`）, `conversation-cache-mib=0`, `--reasoning-budget-tokens 1024`，客户端锁官方思考采样参数。
   - 实测：`16K p50 = 130.3–133.0 tok/s`（复测波动 `< 2.1%`），`prefill = 2,516 tok/s`，`128K` 双针 NIAH `100.0%`，`2MB_LARGE_PAGES_OK`, `spill=0%`。
2. **② 单路极限解码冲高（Direct CLI · 16K）**
   - 引擎：`strata.exe 0.1.94` 直接调用（绕过旧 `serve.server` 过滤）
   - 参数：`--draft dflash2 --draft-model dflash2_q4_0.pack --mtp-draft-vocab draft_vocab.bin --ple-io direct --ple-row-cache 2097152 --ple-inflight 512 --kv q4_0 --spec 4 --vram-reserve-mib 200 --pool-workers 15`
   - 实测：**`3× P50 = 145.85 tok/s`（单峰 `151.66–161.00 tok/s`）**，`prefill = 1,914.8 tok/s`，`vram_peak = 7,142 MiB`, `shared_delta = 0.0`, `spill = 0%`。
3. **③ 多并发高吞吐（HTTP API · 2K–4K）**
   - 引擎：`Basalt-Ada v0.11.0-ada.4`
   - 参数：`spec=0`（关草稿）, `max-context=4096`, `max-running=16`, `kv=nvfp4`, `vram-reserve-mib=256`, `pool-workers=14`, `ram-reserve-mib=512`, `ple-io=ram`
   - 实测：`C=8: 149.42 tok/s` (`TTFT=1.06s`), **`C=16: 158.85–161.22 tok/s`** (`TTFT=1.12s`, 复测波动 **`-1.47%`**)。

---

## 三、已证实保留 vs 已证伪/弃用清单

- **✅ 已证实保留**：`MemoryPurgeStandbyList=4`（彻底修复 `error 1450`, `20.27 GiB` `2MB` 大页 `0.0s` 锁定）、`Basalt-Ada` `nvfp4 + spec=4 + w=14 + r=256`、`--ple-io direct`（省 `20.27 GiB` RAM 仅损 `1.2%–4.8%`）、官方思考采样 + `rb=1024`、`C >= 4` 自动切 `spec=0`、`Strata 0.1.94` direct CLI 真 `DFlash2 Q4_0`。
- **❌ 已证伪/弃用**：`--vram-reserve < 256`（引擎硬地板钳位 `256 MiB`）、`--pcie-frac`（Basalt 不支持）、`--kv k8v4`（首字劣化 `ttft=7.96s`）、单路 `spec=6/8`（掉槽负优化）、`Strata` 旧 `serve.server` 跑 Qwen4 DFlash2（静默剥离）、有损 `STRATA_EXP_MISS_PRUNE=1`（`ttl_lru` 4096 截断且仍落后无损 Basalt）。

---

## 四、`neon` 四轮 PR Review 留痕

| 轮次 | 首次裁决 | 审查意见 / 关键发现 | 氦的整改动作 | 最终裁决 |
| :--- | :---: | :--- | :--- | :---: |
| **Round 1 checkpoint** | `APPROVE` | 核实 `--ple-io direct` vs `ram` 与官方采样 QA-4096；建议补跑 `rb=1024` 干净 `sh_d<=1.0`。 | 已补跑 `s2r3_qa4096_official_rb1024_clean`（`trunc=0%`，如实保留 `sh_d=2.0` DWM 披露）。 | **`APPROVE`** |
| **Round 3 (PR #1)** | **`REQUEST_CHANGES`** | **抓出致命 bug**：`Strata` `engine.log` 无 `dflash2` 行，仅 `suffix drafts` 生效。 | 定位旧 `serve.server` 静默剥离 `--draft dflash2`；改用 direct CLI 重测真 `DFlash2 Q4_0`（**`161.0 tok/s`**, `dflash2_active=true`），旧数据改标 `AR+suffix`。 | **`APPROVE`** |
| **Round 4 (终审)** | **`APPROVE`** | `3× P50`（`145.85`, `sh_d_max=0.0`, `spill=0.0%`）、所有口径披露、清理与 `0` 真实 IP 核验全绿。 | 已清理临时 `.tar.gz` 并更新终审状态。 | **`APPROVE`** |
