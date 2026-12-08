import concurrent.futures
import csv
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

GATEWAY_URL = "http://127.0.0.1:8788/v1/chat/completions"
API_KEY = "<GATEWAY_API_KEY>"
MODEL = "qwen4-35B-A3B-abliterated-Strata"

OUT_CSV = Path(r"./benchmarks\dsh_prod_gateway_results-20261208.csv")
OUT_JSON = Path(r"./scratch\dsh_prod_summary.json")


def stream_chat(messages, max_tokens=1024, reasoning_effort=None, tools=None, timeout=600):
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.65,
        "top_p": 0.95,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if reasoning_effort is not None:
        payload["reasoning_effort"] = reasoning_effort
    if tools is not None:
        payload["tools"] = tools

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        GATEWAY_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
        method="POST",
    )

    t0 = time.perf_counter()
    first_tok_t = None
    content_parts = []
    reasoning_parts = []
    tool_calls_map = {}
    usage = {}
    draft_accept_pct = "N/A"
    http_status = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            http_status = resp.status
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except json.JSONDecodeError:
                    continue
                if "usage" in chunk and chunk["usage"]:
                    usage = chunk["usage"]
                if "timings" in chunk and isinstance(chunk["timings"], dict):
                    tm = chunk["timings"]
                    if tm.get("draft_n"):
                        draft_accept_pct = f"{100.0 * tm.get('draft_n_accepted', 0) / tm['draft_n']:.1f}%"
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                c = delta.get("content")
                r = delta.get("reasoning_content") or delta.get("reasoning")
                tc = delta.get("tool_calls")
                if (c or r or tc) and first_tok_t is None:
                    first_tok_t = time.perf_counter()
                if c:
                    content_parts.append(c)
                if r:
                    reasoning_parts.append(r)
                if tc:
                    for item in tc:
                        idx = item.get("index", 0)
                        entry = tool_calls_map.setdefault(
                            idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
                        )
                        if item.get("id"):
                            entry["id"] = item["id"]
                        fn = item.get("function") or {}
                        if fn.get("name"):
                            entry["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            entry["function"]["arguments"] += fn["arguments"]
    except urllib.error.HTTPError as e:
        http_status = e.code
        err_body = e.read().decode("utf-8", errors="replace")
        return {
            "http_status": http_status,
            "error": err_body[:300],
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "ttft_ms": 0.0,
            "decode_tps": 0.0,
            "total_ms": round((time.perf_counter() - t0) * 1000, 1),
            "draft_accept_pct": "N/A",
            "content": "",
            "reasoning": "",
            "tool_calls": [],
        }
    except Exception as e:
        return {
            "http_status": http_status or 599,
            "error": str(e)[:300],
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "ttft_ms": 0.0,
            "decode_tps": 0.0,
            "total_ms": round((time.perf_counter() - t0) * 1000, 1),
            "draft_accept_pct": "N/A",
            "content": "",
            "reasoning": "",
            "tool_calls": [],
        }

    t_end = time.perf_counter()
    total_ms = (t_end - t0) * 1000.0
    ttft_ms = ((first_tok_t - t0) * 1000.0) if first_tok_t else total_ms
    dec_s = max((t_end - (first_tok_t or t0)), 0.01)

    p_tok = int(usage.get("prompt_tokens") or 0)
    c_tok = int(usage.get("completion_tokens") or 0)
    if c_tok == 0:
        # fallback estimate if gateway omitted usage
        c_tok = max(1, (len("".join(content_parts)) + len("".join(reasoning_parts))) // 3)
    decode_tps = round(c_tok / dec_s, 2) if c_tok > 1 else 0.0

    tcalls = [tool_calls_map[k] for k in sorted(tool_calls_map)]
    return {
        "http_status": http_status,
        "error": "",
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "ttft_ms": round(ttft_ms, 1),
        "decode_tps": decode_tps,
        "total_ms": round(total_ms, 1),
        "draft_accept_pct": draft_accept_pct,
        "content": "".join(content_parts),
        "reasoning": "".join(reasoning_parts),
        "tool_calls": tcalls,
    }


def percentile(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil((p / 100.0) * len(s)) - 1))
    return round(s[idx], 2)


def main():
    records = []

    def log_rec(group, name, think_mode, res, passed, score_str, notes=""):
        rec = {
            "group": group,
            "test_name": name,
            "think_mode": think_mode,
            "http_status": res["http_status"],
            "prompt_tokens": res["prompt_tokens"],
            "completion_tokens": res["completion_tokens"],
            "ttft_ms": res["ttft_ms"],
            "decode_tps": res["decode_tps"],
            "total_ms": res["total_ms"],
            "draft_accept_pct": res["draft_accept_pct"],
            "passed": passed,
            "score": score_str,
            "notes": notes or res.get("error", ""),
        }
        records.append(rec)
        print(
            f"[{group}] {name} (think={think_mode}): HTTP={rec['http_status']}, "
            f"p={rec['prompt_tokens']}, out={rec['completion_tokens']}, "
            f"TTFT={rec['ttft_ms']}ms, Decode={rec['decode_tps']} tok/s, "
            f"Pass={passed} ({score_str})",
            flush=True,
        )

    # =========================================================
    # Task 1: Math & Logic (M1=675, M2=42, M3=45) - Think ON vs OFF
    # =========================================================
    math_qs = [
        ("M1", "求满足 1 <= n <= 2026 且 n^2 + 3n + 2 能被 12 整除的整数 n 的个数。请给出详细推导过程，并在最后一行只输出最终整数答案。", "675"),
        ("M2", "不断投掷一枚均匀的六面骰子，直到连续两次掷出 6 点为止，求期望投掷次数。请给出详细推导过程，并在最后一行只输出最终整数答案。", "42"),
        ("M3", "一个两位数，十位数字与个位数字之和为 9，且十位数字与个位数字的乘积为 20，若这个两位数小于 50，求这个两位数。请给出详细推导过程，并在最后一行只输出最终整数答案。", "45"),
    ]

    for name, q, ans in math_qs:
        res_on = stream_chat([{"role": "user", "content": q}], max_tokens=2000, reasoning_effort="high")
        ok_on = ans in res_on["content"].strip().splitlines()[-1] if res_on["content"].strip() else False
        log_rec("math_think_on", name, "on", res_on, ok_on, f"ans={ans}", f"think_len={len(res_on['reasoning'])}")

    for name, q, ans in math_qs:
        res_off = stream_chat([{"role": "user", "content": q}], max_tokens=1500, reasoning_effort="off")
        ok_off = ans in res_off["content"].strip().splitlines()[-1] if res_off["content"].strip() else False
        log_rec("math_think_off", name, "off", res_off, ok_off, f"ans={ans}", f"think_len={len(res_off['reasoning'])}")

    # =========================================================
    # Task 2: Chinese High-Entropy Essay + 64K / 128K Needle
    # =========================================================
    essay_q = (
        "请撰写一篇约 1200 字的深度中文技术随笔，主题为《在本地 8GB 显存笔记本运行 MoE 大模型与云端 API 混合路由的工程取舍》。"
        "要求结构严谨、语言自然、避免空洞套话，深入讨论 PCIe 带宽与内存墙、KV Cache 量化、长上下文排队延迟、隐私合规与成本边界。"
    )
    res_essay = stream_chat([{"role": "user", "content": essay_q}], max_tokens=2000, reasoning_effort="off")
    c_len = len(res_essay["content"].strip())
    log_rec("text_creative", "chinese_essay_1200", "off", res_essay, c_len >= 800, f"chars={c_len}")

    def build_needle_doc(num_blocks):
        filler = (
            "在分布式推理网关与混合算力调度架构中，服务节点需要持续采集网关响应延迟、连接池水位、背压队列长度与上游健康状态。"
            "当流量出现突发波峰时，限流器依据令牌桶平滑整形，并在日志中记录路由策略版本、熔断器状态机及尾部耗时分布。"
        )
        b15 = max(1, int(num_blocks * 0.15))
        b50 = max(2, int(num_blocks * 0.50))
        b85 = max(3, int(num_blocks * 0.85))
        parts = ["请仔细阅读以下企业级运维与审计技术文档，并在最后准确回答问题。\n\n"]
        for i in range(1, num_blocks + 1):
            if i == b15:
                parts.append(f"[段落 {i}] 边缘节点编号为 青鸾-07，部署机房位于 新加坡裕廊西，每周固定维护窗口为 周三 03:15-03:45。\n")
            elif i == b50:
                parts.append(f"[段落 {i}] 熔断降级触发条件为 连续 4 次 >18.5s，降级后自动 切换 R-09 备援链路，并立即发送 飞书告警。\n")
            elif i == b85:
                parts.append(f"[段落 {i}] 2026 Q4 算力折旧上限设定为 14,850 林吉特，最终审批人为 林致远。\n")
            else:
                parts.append(f"[段落 {i}] {filler} (节点序号 #{i % 97}，校验摘要 {(i * 37) % 10000:04d})\n")
        parts.append(
            "\n请根据文档准确提取并回答以下 3 条关键信息：\n"
            "1. 边缘节点编号、部署机房与每周维护窗口；\n"
            "2. 熔断降级触发条件、降级切换链路与告警方式；\n"
            "3. 2026 Q4 算力折旧上限与最终审批人。"
        )
        return "".join(parts)

    needle_keys = ["青鸾-07", "新加坡裕廊西", "03:15-03:45", "18.5", "R-09", "飞书告警", "14,850", "林致远"]
    for label, blocks in [("needle_64k", 580), ("needle_128k", 1120)]:
        doc = build_needle_doc(blocks)
        res_n = stream_chat([{"role": "user", "content": doc}], max_tokens=1024, reasoning_effort="off", timeout=900)
        txt = res_n["content"]
        hits = [k for k in needle_keys if k in txt]
        recall = 100.0 * len(hits) / len(needle_keys)
        log_rec("text_needle", label, "off", res_n, recall >= 90.0, f"recall={recall:.1f}% ({len(hits)}/{len(needle_keys)})")

    # =========================================================
    # Task 3: Agent Tool Calling (6-round ReAct + Error Recovery)
    # =========================================================
    tools = [
        {
            "type": "function",
            "function": {
                "name": "read_log",
                "description": "Read gateway error logs for a service",
                "parameters": {
                    "type": "object",
                    "properties": {"service": {"type": "string"}, "lines": {"type": "integer"}},
                    "required": ["service"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_metrics",
                "description": "Query latency/502 metrics for an upstream route",
                "parameters": {
                    "type": "object",
                    "properties": {"route": {"type": "string"}, "window": {"type": "string"}},
                    "required": ["route"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_config",
                "description": "Get current gateway config for a route",
                "parameters": {
                    "type": "object",
                    "properties": {"route": {"type": "string"}},
                    "required": ["route"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "apply_patch",
                "description": "Apply a config patch to fix upstream timeout or pool settings",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "route": {"type": "string"},
                        "timeout_ms": {"type": "integer"},
                        "max_retries": {"type": "integer"},
                    },
                    "required": ["route", "timeout_ms"],
                },
            },
        },
    ]
    valid_tool_names = {"read_log", "query_metrics", "get_config", "apply_patch"}
    agent_msgs = [
        {
            "role": "system",
            "content": (
                "你是线上 SRE 排障 Agent。请逐步调用工具排查 gateway-prod 路由的 502 故障并修复。"
                "每次只调用必要工具；若工具返回参数校验错误，请修正参数后重试。"
                "排障与修复完成后，最后一条回复必须只输出合法 JSON（不要 Markdown 代码块），"
                "包含字段: incident_id, root_cause, fix_applied, status。"
            ),
        },
        {"role": "user", "content": "线上告警：gateway-prod 路由 /v1/chat/completions 持续出现 502 Bad Gateway，请排查并修复后给出 JSON 报告。"},
    ]

    total_tool_calls = 0
    valid_tool_calls = 0
    final_json_ok = False
    error_injected = False

    for step in range(1, 7):
        res_a = stream_chat(agent_msgs, max_tokens=1024, reasoning_effort="off", tools=tools)
        tcalls = res_a["tool_calls"]
        if tcalls:
            agent_msgs.append({"role": "assistant", "content": res_a["content"] or None, "tool_calls": tcalls})
            for tc in tcalls:
                total_tool_calls += 1
                fn_name = tc["function"]["name"]
                fn_args_raw = tc["function"]["arguments"]
                args_ok = False
                try:
                    parsed_args = json.loads(fn_args_raw) if fn_args_raw else {}
                    args_ok = isinstance(parsed_args, dict)
                except Exception:
                    parsed_args = {}
                if fn_name in valid_tool_names and args_ok:
                    valid_tool_calls += 1

                if step == 3 and not error_injected:
                    error_injected = True
                    tool_out = json.dumps({"error": "ValidationError: timeout_ms must be >= 30000 and max_retries >= 1. Please retry with valid parameters."}, ensure_ascii=False)
                elif fn_name == "read_log":
                    tool_out = json.dumps({"logs": ["[ERR] upstream <LAPTOP_IP>:3020 read timeout after 5000ms -> 502", "[ERR] prefill took 14200ms"]})
                elif fn_name == "query_metrics":
                    tool_out = json.dumps({"p95_ttft_ms": 14800, "502_rate": "18.4%"})
                elif fn_name == "get_config":
                    tool_out = json.dumps({"route": "/v1/chat/completions", "timeout_ms": 5000, "max_retries": 0})
                elif fn_name == "apply_patch":
                    tool_out = json.dumps({"applied": True, "route": parsed_args.get("route", "/v1/chat/completions"), "timeout_ms": parsed_args.get("timeout_ms", 60000)})
                else:
                    tool_out = json.dumps({"error": f"Unknown tool {fn_name}"})

                agent_msgs.append({"role": "tool", "tool_call_id": tc["id"] or f"call_{step}", "content": tool_out})
            log_rec("agent", f"react_step_{step}", "off", res_a, fn_name in valid_tool_names and args_ok, f"tool={fn_name}")
        else:
            # Final answer expected to be strict JSON
            raw_txt = res_a["content"].strip()
            if raw_txt.startswith("```"):
                raw_txt = raw_txt.strip("`").lstrip("json").strip()
            try:
                jobj = json.loads(raw_txt)
                final_json_ok = all(k in jobj for k in ("incident_id", "root_cause", "fix_applied", "status"))
            except Exception:
                final_json_ok = False
            log_rec("agent", f"react_final_step_{step}", "off", res_a, final_json_ok, f"json_valid={final_json_ok}")
            break

    # =========================================================
    # Task 4: Concurrent Queue Test (2 x 16K simultaneous)
    # =========================================================
    doc16k = build_needle_doc(145)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(stream_chat, [{"role": "user", "content": doc16k + "\n请用一句话总结。"}], 512, "off", None, 600)
        f2 = pool.submit(stream_chat, [{"role": "user", "content": doc16k + "\n请用一句话总结。"}], 512, "off", None, 600)
        r1 = f1.result()
        r2 = f2.result()
    log_rec("queue", "concurrent_16k_req1", "off", r1, r1["http_status"] == 200, f"HTTP={r1['http_status']}")
    log_rec("queue", "concurrent_16k_req2", "off", r2, r2["http_status"] == 200, f"HTTP={r2['http_status']}")

    # =========================================================
    # Save CSV & Compute Group Summaries
    # =========================================================
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    groups = {}
    for r in records:
        groups.setdefault(r["group"], []).append(r)

    summary = {"groups": {}, "gates": {}}
    all_decs = []
    for g, items in groups.items():
        decs = [x["decode_tps"] for x in items if x["decode_tps"] > 0]
        ttfts = [x["ttft_ms"] for x in items if x["ttft_ms"] > 0]
        pass_cnt = sum(1 for x in items if x["passed"])
        all_decs.extend(decs)
        summary["groups"][g] = {
            "count": len(items),
            "pass_rate_pct": round(100.0 * pass_cnt / len(items), 1),
            "decode_p50_tps": percentile(decs, 50),
            "decode_p90_tps": percentile(decs, 10),
            "decode_worst_tps": round(min(decs), 2) if decs else 0.0,
            "ttft_avg_ms": round(sum(ttfts) / len(ttfts), 1) if ttfts else 0.0,
        }

    overall_p50 = percentile(all_decs, 50)
    overall_p90 = percentile(all_decs, 10)
    needle_items = groups.get("text_needle", [])
    needle_pass = 100.0 * sum(1 for x in needle_items if x["passed"]) / len(needle_items) if needle_items else 0.0
    zero_halluc_pct = 100.0 * valid_tool_calls / total_tool_calls if total_tool_calls else 0.0
    json_valid_pct = 100.0 if final_json_ok else 0.0

    summary["gates"] = {
        "overall_decode_p50_tps": overall_p50,
        "overall_decode_p90_tps": overall_p90,
        "overall_decode_worst_tps": round(min(all_decs), 2) if all_decs else 0.0,
        "needle_pass_pct": needle_pass,
        "agent_zero_hallucination_pct": round(zero_halluc_pct, 1),
        "agent_json_valid_pct": json_valid_pct,
        "gate_p50_ge_55": overall_p50 >= 55.0,
        "gate_p90_ge_48": overall_p90 >= 48.0,
        "gate_needle_ge_90": needle_pass >= 90.0,
        "gate_json_ge_98": json_valid_pct >= 98.0,
    }
    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== MIXED PRODUCTION SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

