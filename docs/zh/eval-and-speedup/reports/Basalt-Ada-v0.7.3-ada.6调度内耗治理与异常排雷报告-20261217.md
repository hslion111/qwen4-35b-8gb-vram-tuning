# Basalt-Ada v0.7.3-ada.6 调度内耗治理与异常排雷报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **模型**：`D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`（含 `DFlash 2`）
- **原始账本**：[govern_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/govern_summary.json) / [govern_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/govern_summary.csv)

---

## 1. Phase 0 源码审计摘要

1. **`--adapt-*` 自适应换页参数**（`data/flags.toml`）：
   - `--adapt-every N`：`--serve` 默认 `1`（独立运行默认 `4`，`0` 为禁用动态换页）；
   - `--adapt-decay F`：`--serve` 默认 `0.85`（独立运行默认 `0.7`）；
   - `--adapt-swaps N`：默认 `96`（`--serve` 单卡按 13.4 GB/s 链路自动限每轮最多 `26` 个，`0` 为禁用）。
2. **本地画像固化**：支持 `--expert-profile-save P`（QUIT 时及每 `--expert-profile-save-every F` 分钟保存，默认 `10.0`）与 `--expert-profile P` 启动加载。
3. **`BASALT_EXP_DRAFT_COST=1`**（`src/program/serve/batch_round.cpp:21-24, 238-255, 571-576`）：在 `full_draft_windows()` 下启用 `DraftCost` 代价模型 `t(R) = a + b R + c U(R)`，动态裁剪验证窗草稿行数。

---

## 2. Phase 1 & 2 完整对比表（`--kv nvfp4 --kv-resident 32768 --vram-reserve-mib 450 --spec 8 --pool-workers 12 --ple-io ram`，全部 `shared_delta = 0.0 MiB`）

| Phase | 组别 (`arm`) | 档位 (`126K` / `Code` 均值) | 命中率 | `adapt ms` | PCIe 换入 / 换出 (`MiB`) | PP / Dec (`tok/s`) | `ms/win` | `sv ms` | 真实 `acc/win` | 峰值 VRAM (`MiB`) |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| P1 | **`adapt_default`** | `126K` | 81.67% | 0.250 | 2,507.4 / 1,823.3 | 2,095.1 / **108.75** | **27.11** | **21.53** | 2.046 | 7,570 |
| P1 | **`adapt_default`** | `Code` | 85.52% | 0.233 | 2,146.7 / 1,464.9 | 1,619.3 / **111.70** | **24.72** | **19.12** | 1.783 | 7,394 |
| P1 | `adapt_e16` | `126K` | 66.76% | 0.043 | 549.5 / 358.9 | 2,113.4 / 101.10 | 29.03 | 23.53 | 2.097 | 7,570 |
| P1 | `adapt_e16` | `Code` | 80.66% | 0.052 | 816.3 / 550.8 | 1,654.3 / 93.30 | 24.13 | 18.56 | 1.374 | 7,394 |
| P1 | `adapt_e64_d07_s256` | `126K` | 61.90% | 0.021 | 726.4 / 478.5 | 2,116.7 / 94.55 | 30.02 | 24.00 | 1.975 | 7,570 |
| P1 | `adapt_e64_d07_s256` | `Code` | 77.01% | 0.027 | 718.9 / 464.2 | 1,722.5 / 106.85 | 25.98 | 20.07 | 1.832 | 7,394 |
| P1 | `adapt_static` | `126K` | 45.80% | 0.0 | 0.0 / 0.0 | 2,115.3 / 90.40 | 32.79 | 27.31 | 2.039 | 7,570 |
| P1 | `adapt_static` | `Code` | 46.98% | 0.0 | 0.0 / 0.0 | 1,632.4 / 87.25 | 28.51 | 23.03 | 1.589 | 7,394 |
| P1 | `local_prof_static` | `126K` | 67.21% | 0.0 | 0.0 / 0.0 | 2,051.9 / 93.35 | 32.98 | 27.36 | 2.179 | 7,570 |
| P1 | `local_prof_static` | `Code` | **90.47%** | 0.0 | 0.0 / 0.0 | 1,632.4 / 109.30 | 25.03 | 19.40 | 1.809 | 7,394 |
| P1 | `local_prof_best_dyn` | `126K` | **86.63%** | 0.283 | 2,272.4 / 1,157.1 | 2,048.4 / 101.75 | 27.96 | 22.09 | 1.964 | 7,570 |
| P1 | `local_prof_best_dyn` | `Code` | 85.77% | 0.283 | 2,178.3 / 1,276.6 | 1,629.7 / 106.35 | 26.72 | 20.84 | 1.927 | 7,394 |
| P2 | `P2_draft_cost` (`DRAFT_COST=1`) | `126K` | 81.28% | 0.318 | 2,629.6 / 1,915.1 | 2,063.3 / 101.10 | 29.98 | 24.13 | 2.249 | 7,570 |
| P2 | `P2_draft_cost` (`DRAFT_COST=1`) | `Code` | 86.20% | 0.537 | 2,178.4 / 1,560.4 | 1,525.6 / 97.90 | 26.95 | 21.02 | 1.809 | 7,394 |

- **Phase 1 裁决**：**保留 `adapt_default`**（4 请求综合 `sv_ms = 20.32 ms`、`ms/win = 25.91 ms` 最低）。关闭动态换页导致命中率跌至 `45.8%`，放宽间隔（`e16` / `e64`）导致首请求命中率跌至 `49.5–57.0%`。
- **Phase 2 裁决**：**弃用 `BASALT_EXP_DRAFT_COST=1`**（`sv_ms` 从 `20.32` 恶化至 `22.58 ms`，`126K / Code` 均降速）。

---

## 3. Phase 3 `512K direct` 确定性排雷结论与最终定型

- **`temperature=0` 确定性复核**：
  - `P3_512K_ram`：`hit=79.71%`、`pp=1,831.8`、`dec=71.0`、`ms/w=31.14`、`sv=25.26`、`acc/w=1.261`、**`NIAH=True`**；
  - `P3_512K_direct`：`hit=79.71%`、`pp=1,817.2`、`dec=70.4`、`ms/w=31.40`、`sv=25.49`、`acc/w=1.261`、**`NIAH=True`**；
  - 两者 `reasoning_content` 与 `content` 前缀 **完全一致（100% 比特级一致）**，实锤上轮 `NIAH=False` 非 `direct I/O` 精度 Bug；同时 `ram` 在 `512K` 仍略快于 `direct`（`31.14 vs 31.40 ms/w`）。
- **最终三档生产配置 JSON**：沿用上一轮定型配置（`nvfp4, kv-resident=32768, spec=8, pool-workers=12, vram-reserve-mib=450, release-vram-commit=true`，`128K / 256K` 用 `ple-io: "direct"`、`512K` 用 `ple-io: "ram"`，默认 `adapt` 参数，不加 `BASALT_EXP_DRAFT_COST`）。
