# Reusable Four-Domain LLM Streaming & Quality Benchmarks

Two complete, deterministic benchmark tiers stored locally for repeat model comparisons across **Math**, **Text**, **Coding**, and **Agent**:

| Tier | File | Default per Domain | Total (4 Domains) | Typical Context / Req | Difficulty |
|---|---|---:|---:|---:|---|
| `complex` | `suites_complex.py` | 1,000,000 tok | 4,000,000 tok | ~26K-45K (`--ctx-limit 32768` shrinks `math`/`text` to ~27K) | Competition math, 88-page JSON/3-line extraction, algorithmic coding, 5-tool SRE calls |
| `simple` | `suites_simple.py` | 500,000 tok | 2,000,000 tok | ~12K-15K | 1-step arithmetic/linear math, 44-section 2-line/JSON extraction, foundational Python helpers, 3-tool explicit SRE calls |

## Quick Usage

Verify all 208 tasks offline:
```powershell
python D:\shared\ai-gateway\scripts\bench\runner.py --self-test
```

Run the **Simple** 4 × 500K suite (2M total):
```powershell
python -u D:\shared\ai-gateway\scripts\bench\runner.py `
  --tier simple `
  --model qwen3.5-9b `
  --endpoint http://<TAILSCALE_HOST_A>:3020/v1/chat/completions `
  --out-json D:\shared\ai-gateway\scripts\bench\last-simple.log
```

Run the **Complex** 4 × 1M suite (4M total, 32K ctx compatible):
```powershell
python -u D:\shared\ai-gateway\scripts\bench\runner.py `
  --tier complex `
  --ctx-limit 32768 `
  --model swift-1.5-Qwen3.8-flash-Next `
  --endpoint http://127.0.0.1:8788/v1/chat/completions `
  --api-key sk-hub-laptop
```
