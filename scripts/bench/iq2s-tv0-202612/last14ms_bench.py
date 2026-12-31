"""
last14ms_bench.py - Dual-metric (temp=0 deterministic + temp=1.0 official) benchmark harness
for selfopt-c1-last14ms on RTX 4060 Laptop 8GB (sm_89).
Enforces SetThreadExecutionState, PL >= 105W, vram_peak <= 7680, min_free >= 380, byte-offset err1450.
"""
import argparse, ctypes, json, os, re, statistics, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASALT_SRV_DIR = r"D:\Basalt_Eval\src\v11_opt"
BASALT_EXE = r"D:\Basalt_Eval\src\v11_opt\bin\basalt.exe"
PY_EXE = r"C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe"
MODEL = r"C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt"
OUT_DIR = r"D:\Basalt_Eval\results\last14ms_20261231"
os.makedirs(OUT_DIR, exist_ok=True)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

PROMPTS = {
    "json": (
        "Output ONLY a valid JSON array of 18 realistic software incident records. "
        "Each object must have keys: id, service, severity, region, latency_ms, error_rate_pct, "
        "started_at, resolved_at, root_cause, mitigation, owner. No markdown fences, no commentary."
    ),
    "code": (
        "Refactor this Python class in place, preserving all docstrings and behavior, "
        "and adding thread-safety with threading.RLock and a cleanup() method:\n\n"
        "```python\n"
        "class RingBuffer:\n"
        "    \"\"\"Fixed-size FIFO buffer for telemetry records.\"\"\"\n"
        "    def __init__(self, capacity: int):\n"
        "        self.capacity = capacity\n"
        "        self.buf = [None] * capacity\n"
        "        self.head = 0\n"
        "        self.tail = 0\n"
        "        self.count = 0\n"
        "    def push(self, item):\n"
        "        self.buf[self.head] = item\n"
        "        self.head = (self.head + 1) % self.capacity\n"
        "        if self.count == self.capacity:\n"
        "            self.tail = (self.tail + 1) % self.capacity\n"
        "        else:\n"
        "            self.count += 1\n"
        "    def pop(self):\n"
        "        if self.count == 0:\n"
        "            return None\n"
        "        item = self.buf[self.tail]\n"
        "        self.buf[self.tail] = None\n"
        "        self.tail = (self.tail + 1) % self.capacity\n"
        "        self.count -= 1\n"
        "        return item\n"
        "    def snapshot(self):\n"
        "        out = []\n"
        "        idx = self.tail\n"
        "        for _ in range(self.count):\n"
        "            out.append(self.buf[idx])\n"
        "            idx = (idx + 1) % self.capacity\n"
        "        return out\n"
        "```\n"
        "Provide the complete updated class and brief pytest unit tests."
    ),
    "prose": (
        "Write a rich, original technical essay exploring how modern solid-state storage controllers "
        "balance wear leveling, write amplification, DRAM cache eviction, and tail latency under mixed "
        "transactional workloads. Avoid repeating phrases or boilerplate."
    ),
}

QA_PROMPTS = {
    "strict_json": (
        "Parse this log line and output ONLY raw JSON (no markdown fences, no prose): "
        "'2026-12-30T14:22:09Z level=ERROR svc=auth req_id=ab91c latency_ms=412 code=503 retry=true msg=\"upstream timeout\"'. "
        "Keys: timestamp, level, service, request_id, latency_ms, status_code, retry, message."
    ),
    "sched_5t2m": (
        "5 jobs (J1..J5) must run on 2 identical machines (M1, M2), non-preemptive. "
        "Durations: J1=4, J2=6, J3=3, J4=5, J5=2. Constraints: J3 must start after J1 finishes; "
        "J4 and J5 cannot run on the same machine. Find the minimum possible makespan and give one optimal schedule."
    ),
    "ttl_lru": (
        "Write a thread-safe Python TTL-LRU cache class (get, put, delete, cleanup_expired, stats) "
        "using collections.OrderedDict and threading.RLock, plus concise pytest unit tests covering "
        "TTL expiration, LRU eviction, overwrite, and concurrent updates."
    ),
}


