"""Public coding benchmark runner supporting HumanEval (164) and Sanitized-MBPP (427)."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from pathlib import Path

from suites_common import extract_code

BENCH_DIR = Path(__file__).resolve().parent
DATA_DIR = BENCH_DIR / "datasets"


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


def load_humaneval(limit: int = 0) -> list[dict]:
    rows = [json.loads(ln) for ln in (DATA_DIR / "HumanEval.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    if limit > 0:
        rows = rows[:limit]
    items = []
    for r in rows:
        check_src = r["test"] + f"\ncheck({r['entry_point']})\n"
        items.append({
            "id": r["task_id"],
            "entry_point": r["entry_point"],
            "raw_prompt": r["prompt"],
            "user_prompt": (
                "Complete the following Python 3 function cleanly. Output ONLY a single ```python code block "
                "containing imports and the complete function implementation, no prose.\n\n"
                + r["prompt"]
            ),
            "canonical_program": r["prompt"] + r["canonical_solution"],
            "check_code": check_src,
        })
    return items


def load_mbpp(limit: int = 0) -> list[dict]:
    rows = json.loads((DATA_DIR / "sanitized-mbpp.json").read_text(encoding="utf-8"))
    if limit > 0:
        rows = rows[:limit]
    items = []
    for r in rows:
        imports = "\n".join(r.get("test_imports") or [])
        tests = "\n".join(r["test_list"])
        first_assert = r["test_list"][0] if r.get("test_list") else ""
        items.append({
            "id": f"MBPP/{r['task_id']}",
            "entry_point": None,
            "raw_prompt": r["prompt"],
            "user_prompt": (
                f"{r['prompt']}\nReference test example: `{first_assert}`\n"
                "Output ONLY a single ```python code block with the complete function, no prose."
            ),
            "canonical_program": (imports + "\n" + r["code"]).strip(),
            "check_code": (imports + "\n" + tests).strip(),
        })
    return items


def run_python_check(program: str, check_code: str, timeout_s: float = 4.0) -> tuple[bool, str, str]:
    """Execute candidate program + unit tests in isolated subprocess with timeout."""
    full_src = program.rstrip() + "\n\n" + check_code.rstrip() + "\n"
    fd, tmp_path = tempfile.mkstemp(prefix="eval_", suffix=".py")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(full_src)
        proc = subprocess.run(
            [sys.executable, "-I", tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        if proc.returncode == 0:
            return True, "PASS", "ok"
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        last_line = err[-1] if err else f"exit={proc.returncode}"
        if "IndentationError" in last_line or any("IndentationError" in ln for ln in err):
            cat = "IndentationError"
        elif "SyntaxError" in last_line or any("SyntaxError" in ln for ln in err):
            cat = "SyntaxError"
        elif "AssertionError" in last_line or any("AssertionError" in ln for ln in err):
            cat = "AssertionError"
        else:
            cat = last_line.split(":", 1)[0].strip() or "RuntimeError"
        return False, cat, last_line[:160]
    except subprocess.TimeoutExpired:
        return False, "TimeoutError", f"timed out after {timeout_s}s"
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def assemble_candidate(item: dict, reply: str) -> str:
    code = extract_code(reply)
    ep = item.get("entry_point")
    if ep and f"def {ep}" not in code:
        # Model returned function body only; attach prompt header cleanly
        return item["raw_prompt"].rstrip("\n") + "\n" + code
    return code


def self_test() -> None:
    he = load_humaneval()
    assert len(he) == 164
    for item in he:
        ok, cat, det = run_python_check(item["canonical_program"], item["check_code"])
        assert ok, f"{item['id']} failed canonical check: {cat} {det}"
    print(f"SELF_TEST OK: HumanEval canonical solutions {len(he)}/{len(he)} PASS")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run HumanEval or MBPP coding benchmark via OpenAI SSE endpoint")
    ap.add_argument("--dataset", choices=["humaneval", "mbpp"], default="humaneval")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--endpoint", default="http://<TAILSCALE_HOST_A>:3020/v1/chat/completions")
    ap.add_argument("--api-key", default=None)
    ap.add_argument("--model", default="qwen 3.5 9b Distillation deepseek v4 pro")
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--think", action="store_true")
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return

    items = load_humaneval(args.limit) if args.dataset == "humaneval" else load_mbpp(args.limit)
    key = resolve_api_key(args.api_key)

    results = []
    errors = 0
    cats = Counter()
    t_all = time.perf_counter()

    for idx, item in enumerate(items, 1):
        body = {
            "model": args.model,
            "messages": [
                {"role": "system", "content": "You are an expert Python 3 programmer. Follow PEP8 4-space indentation strictly."},
                {"role": "user", "content": item["user_prompt"]},
            ],
            "max_tokens": args.max_tokens,
            "temperature": 0.1,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if not args.think:
            body["chat_template_kwargs"] = {"enable_thinking": False}

        last_err = None
        for attempt in range(4):
            req = urllib.request.Request(
                args.endpoint,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            )
            t0 = time.perf_counter()
            chunks_t = []
            c_parts, r_parts = [], []
            usage = {}
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    for raw in resp:
                        ln = raw.decode("utf-8", errors="replace").strip()
                        if not ln.startswith("data:"):
                            continue
                        pl = ln[5:].strip()
                        if pl == "[DONE]":
                            break
                        now = time.perf_counter()
                        ev = json.loads(pl)
                        if ev.get("usage"):
                            usage = ev["usage"]
                        ch = ev.get("choices") or []
                        if not ch:
                            continue
                        d = ch[0].get("delta") or {}
                        if d.get("content"):
                            c_parts.append(d["content"])
                            chunks_t.append(now)
                        elif d.get("reasoning_content"):
                            r_parts.append(d["reasoning_content"])
                            chunks_t.append(now)
                last_err = None
                break
            except Exception as e:
                last_err = e
                if attempt < 3:
                    time.sleep(3.0 * (attempt + 1))

        if last_err is not None:
            errors += 1
            cats["HTTPError"] += 1
            results.append({"id": item["id"], "passed": False, "cat": "HTTPError", "detail": str(last_err)[:160], "pt": 0, "ct": 0, "ttft_s": 0.0, "decode_tps": 0.0, "dts_ms": []})
            continue

        t1 = time.perf_counter()
        reply = "".join(c_parts) or "".join(r_parts)
        prog = assemble_candidate(item, reply)
        ok, cat, det = run_python_check(prog, item["check_code"])
        cats[cat] += 1

        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        ttft = (chunks_t[0] - t0) if chunks_t else (t1 - t0)
        dec_s = (t1 - chunks_t[0]) if chunks_t else 0.0
        dts = [(chunks_t[j] - chunks_t[j - 1]) * 1000.0 for j in range(1, len(chunks_t))]
        results.append({
            "id": item["id"], "passed": ok, "cat": cat, "detail": det,
            "pt": pt, "ct": ct, "ttft_s": ttft,
            "decode_tps": (ct / dec_s) if dec_s > 0 and ct > 0 else 0.0,
            "dts_ms": dts,
        })
        if idx % 20 == 0 or idx == len(items):
            p_now = sum(1 for r in results if r["passed"])
            print(f"[{idx}/{len(items)}] pass={p_now}/{idx} ({p_now/idx*100:.1f}%) cats={dict(cats)}", flush=True)
        time.sleep(0.15)

    elapsed = time.perf_counter() - t_all
    all_dts = sorted([x for r in results for x in r["dts_ms"]])
    dec_list = [r["decode_tps"] for r in results if r["decode_tps"] > 0]
    ttfts = sorted([r["ttft_s"] for r in results if r["ttft_s"] > 0])
    passed_cnt = sum(1 for r in results if r["passed"])
    mean_dt = statistics.mean(all_dts) if all_dts else 0.0
    std_dt = statistics.stdev(all_dts) if len(all_dts) > 1 else 0.0
    summary = {
        "dataset": args.dataset,
        "model": args.model,
        "tasks": len(items),
        "http_errors": errors,
        "passed": passed_cnt,
        "pass_at_1_pct": round(passed_cnt / len(items) * 100.0, 2) if items else 0.0,
        "failure_taxonomy": dict(cats),
        "elapsed_s": round(elapsed, 2),
        "prompt_tokens": sum(r["pt"] for r in results),
        "completion_tokens": sum(r["ct"] for r in results),
        "decode_tps_mean": round(statistics.mean(dec_list), 2) if dec_list else 0.0,
        "ttft_p50_s": round(ttfts[len(ttfts) // 2], 3) if ttfts else None,
        "smoothness_dt_ms": {
            "samples": len(all_dts),
            "p50": round(all_dts[len(all_dts) // 2], 2) if all_dts else None,
            "mean": round(mean_dt, 2),
            "cov": round(std_dt / mean_dt, 3) if mean_dt > 0 else 0.0,
            "max": round(max(all_dts), 2) if all_dts else None,
        },
        "sample_failures": [
            f"{r['id']} [{r['cat']}]: {r['detail']}" for r in results if not r["passed"]
        ][:10],
    }
    print("=== FINISHED PUBLIC CODING ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    if args.out_json:
        p = Path(args.out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
