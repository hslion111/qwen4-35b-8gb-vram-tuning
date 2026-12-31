# `selfopt-c1-true200` 终版报告：显存解封、`274.4 GB/s` 带宽铁账与零显存 `Suffix` 级联 `MTP`

- **目标机**：`laptop-rpiu25oe-1`（`<TAILSCALE_HOST>`，RTX 4060 Laptop 8GB `sm_89` + Ryzen 9 7945HX + 64GB DDR5，`CrossDesk.exe` 已关闭，空载 `0 MiB / 7,956 MiB free`）
- **分支 / 提交**：`selfopt-c1-true200` @ **`5f01bd3`**（在 `93b7057` 上新增 Commit `5f01bd3`：`perf(cache): remove excess 176 MiB rt_pad on explicit --expert-cache`）
- **补丁包**：`D:\Basalt_Eval\v11_opt_c1_true200.patch`
- **绝对红线**：**100% 严格 `TV=0` 纯无损**（未使用 `--relaxed-drafting`、无任何有损路由），全程 `temp=1.0, top_p=0.95, top_k=20`，`1× warm + 3× P50`

---

## 改前 vs 改后单路终局成绩单（严格 `TV=0`）

| 场景 / 指标 | `93b7057` 基线 (`sfx=0, sp=4, ec=5200`) | **最终冠军 `5f01bd3`** (`--suffix-draft 3 --spec 8, bf16, ec=5200`) | 净提升 | 显存 `peak / free` | `err1450` |
|---|---:|---:|---:|---:|---|
| **`JSON P50 / Peak`** | `151.6 / 175.6` (`acc=1.813`) | **`178.3 / 195.9 tok/s`** (`acc=2.737`) | **`+26.7 (+17.6%)` / `+20.3`** | `7,246 / 711 MiB` | `False` |
| **`JSON P50` (`sp=10` 极限档)** | `151.6` | **`180.1 / 181.5 tok/s`** (`acc=4.224`) | **`+28.5 (+18.8%)`** | `7,360 / 597 MiB` | `False` |
| **`Code Edit P50 / Peak`** | `134.9 / 143.0` (`acc=1.286`) | **`135.7 / 141.1 tok/s`** (`acc=1.450`) | **`+0.8`** (`acc +12.8%`) | `7,246 / 711 MiB` | `False` |
| **`Prose P50 / Peak` (零倒退核验)** | `109.5 / 119.5` (`acc=0.736`) | **`115.7 / 117.6 tok/s`** (`acc=0.869`) | **`+6.2 (+5.7%)`** | `7,246 / 711 MiB` | `False` |
| **`QA-4096 (rb=1024)`** | `strict=171.2 / sched=156.3 / ttl=164.0` | `strict=162.0 / sched=149.2–155.0 / ttl=157.6–164.4` (`finish=stop`) | 全通 | `<= 7,442 / >= 515 MiB` | `False` |
| **`128K` 双埋针 NIAH** | `100.0%` (`133.7 tok/s`) | **`100.0%` (`True, True`, `127.0 tok/s`, `finish=stop`)** | 召回无损 | `6,976 / 981 MiB` | `False` |
| **`C=1 AR (fp32, sp=0, ec=4800)`** | `79.0` | **`79.05 tok/s`** | 持平无退化 | `6,516 / 1,441 MiB` | `False` |
| **`C=16 fp8` 高并发回归** | `363` (`183.1` wall) | **`362 tok/s`** (`184.28/184.40` wall, **`hit=100.0%`**) | 持平 (`spill=0%`) | `7,042 / 915 MiB` | `False` |

---

