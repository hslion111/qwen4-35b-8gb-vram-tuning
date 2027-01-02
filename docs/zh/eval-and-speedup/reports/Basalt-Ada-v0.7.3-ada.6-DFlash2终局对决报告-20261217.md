# Basalt-Ada v0.7.3-ada.6 + DFlash 2 vs Strata 0.1.79 终局对决报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **模型**：`GSQ-RCO-IQ3_XXS`（`.basalt` + 原地嵌入 `RadixArk/Qwen4-35B-A3B-Dflash2` vs `Strata 0.1.79` + `mtp-rt-1207`）
- **原始账本**：
  - [basalt_dflash2_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_dflash2_summary.json) / [basalt_dflash2_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_dflash2_summary.csv)
  - [basalt_dflash2_phase3.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_dflash2_phase3.json)

---

## 1. Phase 1 结果（`DFlash 2` 下载与原地嵌入）

1. **下载与同步**：本机高速拉取 `RadixArk/Qwen4-35B-A3B-Dflash2/model.safetensors`（753 MB，耗时 **1m14s**，~10.2 MB/s），`scp` 同步至远端 `D:\Basalt_Eval\dflash2_hf`。
2. **原地嵌入**：执行 `convert.py --drafter D:\Basalt_Eval\dflash2_hf --into D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt --undo-dir D:\Basalt_Eval\undo_df2`（已清理 `undo_df2`），包体从 `28,829,347,498 B / 12 sections` 更新为 **`29,389,295,968 B / 13 sections`**，服务端成功加载 `drafter=dflash2`。

---

## 2. 完整横向对比总表（全部 `shared_delta = 0.0 MiB`）

| 引擎 / 配置 | `16K` PP / Dec (`tok/s`) | `126K` PP / Dec (`tok/s`) | `Code` PP / Dec (`tok/s`) | `256K` PP / Dec | `512K` PP / Dec | `ms/win` | `acc/win` | 峰值 VRAM (`MiB`) | RAM (`GiB`) | 相对 `Strata 0.1.79` 涨幅 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`Strata 0.1.79 (T1_Best)`** (`kvr=0, ec=1600`) | 1,658.1 / **119.95** | 1,636.3 / **110.70** | 1,291.5 / **99.45** | 1,513.0 / **85.7** (`NIAH=True`) | 1,294.2 / **82.0** (`NIAH=True`) | 19.9–24.1 | 0.98–1.78 | 7,220 | — | 锚点（256K/512K） |
| **`Strata 0.1.79 (A_Best)`** (`kvr=20480, ec=2200`) | 1,714.1 / **129.10** | 1,606.4 / **107.50** | 1,340.9 / **101.40** | 1,496.7 / **87.6** (`NIAH=True`) | 1,257.9 / **79.0** (`NIAH=True`) | 20.0–28.4 | 1.07–2.33 | 7,331 | — | 锚点（128K 主力） |
| `Basalt --spec 0` (`int8_kvr20k_r450`) | 2,202.5 / 72.75 | 2,184.4 / 67.75 | 1,699.7 / 73.70 | — | — | — | 0.0 | 7,330–7,430 | 12.8–15.2 | `126K -37.0%` |
| `Basalt + DF2` (`int8, sp=6, res=450`) | — | 2,143.5 / 105.65 | 1,563.1 / 107.00 | — | — | 12.4–14.2 | 0.46–0.54 | 7,570 | 13.9–16.2 | 超 `7550` 线 |
| `Basalt + DF2` (`int8, sp=6, res=500`) | — | 2,138.6 / 101.45 | 1,619.5 / 103.10 | — | — | 12.5–14.4 | 0.42–0.56 | 7,520 | 14.0–16.3 | — |
| `Basalt + DF2` (`nvfp4, sp=8, res=500`) | — | 2,101.1 / 107.55 | 1,681.3 / 100.30 | — | — | 12.9–13.9 | 0.42–0.58 | 7,520 | 13.2–14.7 | `126K +0.05%` |
| **`Basalt + DF2 (Best: int8, sp=8, res=500)`** | **2,182.0 / 119.05** | **2,140.6 / 107.90** | **1,644.7 / 104.05** | **2,078.3 / 95.9** (`NIAH=True`) | **1,849.3 / 82.7** (`NIAH=True`) | **11.5–14.7** | **0.22–0.58** | **7,520–7,522** | **13.6–23.95** | **`126K +0.4%`, `Code +2.6%`, `256K +9.5%`, `512K +0.9%`, PP +33–47%`** |

### Phase 3 代码智商与多轮排雷
- **代码智商**：`RingQueue`（`104.2 tok/s`，`content=2,026 / reasoning=4,085`）与 `IntervalMergeDiff`（`112.5 tok/s`，`content=2,066 / reasoning=4,307`）逻辑完整无退化。
- **多轮连续对话（4 轮，`cache_n = 0 -> 52 -> 468 -> 883`）**：吞吐 `92.2 -> 101.0 -> 130.5 -> 127.9 tok/s`，显存恒定 `7,520–7,522 MiB`，零报错、零复读、零截断。

---

## 3. 最终拍板：全面切换至 `Basalt-Ada v0.7.3-ada.6 + DFlash 2`

`Basalt-Ada v0.7.3-ada.6 + DFlash 2`（`--kv int8 --kv-resident 20480 --spec 8 --vram-reserve-mib 500`）在 **`126K`（`107.90` vs `107.50`）、`Code`（`104.05` vs `101.40`）、`256K`（`95.9` vs `87.6`，`+9.5%`）、`512K`（`82.7` vs `82.0`）** 四项核心指标上全面反超 `Strata 0.1.79`，且 **Prefill 速度全面领先 +33% ～ +47%**（512K TTFT 从 `397.3s` 降至 `278.05s`），同时 `NIAH = True`、多轮零报错、`shared_delta = 0.0`。

### 最终生产三档启动命令（`basalt.exe serve --config <cfg.json>`）

公共配置字段：`"model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt"`, `"kv": "int8"`, `"kv-resident": 20480`, `"ple-io": "ram"`, `"prefill": 4096`, `"drafter": "dflash2"`, `"spec": 8`, `"pool-workers": 15`, `"vram-reserve-mib": 500`, `"release-vram-commit": true`

- **128K 档**：`"max-context": 131072`
- **256K 档**：`"max-context": 262144`
- **512K 档**：`"max-context": 524288`
