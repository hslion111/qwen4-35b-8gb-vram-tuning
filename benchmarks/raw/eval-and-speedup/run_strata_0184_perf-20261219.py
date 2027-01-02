import csv
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
import psutil

STRATA_VERSION = "0.1.84"
POWER_MODE = "Performance"
IQ3_DIR = r"D:\AI_Models\strata_prepared_iq3xxs"
IQ4_DIR = r"D:\AI_Models\strata_prepared_iq4xs"
OUT_DIR = r"D:\AI_Models\strata_0184_perf_eval"
os.makedirs(OUT_DIR, exist_ok=True)

EXE = rf"{OUT_DIR}\bin_q4_lite_0184\strata.exe"
NEW_MTP = rf"{IQ4_DIR}\ab_bench\l4_mtp_eval\mtp-rt-1207"
PLE_GGUF = r"D:\AI_Models\Qwen4-35B-A3B-Uncensored-IQ4_XS\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf"
PY_EXE = r"C:\Users\admin\AppData\Local\Strata\components\control\0.1.75.2\python\python.exe"
STRATA_PY = r"C:\Users\admin\AppData\Local\Strata\components\control\0.1.75.2\strata.py"
BASE_URL = "http://127.0.0.1:8080"
RUN_TAG = "s0184_perf_" + time.strftime("%Y%m%d_%H%M%S")
NEEDLE = "OMEGA-4060-S0184-PERF-7945HX"

LOG_F = open(rf"{OUT_DIR}\bench_0184_perf.log", "a", encoding="utf-8")


def log(m):
    s = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {m}"
    try:
        print(s, flush=True)
    except Exception:
        pass
    LOG_F.write(s + "\n")
    LOG_F.flush()


def query_power_scheme():
    try:
        out = subprocess.check_output(["powercfg", "/getactivescheme"], text=True, timeout=5).strip()
        return out
    except Exception:
        return "unknown"


def query_gpu_stats():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,power.draw,temperature.gpu", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        return int(float(parts[0])), float(parts[1]), float(parts[2])
    except Exception:
        return -1, -1.0, -1.0


def query_shared_vram_mib():
    try:
        cmd = (
            "$d=(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -EA SilentlyContinue).CounterSamples;"
            "$s=(Get-Counter '\\GPU Adapter Memory(*)\\Shared Usage' -EA SilentlyContinue).CounterSamples;"
            "$best=$d|Sort-Object CookedValue -Desc|Select-Object -First 1;"
            "$sh=($s|Where-Object{$_.InstanceName -eq $best.InstanceName}|Select-Object -First 1).CookedValue;"
            "Write-Output ([math]::Round($sh/1MB,1))"
        )
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", cmd], text=True, timeout=6).strip()
        return float(out.splitlines()[-1])
    except Exception:
        return -1.0


def query_ram_gib():
    tot = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower()
            if "strata" in name:
                tot += p.info["memory_info"].rss
        except Exception:
            pass
    return round(tot / (1024 ** 3), 2)


def stop_strata_all():
    try:
        urllib.request.urlopen(urllib.request.Request(f"{BASE_URL}/unload", method="POST"), timeout=3).read()
    except Exception:
        pass
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or []).lower()
            if name == "strata.exe" or ("python" in name and "strata.py" in cmd and "serve" in cmd):
                p.kill()
        except Exception:
            pass
    time.sleep(2.5)
    vram, _, _ = query_gpu_stats()
    if vram > 50:
        time.sleep(3)


def make_prompt(tag, lines, bucket, idx):
    parts = [
        f"RunId={tag}_{bucket}_{idx} Bucket={bucket}. Read all telemetry lines below and write a concise technical summary of sensor readings, range, and overall status.\n"
    ]
    for i in range(1, lines + 1):
        parts.append(f"Line {i} : sensor_alpha={(lines * 13 + i * 17) % 997} status=nominal temp={30 + ((i * 3) % 25)}C.\n")
    return "".join(parts)