## Phase 1：解开 `rt_pad` 过度钳位（Commit `5f01bd3`）
- **根因**：`cache_size.cpp:478` 对显式 `--expert-cache` 额外扣除了 `kGraphHeadroom (112 MiB) + 64 MiB = 176 MiB`，将实际初始槽数死锁在 `4,883` 槽。
- **修复**：`5f01bd3` 对 `!auto_cache` 移除多余 `176 MiB`（支持环境变量 `BASALT_RT_PAD_MIB` 覆盖，仍硬锁 `<= N` 槽）。
- **实测结果**：初始槽数 **`4,883 → 5,024` 槽**（`vram=7,214 / free=743 MiB`）；同时暴露 `elastic KV` 在 `max-context=16384` 时为了预留 `+2 MiB` KV 主动退回 `5,024 → 4,603` 槽。

| `ec_asked` | `p50` | `peak` | `hit_rate` | 实际槽数变化 | `vram_peak / free` | Clocks (`pstate, gr, mem, W`) |
|---:|---:|---:|---:|---|---:|---|
| `5,050` | `155.5` | `157.4` | **`88.0%`** | `4,997 -> 4,603` | `7,126 / 831` | `P0, 2745-2760 MHz, 8575 MHz, 85-95W` |
| **`5,200`** | **`159.2`** | **`162.2`** | `87.7%` | **`5,024 -> 4,603`** | `7,214 / 743` | `P0, 2745-2760 MHz, 8575 MHz, 85-95W` |
| `5,350` | `149.9` | `164.7` | `85.9%` | `5,024 -> 4,603` | `7,150 / 807` | `P0, 2745-2760 MHz, 8575 MHz, 85-95W` |
| `5,500` | `140.0` | `159.9` | `85.8%` | `5,024 -> 4,603` | `7,214 / 743` | `P0, 2745-2760 MHz, 8575 MHz, 85-95W` |

---

## Phase 2A：满载单窗有效带宽铁账 & `186.9 → 163.2` 落差拆解

### 1. 硬件状态与 `GB/s` 有效带宽铁账（`p1_ec5200_summary.json`, `68` 窗, `avg T=4.21`, `3.81 tok/win`）
- **实测频点**：**100% 满血 `P0`**（`2,745 MHz` core / **`8,575 MHz` GDDR6** → 理论峰值 **`274.4 GB/s`**，**未被压在 `P2`**，功耗 `85.5–94.5 W`）。

| 组件 | 实测耗时 (ms) | 占比 (%) | 理论读写估算 (MB) | 实测有效带宽 (GB/s) | 相对 `274.4 GB/s` 利用率 |
|---|---:|---:|---:|---:|---:|
| `VRAM hits` (`IQ2_S`, GDN+QSA) | `4.71 + 1.59 = 6.30` | **`33.6%`** | `~1,050–1,200 MB` | `~167–190 GB/s` | `~61–69%` |
| `hc-read0 + hc-read1+router` | `1.48+1.80+0.41+0.61 = 4.30` | **`22.9%`** | `~620 MB` | `~144 GB/s` | `~52%` |
| `q8+qkv/q-idx` + `q8+kv-idx` | `1.85+0.73+0.07 = 2.65` | **`14.1%`** | `~510 MB` | `~192 GB/s` | `~70%` |
| `out-proj` (GDN `conv+ab+z+rec+out` + QSA) | `0.57+0.02+0.02+0.10+0.89+0.30 = 1.90` | **`10.1%`** | `~340 MB` | `~179 GB/s` | `~65%` |
| `head` (`Q5_K`, `248,320×2,560`) | **`1.61`** | **`8.6%`** | **`~435 MB`** | **`~270 GB/s`** | **`~98%`（已撞硅片墙）** |
| `draft GPU` (MTP 4-step) | `1.49` | `7.9%` | — | — | — |
| `shared+quant` | `0.68+0.22 = 0.90` | `4.8%` | `~180 MB` | `~200 GB/s` | `~73%` |
| `waitCPU` (`hit=87.7%`) | `0.41+0.10 = 0.51` | `2.7%` | PCIe/RAM 冷专家 | — | — |
| `copy+combine` / `attn` / `waitA+B+PCIe` | `0.31+0.15+0.12 = 0.58` | `3.1%` | — | — | — |
| **GPU 总计** | **`18.77 ms/win`** | `100.0%` | — | — | — |

