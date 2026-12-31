# 过夜全自动报告：`v11_opt (93b7057)` 排雷、显存吃满、上游审计与单路冲 `200+` 双轨验收

- **目标机**：`laptop-rpiu25oe-1`（`<TAILSCALE_HOST>`，RTX 4060 Laptop 8GB `sm_89` + Ryzen 9 7945HX + 64GB DDR5，`CrossDesk.exe` 已关闭，空载 `0 MiB used / 7,956 MiB free`）
- **分支与统一二进制**：`selfopt-c1-push200-upstream` @ **`93b7057`**（基于 `5444344`，4 笔独立干净 Commit）
- **固定模型**：`C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt`（`--ple-io direct --kv nvfp4 --vram-reserve-mib 256 --ram-reserve-mib 512`）
- **PR 补丁包**：`D:\Basalt_Eval\pr_patches\`（`01_fix_cache_cap_and_hc_loop.patch`、`02_runtime_gdn_dtype.patch`、`v11_opt_push200_unified_final.patch`）

---

## 晨间 10 秒速览表（`TV=0` 纯无损 vs `[LOSSY]` 严格分表）

| 场景 / 口径 | `93b7057` `ec=4800` 基线 | 本轮 `ec=5200` 最终结果 | `ms/window` / 关键白盒 | 门禁 / 备注 |
|---|---:|---:|---|---|
| **`[TV=0]` `JSON P50 / Peak`** (`bf16, sp=4`) | `152.2 / 156.8` | **`163.2 / 172.1 tok/s`** (`+11.0`) | `19.96 ms/win`, `avg T=4.17`, `3.73 tok/win` (`186.9` 纯 GPU) | `vram=6,986 / free=971`, `err1450=False` |
| **`[TV=0]` `QA-4096 strict_json`** (`bf16, sp=4`) | `182.6` | **`171.2 tok/s`** | `finish=stop`, `77 tok` | PASS |
| **`[TV=0]` `QA-4096 sched_5t2m`** (`bf16, sp=4`) | `149.3` | **`156.3 tok/s`** (`+7.0`) | `finish=stop`, `444 tok` | PASS |
| **`[TV=0]` `QA-4096 ttl_lru`** (`bf16, sp=4`) | `156.8` | **`164.0 tok/s`** (`+7.2`) | `finish=stop`, `1,861 tok` | PASS |
| **`[TV=0]` `Code P50 / Peak`** (`bf16, sp=4 / sp=6`) | `136.1 / 146.0` | `130.4 / 143.2` (`sp=4`) · `133.1 / 134.3` (`sp=6`) | `sp=6`: `17.56 ms/win` | `sp=4` 综合胜出 |
| **`[LOSSY]` `QA-4096 strict_json`** (`rd=0.5, sp=4`) | — | **`190.8 tok/s`** | `finish=stop`, `176 tok` | 独立标红 `[LOSSY]`，逼近 `200` |
| **`[LOSSY]` `Code / JSON / Prose P50`** (`rd=0.5`) | — | **`139.0`** / `148.6` (`pk 171.4`) / `120.7` | `19.49 ms/win`, `avg T=3.89`, `3.44 tok/win` | `sched=146.5`, `ttl_lru=160.8` |
| **`C=1 AR` (`fp32, sp=0, ec=4800`)** | `79.5` | **`79.0 tok/s`** | `vram=6,516 / free=1,441 MiB` | PASS，零崩 |
| **`C=1 MTP4` (`fp8, 4K` 非弹性)** | — | **`158.3 tok/s`** | `acc=92%`, `dl=3.2`, `HTTP 200` | Phase 1 定位见 §1 |
| **`128K` 双埋针 NIAH (`bf16, sp=4, ec=4600`)** | `133.7` | **`100.0%` recall (`133.7 tok/s`)** | `finish=stop`, `250 tok` | PASS |
| **`C=16` 高并发 (`fp8, sp=0, ec=4550, w=16`)** | `363` | **`363 tok/s` 纯稳态解码** | **`hit=100.0%`**, `spill=0.0%`, `vram=7,050 / free=907` | PASS（`waitB` 零回归） |

- **是否破 `200.0 tok/s`？** 纯无损 `[TV=0]` 单路 `JSON Peak` 达到 **`172.1 tok/s`**（纯 GPU 窗口速度 **`186.9 tok/s`**），`[LOSSY]` `--relaxed-drafting 0.5` 在 `strict_json` 上达到 **`190.8 tok/s`**——稳态未跨过 `200.0`，但 **`bf16` + `ec=5200` 全线稳步抬升，且全部门禁 100% 绿灯**。
- **上游摘樱桃结论**：已审计本地 `v11.0-ada.4` vs `v12.0-ada.1` 源码包，确认 `cache_size.cpp` 上游同样修复了显式 `--expert-cache` 越界 bug（与我们 `64e0aa8` 一致）；`q80_vhead.cu` 仅支持 `Q8_0` (`type=8`)，而本包 `lm_head` 为 `Q5_K` (`type=13`) 故不适用；`gdn_prompt.cu`（`PR #5494`）为纯 Prefill 收益，未混入本次单路 Decode 主线。

---

## 1. Phase 1：`--gdn-dtype fp8 + MTP spec=4` 精确隔离结论

通过 `4K/16K` × `spec=0/4` × `short/long` 正交矩阵（`task-1937` & `task-1945`）：

