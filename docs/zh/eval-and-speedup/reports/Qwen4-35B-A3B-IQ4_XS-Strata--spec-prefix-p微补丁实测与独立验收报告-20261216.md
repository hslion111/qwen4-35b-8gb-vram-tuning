# Qwen4-35B-A3B-UD-IQ4_XS × Strata `--spec-prefix-p` 微补丁实测与独立验收报告

- **目标节点**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`，RTX 4060 Laptop 8,188 MiB / Ryzen 9 7945HX / 63.21 GiB RAM，MSHybrid + 2MB 大页）
- **测试日期**：2026-12-16
- **本地原始数据账本**：
  - 阈值扫描明细 JSON：[prefix_p_eval_summary-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/prefix_p_eval_summary-20261216.json)
  - 阈值扫描明细 CSV：[prefix_p_eval_summary-20261216.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/prefix_p_eval_summary-20261216.csv)
  - 等价性校验 JSON：[prefix_p_equiv_check-20261216.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/prefix_p_equiv_check-20261216.json)

---

## 第一部分：补丁文件清单、精确 LOC 与单测结果

| 文件 | 新增 | 删除 | 净增 | 改动摘要 |
| :--- | :---: | :---: | :---: | :--- |
| `engine/include/strata/core/mtp.hpp` | +2 | -0 | +2 | `set_prefix_p(float)` 与 `prefix_p_ = 0.0f` |
| `engine/include/strata/spec/window_rule.hpp` | +7 | -2 | +5 | `WindowRuleIn::spec_prefix_p` 及 `choose_window` MTP 累积乘积截断 |
| `engine/src/core/mtp.cpp` | +10 | -2 | +8 | `prefix_p_ <= 0.0f` 守卫快速路径与 `step_ok` 前缀乘积早停 |
| `engine/src/program/generate.cpp` | +7 | -0 | +7 | `--spec-prefix-p` CLI、`usage()`、`serve`/`generate` 接线 |
| `engine/src/spec/window_rule_test.cpp` | +10 | -0 | +10 | 4 项 `spec_prefix_p` 边界单测 |
| **合计** | **+36** | **-4** | **+32** | — |

- **单测结果**：`window_rule_test.exe` **34/34 全部通过**（`window_rule_test: ok`）。

---

## 第二部分：阈值扫描对比总表（`--spec 4 --spec-min-p 0.5`，`shared_delta = 0.0 MiB`）

| 组别 | 核心配置 | 16K tok/s (ms/win / avg_T / acc/win) | 126K tok/s (ms/win / avg_T / acc/win) | Code tok/s (ms/win / avg_T / acc/win) | 相对 Base 涨幅 (16K / 126K / Code) | 峰值显存 (MiB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`Base` (官方 0.1.79)** | `--spec 3 --spec-min-p 0.5` | `105.95` (`23.03` / `2.70` / `1.440`) | `96.00` (`24.25` / `2.60` / `1.328`) | **`90.50`** (`21.75` / `2.27` / `0.970`) | `—` | `7,248` |
| **`P2_spec4` (官方 0.1.79)** | `--spec 4 --spec-min-p 0.5` | `105.40` (`26.00` / `3.31` / `1.742`) | `96.75` (`26.53` / `3.10` / `1.567`) | `87.05` (`23.66` / `2.62` / `1.056`) | `-0.52%` / `+0.78%` / `-3.81%` | `7,266` |
| **`Smoke_pp0` (自编)** | `--spec 3 --spec-prefix-p 0.0` | `—` | `98.30` (`24.71` / `2.75` / `1.428`) | `—` | `—` / `+2.40%` / `—` | `7,254` |
| **`PP_0.25`** | `--spec 4 --spec-prefix-p 0.25` | **`107.90`** (`25.83` / `3.30` / `1.783`) | **`99.85`** (`26.59` / `3.07` / `1.655`) | `88.15` (`22.34` / `2.35` / `0.969`) | **`+1.84%`** / **`+4.01%`** / **`-2.60%`** | `7,266` |
| **`PP_0.35`** | `--spec 4 --spec-prefix-p 0.35` | `104.95` (`25.84` / `3.30` / `1.713`) | `94.05` (`26.17` / `3.02` / `1.463`) | `89.00` (`22.53` / `2.42` / `1.012`) | `-0.94%` / `-2.03%` / `-1.66%` | `7,266` |
| **`PP_0.45`** | `--spec 4 --spec-prefix-p 0.45` | `106.30` (`26.18` / `3.28` / `1.783`) | `99.45` (`26.41` / `3.00` / `1.626`) | `85.15` (`22.10` / `2.21` / `0.882`) | `+0.33%` / `+3.59%` / `-5.91%` | `7,266` |

---

## 第三部分：独立子代理验收结论（`Independent Patch Auditor`）

1. **Diff 审计**：精确 `--spec-prefix-p` 改动 `+36/-4`（净 `+32` 行）；`spec_prefix_p == 0.0` 默认路径零副作用，`chain_rule_` 与 `df2_active`（DFlash2）路径未受污染。
2. **零智商损失等价性**：`prefix_p_equiv_check-20261216.json` 中 `code_exact_match: true`、`k126_exact_match: true`；**但子代理查明两者的 `choices[0].message.content` 均为空字符串 `""`**（因 `max_tokens=256` 落在 `<think>` 的 `reasoning_content` 内，脚本未保存 `reasoning_content`，故无法仅凭空 `content` 断言文本内容等价）。
3. **硬门槛校验与最终裁决：`FAIL`**
   - 三档均未能守住 `Code >= 90.50` 硬门槛（`PP_0.25`: `88.15`，`PP_0.35`: `89.00`，`PP_0.45`: `85.15`），且 `PP_0.35` 三线均回退。
   - **生产落盘建议**：**放弃 `--spec-prefix-p` 补丁，退回官方 `0.1.79 Base` 封版**（`--spec 3 --spec-min-p 0.5 --pcie-frac 0.20 --vram-reserve-mib 300 --pool-workers 15` + 2MB 大页 + `mtp-rt-1207`，`16K = 105.95 / 126K = 96.00 / Code = 90.50`）。
