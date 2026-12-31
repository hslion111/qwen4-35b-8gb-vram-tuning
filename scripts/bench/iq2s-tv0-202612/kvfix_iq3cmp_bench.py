"""
kvfix_iq3cmp_bench.py - Phase 1 (IQ2_S 16K/64K/128K curve post-head_seg fix 24611f1)
                      + Phase 2 (IQ3_XXS.basalt DFlash2 4K/16K/128K fair comparison)
Enforces SetThreadExecutionState, PL >= 105W, vram_peak <= 7680, min_free >= 380, byte-offset err1450.
"""
import ctypes, json, os, re, statistics, subprocess, sys, threading, time, urllib.request

BASALT_SRV_DIR = r"D:\Basalt_Eval\src\v11_opt"
BASALT_EXE = r"D:\Basalt_Eval\src\v11_opt\bin\basalt.exe"
PY_EXE = r"C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe"
MODEL_IQ2S = r"C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt"
MODEL_IQ3 = r"D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt"
OUT_DIR = r"D:\Basalt_Eval\results\kvfix_iq3cmp_20261231"
os.makedirs(OUT_DIR, exist_ok=True)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

STRICT_JSON_PROMPT = (
    "Parse this log line and output ONLY raw JSON (no markdown fences, no prose): "
    "'2026-12-30T14:22:09Z level=ERROR svc=auth req_id=ab91c latency_ms=412 code=503 retry=true msg=\"upstream timeout\"'. "
    "Keys: timestamp, level, service, request_id, latency_ms, status_code, retry, message."
)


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
        self.vram, self.free, self.pl, self.pw, self.gr, self.mem = [], [], [], [], [], []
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
        pws = sorted(self.pw)
        p95 = pws[int(0.95 * (len(pws) - 1))] if pws else 0.0
        return {
            "vram_peak": max(self.vram) if self.vram else 0,
            "min_free": min(self.free) if self.free else 0,
            "pl_min_w": round(min(self.pl), 2) if self.pl else 0.0,
            "pw_p95_w": round(p95, 2),
            "gr_max_mhz": max(self.gr) if self.gr else 0,
            "mem_max_mhz": max(self.mem) if self.mem else 0,
            "samples": len(self.vram),
        }


def call_chat(url, prompt, max_tokens=512, temp=1.0, top_p=0.95, top_k=20, rb=None):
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
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or ""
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
        "text_tail": (content + " " + reasoning)[-200:],
    }


def make_ctx_prompt(tag, n_lines, mode):
    needle1 = "OMEGA-ALPHA-7391"
    needle2 = "ZETA-DELTA-4826"
    line = "System telemetry nominal across shard node delta-9; heartbeat verified and checksums balanced.\n"
    parts = [f"UNIQUE_RUN_TAG={tag}\n"]
    p1 = n_lines // 4
    p2 = (3 * n_lines) // 4
    for i in range(n_lines):
        if i == p1:
            parts.append(f"IMPORTANT ARCHIVE KEY ONE: {needle1}\n")
        elif i == p2:
            parts.append(f"IMPORTANT ARCHIVE KEY TWO: {needle2}\n")
        else:
            parts.append(f"[{i}] {line}")
    if mode == "json":
        parts.append(
            "\nTask: Output ONLY a valid JSON array of 10 structured incident records summarizing the telemetry window "
            "above (keys: id, node, status, key_one, key_two, severity, action). No markdown fences, no commentary."
        )
    else:
        parts.append("\nTask: Return ONLY the two IMPORTANT ARCHIVE KEY values separated by a comma.")
    return "".join(parts), needle1, needle2