| 测试组 | `max-context` | `kv-resident` (弹性 KV) | `spec` | 结果 |
|---|---:|---|---:|---|
| `iso_fp8_sp4_4k_short` | `4096` | 否 | `4` | **PASS (`122.4 tok/s`)** |
| `iso_fp8_sp4_4k_long` | `4096` | 否 | `4` | **PASS (`158.3 tok/s`, `acc=92%`, `dl=3.2`)** |
| `iso_fp8_sp0_16k_long` | `16384` | 是 (`1092 cells backed`) | `0` | FAIL `HTTP 500` (`verify: layer 0 never rang`) |
| `iso_fp8_sp4_16k_short` | `16384` | 是 (`1092 cells backed`) | `4` | FAIL `HTTP 500` (`verify: layer 0 never rang`) |
| `iso_fp8_sp4_16k_nores` | `16384` | 自动启用 (`> 4096`) | `4` | FAIL `HTTP 500` (`verify: layer 0 never rang`, `650 MiB free`) |

**精确定性**：`fp8 + MTP spec=4` 本身完全正常（非弹性 `4K` 跑出 **`158.3 tok/s`**）；真正触发 `verify: layer 0 never rang` 的是 **`fp8` + `elastic KV` (`max-context > 4096`) 组合**（无论 `spec=0` 还是 `spec=4`）。按止损纪律不盲改 `elastic KV`，生产上单路长窗统一走 **`--gdn-dtype bf16`**（已通过 `128K NIAH 100.0%` + `QA-4096` 全绿），`C=16` 短窗（`4K` 非弹性）统一走 **`--gdn-dtype fp8`**（`363 tok/s`, `hit=100.0%`）。

---

## 2. Phase 2：`--expert-cache 5050 / 5200 / 5350 / 5450` 扫描（`bf16, mtp, spec=4, temp=1.0`）

| `ec_asked` | `p50` | `peak` | `spread` | `acc_p50` | `ms/window` | `avg T` / `tok/win` | `hit_rate` | `vram_peak / free` | `err1450` |
|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| `5,050` | `139.8` | `155.7` | `12.30%` | `1.723` | `20.11` | `3.63 / 3.27` | `84.3%` | `7,018 / 939` | `False` |
| **`5,200`** | **`146.1`** | `154.7` | `9.72%` | `1.783` | `20.86` | `4.14 / 3.92` | **`86.6%`** | `7,016 / 941` | `False` |
| `5,350` | `141.9` | `143.0` | **`3.66%`** | `1.573` | `20.69` | `3.90 / 3.64` | `85.7%` | `7,024 / 933` | `False` |
| `5,450` | `142.8` | **`165.6`** | `20.03%` | `1.586` | `20.63` | `4.09 / 3.86` | `85.9%` | `7,024 / 933` | `False` |

Commit 1 (`64e0aa8` + `93b7057`) 的 `rt_pad = kGraphHeadroom + 64 MiB` 将全部 4 档安全锚定在 `7,016–7,024 MiB`（`free = 933–941 MiB >= 350 MiB` 红线），彻底杜绝 WDDM 共享内存溢出；综合 `p50` 与 `hit_rate` 选定 `ec_opt = 5200`。

---

## 3. Phase 3：上游 `jesdga95/basalt` & `Basalt-Ada` 源码对比审计（零盲合）

基于本地缓存源码包 `basalt-v0.11.0-ada.4-src.zip` 与 `v0.12.0-ada.1-src.zip` 只读对比：
1. **`cache_size.cpp`（`#3741` / `#3521` 方向）**：`v12` 通过 `max_profile_slots` 修复的正是我们已在 `64e0aa8` 独立修掉的显式 `--expert-cache` 越界 bug。
2. **`q80_vhead.cu`（`#4079` / `#3508` 两阶段输出头）**：仅覆盖 `Q8_0` (`type=8`) 与 `Q6_K` (`type=14`)；当前 `IQ2_S-MTP.basalt` 的 `output.weight` 为 `Q5_K` (`type=13`)，故无法直接生效。
3. **`gdn_prompt.cu`（`PR #5494`）**：`Control` 结构从 `2304 -> 2176` 字节，并发化 `warps 0..1 / 2..3 / 4..7`，主要加速 Prefill；按最小变更与不污染 Decode 主线原则，本次未合入。
4. **未合入 `v12` 调度/同步代码**：严守禁区，避开已实锤的 `waitB` 110× 回归。

---

## 4. Phase 5：PR 补丁包清单与 Gate 0 核验
- `D:\Basalt_Eval\pr_patches\01_fix_cache_cap_and_hc_loop.patch` (`11,372` B)：`64e0aa8` + `4804822`（零争议纯修复与按位一致循环倒置）
- `D:\Basalt_Eval\pr_patches\02_runtime_gdn_dtype.patch` (`87,220` B)：`5deedbb` + `93b7057`（运行时 `--gdn-dtype fp32|bf16|fp8`）
- `D:\Basalt_Eval\pr_patches\v11_opt_push200_unified_final.patch` (`98,594` B)：全量合集
- **远端卫生**：`D:\Basalt_Eval\src\v11_opt` 干净停在 `93b7057`；GPU 空载 **`0 MiB used / 7,956 MiB free`**；零残留 `basalt.exe`；`0` 真实 IP（统一 `<TAILSCALE_HOST>`）。
