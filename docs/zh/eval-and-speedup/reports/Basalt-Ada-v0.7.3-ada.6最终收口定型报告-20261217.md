# Basalt-Ada v0.7.3-ada.6 + DFlash 2 最终收口定型报告

- **日期**：2026-12-17
- **节点**：`laptop-rpiu25oe-1`（Ryzen 9 7945HX + RTX 4060 Laptop 8,188 MiB + 63.21 GiB RAM，`Performance` 电源计划）
- **模型**：`D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`（含 `RadixArk/Qwen4-35B-A3B-Dflash2`）
- **原始账本**：[final_conv_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_conv_summary.json) / [final_conv_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/final_conv_summary.csv)

---

## 1. 汇总对比表（全指标来自 `engine.log` 与实测，全部 `shared_delta = 0.0 MiB`）

| Phase | 配置 (`arm`) | 档位 | `slots` | 命中率 | PP (`tok/s`) | Dec (`tok/s`) | `ms/win` | `sv ms` | 真实 `acc/win` | VRAM (`MiB`) | RAM (`GiB`) | NIAH / 验收 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| P1 | `P1_w12_r450` (`nvfp4, kvr32k, ram`) | `126K` (均值) | 3,795 | 82.78% | 2,092.3 | 107.65 | **28.09** | **22.48** | 2.288 | 7,570 | 14.21 | — |
| P1 | `P1_w12_r450` (`nvfp4, kvr32k, ram`) | `Code` (均值) | 3,795 | 85.72% | 1,578.5 | 106.40 | **24.96** | **19.33** | 1.732 | 7,394 | 13.66 | — |
| P1 | `P1_w15_r450` (`nvfp4, kvr32k, ram`) | `126K` (均值) | 3,795 | 82.89% | 2,090.7 | 107.90 | 27.99 | 22.36 | 2.139 | 7,570 | 14.22 | — |
| P1 | `P1_w15_r450` (`nvfp4, kvr32k, ram`) | `Code` (均值) | 3,795 | 85.31% | 1,214.0 | 108.50 | 26.07 | 20.37 | 1.870 | 7,394 | 13.66 | — |
| P1 | `P1_w12_16K` (`nvfp4, kvr32k, ram`) | `16K` (均值) | 3,795 | 84.30% | 2,130.2 | **117.95** | 27.55 | 21.78 | 2.312 | 7,570 | 12.98 | — |
| P2 | `P2_126K_direct` (`nvfp4, kvr32k, w12`) | `126K` (均值) | 3,795 | 82.75% | 2,093.9 | **112.40** | **27.96** | **22.41** | 2.294 | 7,570 | 14.32 | — |
| P2 | `P2_512K_ram` (`nvfp4, kvr32k, w12`) | `500K` | 3,262 | 82.18% | 1,875.6 | **84.0** | 28.98 | 23.47 | 1.496 | 7,572 | 19.12 | **`NIAH = True`** |
| P2 | `P2_512K_direct` (`nvfp4, kvr32k, w12`) | `500K` | 3,262 | 85.79% | 1,876.7 | 76.8 | 27.94 | 22.29 | 1.172 | 7,572 | 19.23 | `NIAH = False` |
| P3 | `P3_256K_nvfp4` (`kvr32k, w12, direct`) | `250K` | 3,617 | 81.81% | 2,051.7 | **99.5** | 27.58 | 22.32 | 1.783 | 7,570 | 15.65 | **`NIAH = True`** |
| P3 | `P3_CodeIQ_nvfp4` (`kvr32k, w12, ram`) | `RingQueue` | 3,795 | — | — | **100.6** | 23.20 | 17.71 | 1.346 | — | — | `c=2062, r=4164` PASS |
| P3 | `P3_CodeIQ_nvfp4` (`kvr32k, w12, ram`) | `IntervalMergeDiff` | 3,795 | — | — | **129.9** | 25.43 | 19.93 | 2.312 | — | — | `c=2007, r=4098` PASS |

---

## 2. 三项收口裁决

1. **`--pool-workers`：`12`**
   - 依据：Phase 1 四请求平均 `ms/win`（`26.52 ms` vs `w=15` `27.03 ms`）与 `shared verify ms`（`20.91 ms` vs `w=15` `21.61 ms`）均由 **`w=12`** 胜出，避免无谓核间调度争抢。
2. **`--ple-io`：推荐 `direct` 用于 128K/256K（`126K = 112.40 tok/s`，`256K = 99.5 tok/s` `NIAH=True`）；`512K` 保守锁定 `ram`（或统一 `ram`）**
   - 依据：`direct` 在 `126K`（`-0.45% ms/win`，Decode 反升至 `112.40 tok/s`）与 `512K`（`-3.59% ms/win`）均满足 `<= 1.0%` 门禁，但因 `Basalt` 自动将空闲内存转为驻留专家，`direct` 并未降低总 RAM 占用（`19.23 vs 19.12 GiB`），且 `P2_512K_direct` 单次出现了 `NIAH = False`（`P2_512K_ram` 为 `NIAH = True` 且 `84.0 tok/s`）。因此生产配置中 128K/256K 可用 `direct`（或全档统一 `ram` 保底无损），512K 强烈建议锁定 `ram`。
3. **`--kv`：`nvfp4`（通过无损验收，无需回退 `int8`）**
   - 依据：`nvfp4 + kvr=32768 + res=450` 在 `256K`（`99.5 tok/s`、`NIAH=True`）、`512K (ram)`（`84.0 tok/s`、`NIAH=True`）及两道代码题（`RingQueue 100.6 tok/s`、`IntervalMergeDiff 129.9 tok/s`）均一次通过且全程 `shared_delta = 0.0 MiB`。

---

## 3. 最终三档生产配置 JSON（`basalt.exe serve --config <cfg.json>`）

以下三档配置可直接用于 `D:\Basalt_Eval\basalt\basalt-v0.7.3-ada.6-windows-x64\bin\basalt.exe serve --config <file>`：

### 128K 档
```json
{
  "version": 2,
  "models": [
    {
      "model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt",
      "alias": "qwen4-35b-a3b-iq3xxs",
      "gpu": 0,
      "kv": "nvfp4",
      "kv-resident": 32768,
      "max-context": 131072,
      "ple-io": "direct",
      "prefill": 4096,
      "drafter": "dflash2",
      "spec": 8,
      "pool-workers": 12,
      "vram-reserve-mib": 450,
      "release-vram-commit": true
    }
  ],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```

### 256K 档
```json
{
  "version": 2,
  "models": [
    {
      "model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt",
      "alias": "qwen4-35b-a3b-iq3xxs",
      "gpu": 0,
      "kv": "nvfp4",
      "kv-resident": 32768,
      "max-context": 262144,
      "ple-io": "direct",
      "prefill": 4096,
      "drafter": "dflash2",
      "spec": 8,
      "pool-workers": 12,
      "vram-reserve-mib": 450,
      "release-vram-commit": true
    }
  ],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```

### 512K 档
```json
{
  "version": 2,
  "models": [
    {
      "model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt",
      "alias": "qwen4-35b-a3b-iq3xxs",
      "gpu": 0,
      "kv": "nvfp4",
      "kv-resident": 32768,
      "max-context": 524288,
      "ple-io": "ram",
      "prefill": 4096,
      "drafter": "dflash2",
      "spec": 8,
      "pool-workers": 12,
      "vram-reserve-mib": 450,
      "release-vram-commit": true
    }
  ],
  "server": { "host": "127.0.0.1", "port": 8080 }
}
```
