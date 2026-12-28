# Ling-3.0-tiny `-bs` 并发提速、16K 无截断补测与配置上线终局报告

> **归档日期**：2026-12-26  
> **目标平台**：`<REMOTE_HOST>` (`<TAILSCALE_IP>`) · Windows 11 · RTX 4060 Laptop 8GB（WDDM 红线 `7,680 MiB`）· Ryzen 9 7945HX · 64GB DDR5  
> **引擎**：`D:\llama.cpp\llama-server.exe`（`1.1.1-dev build 13045`，原生支持 `-bs / --backend-sampling` 与 `--threads-http`）  
> **落盘目录**：`D:\AI_Models\ling3_tiny_opt_bs_20261226\`（`roundA/`、`roundB/`、`roundC/` 与各轮 `pr_review_neon.md`）

---

## 1. Round A：`-bs --threads-http 16` 并发 A/B 与正确性门禁（`neon APPROVE`）
- **正确性门禁 `PASS`**：`temp=0` 贪婪解码 **`100%` 文本完全一致**（`zh_math: True`, `py_code: True`）；官方采样（`temp=1.0, top_p=0.95, top_k=20`）正常 `finish=stop`，无乱码/无重复/无报错。
- **并发纯 Decode 稳态对照**（共享前缀 `512` tok，单次试验 `n=1`，全部 `shared_net_delta = 0.0 MiB`，Dedicated 增量 `+10 ~ +30 MiB`）：
  - **`2K np=1`**: `195.08 → 200.28` (**`+2.7%`**) | **`2K np=4`**: `449.49 → 459.81` (**`+2.3%`**) | **`2K np=8`**: `555.62 → 587.92` (**`+5.8%`**) | **`2K np=16`**: `752.85 →` **`815.61 tok/s`** (**`+8.3%`**, 墙钟 `753.01`, 吃回 **`24.9%`** 服务层差距)
  - **`4K np=1`**: `192.44 → 197.80` (**`+2.8%`**) | **`4K np=4`**: `449.53 → 442.87` (`-1.5%`, 单次波动) | **`4K np=8`**: `535.04 → 581.24` (**`+8.6%`**) | **`4K np=16`**: `717.99 →` **`796.12 tok/s`** (**`+10.9%`**, 墙钟 `721.53`)
  - *注：高并发收益归因于 **`-bs --threads-http 16` 组合**（`np=1` 的 `+2.7% / +2.8%` 验证了 `-bs` 本身的直接贡献）。*

## 2. Round B：`gpqa_diamond` / `logi_qa` `16K` 无截断补测 + 资产快检（`neon APPROVE`）
- **配置**：`Q4_K_M`, `-ngl 99 -fa on -c 81920 -np 4 -ctk f16 -ctv f16 -b 2048 -ub 512 -bs --threads-http 16`（显存 **`5,353 MiB`**，余量 **`+2,327 MiB`**）。
- **长程稳定性**：累计生成 **`426,535`** 个 `thinking=true` tokens，耗时 `18.0 min`，**零报错、零崩溃**，有效 4 路吞吐 **`394.9 tok/s`**（相比 R2 同题子集 `gpqa+logi_qa` 的 `348.3 tok/s` 快 **`+13.4%`**，且在 `2.5×` 上下文与 `3×` 长输出下达成）。
- **得分跃升**：
  - **`gpqa_diamond` (`n=20`)**：`5.00%` (`4096`, `95%` 截断) → **`40.00%`** (`16384`, `55%` 截断, **`+35.00 pp` / `8×`**；完成样本 `8/9 = 88.9%`)*
  - **`logi_qa` (`n=20`)**：`30.00%` (`4096`, `70%` 截断) → **`65.00%`** (`16384`, `30%` 截断, **`+35.00 pp` / `2.17×`**；完成样本 `13/14 = 92.9%`)*
  - *注：条件正确率存在难度选择偏差与小样本（`n=20`）波动；生产高难推理建议默认 `max_tokens=16384`。*
- **资产快检**：`Ling-3.0-tiny IQ4_NL/KS` = **`ASSET_MISSING`**；`D:\ik-llama\build\bin\llama-server.exe` 启动退出码 `-1073741515` (`0xC0000135` / `BLOCKED_DLL_NOT_FOUND`)。

## 3. Round C：`switch-llm.ps1` 安全合入与环境状态
- **备份**：`D:\AI_Models\ling3_tiny_opt_bs_20261226\roundC\switch-llm.ps1.bak`
- **Diff**：仅向 `ValidateSet` 与 `$Map` 新增 4 个 profile（原 `gemma4-mtp` 等 9 个 profile 原样保留，见 `roundC/switch-llm.diff.txt`）：
  - `ling3-q4-128k` → `C:\Users\admin\Models\start-ling3-tiny-q4-128k.bat`（含 `-bs --threads-http 16`）
  - `ling3-q4-batch` → `C:\Users\admin\Models\start-ling3-tiny-q4-batch.bat`（`-c 32768 -np 8`, 含 `-bs --threads-http 16`）
  - `ling3-q8-32k` → `C:\Users\admin\Models\start-ling3-tiny-q8-32k.bat`（保守不加 `-bs`，`deep 4L -t 12 -tb 12`）
  - `ling3-q8-128k` → `C:\Users\admin\Models\start-ling3-tiny-q8-128k.bat`（保守不加 `-bs`，`deep 6L -t 12 -tb 12`）
- **验证**：PowerShell AST 解析 **`AST_PARSE_ERRORS=0`**；`switch-llm.ps1 -Profile status` 执行正常。
- **最终 GPU 状态**：所有测试进程已退出，GPU 空闲归零 **`58 MiB / 8,188 MiB`**（`7,899 MiB` 可用）。一键上线命令：
  ```powershell
  C:\Users\admin\Models\switch-llm.ps1 -Profile ling3-q4-128k
  ```