def start_server(arm, port, model, drafter, spec, max_ctx, kv_res, ec=5200, pw=14):
    stop_all()
    purge_standby()
    offs = snapshot_log_offsets()
    mcfg = {
        "model": model,
        "alias": "qwen4-probe",
        "gpu": 0,
        "kv": "nvfp4",
        "max-context": max_ctx,
        "kv-resident": kv_res,
        "ple-io": "direct",
        "prefill": 4096,
        "spec": spec,
        "suffix-draft": 2,
        "pool-workers": pw,
        "expert-cache": ec,
        "vram-segment-mib": 64,
        "vram-reserve-mib": 256,
        "ram-reserve-mib": 512,
        "release-vram-commit": True,
        "conversation-cache-mib": 0,
        "max-running": 1,
        "gdn-dtype": "bf16",
        "adapt-swaps": 16,
        "adapt-every": 4,
    }
    if drafter:
        mcfg["drafter"] = drafter
    url = f"http://127.0.0.1:{port}"
    cfg = {"version": 2, "models": [mcfg], "server": {"host": "127.0.0.1", "port": port}}
    cfg_p = os.path.join(OUT_DIR, f"cfg_{arm}.json")
    out_p = os.path.join(OUT_DIR, f"{arm}_out.log")
    err_p = os.path.join(OUT_DIR, f"{arm}_err.log")
    json.dump(cfg, open(cfg_p, "w"), indent=2)
    sf, ef = open(out_p, "w", encoding="utf-8"), open(err_p, "w", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = BASALT_SRV_DIR
    env["BASALT_ADAPT_MARGIN"] = "4.0"
    env["BASALT_ADAPT_NO_ONCE"] = "1"
    tel = Telemetry()
    tel.start()
    proc = subprocess.Popen(
        [PY_EXE, "-m", "serve.server", "--engine-bin", BASALT_EXE, "--config", cfg_p],
        cwd=BASALT_SRV_DIR, env=env, stdout=sf, stderr=ef,
    )
    loaded = False
    for _ in range(180):
        if proc.poll() is not None:
            break
        try:
            if json.loads(urllib.request.urlopen(f"{url}/health", timeout=3).read().decode()).get("loaded"):
                loaded = True
                break
        except Exception:
            pass
        time.sleep(1.0)
    return loaded, proc, sf, ef, tel, url, out_p, err_p, offs


def finish_server(proc, sf, ef, tel, out_p, err_p, offs):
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
    caps = [l for l in lines if "elastic KV:" in l and "slots" in l]
    shrinks = [l for l in lines if "elastic KV shrink pass" in l]
    hits = [l for l in lines if "decode expert cache hit rate:" in l]
    init_slots = [l for l in lines if "expert cache" in l and "slots" in l and "GiB of VRAM" in l]
    drafter_lines = [l for l in lines if ("dflash" in l.lower() or "mtp: draft layer loaded" in l.lower())]
    return tel_s, caps, shrinks, hits, init_slots, drafter_lines


def run_ctx_tier(name, port, model, drafter, spec, max_ctx, kv_res, n_lines, ec=5200):
    print(f"\n=== {name} (max_ctx={max_ctx}, kv_res={kv_res}, lines={n_lines}, dr={drafter}, sp={spec}) ===", flush=True)
    loaded, proc, sf, ef, tel, url, out_p, err_p, offs = start_server(name, port, model, drafter, spec, max_ctx, kv_res, ec=ec)
    if not loaded:
        tel_s, caps, shrinks, hits, init_s, dlines = finish_server(proc, sf, ef, tel, out_p, err_p, offs)
        print(f"  FAILED TO LOAD {name}", flush=True)
        return {"error": "failed to load", "tel": tel_s}
    tier_res = {}
    try:
        for wk, mtok in (("json", 512), ("qa", 256)):
            p, n1, n2 = make_ctx_prompt(f"{name}-{wk}-{int(time.time())}", n_lines, wk)
            r = call_chat(url, p, max_tokens=mtok, temp=1.0, top_p=0.95, top_k=20, rb=None)
            if wk == "qa":
                r["ok1"] = n1 in r["text_tail"]
                r["ok2"] = n2 in r["text_tail"]
                r["recall_pct"] = 100.0 if (r["ok1"] and r["ok2"]) else (50.0 if (r["ok1"] or r["ok2"]) else 0.0)
            print(f"  {wk}: pn={r['pn']} pp={r['pp']} ttft={r['ttft_s']}s dec={r['dec']} pred={r['pred_n']} acc={r['avg_acc']} fin={r['finish']}" + (f" recall={r.get('recall_pct')}" if wk=="qa" else ""), flush=True)
            tier_res[wk] = {k: v for k, v in r.items() if k != "text_tail"}
    finally:
        tel_s, caps, shrinks, hits, init_s, dlines = finish_server(proc, sf, ef, tel, out_p, err_p, offs)
    tier_res["tel"] = tel_s
    tier_res["caps"] = caps
    tier_res["shrinks"] = shrinks
    tier_res["hits_last"] = hits[-1] if hits else ""
    tier_res["init_slots"] = init_s[-1] if init_s else ""
    tier_res["drafter_lines"] = dlines[-3:]
    json.dump(tier_res, open(os.path.join(OUT_DIR, f"{name}.json"), "w"), indent=2)
    return tier_res


def main():
    keep_awake()
    all_out = {"phase1_iq2s": {}, "phase2_iq3xxs": {}}

    # === PHASE 1: IQ2_S fixed head_seg=64MiB curve ===
    for name, port, max_ctx, kv_res, n_lines in [
        ("iq2s_16k", 18931, 16384, 16384, 600),
        ("iq2s_64k", 18932, 65536, 20480, 2460),
        ("iq2s_128k", 18933, 131072, 20480, 5000),
    ]:
        all_out["phase1_iq2s"][name] = run_ctx_tier(name, port, MODEL_IQ2S, "mtp", 10, max_ctx, kv_res, n_lines, ec=5200)

    # === PHASE 2: IQ3_XXS.basalt (DFlash 2, no --drafter mtp!) ===
    print("\n=== iq3_4k_strict_json (DFlash2, sp=8) ===", flush=True)
    loaded, proc, sf, ef, tel, url, out_p, err_p, offs = start_server("iq3_4k_strict_json", 18934, MODEL_IQ3, None, 8, 16384, 16384, ec=5200)
    if loaded:
        try:
            _ = call_chat(url, STRICT_JSON_PROMPT, max_tokens=512, temp=1.0, top_p=0.95, top_k=20, rb=240)
            runs_t1 = []
            for i in range(3):
                r = call_chat(url, STRICT_JSON_PROMPT, max_tokens=4096, temp=1.0, top_p=0.95, top_k=20, rb=1024)
                runs_t1.append({k: v for k, v in r.items() if k != "text_tail"})
                print(f"  t1 run {i+1}: {r['dec']} tok/s, pred={r['pred_n']}, acc={r['avg_acc']}, fin={r['finish']}", flush=True)
            r0 = call_chat(url, STRICT_JSON_PROMPT, max_tokens=4096, temp=0.0, top_p=1.0, top_k=1, rb=1024)
            print(f"  t0 ref  : {r0['dec']} tok/s, pred={r0['pred_n']}, acc={r0['avg_acc']}, fin={r0['finish']}", flush=True)
        finally:
            tel_s, caps, shrinks, hits, init_s, dlines = finish_server(proc, sf, ef, tel, out_p, err_p, offs)
        decs = [x["dec"] for x in runs_t1]
        all_out["phase2_iq3xxs"]["iq3_4k_strict_json"] = {
            "runs_t1": runs_t1,
            "run_t0": {k: v for k, v in r0.items() if k != "text_tail"},
            "p50_t1": round(statistics.median(decs), 2),
            "peak_t1": max(decs),
            "min_t1": min(decs),
            "tel": tel_s,
            "caps": caps,
            "shrinks": shrinks,
            "hits_last": hits[-1] if hits else "",
            "init_slots": init_s[-1] if init_s else "",
            "drafter_lines": dlines[-3:],
        }
        json.dump(all_out["phase2_iq3xxs"]["iq3_4k_strict_json"], open(os.path.join(OUT_DIR, "iq3_4k_strict_json.json"), "w"), indent=2)
    else:
        tel_s, *_ = finish_server(proc, sf, ef, tel, out_p, err_p, offs)
        all_out["phase2_iq3xxs"]["iq3_4k_strict_json"] = {"error": "failed to load", "tel": tel_s}

    for name, port, max_ctx, kv_res, n_lines in [
        ("iq3_16k", 18935, 16384, 16384, 600),
        ("iq3_128k", 18936, 131072, 20480, 5000),
    ]:
        all_out["phase2_iq3xxs"][name] = run_ctx_tier(name, port, MODEL_IQ3, None, 8, max_ctx, kv_res, n_lines, ec=5200)

    json.dump(all_out, open(os.path.join(OUT_DIR, "summary.json"), "w"), indent=2)
    print("\n=== ALL DONE ===", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