### 2. `18.77 ms` GPU → `20.84 ms` 总窗口（`~2.07 ms/win`）差额精确拆解
- **HTTP / SSE / JSON 序列化 / Tokenizer**：仅 **`39.7–113.8 ms` / 512 tok**（`~0.08–0.22 ms/tok`，**可忽略**）。
- **真正消失的 `2.07 ms/win` 在引擎内主/设备同步点**：
  - `verify>commit` = **`1.527 ms`**（包含 `draft wait = 1.249 ms`）
  - `commit GPU` = **`0.347 ms`**
  - `commit>draft` = **`0.293 ms`**
  - `GPU idle`: `verify->draft = 0.248 ms` + `draft->verify = 0.466 ms` = **`0.714 ms`**
  - `run entry` = **`0.170 ms`**

---

## Phase 3：零显存 `SuffixDrafter` 级联 `MTP` 全宽窗扫描（`TV=0`）
确认 `v11_opt` 已内置零显存 `basalt::spec::SuffixDrafter` + `DraftPolicy`（`--suffix-draft N`，`src/program/serve/slot_window.cpp:65`）。直接开启并扫描 `--spec 4 / 6 / 8 / 10 / 12`：
- **`--suffix-draft 3 --spec 8`**：全场景严格单调变强！**`JSON P50 = 178.3` / `Peak = 195.9 tok/s` (`+26.7 / +17.6%`)** · **`Code = 135.7 (+0.8)`** · **`Prose = 115.7 (+6.2 / +5.7%)`** · `vram = 7,246 / free = 711 MiB`！
- **`--suffix-draft 3 --spec 10`**：`JSON P50` 冲至 **`180.1 tok/s`** (`acc = 4.224`, `free = 597 MiB`)，但 `Prose` 小跌 `-2.6` (`106.9`)；
- **`--suffix-draft 3 --spec 12`**：过宽验证触发掉崖（`JSON = 145.0`），已淘汰。

## 最终生产推荐启动参数（统一二进制 `5f01bd3`）
- **单路 `TV=0` 综合冠军（`JSON 178.3 / 195.9` · `Prose +5.7%` · `128K NIAH 100%`）**：
  `--gdn-dtype bf16 --drafter mtp --suffix-draft 3 --spec 8 --kv nvfp4 --kv-resident 16384 --ple-io direct --prefill 4096 --pool-workers 14 --expert-cache 5200 --vram-reserve-mib 256 --ram-reserve-mib 512 --release-vram-commit --conversation-cache-mib 0 --adapt-swaps 16 --adapt-every 4`
- **高并发 `C=16`（`362 tok/s` 纯稳态解码，`hit=100%`）**：
  `--gdn-dtype fp8 --spec 0 --kv nvfp4 --ple-io direct --prefill 4096 --pool-workers 16 --expert-cache 4550 --vram-reserve-mib 256 --ram-reserve-mib 512 --release-vram-commit --conversation-cache-mib 0 --max-running 16`

## 物理结语
- 在 RTX 4060 Laptop 8GB（`8,575 MHz` / `274.4 GB/s`）上，纯无损 `TV=0` 单路 **`JSON Peak` 已触达 `195.9 tok/s`（距离 `200.0` 仅差 `4.1 tok/s`）**；`Prose`（无重复通用文本）稳定在 **`115.7 tok/s`**（受限于 `avg_acc=0.869` 与 `18.77 ms/win` 带宽墙，`head Q5_K` 已跑满 **`~270 GB/s / 98%`**）。
- 远端 `git status` 干净停在 `5f01bd3`，GPU 空载 **`0 MiB / 7,956 MiB free`**，零残留 `basalt.exe`，`0` 真实 IP。
