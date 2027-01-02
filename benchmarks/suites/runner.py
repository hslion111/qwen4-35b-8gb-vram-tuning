"""Unified reusable single-lane streaming benchmark runner for complex (1M/domain) and simple (500K/domain) tiers."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

import suites_complex
import suites_simple

TIERS = {
    "complex": suites_complex,
    "simple": suites_simple,
}


def resolve_api_key(explicit_key: str | None) -> str:
    if explicit_key:
        return explicit_key
    env_key = os.environ.get("AIGW_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if env_key:
        return env_key
    magpie_providers = Path(r"C:\Users\admin\.config\magpie\providers.json")
    if magpie_providers.exists():
        data = json.loads(magpie_providers.read_text(encoding="utf-8"))
        for p in data.get("providers", []):
            if p.get("id") == "ai-gateway-laptop" and p.get("key"):
                return p["key"]
    raise RuntimeError("No API key found; pass --api-key or set AIGW_API_KEY")


def run_domain(name, endpoint, model, key, sys_msg, tasks, tools, target_tokens, nothink, tier_label):
    results = []
    total_tokens = 0
    errors = 0
    err_samples = []
    idx = 0
    t_suite_0 = time.perf_counter()

    while total_tokens < target_tokens:
        task = tasks[idx % len(tasks)]
        idx += 1
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": task["prompt"]},
            ],
            "max_tokens": task["max_tokens"],
            "temperature": 0.1,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if nothink:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        last_err = None
        for attempt in range(4):
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            )
            t0 = time.perf_counter()
            chunk_times = []
            content_parts = []
            reason_parts = []
            tc_acc = {}
            usage = {}
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    for raw_ln in resp:
                        ln = raw_ln.decode("utf-8", errors="replace").strip()
                        if not ln.startswith("data:"):
                            continue
                        payload = ln[5:].strip()
                        if payload == "[DONE]":
                            break
                        now = time.perf_counter()
                        ev = json.loads(payload)
                        if ev.get("usage"):
                            usage = ev["usage"]
                        choices = ev.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        has_token = False
                        if delta.get("content"):
                            content_parts.append(delta["content"])
                            has_token = True
                        if delta.get("reasoning_content"):
                            reason_parts.append(delta["reasoning_content"])
                            has_token = True
                        if delta.get("tool_calls"):
                            has_token = True
                            for tc in delta["tool_calls"]:
                                ti = tc.get("index", 0)
                                cur = tc_acc.setdefault(ti, {"name": "", "arguments": ""})
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    cur["name"] += fn["name"]
                                if fn.get("arguments"):
                                    cur["arguments"] += fn["arguments"]
                        if has_token:
                            chunk_times.append(now)
                last_err = None
                break
            except Exception as e:
                last_err = e
                if attempt < 3:
                    time.sleep(5.0 * (attempt + 1))

        if last_err is not None:
            errors += 1
            if len(err_samples) < 5:
                err_samples.append(f"{task['id']}: {last_err}")
            if errors >= 5:
                break
            continue

        t_end = time.perf_counter()
        full_text = "".join(content_parts) or "".join(reason_parts)
        tool_calls = [tc_acc[k] for k in sorted(tc_acc.keys())]
        passed, detail = task["grade"](full_text, tool_calls)

        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        tt = int(usage.get("total_tokens") or (pt + ct))
        cd = int(((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)
        ttft_s = (chunk_times[0] - t0) if chunk_times else (t_end - t0)
        decode_s = (t_end - chunk_times[0]) if chunk_times else 0.0
        dts_ms = [(chunk_times[j] - chunk_times[j - 1]) * 1000.0 for j in range(1, len(chunk_times))]
        total_tokens += tt
        results.append({
            "task_id": task["id"],
            "passed": passed,
            "detail": detail[:120],
            "pt": pt,
            "ct": ct,
            "tt": tt,
            "cd": cd,
            "total_s": t_end - t0,
            "ttft_s": ttft_s,
            "decode_tps": (ct / decode_s) if decode_s > 0 and ct > 0 else 0.0,
            "e2e_tps": (ct / (t_end - t0)) if (t_end - t0) > 0 and ct > 0 else 0.0,
            "dts_ms": dts_ms,
        })
        time.sleep(0.35)

    elapsed = time.perf_counter() - t_suite_0
    all_dts = sorted([x for r in results for x in r["dts_ms"]])
    dec_tps = [r["decode_tps"] for r in results if r["decode_tps"] > 0]
    e2e_tps = [r["e2e_tps"] for r in results if r["e2e_tps"] > 0]
    ttfts = sorted([r["ttft_s"] for r in results])
    pt_sum = sum(r["pt"] for r in results)
    ct_sum = sum(r["ct"] for r in results)
    cd_sum = sum(r["cd"] for r in results)
    pass_cnt = sum(1 for r in results if r["passed"])
    n_res = len(results)
    mean_dt = statistics.mean(all_dts) if all_dts else 0.0
    std_dt = statistics.stdev(all_dts) if len(all_dts) > 1 else 0.0
    return {
        "tier": tier_label,
        "domain": name,
        "requests": n_res,
        "errors": errors,
        "error_samples": err_samples,
        "elapsed_s": round(elapsed, 2),
        "total_tokens": total_tokens,
        "prompt_tokens": pt_sum,
        "completion_tokens": ct_sum,
        "cached_tokens": cd_sum,
        "cache_hit_pct": round(cd_sum / pt_sum * 100.0, 2) if pt_sum else 0.0,
        "total_tok_s": round(total_tokens / elapsed, 1) if elapsed > 0 else 0.0,
        "total_tok_per_hr": round(total_tokens / elapsed * 3600) if elapsed > 0 else 0,
        "decode_tps": {
            "mean": round(statistics.mean(dec_tps), 2) if dec_tps else 0.0,
            "max": round(max(dec_tps), 2) if dec_tps else 0.0,
            "min": round(min(dec_tps), 2) if dec_tps else 0.0,
        },
        "e2e_tps_mean": round(statistics.mean(e2e_tps), 2) if e2e_tps else 0.0,
        "ttft_s": {
            "min": round(min(ttfts), 3) if ttfts else None,
            "p50": round(ttfts[len(ttfts) // 2], 3) if ttfts else None,
            "max": round(max(ttfts), 3) if ttfts else None,
        },
        "smoothness_dt_ms": {
            "samples": len(all_dts),
            "p50": round(all_dts[len(all_dts) // 2], 2) if all_dts else None,
            "mean": round(mean_dt, 2),
            "cov": round(std_dt / mean_dt, 3) if mean_dt > 0 else 0.0,
            "p95": round(all_dts[int(0.95 * (len(all_dts) - 1))], 2) if all_dts else None,
            "max": round(max(all_dts), 2) if all_dts else None,
        },
        "quality_score": {
            "passed": pass_cnt,
            "total": n_res,
            "score_pct": round(pass_cnt / n_res * 100.0, 1) if n_res else 0.0,
            "failed_samples": [f"{r['task_id']}: {r['detail']}" for r in results if not r["passed"]][:5],
        },
    }


def self_test() -> None:
    """Validate prompt structure and task count across both complex and simple suites offline."""
    for tier_name, mod in TIERS.items():
        for dom, builder in mod.BUILDERS.items():
            sys_msg, tasks, tools = builder(ctx_limit=32768)
            assert len(tasks) == 26, f"{tier_name}/{dom} expected 26 tasks, got {len(tasks)}"
            assert len(sys_msg) > 1000, f"{tier_name}/{dom} sys_msg unexpectedly short"
            if dom == "agent":
                assert tools and len(tools) >= 3
            else:
                assert tools is None
            for t in tasks:
                assert callable(t["grade"]) and t["max_tokens"] > 0
    print("SELF_TEST OK: 2 tiers x 4 domains x 26 tasks = 208 tasks validated")


def main():
    ap = argparse.ArgumentParser(description="Reusable 4-domain LLM streaming & quality benchmark")
    ap.add_argument("--tier", choices=sorted(TIERS.keys()), default="simple")
    ap.add_argument("--endpoint", default="http://<TAILSCALE_HOST_A>:3020/v1/chat/completions")
    ap.add_argument("--api-key", default=None, help="Bearer token (falls back to AIGW_API_KEY env or Magpie providers.json)")
    ap.add_argument("--model", default="swift-1.5-Qwen3.8-flash-Next")
    ap.add_argument("--target-tokens", type=int, default=0, help="0 = tier default (simple=500000, complex=1000000)")
    ap.add_argument("--domains", default="math,text,coding,agent")
    ap.add_argument("--ctx-limit", type=int, default=32768)
    ap.add_argument("--think", action="store_true", help="Do not pass enable_thinking=False")
    ap.add_argument("--out-json", default=None, help="Optional file path to save final JSON report")
    ap.add_argument("--self-test", action="store_true", help="Validate all 208 tasks offline without sending requests")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return

    tier_mod = TIERS[args.tier]
    target_tokens = args.target_tokens if args.target_tokens > 0 else tier_mod.DEFAULT_TARGET_TOKENS
    key = resolve_api_key(args.api_key)

    main_db = Path(r"D:\shared\ai-gateway\deploy\run\ai-gateway.db")
    hub_db = Path(r"D:\shared\agent-hub\data\agent_hub.db")
    before_main = before_hub = 0
    if main_db.exists():
        c = sqlite3.connect(f"file:{main_db.as_posix()}?mode=ro", uri=True)
        before_main = c.execute("SELECT MAX(id) FROM logs").fetchone()[0] or 0
        c.close()
    if hub_db.exists():
        c = sqlite3.connect(f"file:{hub_db.as_posix()}?mode=ro", uri=True)
        before_hub = c.execute("SELECT MAX(id) FROM usage_record").fetchone()[0] or 0
        c.close()

    reports = []
    for dom in [d.strip() for d in args.domains.split(",") if d.strip()]:
        sys_msg, tasks, tools = tier_mod.BUILDERS[dom](ctx_limit=args.ctx_limit)
        rep = run_domain(dom, args.endpoint, args.model, key, sys_msg, tasks, tools, target_tokens, not args.think, args.tier)
        reports.append(rep)
        print(f"=== FINISHED {args.tier}/{dom} ===", flush=True)
        print(json.dumps(rep, ensure_ascii=False, indent=2), flush=True)

    if args.out_json:
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Saved report -> {out_p}", flush=True)

    time.sleep(8.0)
    delta = {}
    if main_db.exists():
        c = sqlite3.connect(f"file:{main_db.as_posix()}?mode=ro", uri=True)
        delta["main"] = c.execute("SELECT COUNT(*), COALESCE(SUM(prompt_tokens),0), COALESCE(SUM(completion_tokens),0), COALESCE(SUM(quota),0) FROM logs WHERE id > ?", (before_main,)).fetchone()
        c.close()
    if hub_db.exists():
        c = sqlite3.connect(f"file:{hub_db.as_posix()}?mode=ro", uri=True)
        delta["hub"] = c.execute("SELECT COUNT(*), COALESCE(SUM(prompt_tokens),0), COALESCE(SUM(completion_tokens),0), COALESCE(SUM(cached_tokens),0) FROM usage_record WHERE id > ?", (before_hub,)).fetchone()
        c.close()
    print("=== DB_DELTA ===", json.dumps(delta), flush=True)


if __name__ == "__main__":
    main()
