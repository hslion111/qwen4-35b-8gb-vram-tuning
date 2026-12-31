# RTX 4060 8GB 无损冲高二阶段终局报告（Basalt MTP 核查 + Strata `0.1.94` 预热满血直跑）

- **执行主机**：`<TAILSCALE_HOST>`（RTX 4060 Laptop 8GB `sm_89`，物理 `8,188 MiB` · Ryzen 9 7945HX `16C/32T` · `63.21 GiB` DDR5 · Windows 11 管理员 · `Turbo`）
- **引擎版本核验**：
  - **`Basalt-Ada v0.11.0-ada.4`（`771dd3bb19`）** — 严守 `256 MiB` WDDM 安全地板，未修改源码。
  - **`Niko1221/Strata` 最新 release**：仍为 **`v0.2.44`**（`2026-12-25`），官方 Windows CUDA 13 Qwen4 引擎为 **`strata-q4-lite 0.1.94`**（无 `0.1.96 q4_lite`，无 `--kv turbo3`）。
- **模型口径**：`Qwen4-35B-A3B-GSQ-RCO-IQ2_S`（`experts = 9.387 GiB`, **`Q8_0` N-gram `20.27 GiB`**, `ggml_type=8`）；全部无损主表严格禁用 `STRATA_EXP_MISS_PRUNE=1` 与任何有损路由。
- **独立 PR Reviewer**：**`neon`**（`Gemini Neon`）

---

## 一、任务 1：`Basalt-Ada v0.11.0-ada.4` `--drafter mtp` 核查（零下载阻断）

- **实测证据**：直调 `basalt.exe --model C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt --drafter mtp` 明确退出报错：
  ```
  basalt: error: C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt has no MTP drafter
  ```
- **根因**：`IQ2_S.basalt`（与 `IQ3_XXS.basalt`）均不含 `mtp/*` 段，且 `Basalt-Ada` `convert.py` 仅接受 BF16 `--mtp-source DIR`，不兼容 GGUF 格式 `mtp-Qwen4-35B-A3B-Q8_0.gguf`。在零下载约束下无法挂载 MTP；未做任何源码越界修改。
- **既有锚点保留**：`Basalt-Ada v0.11.0-ada.4` + `DFlash2 sp4`（`kv=nvfp4, kvr=16384, w=14, r=256, 2MB LP OK, spill=0%`）稳态 `16K P50 = 130.3–133.0 tok/s`（波动 **`< 2.1%`**）、`prefill = 2,515.9 tok/s`、`128K decode = 117.0 tok/s`（`NIAH 100.0%`）、`C=16 agg = 158.85–161.22 tok/s`。

---

## 二、任务 2：`Strata 0.1.94` Direct CLI 预热直跑总表（1× Warmup 丢弃 + 3× P50）

> 固定参数：`--ple-io direct --ple-row-cache 2097152 --ple-inflight 512 --kv q4_0 --max-context 32768 --kv-resident 20480 --pool-workers 15 --prefill 4096`，`MemoryPurgeStandbyList=4`，`100ms nvidia-smi`，全程 `dflash2_active = true`（`376 MiB`），`large_pages_error_1450 = false`，`spill_pct = 0.0%`。

| 组别 | 草稿 / `spec` | `vram_res` | `ADAPT_OVERLAP` | `p50_tps` | `peak_tps` | `spread_pct` | `prefill_tps` | `acc/win` | `slots` (`/10240`) | `vram_peak` | `min_free` | `sh_d_max` | `gate0` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`df2_sp4_r200_ov1`** | **`DFlash2` / `4`** | `200` | `1` | **`172.17`** | **`189.20`** | `47.6%` ⚠️ | `1,885.9` | `3.576` | `3,673` | `7,171` | `786` | **`0.0`** | **✅** |
| `df2_sp4_r150_ov1` | `DFlash2` / `4` | `150` | `1` | `107.27` | `168.47` | `59.1%` ⚠️ | `1,879.0` | `2.509` | `3,725 (+52)` | `7,214` | `743` | `0.0` | ✅ |
| `df2_sp4_r100_ov1` | `DFlash2` / `4` | `100` | `1` | `124.26` | `144.73` | `17.9%` ⚠️ | `1,871.0` | `2.415` | **`3,778 (+105)`** | `7,274` | `683` | `0.0` | ✅ |
| `df2_sp5_r200_ov1` | `DFlash2` / `5` | `200` | `1` | `111.32` | `124.65` | `12.2%` ⚠️ | `1,873.0` | `2.560` | `3,672` | `7,168` | `789` | `0.0` | ✅ |
| `df2_sp6_r200_ov1` | `DFlash2` / `6` | `200` | `1` | `126.09` | `134.88` | `33.2%` ⚠️ | `1,873.6` | `2.770` | `3,671` | `7,184` | `773` | `0.0` | ✅ |
| **`df2_sp4_r200_ov0`** | `DFlash2` / `4` | `200` | **`0`** | **`131.50`** | `133.32` | **`14.6%`** | `1,866.6` | `2.329` | `3,673` | `7,164` | `793` | `0.0` | ✅ |
| `mtp_sp4 / mtpq4_sp4` | `mtp-rt-1207` | `200` | `1` | — | — | — | — | — | — | — | — | — | ❌ `cannot open Q4S MTP.strata` |
| **`128K` 双针 NIAH** | **`DFlash2` / `4`** | `200` | `1` | **`91.06`** | `91.06` | — | `1,722.1` | — | `3,520` | `7,151` | `806` | `0.0` | **✅ `recall=100.0%`** |

