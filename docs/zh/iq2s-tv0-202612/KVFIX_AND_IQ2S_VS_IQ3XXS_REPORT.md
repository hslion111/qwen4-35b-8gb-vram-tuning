# `selfopt-c1-kvfix-iq3cmp` Final Report — `head_seg` 1 GiB 崖跌根治 & 同引擎 `IQ2_S` vs `IQ3_XXS` 对撞

> [!NOTE]
> **Root Cause & 1-Line Fix (`24611f1` off `7b3d2fb`)**
> `src/core/expert_cache.cpp:178` hard-coded `head_seg = 1ull << 30` (`1,024 MiB`) whenever `--vram-elastic` was not passed (`seg_bytes == 0`), even with `--vram-segment-mib 64`. Thus crossing slot `4,407` by just `32 MiB` evicted an entire **`1,024 MiB` (`1,105` slots)** down to `3,302`.  
> Changing `head_seg` to `std::max<uint64_t>(g, (64ull << 20) / g * g)` (`64 MiB`, `+1/-1` line) completely eliminated the `3,302` cliff on `16K / 64K / 128K`.
>
> **Gate 0**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`), `SetThreadExecutionState` enabled, `CrossDesk` closed, `PL_min = 105.0 W`, `gr_max = 2,760–2,775 MHz`, `mem_max = 8,575 MHz`, `err1450 = False`, idle GPU **`0 MiB / 7,956 MiB free`**, zero `basalt.exe` residue, clean `git status`, `0` real IPs.

---

## 表 1：`IQ2_S` 修复 `head_seg`（`24611f1`）前后实填 `16K / 64K / 128K` 对比

| 档位 | `actual_prompt_tokens` | 修复前槽位 (`7b3d2fb`) | **修复后槽位 (`24611f1`)** | 命中率 (`前 → 后`) | `JSON dec` (`ms/win`) | `QA dec` (`ms/win`, `recall`) | `prefill_tps` (`JSON`) | `vram_peak / min_free` |
|---|---:|---:|---:|---|---|---|---|---|
| **`16K`** (`ctx=16384`) | `13,773` / `13,743` | `4,407 → 3,302` | **`4,337`** (**`+1,035`**) | `72.6%` → **`85.9%` (`+13.3 pp`)** | `173.4` → `169.5` (`23.42 ms`) | `154.1` → **`168.0`** (`27.02 ms`, `100%`) | `2,396.1` → **`2,457.8`** | `7,434 / 523 MiB` |
| **`64K`** (`ctx=65536`) | `58,012` / `57,982` | `4,861 → 4,407` | **`4,407`** | `84.0%` → **`86.0%` (`+2.0 pp`)** | `160.3` → **`163.4`** (`22.65 ms`) | `144.8` → `139.2` (`26.05 ms`, `100%`) | `2,693.3` → `2,692.3` | `7,442 / 515 MiB` |
| **`128K`** (`ctx=131072`) | `118,972` / `118,942` | `4,858 → 3,302` | **`4,337`** (**`+1,035`**) | `74.1%` → **`87.6%` (`+13.5 pp`)** | `158.0` → **`158.2`** (`26.56→22.07 ms`) | `192.9` → `174.4` (`25.92→23.79 ms`, `100%`) | `2,500.2` → **`2,726.4` (`+9.0%`)** | `7,442 / 515 MiB` |

*Exact shrink logs (`24611f1`):*
- `16K`: `5022 -> 4684 -> 4617` (`+78 MiB`), then `4617 -> 4407 -> 4337` (`+20 MiB`).
- `64K`: `4861 -> 4477 -> 4407` (`+124 MiB`).
- `128K`: `4858 -> 4384 -> 4337` (`+220 MiB`, second pass freed exactly **`42 MiB`** instead of `1,002 MiB`).

---

## 表 2：同引擎（`24611f1`）`IQ2_S`（MTP `sp=10`）vs `IQ3_XXS`（DFlash 2 `sp=8`）终极对撞

| 场景 | 指标 | `IQ2_S` (`MTP`, `sp=10`) | `IQ3_XXS` (`DFlash 2`, `sp=8`) | `IQ2_S` 领先幅度 |
|---|---|---:|---:|---:|
| **`4K strict_json`** | `temp=1.0` P50 (Peak) | **`195.9`** (`213.4`) | `165.4` (`191.0`) | **`+18.4%`** (`+11.7%` Peak) |
| **`4K strict_json`** | `temp=0.0` ref | **`217.9`** (`avg_acc=5.667`) | `161.0` (`avg_acc=3.545`) | **`+35.3%`** |
| **`4K strict_json`** | `actual_slots` / `hit` / `min_free` | **`4,745`** / `95.2%` / `523` | `3,916` / `92.4%` / `761` | **`+829` 槽** |
| **`16K` 实填** (`13.7K`) | `JSON dec` / `pp` | **`169.5`** / **`2,457.8`** | `142.8` / `2,333.7` | **`+18.7%` dec** / **`+5.3%` pp** |
| **`16K` 实填** (`13.7K`) | `QA dec` (`100%` recall) / `pp` | **`168.0`** / **`2,478.0`** | `115.5` / `2,373.3` | **`+45.5%` dec** / **`+4.4%` pp** |
| **`16K` 实填** (`13.7K`) | `actual_slots` / `hit` / `min_free` | **`4,337`** / `85.9%` / `523` | `3,547` / `83.0%` / `769` | **`+790` 槽** |
| **`128K` 实填** (`118.9K`) | `JSON dec` / `pp` | **`158.2`** / **`2,726.4`** | `137.1` / `2,529.9` | **`+15.4%` dec** / **`+7.8%` pp** |
| **`128K` 实填** (`118.9K`) | `QA dec` (`100%` recall) / `pp` | **`174.4`** / **`2,678.5`** | `151.4` / `2,480.9` | **`+15.2%` dec** / **`+8.0%` pp** |
| **`128K` 实填** (`118.9K`) | `actual_slots` / `hit` / `min_free` | **`4,337`** / `87.6%` / `515` | `3,371` / `73.6%` / `769` | **`+966` 槽** (`+14.0 pp` hit) |

*Note on model/drafter parity*: `IQ3_XXS.basalt` carries an embedded `DFlash 2` drafter (`lane 0: 2.1 MiB`, `lane 1: 15.5 MiB`; no matching MTP weights) and uses `IQ3_XXS` expert blobs (`~1.12 MiB`/expert vs `~0.93 MiB` for `IQ2_S`), so the engine naturally holds `790–966` fewer expert cache slots at the same `256 MiB` reserve. `IQ2_S` + `MTP` wins every single decode and prefill metric across `4K / 16K / 128K` while matching **`100.0%`** dual-needle recall at every context length.

---

## 交付补丁与原始日志
- 增量补丁（`7b3d2fb..24611f1`）：`D:\Basalt_Eval\v11_opt_c1_kvfix_final.patch`（`2,320` bytes，`src/core/expert_cache.cpp` `+1/-1`）
- 合并终版补丁（`5444344..24611f1`）：`D:\Basalt_Eval\v11_opt_c1_final_unified.patch`（`149,120` bytes，`9` commits）
- 原始结果：`D:\Basalt_Eval\results\kvfix_iq3cmp_20261231\summary.json`
