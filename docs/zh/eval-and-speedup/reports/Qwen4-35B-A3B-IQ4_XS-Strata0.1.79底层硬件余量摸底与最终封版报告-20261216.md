# Qwen4-35B-A3B-UD-IQ4_XS × Strata 0.1.79 底层硬件余量摸底与最终封版报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，AMD Ryzen 9 7945HX 16 核 / RTX 4060 Laptop 8,188 MiB / 63.21 GiB RAM，MSHybrid + 2MB 大页）
- **测试日期**：2026-12-16
- **本地原始数据账本**：
  - 明细 JSON：[hw_floor_eval_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/hw_floor_eval_summary-20261216.json)
  - 明细 CSV：[hw_floor_eval_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/hw_floor_eval_summary-20261216.csv)

---

## 第一部分：Step 1 — CPU 冷专家 AVX-512 路径核查铁证

1. **源码与编译开关证据**：
   - `engine/CMakeLists.txt:L49`：`Strata's own AVX-512 kernels are per-file and chosen at run time either way`（即使启用 `STRATA_PORTABLE=ON` 也仅将基准 TU 设为 AVX2，AVX-512 内核独立编译并运行时按 CPU 特性分派）。
   - `engine/CMakeLists.txt:L193`：`STRATA_OWN_CPU_QUANT` 默认 `ON`，使用 `src/quant` 自研量化层。
   - `engine/src/quant/x86/dot_avx512.cpp:L328, L910, L1060, L1069`：`dot_iq4_xs_q8_K_zmm` 与 `dot_iq4_xs_q8_K_x4` 编译于 AVX-512 专属 TU 并注册至 `avx512_dot_table()`。
   - `engine/src/quant/isa.cpp:L79-80, L116` & `dispatch.cpp:L30, L68`：运行时探测 `avx512 && avx512_vnni`（含 OS ZMM 状态），满足即返回 `Isa::Avx512` 并分派 ZMM 内核。
2. **远端 7945HX 实跑状态**：
   - 7945HX（Zen 4，16 核 32 线程）原生支持完整 AVX-512 + VNNI，官方 `0.1.79` 已运行在 **AVX-512 ZMM** 路径，无需重编。

---

## 第二部分：Step 2 & Step 3 实测对比总表（对齐官方 0.1.79 `Base`）

| 组别 | 核心参数 | 槽位数 | 16K tok/s (ms/win) | 126K tok/s (ms/win) | Code tok/s (ms/win) | 相对 Base 涨幅 (16K / 126K / Code) | 峰值显存 / 共享溢出 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Base`** | `--vram-reserve-mib 300 --pool-workers 15` | `1,158` | `105.95` (`23.03`) | `96.00` (`24.25`) | `90.50` (`21.75`) | `—` | `7,248 MiB` / `0.0 MiB` |
| **`VRAM_res200`** | `--vram-reserve-mib 200 --pool-workers 15` | **`1,222`** | **`107.60`** (`23.34`) | **`99.70`** (`24.81`) | `90.35` (`21.41`) | **`+1.56%`** / **`+3.85%`** / `-0.17%` | `7,354 MiB` / `0.0 MiB` |
| **`VRAM_res150`** | `--vram-reserve-mib 150 --pool-workers 15` (熔断) | `1,252` | `—` | `94.80` (`23.80`) | `—` | `—` / `-1.25%` / `—` | `7,404 MiB` / `0.0 MiB` |
| **`PW_14`** | `--vram-reserve-mib 200 --pool-workers 14` | `1,222` | `—` | `94.90` (`23.99`) | **`90.80`** (`21.20`) | `—` / `-1.15%` / `+0.33%` | `7,352 MiB` / `0.0 MiB` |
| **`PW_16`** | `--vram-reserve-mib 200 --pool-workers 16` | `1,222` | `—` | `13.55` (`178.16`) | `10.40` (`179.71`) | 严重线程争抢（`-85.9%`） | `7,354 MiB` / `0.0 MiB` |

---

## 第三部分：最终封版参数

- **`--vram-reserve-mib 200`** 相比 `300` 净增 `+64` 个热专家槽位（`1,158 -> 1,222`），将 `126K` 推至 **`99.70 tok/s`（`+3.85%`，`req1` 达 `100.6 tok/s`）**、`16K` 推至 **`107.60 tok/s`（`+1.56%`）**、`Code` 持平 **`90.35 tok/s`**，三线均值净增 **`+1.75%`**，峰值显存 `7,354 MiB`（`shared_delta = 0.0 MiB`）。
- **`--pool-workers 15`** 不可动摇：15 个工作线程 + 1 个宿主线程恰好独占 7945HX 全部 16 个物理核；`16` 会导致 17 线程抢占 16 核而雪崩至 `13.55 tok/s`。
- **最终官方 `0.1.79` 生产封版组合**：
  `官方 strata 0.1.79` + `mtp-rt-1207` + `--spec 3 --spec-min-p 0.5 --pcie-frac 0.20 --vram-reserve-mib 200 --pool-workers 15 --kv q4_0 --max-context 131072` + `profile_real.bin` + MSHybrid 核显输出 + Windows 2MB 大页（长文本/日志归纳场景可按需叠加 `--lookup-chain 4`）。