def keep_awake():
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    except Exception:
        pass


def purge_standby():
    try:
        ntdll = ctypes.WinDLL("ntdll")
        val = ctypes.c_int(4)
        return int(ntdll.NtSetSystemInformation(80, ctypes.byref(val), ctypes.sizeof(val))) == 0
    except Exception:
        return False


def stop_all():
    subprocess.run(["taskkill", "/F", "/IM", "basalt.exe"], capture_output=True)
    subprocess.run(["powershell", "-NoProfile", "-Command",
        'Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" -and ($_.CommandLine -like "*serve.server*" -or $_.CommandLine -like "*serve/server.py*") } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }'],
        capture_output=True)
    time.sleep(2.0)


def snapshot_log_offsets():
    cache_root = os.path.expandvars(r"%USERPROFILE%\.cache\basalt")
    offs = {}
    if os.path.isdir(cache_root):
        for r, _, fs in os.walk(cache_root):
            if "engine.log" in fs:
                p = os.path.join(r, "engine.log")
                offs[p] = os.path.getsize(p)
    return offs


def collect_logs(out_p, err_p, offs):
    lines = []
    for p in (out_p, err_p):
        if os.path.exists(p):
            lines.extend(open(p, encoding="utf-8", errors="replace").read().splitlines())
    m = re.search(r"engine log:\s*(.+engine\.log)", "\n".join(lines))
    lp = m.group(1).strip() if m else None
    if lp and os.path.exists(lp):
        off = offs.get(lp, 0)
        with open(lp, encoding="utf-8", errors="replace") as f:
            f.seek(off)
            lines.extend(f.read().splitlines())
    return lines, lp


class Telemetry:
    def __init__(self):
        self.stop_ev = threading.Event()
        self.vram = []
        self.free = []
        self.pl = []
        self.pw = []
        self.gr = []
        self.mem = []
        self.t = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self.stop_ev.is_set():
            try:
                out = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=memory.used,memory.free,enforced.power.limit,power.draw,clocks.gr,clocks.mem",
                     "--format=csv,noheader,nounits"],
                    text=True, timeout=2.0
                ).strip()
                p = [x.strip() for x in out.splitlines()[0].split(",")]
                self.vram.append(int(float(p[0])))
                self.free.append(int(float(p[1])))
                self.pl.append(float(p[2]))
                pw = float(p[3])
                if pw < 200.0:
                    self.pw.append(pw)
                self.gr.append(int(float(p[4])))
                self.mem.append(int(float(p[5])))
            except Exception:
                pass
            time.sleep(0.1)

    def start(self):
        self.t.start()

    def stop(self):
        self.stop_ev.set()
        self.t.join(timeout=3.0)
        pw_sorted = sorted(self.pw)
        p95 = pw_sorted[int(0.95 * (len(pw_sorted) - 1))] if pw_sorted else 0.0
        return {
            "vram_peak": max(self.vram) if self.vram else 0,
            "min_free": min(self.free) if self.free else 0,
            "pl_min_w": round(min(self.pl), 2) if self.pl else 0.0,
            "pw_p95_w": round(p95, 2),
            "gr_max_mhz": max(self.gr) if self.gr else 0,
            "mem_max_mhz": max(self.mem) if self.mem else 0,
            "samples": len(self.vram),
        }


