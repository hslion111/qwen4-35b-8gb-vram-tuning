# Qwen4-35B-A3B-UD-IQ4_XS × Strata 0.1.79 三大原生杠杆（B1 / B2 / B3）核查与实测报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，RTX 4060 Laptop 8,188 MiB / Ryzen 9 7945HX / 63.21 GiB RAM，MSHybrid + 2MB 大页）
- **测试日期**：2026-12-16
- **本地原始数据账本**：
  - B1/B2 明细 JSON：[b123_eval_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/b123_eval_summary-20261216.json)
  - B1/B2 明细 CSV：[b123_eval_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/b123_eval_summary-20261216.csv)
  - Base 基线账本：[zero_code_opt_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/zero_code_opt_summary-20261216.json)

---

## 第一部分：Step 1 源码与远端资产核查清单

| 项目 | 0.1.79 主路径 (`generate.cpp`) 支持状态 | 精确参数名与默认值 | 远端资产与备注 |
| :--- | :--- | :--- | :--- |
| **B1 (`DFlash2`)** | **支持** | `--draft dflash2\|mtp\|auto`、`--draft-model PATH`、`--draft-conf P`（默认 `0.0`，auto 向导 `0.35`）、`--draft-cap N`、`--draft-fallback mtp\|none`、`--draft-tap output\|block-input` | 远端已有两份包：`qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack`（`339.7 MB`）与 `qwen4-35b-a3b-dflash2.q4_0-selq4.pack`（`222.7 MB`，此前 `v0179_eval` 已测） |
| **B2 (`Suffix Drafter`)** | **支持（默认已开启）** | `--suffix-draft N`（**默认 `3`**，`generate.cpp:1202`）；`--lookup-chain N`（**默认 `0` 关闭**，`0..7`，`generate.cpp:1208`）；`--lookup-chain-min N`、`--lookup-sizes`、`--lookup-max-t` | `generate.cpp:26657` 仅在进程退出前打印 `suffix drafts` 汇总（`Stop-Process` 强杀时无该行输出，需以开关 A/B 差值直接量化） |
| **B3 (`--mtp-tail`)** | **不支持（跳过）** | 仅存在于 `q4_main.cpp:80/212/755`，`0.1.79` 主路径 `generate.cpp` 与 `strata.exe --help` 均无此参数 | 跳过实测 |

---

## 第二部分：Step 2 实测对比总表（对齐 Base）

| 组别 | 核心配置 | 槽位数 | 16K tok/s (ms/win / acc/win) | 126K tok/s (ms/win / acc/win) | Code tok/s (ms/win / acc/win) | 相对 Base 涨幅 (16K / 126K / Code) | 峰值显存 / 共享溢出 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Base`** | `--spec 3 --spec-min-p 0.5 --suffix-draft 3` | `1,158` | **`105.95`** (`23.03` / `1.440`) | `96.00` (`24.25` / `1.328`) | **`90.50`** (`21.75` / `0.970`) | `—` | `7,248 MiB` / `0.0 MiB` |
| **`B2_sfx_off`** | `Base` + `--suffix-draft 0`（关后缀草稿） | `1,163` | `104.55` (`22.26` / `1.328`) | `95.60` (`24.38` / `1.332`) | `90.00` (`21.79` / `0.962`) | `-1.32%` / `-0.42%` / `-0.55%` | `7,160 MiB` / `0.0 MiB` |
| **`B2_lookup4`** | `Base` + `--lookup-chain 4` | `1,160` | `105.60` (`22.88` / `1.417`) | **`98.05`** (`24.74` / `1.426`) | `88.40` (`21.38` / `0.890`) | `-0.33%` / **`+2.14%`** / `-2.32%` | `7,250 MiB` / `0.0 MiB` |
| **`B1_df2_def`** | `--draft dflash2` (`qwen3.8-flash-next` 包，熔断) | `1,600` | `—` | `61.10` (`17.73` / `0.083`) | `—` | `—` / `-36.35%` / `—` | `6,760 MiB` / `0.0 MiB` |
| *参考 (`v0179_eval`)* | `--draft dflash2` (`qwen4-35b-a3b` 包) | `1,600` | `94.60` | `80.65` | `64.15` | `-10.71%` / `-15.99%` / `-29.12%` | `7,252 MiB` / `—` |

---

## 第三部分：拍板结论

1. **B1 / B2 / B3 保留与淘汰**：
   - **B1 (`DFlash2`)：淘汰**。不挂 MTP 确实能释放全部热专家槽位至 `1,600` 槽（`ms/win` 压到 `17.73 ms`），但两份可用权重在 `UD-IQ4_XS` 上草稿接受率过低（`qwen3.8-flash-next` 仅 `0.083 acc/win` -> `61.10 tok/s` 熔断；此前 `qwen4-35b-a3b` 包也仅 `80.65 tok/s`），无法替代 `mtp-rt-1207`。
   - **B2 (`Suffix Drafter`)：保留默认 `--suffix-draft 3`；`--lookup-chain 4` 按场景选开**。对比 `--suffix-draft 0`，默认 `--suffix-draft 3` 在三口径均提供稳定正收益（`16K +1.40`、`126K +0.40`、`Code +0.50 tok/s`）；当前 `Code_1/Code_2` 为新写算法题而非代码改写复用上下文，因此 `Code` 仅微涨。`--lookup-chain 4` 可把重复上下文 `126K` 推到 **`98.05 tok/s`（`req1 = 99.2`）**，但 `Code` 掉 `-2.32%`，**默认生产建议保持 `--lookup-chain 0`，长文本/日志分析场景可单独加 `--lookup-chain 4`**。
   - **B3 (`--mtp-tail`)：淘汰**（`0.1.79` 主路径不支持）。
2. **当前零代码无损天花板**：
   - 均衡生产配置（`Base`）：`16K = 105.95`、`126K = 96.00`、`Code = 90.50 tok/s`。
   - 长文极限配置（`Base + --lookup-chain 4`）：`126K = 98.05 tok/s`（逼近 `100 tok/s`）。
3. **是否需要写 ~35 LOC `--spec-prefix-p` 补丁？**
   - **有必要，且是下一步最轻量（零显存增量）的正确方向**。`DFlash2` 已证伪淘汰后，MTP 仍是唯一高接受率草稿源；在 `--spec 4`（`126K` 可达 `96.75 tok/s`）基础上补入 `--spec-prefix-p` 截断 `Code` 低置信度尾部，可兼得 `126K` 提速与 `Code` 保底，然后再配合 Track 1/底层算子缩减 `126K` 单窗耗时向 `110–120 tok/s` 推进。
