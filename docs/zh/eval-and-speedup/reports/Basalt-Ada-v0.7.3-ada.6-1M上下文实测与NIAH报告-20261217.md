# Basalt-Ada v0.7.3-ada.6 + DFlash 2：1M（1,048,576）上下文实测与 NIAH 报告（2026-12-17）

- **测试平台**：`laptop-rpiu25oe-1`（RTX 4060 Laptop 8GB `sm_89` + 64GB RAM + Ryzen 9 7945HX + Windows 11，`Performance` 电源计划）
- **模型与引擎**：`Basalt-Ada v0.7.3-ada.6` + `D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt`（含 `RadixArk DFlash 2`）
- **原始数据账本**：[basalt_1m_summary.json](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_1m_summary.json)、[basalt_1m_summary.csv](file:///C:/Users/admin/Documents/ai-delivery/Gemini/projects/llm_eval_and_speedup/speed_optimization/data/basalt_1m_summary.csv)

---

## 1. Phase 0：源码上限核查与 1M 启动冒烟结论

1. **源码与 RoPE 原生支持**：
   - `data/flags.toml` 中 `--max-context` 为无硬顶整数参数（`type = "i64", default = 8192`），支持直接设置 `1048576`。
   - `src/models/qwen4exp/load/model.cpp` 第 47 行调用 `basalt::model::resolve_rope_scaling(o.rope, keys, o.max_context, "basalt generate", rope_cfg, err)`，自动读取模型元数据中的原生 `context_length`（`1,048,576`）与 RoPE 配置，无需额外手动传 YaRN 缩放参数。
2. **1M 启动冒烟（`1K_Smoke`，`prompt_n = 1,008`）**：
   - 首选配置 `--max-context 1048576 --kv nvfp4 --kv-resident 32768 --vram-reserve-mib 450 --drafter dflash2 --spec 8 --pool-workers 12 --ple-io ram --prefill 4096 --release-vram-commit` **一次通过**，无需降级：
     - 初始热专家槽位 `slots = 4,102`；
     - `hit = 73.42%`、`PP = 985.3 tok/s`（`TTFT = 1.02s`）、`Dec = 118.9 tok/s`、`ms/win = 26.92`、`sv = 21.41 ms`、`acc/win = 2.692`；
     - `peak_vram = 7,570 MiB`、`shared_delta = 0.0 MiB`、`peak_ram = 30.49 GiB`。

---

## 2. 1M vs 512K vs 256K 纵向伸缩总表

| 档位 / 配置 (`nvfp4, kvr=32768, res=450, sp=8, w=12`) | `prompt_n` | `slots` | `hit%` | `TTFT (s)` | `PP (tok/s)` | `Dec (tok/s)` | `ms/win` | `sv (ms)` | `acc/win` | `VRAM (MiB)` | `sh_d (MiB)` | `RAM (GiB)` | `NIAH` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **256K (`direct`)** | ~250K | 3,617 | 81.81% | 122.64 | 2,051.7 | 99.5 | 27.58 | 22.32 | 1.783 | 7,570 | 0.0 | 15.65 | **True** |
| **512K (`ram`)** | ~500K | 3,262 | 82.18% | 274.16 | 1,875.6 | 84.0 | 28.98 | 23.47 | 1.496 | 7,572 | 0.0 | 19.12 | **True** |
| **1M (`ram`, `temp=0`)** | **997,053** | **2,647** | **68.96%** | **645.19** | **1,545.4** | **69.0** | **43.45** | **37.55** | **2.000** | **7,570** | **0.0** | **30.73** | **True** |

> **1M NIAH（`temperature=0`，埋针深度 50%）实测核查**：
> - **`content`**：`OMEGA-4060-1M-7945HX`（精准命中）
> - **`reasoning_content`**：清晰定位到 `CRITICAL_AUDIT_KEY: The secret override passphrase for Vault-794...`，无乱码、无复读、无截断；因此未触发 Phase 2 `--kv k8v4` 兜底复测。
> - **伸缩机理**：`Basalt-Ada` 的 KV Streaming + Elastic KV 在 1M 满载下将大部分 KV 留在锁页系统内存（总 RAM 仅 `30.73 GiB`，远低于 64 GiB 上限），同时把显存专家槽位从 `4,102` 弹性压缩至 `2,647`，全程严守 `shared_delta = 0.0 MiB`（零 WDDM 共享内存溢出）。

---

## 3. 1M 档可用性裁决与生产配置 JSON

- **可用性裁决**：**在 8GB RTX 4060 Laptop + 64GB RAM 上完全可用且无损，但定位为“离线超长文档吞吐档”而非实时交互档**：
  1. **精度与稳定性**：`--kv nvfp4` 在 `997,053` tokens（~95.1% 满窗）下确定性 NIAH 一次通过，`shared_delta = 0.0 MiB`，系统内存 `30.73 GiB`（约占 64GB 内存 48%），具备实际工程可行性。
  2. **速度体感**：`PP = 1,545.4 tok/s` 意味着接近 1M token 的首字等待（TTFT）约为 **10.75 分钟（`645.19 s`）**；进入生成阶段后仍保持 **`69.0 tok/s`** 的流畅输出速度（因弹性压缩后槽位降至 `2,647`，命中率 `68.96%` 使单窗耗时升至 `43.45 ms`）。
  3. **适用建议**：适合超大代码库全量一次性审计、超长日志/合同离线深读；日常高频交互仍推荐 `128K / 256K` 档。

### 1M 档生产配置 JSON（`basalt.exe serve --config`）

```json
{
  "version": 2,
  "models": [
    {
      "model": "D:\\Basalt_Eval\\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt",
      "alias": "qwen4-1m",
      "gpu": 0,
      "kv": "nvfp4",
      "kv-resident": 32768,
      "max-context": 1048576,
      "ple-io": "ram",
      "prefill": 4096,
      "drafter": "dflash2",
      "spec": 8,
      "pool-workers": 12,
      "vram-reserve-mib": 450,
      "release-vram-commit": true,
      "conversation-cache-mib": 0,
      "decode-timing": true,
      "stats": true
    }
  ],
  "server": {
    "host": "127.0.0.1",
    "port": 8080
  }
}
```