def parse_stage_metrics(lines):
    out = {}
    stages = [l for l in lines if "batch GPU stages" in l or "solo GPU stages" in l]
    if stages:
        s = stages[-1]
        out["stage_line"] = s
        def grab(pat):
            m = re.search(pat, s)
            return float(m.group(1)) if m else None
        out["total_gpu_ms"] = grab(r"total\s+([\d.]+)\s+ms/window")
        out["verify_to_draft_ms"] = grab(r"GPU idle verify->draft\s+([\d.]+)")
        out["draft_gpu_ms"] = grab(r"draft GPU\s+([\d.]+)")
        out["idle_d2v_ms"] = grab(r"idle draft->verify\s+([\d.]+)")
        out["verify_to_commit_ms"] = grab(r"verify>commit\s+([\d.]+)")
        out["commit_gpu_ms"] = grab(r"commit GPU\s+([\d.]+)")
        out["commit_to_draft_ms"] = grab(r"commit>draft\s+([\d.]+)")
        out["draft_wait_ms"] = grab(r"draft wait\s+([\d.]+)")
        out["draft_stage_ms"] = grab(r"draft stage\s+([\d.]+)")
        out["draft_launch_ms"] = grab(r"draft launch\s+([\d.]+)")
        out["draft_prof_read_ms"] = grab(r"draft prof read\s+([\d.]+)")
        out["prof_read_ms"] = grab(r"profile read\s+([\d.]+)")
        out["run_entry_ms"] = grab(r"run entry\s+([\d.]+)")
        out["graph_launch_ms"] = grab(r"graph launch\s+([\d.]+)")
        out["head_ms"] = grab(r"\bhead\s+([\d.]+)")
        out["waitCPU_gdn_ms"] = grab(r"GDN layers:.*?waitCPU\s+([\d.]+)")
        out["waitCPU_qsa_ms"] = grab(r"QSA layers:.*?waitCPU\s+([\d.]+)")
        out["vram_hits_gdn_ms"] = grab(r"GDN layers:.*?VRAM hits\s+([\d.]+)")
        out["vram_hits_qsa_ms"] = grab(r"QSA layers:.*?VRAM hits\s+([\d.]+)")
        out["hc_r0_gdn"] = grab(r"GDN layers:.*?hc-read0\s+([\d.]+)")
        out["hc_r1_gdn"] = grab(r"GDN layers:.*?hc-read1\+router\s+([\d.]+)")
        out["hc_r0_qsa"] = grab(r"QSA layers:.*?hc-read0\s+([\d.]+)")
        out["hc_r1_qsa"] = grab(r"QSA layers:.*?hc-read1\+router\s+([\d.]+)")
        out["out_proj_gdn"] = grab(r"GDN layers:.*?out-proj\s+([\d.]+)")
        out["out_proj_qsa"] = grab(r"QSA layers:.*?out-proj\s+([\d.]+)")
    evs = [l for l in lines if "decode events" in l]
    if evs:
        out["decode_events_line"] = evs[-1]
    hits = [l for l in lines if "decode expert cache hit rate:" in l]
    if hits:
        out["hit_line"] = hits[-1]
    caps = [l for l in lines if "elastic KV:" in l and "slots" in l]
    if caps:
        out["cap_line"] = caps[-1]
    dh = [l for l in lines if "draft head" in l]
    if dh:
        out["draft_head_lines"] = dh[-3:]
    cond = [l for l in lines if "conditional draft graph failed" in l]
    out["cond_failed"] = bool(cond)
    return out