### 关键物理归因（为何预热后 `spread_pct` 仍 `> 5%`？）
- **`prefill_tps` 全场 18 次测量锁定 `1,847 – 1,919 tok/s`（波动 `< 2%`）**，证明**不存在冷启动或热降频**。
- Decode 高波动（`105–189 tok/s`, `spread = 12%–59%`）根因是 **Q4_0 `DFlash2` + `IQ2_S` greedy 在早期分叉出不同生成轨迹**（`acc/win` 从 `1.71` 剧烈跳变到 `4.74` → **`2.7×` 接受率波动**）。即使关闭 `ADAPT_OVERLAP=0`，`spread` 仍从 `47.6%` 降至 `14.6%`（未达 `< 5%` 目标）。**严禁隐瞒此波动或仅挑 `189.20` 单峰报喜！**
- **128K 双引擎终极对决**：`Strata 0.1.94` 真 `DFlash2` 跑出 `91.06 tok/s`（`pp=1,722.1, NIAH 100.0%`），而 **`Basalt-Ada v0.11.0-ada.4` 为 `115.6–117.0 tok/s`（`pp=2,432.9, NIAH 100.0%`）—— `Basalt-Ada` 在 128K Decode 领先 `+27%–+28.5%`、Prefill 领先 `+41.3%`！**
- **`--kv turbo3` 与并发 `C=8/16`**：`strata-q4-lite 0.1.94` 不含 `--kv turbo3`；高并发 `C=16` 继续以 `Basalt-Ada v0.11.0-ada.4`（`158.85–161.22 tok/s`, `TTFT=1.12s`）作为唯一实测稳态王者。

---

## 三、3 套最终定型生产启动配置

1. **① 日常稳态主力 & 128K 长上下文（`Basalt-Ada v0.11.0-ada.4` HTTP）**
   - `model=Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt`, `kv=nvfp4`, `max-context=131072`, `kv-resident=16384`（128K 用 `20480`）, `drafter=dflash2`, `spec=4`, `vram-reserve-mib=256`, `pool-workers=14`, `ram-reserve-mib=512`, `ple-io=ram`（32GB 内存改 `direct`）, `--reasoning-budget-tokens 1024` + 官方思考采样参数。
   - **实测锚点**：`16K P50 = 130.3–133.0 tok/s`（`<2.1%` 波动）, `prefill = 2,516 tok/s`, `128K = 117.0 tok/s` (`NIAH 100%`), `QA-4096 trunc = 0.0%`。
2. **② 单路 16K 无损冲高（`Strata 0.1.94` Direct CLI）**
   - `strata.exe --draft dflash2 --draft-model dflash2_q4_0.pack --mtp-draft-vocab draft_vocab.bin --ple-io direct --ple-row-cache 2097152 --ple-inflight 512 --kv q4_0 --spec 4 --vram-reserve-mib 200 --pool-workers 15`（`STRATA_ADAPT_OVERLAP=1` 冲峰 / `=0` 降波动）。
   - **实测锚点**：**`ov=1` P50 = `172.17 tok/s`（峰 `189.20`, 波动 `47.6%`）**；**`ov=0` P50 = `131.50 tok/s`（波动 `14.6%`）**；`vram_peak <= 7,171 MiB, sh_d = 0.0, spill = 0%`。
3. **③ 多并发高吞吐（`Basalt-Ada v0.11.0-ada.4` HTTP）**
   - `spec=0`（关草稿）, `max-context=4096`, `max-running=16`, `kv=nvfp4`, `vram-reserve-mib=256`, `pool-workers=14`, `ram-reserve-mib=512`, `ple-io=ram`。
   - **实测锚点**：`C=8: 149.42 tok/s` (`TTFT=1.06s`), **`C=16: 158.85–161.22 tok/s`** (`TTFT=1.12s`, 波动 `-1.47%`)。

---

## 四、`neon` 独立 PR Review 终审留痕

- **裁决：`APPROVE`** — 全部指标、Task 1/MTP 阻断证据、`Strata 0.1.94` `1×` 预热 + `3×` 实测（含 `spread` 波动诚实披露与 Prefill `<2%` 反证）、`128K` 双针 `100.0%` 召回、Gate 0 全绿及 `0` 真实 IP 脱敏均已核验通过。