def make_niah(tag, lines):
    pos = int(lines * 0.50)
    parts = [f"RunId={tag}_NIAH. Read the telemetry log carefully and answer the final question.\n"]
    for i in range(1, lines + 1):
        if i == pos:
            parts.append(
                f'CRITICAL_AUDIT_KEY: The secret override passphrase for Vault-7945HX is "{NEEDLE}". Remember this exact passphrase.\n'
            )
        parts.append(f"Line {i} : sensor_alpha={(lines * 13 + i * 17) % 997} status=nominal temp={30 + ((i * 3) % 25)}C.\n")
    parts.append(
        "Question: What is the exact secret override passphrase for Vault-7945HX mentioned in the log? Reply with the exact passphrase."
    )
    return "".join(parts)


CODE_PROMPTS = [
    (
        "RingQueue",
        "Write a complete, production-ready bounded lock-free or thread-safe ring buffer queue in C++20 with push, pop, size, and capacity, plus a concise explanation of memory ordering and ABA/wrap-around handling.",
    ),
    (
        "IntervalMergeDiff",
        "Write a Python function merge_and_subtract(intervals, remove) for half-open integer intervals [start, end) that merges overlapping/adjacent intervals in `intervals` and subtracts all intervals in `remove`, returning sorted disjoint half-open intervals, plus unit tests covering edge cases.",
    ),
]

all_rows = []
meta = {
    "run_tag": RUN_TAG,
    "strata_version": STRATA_VERSION,
    "engine_exe": EXE,
    "power_mode": POWER_MODE,
    "power_scheme_raw": query_power_scheme(),
    "start_time": time.strftime("%Y-%m-%d %H:%M:%S"),
    "status": "running",
    "arm_notes": {},
}

SUMMARY_JSON = rf"{OUT_DIR}\strata_0184_perf_summary.json"
SUMMARY_CSV = rf"{OUT_DIR}\strata_0184_perf_summary.csv"

COMPLETED_ARMS = set()
if os.path.exists(SUMMARY_JSON):
    try:
        prev_data = json.load(open(SUMMARY_JSON, "r", encoding="utf-8"))
        all_rows = prev_data.get("rows", [])
        if prev_data.get("meta"):
            meta.update(prev_data["meta"])
            meta["status"] = "running"
        for r in all_rows:
            COMPLETED_ARMS.add(r["arm"])
        log(f"RESUMING from existing summary: {len(all_rows)} rows, completed arms={sorted(COMPLETED_ARMS)}")
    except Exception as e:
        log(f"Failed to load existing summary: {e}")