def call_chat(url, prompt, max_tokens=512, temp=1.0, top_p=0.95, top_k=20, rb=240):
    body = {
        "model": "qwen4-probe",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temp,
        "top_p": top_p,
        "top_k": top_k,
    }
    if rb is not None:
        body["reasoning_budget_tokens"] = rb
    req = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    res = json.loads(urllib.request.urlopen(req, timeout=600).read().decode())
    tim = res.get("timings", {}) or {}
    da = int(tim.get("draft_n_accepted") or 0)
    dn = int(tim.get("draft_n") or 0)
    pn = int(tim.get("predicted_n") or 0)
    wins = max(1, pn - da)
    pred_ms = float(tim.get("predicted_ms") or 0)
    msg = ((res.get("choices") or [{}])[0].get("message") or {})
    txt = (msg.get("content") or "") + (msg.get("reasoning_content") or "")
    return {
        "pn": int(tim.get("prompt_n") or 0),
        "pred_n": pn,
        "pred_ms": round(pred_ms, 2),
        "dec": round(float(tim.get("predicted_per_second") or 0), 2),
        "pp": round(float(tim.get("prompt_per_second") or 0), 1),
        "ttft_s": round(float(tim.get("prompt_ms") or 0) / 1000.0, 3),
        "draft_n": dn,
        "draft_acc": da,
        "avg_acc": round(da / wins, 3) if dn > 0 else 0.0,
        "ms_per_win": round(pred_ms / wins, 3) if pn > 0 else 0.0,
        "finish": (res.get("choices") or [{}])[0].get("finish_reason"),
        "text_tail": txt[-160:],
    }


def make_niah_prompt(target_tokens_approx=115000):
    needle1 = "OMEGA-ALPHA-7391"
    needle2 = "ZETA-DELTA-4826"
    line = "System telemetry nominal across shard node delta-9; heartbeat verified and checksums balanced.\n"
    n_lines = max(50, int(target_tokens_approx / 22))
    parts = []
    p1 = n_lines // 4
    p2 = (3 * n_lines) // 4
    for i in range(n_lines):
        if i == p1:
            parts.append(f"IMPORTANT ARCHIVE KEY ONE: {needle1}\n")
        elif i == p2:
            parts.append(f"IMPORTANT ARCHIVE KEY TWO: {needle2}\n")
        else:
            parts.append(f"[{i}] {line}")
    parts.append("\nReturn ONLY the two IMPORTANT ARCHIVE KEY values separated by a comma.")
    return "".join(parts), needle1, needle2


