# Qwen4-35B-A3B-UD-IQ4_XS 1M+ Tokens 任务与速度测试报告

- **测试设备**：`LAPTOP-RPIU25OE`（`laptop-rpiu25oe-1`）
- **硬件规格**：NVIDIA GeForce RTX 4060 Laptop GPU（8,188 MiB VRAM）、AMD Ryzen 9 7945HX（AVX-512）、63.21 GiB 系统内存
- **测试时间**：2026-12-08
- **原始测试日志（笔记本端）**：`D:\AI_Models\qwen4_1m_bench.csv`

---

## 1. 运行配置（最优配置）

测试沿用笔记本上既有的最优启动脚本 `D:\AI_Models\start-qwen4-35b-a3b-iq4xs.bat`（`llama-server.exe` 构建版本 `b13045-330e9e899`，监听 `http://127.0.0.1:8080`）：

```bat
"D:\llama.cpp\llama-server.exe" ^
  -m "D:\AI_Models\Qwen4-35B-A3B-Uncensored-IQ4_XS\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf" ^
  --ctx-size 32768 -np 1 -fa on -ngl all -ub 2048 -ncmoe 32 --load-mode none ^
  -t 16 -tb 16 -C 0x55555555 -Cb 0x55555555 --cpu-strict 1 --prio 2 --poll 100 ^
  -ctk q4_0 -ctv q4_0 ^
  --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-ubatch 256 ^
  --port 8080 --host 127.0.0.1
```

---

## 2. 不同上下文长度的基准参考

在正式 1M Tokens 压测前，对同一实例进行了三组单次请求基准测试：

| 测试场景 | Prompt Tokens | 缓存命中 | 生成 Tokens | 预填充速度 (pp) | 生成速度 (tg) | MTP 接受率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 短文本生成 | 31 | 0 | 128 | 37.60 tok/s | 42.68 tok/s | 63/126 (50.0%) |
| ~3.7K 上下文摘要 | 3,659 | 13 | 32 | 1,235.62 tok/s | 58.83 tok/s | 20/22 (90.9%) |
| ~32K 满窗单轮 | 32,385 | 0 | 64 | 1,074.94 tok/s | 46.93 tok/s | 38/49 (77.6%) |

---

## 3. 1M+ Tokens 连续任务压测结果

在保持 `--ctx-size 32768` 不变的前提下，连续发送 **32 轮** 独立遥测日志分析请求（每轮约 31.9K prompt tokens、`max_tokens=64`、`temperature=0`，并强制 `cache_prompt=false` 以确保所有轮次均进行全量预填充而不复用 KV 缓存）。

### 核心汇总指标

| 指标 | 实测结果 |
| :--- | :--- |
| **总请求轮数** | 32 轮 |
| **总 Prompt Tokens** | 1,021,469 |
| **总生成 Tokens** | 1,425 |
| **总处理 Tokens** | **1,022,894** |
| **KV 缓存命中 Tokens** | 0（100% 全量实算） |
| **总耗时（Wall Time）** | **967.32 秒（16.12 分钟）** |
| **平均 Prompt 预填充速度（pp）** | **1,098.27 tok/s**（最低 `1,088.86`，最高 `1,101.96 tok/s`） |
| **平均生成速度（tg，~32K 上下文）** | **43.61 tok/s**（最低 `37.53`，最高 `48.40 tok/s`） |
| **端到端总吞吐量** | **1,057.45 tok/s** |
| **MTP 投机采样总接受率** | **784 / 1,215（64.5%）** |
| **测试后 GPU 状态** | 温度 `56.48 °C`、功耗 `5.08 W`（空闲）、显存 `7,770 / 8,188 MiB` |

---

## 4. 结论与备注

1. **长时稳定性良好**：连续运行 16.12 分钟处理 102 万余 tokens 期间，32 轮预填充速度稳定维持在 `1,088.86 ~ 1,101.96 tok/s` 区间，未出现显著热降频或性能衰退；~32K 满上下文下配合 MTP 仍保持约 `43.6 tok/s` 的生成速度。
2. **思考输出截断说明**：第 16 轮植入的异常日志（`status=CRITICAL code=ERR_9912`）因模型默认开启 `<think>` 推理且单轮 `max_tokens=64` 消耗在推理阶段，导致 `content` 字段为空即达到长度上限；正常轮次（输出 `NOMINAL`）均在 30～49 tokens 内完成。