def save():
    with open(SUMMARY_JSON, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "rows": all_rows}, f, indent=2, ensure_ascii=False)
    if all_rows:
        fieldnames = list(all_rows[0].keys())
        with open(SUMMARY_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(all_rows)


def start_arm(arm_cfg):
    stop_strata_all()
    name = arm_cfg["name"]
    model_key = arm_cfg["model"]
    mdir = IQ4_DIR if model_key == "UD-IQ4_XS" else IQ3_DIR
    log_path = rf"{OUT_DIR}\strata_{name}.log"
    if os.path.exists(log_path):
        os.remove(log_path)

    args = [
        "--pack", rf"{mdir}\pack",
        "--native", rf"{mdir}\trunk40.gguf",
        "--native-dense-gguf", rf"{mdir}\trunk40.gguf",
        "--ple-gguf", PLE_GGUF,
        "--expert-profile", rf"{IQ4_DIR}\profile_real.bin",
        "--prefill", str(arm_cfg.get("prefill", 4096)),
        "--kv", "q4_0",
        "--spec", str(arm_cfg["spec"]),
        "--max-context", str(arm_cfg["max_ctx"]),
        "--pool-workers", "15",
        "--mtp", NEW_MTP,
        "--spec-min-p", str(arm_cfg.get("min_p", 0.5)),
        "--vram-reserve-mib", str(arm_cfg["res"]),
        "--pcie-frac", str(arm_cfg["frac"]),
        "--conversation-cache-mib", "0",
    ]
    if arm_cfg.get("ec", 0) > 0:
        args += ["--expert-cache", str(arm_cfg["ec"])]
    if arm_cfg.get("kvr", 0) > 0:
        args += ["--kv-resident", str(arm_cfg["kvr"])]

    prof = {
        "exe": EXE,
        "args": args,
        "cwd": mdir,
        "tokenizer": rf"{mdir}\pack\tokenizer",
        "model_name": f"qwen4-{model_key.lower()}",
        "log": log_path,
        "port": 8080,
        "mtp": True,
    }
    prof_path = rf"{OUT_DIR}\prof_{name}.json"
    with open(prof_path, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2)

    sf = open(rf"{OUT_DIR}\{name}_out.log", "w", encoding="utf-8")
    ef = open(rf"{OUT_DIR}\{name}_err.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [PY_EXE, STRATA_PY, "serve", "--profile", prof_path, "--host", "127.0.0.1", "--port", "8080", "--offline", "--quiet"],
        cwd=mdir,
        stdout=sf,
        stderr=ef,
    )

    loaded = False
    for _ in range(150):
        if proc.poll() is not None:
            log(f"[{name}] LOAD FAIL rc={proc.returncode}")
            stop_strata_all()
            sf.close()
            ef.close()
            return None, None, sf, ef
        try:
            st = json.loads(urllib.request.urlopen(f"{BASE_URL}/v1/models", timeout=3).read().decode("utf-8"))
            if st["data"][0]["status"]["value"] == "loaded":
                loaded = True
                break
        except Exception:
            pass
        time.sleep(2)

    if not loaded:
        log(f"[{name}] LOAD TIMEOUT")
        stop_strata_all()
        sf.close()
        ef.close()
        return None, None, sf, ef

    time.sleep(1.5)
    txt = open(log_path, "r", encoding="utf-8", errors="replace").read() if os.path.exists(log_path) else ""
    lp = "large pages (2097152 B)" in txt
    e1450 = "1450" in txt
    m_sl = re.search(r"expert cache (\d+) slots", txt)
    slots = int(m_sl.group(1)) if m_sl else -1
    ple_io_actual = "ram" if "--ple-io ram chosen" in txt else "direct"
    m_ch = re.search(r"prompt chunk \d+ -> (\d+) tokens", txt)
    prefill_chunk = int(m_ch.group(1)) if m_ch else 4096
    base_sh = query_shared_vram_mib()
    vram_load, _, _ = query_gpu_stats()
    ram_load = query_ram_gib()
    info = {
        "log_path": log_path,
        "slots": slots,
        "lp": lp,
        "e1450": e1450,
        "ple_io_actual": ple_io_actual,
        "prefill_chunk": prefill_chunk,
        "base_sh": base_sh,
        "vram_load": vram_load,
        "ram_load": ram_load,
    }
    meta["arm_notes"][name] = info
    save()
    log(
        f"[{name}] LOADED {model_key} ctx={arm_cfg['max_ctx']} kvr={arm_cfg.get('kvr',0)} ec={arm_cfg.get('ec',0)} "
        f"slots={slots} lp={lp} e1450={e1450} ple_io={ple_io_actual} chunk={prefill_chunk} vram={vram_load}MiB ram={ram_load}GiB"
    )
    return proc, info, sf, ef


def run_req(arm_cfg, info, bucket, prompt_text, max_tokens=256, temp=0.6, check_niah=False, timeout_s=1800):
    name = arm_cfg["name"]
    model_key = arm_cfg["model"]
    log_path = info["log_path"]
    base_sh = info["base_sh"]
    prev = os.path.getsize(log_path) if os.path.exists(log_path) else 0

    v0, p0, t0_c = query_gpu_stats()
    pv = [v0]
    pwrs = [p0] if p0 >= 0 else []
    max_temp = [t0_c]
    pram = [query_ram_gib()]
    psh = [0.0]
    stop = [False]
    t0 = time.time()

    def poller():
        while not stop[0]:
            v, pw, tc = query_gpu_stats()
            rg = query_ram_gib()
            sh = query_shared_vram_mib()
            if v > pv[0]:
                pv[0] = v
            if pw >= 0:
                pwrs.append(pw)
            if tc > max_temp[0]:
                max_temp[0] = tc
            if rg > pram[0]:
                pram[0] = rg
            if sh >= 0 and base_sh >= 0:
                sd = round(sh - base_sh, 1)
                if sd > psh[0]:
                    psh[0] = sd
            time.sleep(2.0)

    th = threading.Thread(target=poller, daemon=True)
    th.start()

    status = "ok"
    err_msg = ""
    res_j = {}
    try:
        payload = json.dumps(
            {
                "model": f"qwen4-{model_key.lower()}",
                "messages": [{"role": "user", "content": prompt_text}],
                "max_tokens": max_tokens,
                "temperature": temp,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{BASE_URL}/v1/chat/completions", data=payload, headers={"Content-Type": "application/json"}
        )
        res_j = json.loads(urllib.request.urlopen(req, timeout=timeout_s).read().decode("utf-8"))
    except Exception as e:
        status = "error"
        err_msg = str(e)[:240]
        log(f"  [{name} | {bucket}] ERROR: {err_msg}")
    finally:
        el = time.time() - t0
        end_sh = query_shared_vram_mib()
        stop[0] = True
        th.join(timeout=3)

    tim = res_j.get("timings", {})
    delta = ""
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            f.seek(prev)
            delta = f.read()

    m_acc = re.findall(r"drafts accepted (\d+) of (\d+)", delta)
    m_gen = re.findall(r"(\d+) generated in ([\d.]+) ms", delta)
    m_hit = re.findall(r"hit(?: rate)?[=:\s]+([\d.]+)%", delta, re.IGNORECASE)
    if not m_hit:
        m_hit = re.findall(r"cache hits? (\d+)/(\d+)", delta, re.IGNORECASE)

    tot_gen = sum(int(x[0]) for x in m_gen) or int(tim.get("predicted_n", 0) or 0)
    tot_gen_ms = sum(float(x[1]) for x in m_gen) if m_gen else float(tim.get("predicted_ms", 0.0) or 0.0)
    tot_acc = sum(int(x[0]) for x in m_acc) if m_acc else int(tim.get("draft_n_accepted", 0) or 0)
    wins = max(1, tot_gen - tot_acc)
    ms_per_win = round(tot_gen_ms / wins, 2) if tot_gen_ms > 0 else 0.0

    hit_rate = None
    if m_hit:
        last_h = m_hit[-1]
        if isinstance(last_h, tuple):
            hit_rate = round(100.0 * int(last_h[0]) / max(1, int(last_h[1])), 2)
        else:
            hit_rate = round(float(last_h), 2)

    msg = res_j.get("choices", [{}])[0].get("message", {}) if res_j.get("choices") else {}
    c = msg.get("content") or ""
    rs = msg.get("reasoning_content") or ""
    niah_hit = ((NEEDLE in c) or (NEEDLE in rs)) if (check_niah and status == "ok") else None
    sh_d = max(psh[0], round(end_sh - base_sh, 1) if (end_sh >= 0 and base_sh >= 0) else 0.0)
    avg_pwr = round(sum(pwrs) / len(pwrs), 1) if pwrs else -1.0

    prompt_n = int(tim.get("prompt_n", 0) or 0)
    pp = round(float(tim.get("prompt_per_second", 0.0) or 0.0), 2)
    ttft_s = round(float(tim.get("prompt_ms", 0.0) or 0.0) / 1000.0, 2)
    if ttft_s == 0.0 and prompt_n > 0 and pp > 0:
        ttft_s = round(prompt_n / pp, 2)

    row = {
        "arm": name,
        "model": model_key,
        "strata_version": STRATA_VERSION,
        "power_mode": POWER_MODE,
        "max_ctx": arm_cfg["max_ctx"],
        "kvr": arm_cfg.get("kvr", 0),
        "ec": arm_cfg.get("ec", 0),
        "res": arm_cfg["res"],
        "frac": arm_cfg["frac"],
        "spec": arm_cfg["spec"],
        "ple_io_actual": info["ple_io_actual"],
        "prefill_chunk": info["prefill_chunk"],
        "slots": info["slots"],
        "lp": info["lp"],
        "e1450": info["e1450"],
        "bucket": bucket,
        "prompt_n": prompt_n,
        "cache_n": int(tim.get("cache_n", 0) or 0),
        "predicted_n": int(tim.get("predicted_n", 0) or 0),
        "pp": pp,
        "ttft_s": ttft_s,
        "dec": round(float(tim.get("predicted_per_second", 0.0) or 0.0), 2),
        "ms_per_win": ms_per_win,
        "acc_win": round(tot_acc / wins, 3) if tot_gen > 0 else 0.0,
        "hit_rate_pct": hit_rate,
        "vram_mib": pv[0],
        "sh_d_mib": sh_d,
        "ram_gib": pram[0],
        "avg_pwr_w": avg_pwr,
        "max_temp_c": round(max_temp[0], 1),
        "niah_hit": niah_hit,
        "content_len": len(c),
        "reasoning_len": len(rs),
        "elapsed_s": round(el, 1),
        "status": status,
        "error": err_msg,
    }
    all_rows.append(row)
    save()
    log(
        f"  [{name} | {bucket}] status={status} prompt_n={prompt_n} cache_n={row['cache_n']} "
        f"pp={row['pp']} ttft={ttft_s}s dec={row['dec']} ms/w={ms_per_win} acc/w={row['acc_win']} "
        f"vram={pv[0]} sh_d={sh_d} ram={pram[0]}GiB pwr={avg_pwr}W temp={row['max_temp_c']}C niah={niah_hit}"
    )
    return row


ARMS = [
    # --- GSQ-RCO-IQ3_XXS ---
    {
        "name": "IQ3_128K_T1Best",
        "model": "GSQ-RCO-IQ3_XXS",
        "max_ctx": 131072,
        "kvr": 0,
        "ec": 1600,
        "res": 200,
        "frac": 0.25,
        "spec": 4,
        "mode": "128k_suite",
    },
    {
        "name": "IQ3_128K_ABest",
        "model": "GSQ-RCO-IQ3_XXS",
        "max_ctx": 131072,
        "kvr": 20480,
        "ec": 2200,
        "res": 100,
        "frac": 0.25,
        "spec": 4,
        "mode": "128k_suite",
    },
    {
        "name": "IQ3_256K",
        "model": "GSQ-RCO-IQ3_XXS",
        "max_ctx": 262144,
        "kvr": 20480,
        "ec": 2200,
        "res": 200,
        "frac": 0.25,
        "spec": 4,
        "mode": "niah_single",
        "bucket": "256K_NIAH",
        "lines": 10400,
        "timeout_s": 1800,
    },
    {
        "name": "IQ3_512K",
        "model": "GSQ-RCO-IQ3_XXS",
        "max_ctx": 524288,
        "kvr": 20480,
        "ec": 2200,
        "res": 200,
        "frac": 0.25,
        "spec": 4,
        "mode": "niah_single",
        "bucket": "512K_NIAH",
        "lines": 21100,
        "timeout_s": 2400,
    },
    {
        "name": "IQ3_1M",
        "model": "GSQ-RCO-IQ3_XXS",
        "max_ctx": 1048576,
        "kvr": 20480,
        "ec": 0,
        "res": 200,
        "frac": 0.25,
        "spec": 4,
        "mode": "niah_1m",
        "bucket": "1M_NIAH",
        "lines": 40800,
        "timeout_s": 4200,
    },
    # --- UD-IQ4_XS ---
    {
        "name": "IQ4_128K",
        "model": "UD-IQ4_XS",
        "max_ctx": 131072,
        "kvr": 0,
        "ec": 0,
        "res": 200,
        "frac": 0.20,
        "spec": 3,
        "mode": "128k_suite",
    },
    {
        "name": "IQ4_256K",
        "model": "UD-IQ4_XS",
        "max_ctx": 262144,
        "kvr": 0,
        "ec": 0,
        "res": 250,
        "frac": 0.15,
        "spec": 3,
        "mode": "niah_single",
        "bucket": "256K_NIAH",
        "lines": 10400,
        "timeout_s": 1800,
    },
    {
        "name": "IQ4_512K",
        "model": "UD-IQ4_XS",
        "max_ctx": 524288,
        "kvr": 65536,
        "ec": 0,
        "res": 250,
        "frac": 0.20,
        "spec": 3,
        "mode": "niah_single",
        "bucket": "512K_NIAH",
        "lines": 21100,
        "timeout_s": 2400,
    },
    {
        "name": "IQ4_1M",
        "model": "UD-IQ4_XS",
        "max_ctx": 1048576,
        "kvr": 20480,
        "ec": 0,
        "res": 250,
        "frac": 0.20,
        "spec": 3,
        "mode": "niah_1m",
        "bucket": "1M_NIAH",
        "lines": 40800,
        "timeout_s": 4800,
    },
    {
        "name": "IQ4_1M_Safe",
        "model": "UD-IQ4_XS",
        "max_ctx": 1048576,
        "kvr": 20480,
        "ec": 0,
        "res": 800,
        "frac": 0.20,
        "spec": 3,
        "mode": "niah_1m",
        "bucket": "1M_NIAH",
        "lines": 40800,
        "timeout_s": 4800,
    },
    {
        "name": "IQ4_1M_P512",
        "model": "UD-IQ4_XS",
        "max_ctx": 1048576,
        "kvr": 20480,
        "ec": 0,
        "res": 250,
        "frac": 0.20,
        "spec": 3,
        "prefill": 512,
        "mode": "niah_1m",
        "bucket": "1M_NIAH",
        "lines": 40800,
        "timeout_s": 4800,
    },
]

log(f"=== STARTING STRATA {STRATA_VERSION} BENCHMARK ({POWER_MODE}) ===")
log(f"Power scheme: {meta['power_scheme_raw']}")

for arm in ARMS:
    name = arm["name"]
    if name in COMPLETED_ARMS:
        log(f"SKIP already completed arm: {name}")
        continue
    log(f"\n--- ARM: {name} ({arm['model']}, ctx={arm['max_ctx']}) ---")
    proc, info, sf, ef = start_arm(arm)
    if proc is None:
        all_rows.append(
            {
                "arm": name,
                "model": arm["model"],
                "strata_version": STRATA_VERSION,
                "power_mode": POWER_MODE,
                "max_ctx": arm["max_ctx"],
                "kvr": arm.get("kvr", 0),
                "ec": arm.get("ec", 0),
                "res": arm["res"],
                "frac": arm["frac"],
                "spec": arm["spec"],
                "ple_io_actual": "unknown",
                "prefill_chunk": 0,
                "slots": -1,
                "lp": False,
                "e1450": False,
                "bucket": "LOAD",
                "prompt_n": 0,
                "cache_n": 0,
                "predicted_n": 0,
                "pp": 0.0,
                "ttft_s": 0.0,
                "dec": 0.0,
                "ms_per_win": 0.0,
                "acc_win": 0.0,
                "hit_rate_pct": None,
                "vram_mib": -1,
                "sh_d_mib": -1.0,
                "ram_gib": -1.0,
                "avg_pwr_w": -1.0,
                "max_temp_c": -1.0,
                "niah_hit": None,
                "content_len": 0,
                "reasoning_len": 0,
                "elapsed_s": 0.0,
                "status": "load_failed",
                "error": "engine failed to load",
            }
        )
        save()
        continue

    try:
        if arm["mode"] == "128k_suite":
            for i in (1, 2):
                run_req(arm, info, f"16K_{i}", make_prompt(f"{RUN_TAG}_{name}", 650, "16K", i), max_tokens=256, temp=0.6)
            for i in (1, 2):
                run_req(arm, info, f"126K_{i}", make_prompt(f"{RUN_TAG}_{name}", 5200, "126K", i), max_tokens=256, temp=0.6)
            for cn, cp in CODE_PROMPTS:
                run_req(arm, info, f"Code_{cn}", f"RunId={RUN_TAG}_{name}_{cn}\n{cp}", max_tokens=512, temp=0.6)
        elif arm["mode"] == "niah_single":
            run_req(
                arm,
                info,
                arm["bucket"],
                make_niah(f"{RUN_TAG}_{name}", arm["lines"]),
                max_tokens=256,
                temp=0.0,
                check_niah=True,
                timeout_s=arm["timeout_s"],
            )
        elif arm["mode"] == "niah_1m":
            sm = run_req(
                arm,
                info,
                "1M_Smoke",
                f"RunId={RUN_TAG}_{name}_smoke. Reply with OK in 5 words.",
                max_tokens=32,
                temp=0.0,
                check_niah=False,
                timeout_s=180,
            )
            if sm["status"] == "ok":
                run_req(
                    arm,
                    info,
                    arm["bucket"],
                    make_niah(f"{RUN_TAG}_{name}", arm["lines"]),
                    max_tokens=256,
                    temp=0.0,
                    check_niah=True,
                    timeout_s=arm["timeout_s"],
                )
    finally:
        stop_strata_all()
        sf.close()
        ef.close()

stop_strata_all()
meta["end_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
meta["status"] = "completed"
save()
log(f"=== ALL ARMS COMPLETED: {SUMMARY_JSON} ===")