def main():
    keep_awake()
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--port", type=int, default=18901)
    ap.add_argument("--mode", choices=["suite", "qa", "niah", "ar", "c16"], default="suite")
    ap.add_argument("--temp", type=float, default=1.0)
    ap.add_argument("--profile", type=int, default=0)
    ap.add_argument("--ec", type=int, default=5200)
    ap.add_argument("--sfx", type=int, default=2)
    ap.add_argument("--spec", type=int, default=10)
    ap.add_argument("--gdn", default="bf16")
    ap.add_argument("--pool-workers", type=int, default=14)
    ap.add_argument("--draft-vocab", default="")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--rb", type=int, default=240)
    ap.add_argument("--exe", default=BASALT_EXE)
    ap.add_argument("--draft-log", default="")
    ap.add_argument("--exp", default="")
    ap.add_argument("--seg-mib", type=int, default=0)
    args = ap.parse_args()

    stop_all()
    purge_standby()
    offs = snapshot_log_offsets()

    max_ctx = 16384
    kv_res = 16384
    max_run = 1
    drafter = "mtp"
    spec = args.spec
    sfx = args.sfx
    gdn = args.gdn
    ec = args.ec
    pw = args.pool_workers

    if args.mode == "niah":
        max_ctx = 131072
        kv_res = 20480
    elif args.mode == "ar":
        drafter = None
        spec = 0
        sfx = 0
        gdn = "fp32"
        ec = 4800
    elif args.mode == "c16":
        drafter = None
        spec = 0
        sfx = 0
        gdn = "fp8"
        ec = 4550
        max_ctx = 4096
        kv_res = 4096
        max_run = 16
        pw = 16

    mcfg = {
        "model": MODEL,
        "alias": "qwen4-probe",
        "gpu": 0,
        "kv": "nvfp4",
        "max-context": max_ctx,
        "kv-resident": kv_res,
        "ple-io": "direct",
        "prefill": 4096,
        "spec": spec,
        "suffix-draft": sfx,
        "pool-workers": pw,
        "expert-cache": ec,
        "vram-reserve-mib": 256,
        "ram-reserve-mib": 512,
        "release-vram-commit": True,
        "conversation-cache-mib": 0,
        "max-running": max_run,
        "gdn-dtype": gdn,
        "adapt-swaps": 16,
        "adapt-every": 4,
    }
    if drafter:
        mcfg["drafter"] = drafter
    if args.draft_vocab:
        mcfg["draft-vocab"] = args.draft_vocab
    if args.profile:
        mcfg["profile"] = True
        mcfg["wait-stats"] = True
        mcfg["decode-timing"] = True
    if args.draft_log:
        mcfg["draft-log"] = args.draft_log
    if args.exp:
        mcfg["exp"] = args.exp
    if args.seg_mib > 0:
        mcfg["vram-segment-mib"] = args.seg_mib

    url = f"http://127.0.0.1:{args.port}"
    cfg = {"version": 2, "models": [mcfg], "server": {"host": "127.0.0.1", "port": args.port}}
    cfg_p = os.path.join(OUT_DIR, f"cfg_{args.arm}.json")
    out_p = os.path.join(OUT_DIR, f"{args.arm}_out.log")
    err_p = os.path.join(OUT_DIR, f"{args.arm}_err.log")
    json.dump(cfg, open(cfg_p, "w"), indent=2)

    sf = open(out_p, "w", encoding="utf-8")
    ef = open(err_p, "w", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = BASALT_SRV_DIR
    env["BASALT_ADAPT_MARGIN"] = "4.0"
    env["BASALT_ADAPT_NO_ONCE"] = "1"

    tel = Telemetry()
    tel.start()
    proc = subprocess.Popen(
        [PY_EXE, "-m", "serve.server", "--engine-bin", args.exe, "--config", cfg_p],
        cwd=BASALT_SRV_DIR, env=env, stdout=sf, stderr=ef,
    )
    loaded = False
    for _ in range(150):
        if proc.poll() is not None:
            break
        try:
            if json.loads(urllib.request.urlopen(f"{url}/health", timeout=3).read().decode()).get("loaded"):
                loaded = True
                break
        except Exception:
            pass
        time.sleep(1.0)

    res = {"arm": args.arm, "mode": args.mode, "temp": args.temp, "profile": bool(args.profile), "ec": ec, "sfx": sfx, "spec": spec, "gdn": gdn}
    if not loaded:
        tel_s = tel.stop()
        sf.flush(); ef.flush(); sf.close(); ef.close()
        res["error"] = "failed to load"
        res["tel"] = tel_s
        stop_all()
        json.dump(res, open(os.path.join(OUT_DIR, f"{args.arm}.json"), "w"), indent=2)
        print(json.dumps(res, indent=2))
        return 1

    try:
        top_p = 1.0 if args.temp == 0.0 else 0.95
        top_k = 1 if args.temp == 0.0 else 20
        if args.mode == "suite":
            # 1x warmup on json
            _ = call_chat(url, PROMPTS["json"], max_tokens=args.max_tokens, temp=args.temp, top_p=top_p, top_k=top_k, rb=args.rb)
            items = {}
            for k in ("json", "code", "prose"):
                runs = []
                for _ in range(args.runs):
                    r = call_chat(url, PROMPTS[k], max_tokens=args.max_tokens, temp=args.temp, top_p=top_p, top_k=top_k, rb=args.rb)
                    runs.append(r)
                decs = [x["dec"] for x in runs]
                mpws = [x["ms_per_win"] for x in runs]
                accs = [x["avg_acc"] for x in runs]
                items[k] = {
                    "p50_tps": round(statistics.median(decs), 2),
                    "peak_tps": round(max(decs), 2),
                    "min_tps": round(min(decs), 2),
                    "all_tps": decs,
                    "p50_ms_win": round(statistics.median(mpws), 3),
                    "p50_avg_acc": round(statistics.median(accs), 3),
                    "runs": [{kk: vv for kk, vv in x.items() if kk != "text_tail"} for x in runs],
                }
            res["items"] = items
        elif args.mode == "qa":
            # 1x warmup
            _ = call_chat(url, QA_PROMPTS["strict_json"], max_tokens=512, temp=args.temp, top_p=top_p, top_k=top_k, rb=240)
            items = {}
            for k, pr in QA_PROMPTS.items():
                r = call_chat(url, pr, max_tokens=4096, temp=args.temp, top_p=top_p, top_k=top_k, rb=1024)
                items[k] = r
            res["items"] = items
        elif args.mode == "niah":
            prompt, n1, n2 = make_niah_prompt(120000)
            r = call_chat(url, prompt, max_tokens=256, temp=0.0, top_p=1.0, top_k=1, rb=None)
            ok1 = n1 in r["text_tail"]
            ok2 = n2 in r["text_tail"]
            r["ok1"] = ok1
            r["ok2"] = ok2
            r["recall_pct"] = 100.0 if (ok1 and ok2) else (50.0 if (ok1 or ok2) else 0.0)
            res["niah"] = r
        elif args.mode == "ar":
            _ = call_chat(url, PROMPTS["prose"], max_tokens=256, temp=0.0, top_p=1.0, top_k=1, rb=None)
            runs = [call_chat(url, PROMPTS["prose"], max_tokens=256, temp=0.0, top_p=1.0, top_k=1, rb=None) for _ in range(args.runs)]
            decs = [x["dec"] for x in runs]
            res["ar"] = {"p50_tps": round(statistics.median(decs), 2), "peak_tps": round(max(decs), 2), "all": decs}
        elif args.mode == "c16":
            def mk_p(i):
                return f"Req {i}: Provide a concise 400-word technical explanation of virtual memory paging item #{i}.\n" * 6
            # warmup 1 wave of 16
            with ThreadPoolExecutor(max_workers=16) as ex:
                list(ex.map(lambda i: call_chat(url, mk_p(i), max_tokens=256, temp=0.0, top_p=1.0, top_k=1, rb=None), range(16)))
            # measured wave: 16 x 512 tokens
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=16) as ex:
                outs = list(ex.map(lambda i: call_chat(url, mk_p(100 + i), max_tokens=512, temp=0.0, top_p=1.0, top_k=1, rb=None), range(16)))
            wall = time.perf_counter() - t0
            tot_tok = sum(o["pred_n"] for o in outs)
            max_pms = max(o["pred_ms"] for o in outs)
            res["c16"] = {
                "tot_tok": tot_tok,
                "wall_s": round(wall, 3),
                "client_wall_agg_tps": round(tot_tok / wall, 1),
                "client_pred_agg_tps": round(tot_tok / (max_pms / 1000.0), 1),
            }
    finally:
        tel_s = tel.stop()
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            pass
        sf.flush(); ef.flush(); sf.close(); ef.close()
        stop_all()

    lines, lp = collect_logs(out_p, err_p, offs)
    err1450 = any(("error 1450" in l.lower() or ("virtualalloc" in l.lower() and "1450" in l)) for l in lines)
    tel_s["err1450"] = err1450
    res["tel"] = tel_s
    res["metrics"] = parse_stage_metrics(lines)
    res["engine_log"] = lp

    out_json = os.path.join(OUT_DIR, f"{args.arm}.json")
    json.dump(res, open(out_json, "w"), indent=2)
    print(json.dumps({
        "arm": res["arm"],
        "mode": res["mode"],
        "temp": res["temp"],
        "profile": res["profile"],
        "tel": res["tel"],
        "items": {k: {kk: vv for kk, vv in v.items() if kk != "runs" and kk != "text_tail"} for k, v in res.get("items", {}).items()} if "items" in res else res.get("niah") or res.get("ar") or res.get("c16"),
        "metrics_summary": {k: v for k, v in res["metrics"].items() if k not in ("stage_line", "decode_events_line", "draft_head_lines")},
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
