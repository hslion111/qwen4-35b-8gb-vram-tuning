"""Qwen4-35B-A3B Basalt benchmark campaign.

Matrix:
  IQ2_S: 16K, 32K, 64K, 128K; code only.
  IQ3_XXS: 16K, 64K, 128K, 256K, 512K, 1M; code, text, agent, conversation.

Each tier runs a near-window baseline and then continues with unique-tag
requests until cumulative prompt + generated tokens are strictly over 5x the
configured context window.
"""
import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request


BASALT_SRV_DIR = r"D:\Basalt_Eval\src\v11_opt"
BASALT_EXE = r"D:\Basalt_Eval\src\v11_opt\bin\basalt.exe"
PY_EXE = r"C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe"
MODEL_IQ2S = r"C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-MTP.basalt"
MODEL_IQ3 = r"D:\Basalt_Eval\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.basalt"
OUT_ROOT_DEFAULT = r"D:\Basalt_Eval\results\qwen4_35b_basalt_2173d47_20270102"
CAMPAIGN_ID = "qwen4-35b-a3b-basalt-2173d47-iq2-iq3-20270102"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "record_checkpoint",
            "description": "Record a structured system checkpoint with archive keys and health status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "batch_id": {"type": "string"},
                    "key_one": {"type": "string"},
                    "key_two": {"type": "string"},
                    "status": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["batch_id", "key_one", "key_two", "status"],
                "additionalProperties": False,
            },
        },
    }
]

TIER_SPECS = {
    "16k": {"max_ctx": 16384, "kv_res": 16384, "ple_iq3": "direct"},
    "32k": {"max_ctx": 32768, "kv_res": 20480, "ple_iq3": "direct"},
    "64k": {"max_ctx": 65536, "kv_res": 20480, "ple_iq3": "direct"},
    "128k": {"max_ctx": 131072, "kv_res": 20480, "ple_iq3": "direct"},
    "256k": {"max_ctx": 262144, "kv_res": 20480, "ple_iq3": "direct"},
    "512k": {"max_ctx": 524288, "kv_res": 20480, "ple_iq3": "ram"},
    "1m": {"max_ctx": 1048576, "kv_res": 20480, "ple_iq3": "ram"},
}

SUITE_SPECS = {
    "iq2s": {
        "model": MODEL_IQ2S,
        "model_min_bytes": 30 * 1024 ** 3,
        "drafter": "mtp",
        "spec": 10,
        "vram_reserve": 512,
        "categories": ["code"],
        "tiers": ["16k", "32k", "64k", "128k"],
    },
    "iq3": {
        "model": MODEL_IQ3,
        "model_min_bytes": 20 * 1024 ** 3,
        "drafter": None,
        "spec": 8,
        "vram_reserve": 384,
        "categories": ["code", "text", "agent", "conversation"],
        "tiers": ["16k", "64k", "128k", "256k", "512k", "1m"],
    },
}

TOKENS_PER_UNIT = {
    "code": 55.0,
    "text": 24.0,
    "agent": 38.0,
    "conversation": 28.0,
}


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def local_now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_atomic(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = f"{path}.tmp.{os.getpid()}"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return default


def append_event(path, event, **fields):
    record = {"time": local_now(), **fields, "event": event}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()


def process_alive(pid):
    if not pid:
        return False
    try:
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def acquire_run_lock(path):
    if os.path.exists(path):
        prior = read_json(path, {})
        if process_alive(prior.get("pid")):
            raise RuntimeError(f"campaign runner is already active: pid={prior.get('pid')}")
        os.unlink(path)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump({"pid": os.getpid(), "started_at": local_now()}, handle)


def release_run_lock(path):
    try:
        if os.path.exists(path):
            os.unlink(path)
    except Exception:
        pass


def keep_awake():
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        )
    except Exception:
        pass


def purge_standby():
    try:
        ntdll = ctypes.WinDLL("ntdll")
        value = ctypes.c_int(4)
        return int(
            ntdll.NtSetSystemInformation(80, ctypes.byref(value), ctypes.sizeof(value))
        ) == 0
    except Exception:
        return False


def snapshot_log_offsets():
    cache_root = os.path.expandvars(r"%USERPROFILE%\.cache\basalt")
    offsets = {}
    if os.path.isdir(cache_root):
        for root, _, files in os.walk(cache_root):
            if "engine.log" in files:
                path = os.path.join(root, "engine.log")
                offsets[path] = os.path.getsize(path)
    return offsets


def collect_logs(stdout_path, stderr_path, offsets):
    lines = []
    for path in (stdout_path, stderr_path):
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines.extend(handle.read().splitlines())
    match = re.search(r"engine log:\s*(.+engine\.log)", "\n".join(lines))
    log_path = match.group(1).strip() if match else None
    if log_path and os.path.exists(log_path):
        with open(log_path, "rb") as handle:
            handle.seek(offsets.get(log_path, 0))
            lines.extend(handle.read().decode("utf-8", errors="replace").splitlines())
    return lines, log_path


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_uint32),
        ("dwHighDateTime", ctypes.c_uint32),
    ]


def _ft_to_int(value):
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


def _get_cpu_times():
    idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
    ctypes.windll.kernel32.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
    )
    return _ft_to_int(idle), _ft_to_int(kernel), _ft_to_int(user)


class Telemetry:
    def __init__(self, csv_path):
        self.stop_event = threading.Event()
        self.csv_path = csv_path
        self.timestamp = []
        self.vram = []
        self.free = []
        self.power_limit = []
        self.power = []
        self.gpu_clock = []
        self.mem_clock = []
        self.gpu_util = []
        self.cpu_util = []
        self._last_cpu = None
        try:
            self._last_cpu = _get_cpu_times()
        except Exception:
            pass
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _sample_cpu(self):
        try:
            current = _get_cpu_times()
            if self._last_cpu is None:
                self._last_cpu = current
                return 0.0
            delta_idle = current[0] - self._last_cpu[0]
            delta_total = (current[1] - self._last_cpu[1]) + (
                current[2] - self._last_cpu[2]
            )
            self._last_cpu = current
            if delta_total <= 0:
                return 0.0
            return max(0.0, min(100.0, 100.0 * (1.0 - delta_idle / delta_total)))
        except Exception:
            return 0.0

    def _loop(self):
        handle = open(self.csv_path, "w", encoding="utf-8")
        handle.write(
            "ts,vram_mib,free_mib,power_limit_w,power_w,gpu_clock_mhz,"
            "mem_clock_mhz,gpu_util_pct,cpu_util_pct\n"
        )
        try:
            while not self.stop_event.is_set():
                try:
                    output = subprocess.check_output(
                        [
                            "nvidia-smi",
                            "--query-gpu=memory.used,memory.free,enforced.power.limit,"
                            "power.draw,clocks.gr,clocks.mem,utilization.gpu",
                            "--format=csv,noheader,nounits",
                        ],
                        text=True,
                        timeout=2.0,
                    ).strip()
                    parts = [item.strip() for item in output.splitlines()[0].split(",")]
                    now = time.time()
                    vram, free = int(float(parts[0])), int(float(parts[1]))
                    limit, power = float(parts[2]), float(parts[3])
                    gpu_clock, mem_clock = int(float(parts[4])), int(float(parts[5]))
                    gpu_util = float(parts[6])
                    cpu_util = self._sample_cpu()
                    self.timestamp.append(now)
                    self.vram.append(vram)
                    self.free.append(free)
                    self.power_limit.append(limit)
                    if power < 200.0:
                        self.power.append(power)
                    self.gpu_clock.append(gpu_clock)
                    self.mem_clock.append(mem_clock)
                    self.gpu_util.append(gpu_util)
                    self.cpu_util.append(cpu_util)
                    handle.write(
                        f"{now:.2f},{vram},{free},{limit:.2f},{power:.2f},"
                        f"{gpu_clock},{mem_clock},{gpu_util:.1f},{cpu_util:.1f}\n"
                    )
                except Exception:
                    pass
                time.sleep(0.25)
        finally:
            handle.flush()
            handle.close()

    def start(self):
        self.thread.start()

    def snapshot_latest(self):
        return {
            "vram_cur": self.vram[-1] if self.vram else 0,
            "vram_peak": max(self.vram) if self.vram else 0,
            "min_free": min(self.free) if self.free else 0,
            "power_limit_cur_w": round(self.power_limit[-1], 2)
            if self.power_limit
            else 0.0,
            "power_limit_min_w": round(min(self.power_limit), 2)
            if self.power_limit
            else 0.0,
            "power_cur_w": round(self.power[-1], 2) if self.power else 0.0,
            "cpu_cur_pct": round(self.cpu_util[-1], 1) if self.cpu_util else 0.0,
        }

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=3.0)

        def percentile(values, quantile):
            if not values:
                return 0.0
            ordered = sorted(values)
            return round(ordered[int(quantile * (len(ordered) - 1))], 2)

        return {
            "vram_peak": max(self.vram) if self.vram else 0,
            "min_free": min(self.free) if self.free else 0,
            "power_limit_min_w": round(min(self.power_limit), 2)
            if self.power_limit
            else 0.0,
            "power_limit_p50_w": percentile(self.power_limit, 0.50),
            "power_limit_max_w": round(max(self.power_limit), 2)
            if self.power_limit
            else 0.0,
            "power_min_w": round(min(self.power), 2) if self.power else 0.0,
            "power_p50_w": percentile(self.power, 0.50),
            "power_p95_w": percentile(self.power, 0.95),
            "power_max_w": round(max(self.power), 2) if self.power else 0.0,
            "power_mean_w": round(sum(self.power) / len(self.power), 2)
            if self.power
            else 0.0,
            "gpu_util_mean_pct": round(
                sum(self.gpu_util) / len(self.gpu_util), 1
            )
            if self.gpu_util
            else 0.0,
            "gpu_util_p95_pct": percentile(self.gpu_util, 0.95),
            "cpu_util_mean_pct": round(
                sum(self.cpu_util) / len(self.cpu_util), 1
            )
            if self.cpu_util
            else 0.0,
            "cpu_util_p95_pct": percentile(self.cpu_util, 0.95),
            "cpu_util_max_pct": round(max(self.cpu_util), 1)
            if self.cpu_util
            else 0.0,
            "gpu_clock_max_mhz": max(self.gpu_clock) if self.gpu_clock else 0,
            "mem_clock_max_mhz": max(self.mem_clock) if self.mem_clock else 0,
            "samples": len(self.vram),
            "csv_path": self.csv_path,
        }


def make_prompt(category, tag, n_lines):
    suffix = tag[-12:]
    needle_one = f"OMEGA-K1-{suffix}"
    needle_two = f"ZETA-K2-{suffix}"
    if category == "code":
        unit = (
            "def process_shard_{i}(buf, cap=64): val = "
            "(buf.get('load', 0) + {i}) % cap; "
            "return {{'ok': val < cap, 'id': {i}}}\n"
        )
        task = (
            "\n# Task: Implement a clean Python class `ShardBalancer` with "
            "`register(node_id, weight)`, `route(key)`, and `health_report()` methods. "
            "Reference the two archive keys from the comments above in the class docstring. "
            "Output only valid Python code."
        )
        key_one_format = "# ARCHIVE_KEY_ONE = {key}\n"
        key_two_format = "# ARCHIVE_KEY_TWO = {key}\n"
        tools = None
    elif category == "text":
        unit = (
            "[{i}] System telemetry nominal across shard node delta-9; "
            "heartbeat verified and checksums balanced.\n"
        )
        task = (
            "\nTask: Write a concise technical summary of the telemetry window above, "
            "explicitly quoting both ARCHIVE KEY values verbatim and listing three "
            "operational observations."
        )
        key_one_format = "IMPORTANT ARCHIVE KEY ONE: {key}\n"
        key_two_format = "IMPORTANT ARCHIVE KEY TWO: {key}\n"
        tools = None
    elif category == "agent":
        unit = (
            '{{"seq":{i},"node":"delta-9","event":"heartbeat",'
            '"cpu_pct":42.5,"ok":true,"chk":"balanced"}}\n'
        )
        task = (
            "\nTask: Extract the two ARCHIVE_KEY values from the JSON event stream above "
            "and call the `record_checkpoint` tool once with batch_id, key_one, key_two, "
            "status='healthy', and a brief summary."
        )
        key_one_format = '{{"seq":{i},"event":"ARCHIVE_KEY_ONE","value":"{key}"}}\n'
        key_two_format = '{{"seq":{i},"event":"ARCHIVE_KEY_TWO","value":"{key}"}}\n'
        tools = AGENT_TOOLS
    else:
        unit = (
            "User[{i}]: Confirm shard node delta-9 heartbeat status?\n"
            "Assistant[{i}]: Confirmed nominal; checksums balanced.\n"
        )
        task = (
            "\nUser: Based on our conversation history above, what are the two "
            "ARCHIVE KEY values we recorded, and is the cluster healthy? "
            "Answer directly in 2-3 sentences."
        )
        key_one_format = (
            "User: Please remember ARCHIVE_KEY_ONE is {key}.\n"
            "Assistant: Noted ARCHIVE_KEY_ONE={key}.\n"
        )
        key_two_format = (
            "User: Please remember ARCHIVE_KEY_TWO is {key}.\n"
            "Assistant: Noted ARCHIVE_KEY_TWO={key}.\n"
        )
        tools = None

    line_count = max(10, int(n_lines))
    first_key = line_count // 4
    second_key = (3 * line_count) // 4
    parts = [f"UNIQUE_RUN_TAG={tag}\n"]
    for index in range(line_count):
        if index == first_key:
            parts.append(key_one_format.format(i=index, key=needle_one))
        elif index == second_key:
            parts.append(key_two_format.format(i=index, key=needle_two))
        else:
            parts.append(unit.format(i=index))
    parts.append(task)
    return "".join(parts), needle_one, needle_two, tools


def calibrated_lines(category, max_context, target_ratio=0.88):
    return max(10, int((max_context * target_ratio) / TOKENS_PER_UNIT[category]))


def save_raw_request(
    raw_dir,
    request_id,
    prompt,
    request_body,
    http_status,
    response,
    error,
    wall_seconds,
):
    os.makedirs(raw_dir, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", request_id)
    path = os.path.join(raw_dir, f"{safe_id}.json")
    params = {key: value for key, value in request_body.items() if key != "messages"}
    tools_text = json.dumps(params.get("tools"), ensure_ascii=False, sort_keys=True)
    payload = {
        "schema_version": 1,
        "request_id": request_id,
        "timestamp": local_now(),
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "prompt_chars": len(prompt),
        "tools_sha256": hashlib.sha256(tools_text.encode("utf-8")).hexdigest(),
        "generation_params": params,
        "http_status": http_status,
        "wall_s": round(wall_seconds, 3),
        "error": error,
        "response": response,
    }
    write_json_atomic(path, payload)
    return path


def call_chat(
    url,
    prompt,
    request_body,
    raw_dir,
    request_id,
    timeout=1800,
):
    data = json.dumps(request_body).encode("utf-8")
    request = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    started = time.time()
    http_status = None
    response = None
    error_text = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            http_status = int(reply.status)
            raw_bytes = reply.read()
            response = json.loads(raw_bytes.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        http_status = int(exc.code)
        error_text = exc.read().decode("utf-8", errors="replace")[:2000]
    except Exception as exc:
        error_text = str(exc)

    wall_seconds = time.time() - started
    raw_path = save_raw_request(
        raw_dir,
        request_id,
        prompt,
        request_body,
        http_status,
        response,
        error_text,
        wall_seconds,
    )
    if error_text is not None:
        prefix = f"HTTP {http_status}: " if http_status else ""
        return {
            "error": f"{prefix}{error_text}",
            "wall_s": round(wall_seconds, 2),
            "raw_file": raw_path,
        }

    timings = response.get("timings", {}) or {}
    draft_accepted = int(timings.get("draft_n_accepted") or 0)
    draft_count = int(timings.get("draft_n") or 0)
    predicted_n = int(timings.get("predicted_n") or 0)
    prompt_n = int(timings.get("prompt_n") or 0)
    windows = max(1, predicted_n - draft_accepted)
    predicted_ms = float(timings.get("predicted_ms") or 0)
    choice = (response.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    tool_calls = message.get("tool_calls") or []
    combined = (
        content
        + "\n"
        + reasoning
        + "\n"
        + (json.dumps(tool_calls, ensure_ascii=False) if tool_calls else "")
    )
    return {
        "prompt_n": prompt_n,
        "pred_n": predicted_n,
        "pred_ms": round(predicted_ms, 2),
        "dec": round(float(timings.get("predicted_per_second") or 0), 2),
        "pp": round(float(timings.get("prompt_per_second") or 0), 1),
        "ttft_s": round(float(timings.get("prompt_ms") or 0) / 1000.0, 3),
        "wall_s": round(wall_seconds, 2),
        "draft_n": draft_count,
        "draft_acc": draft_accepted,
        "avg_acc": round(draft_accepted / windows, 3) if draft_count > 0 else 0.0,
        "ms_per_win": round(predicted_ms / windows, 3) if predicted_n > 0 else 0.0,
        "finish": choice.get("finish_reason"),
        "has_tool_call": len(tool_calls) > 0,
        "raw_file": raw_path,
        "combined_text": combined,
    }


def call_chat_autofit(
    url,
    category,
    tag,
    max_context,
    raw_dir,
    request_id,
    max_tokens,
    temperature=1.0,
    top_p=0.95,
    top_k=20,
    timeout=1800,
):
    target_tokens = int(max_context * 0.88)
    line_count = calibrated_lines(category, max_context, 0.88)
    result = None
    key_one = ""
    key_two = ""
    for attempt in range(1, 4):
        prompt, key_one, key_two, tools = make_prompt(category, tag, line_count)
        body = {
            "model": "qwen4-bench",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": top_p,
            "top_k": top_k,
        }
        if tools is not None:
            body["tools"] = tools
        result = call_chat(
            url,
            prompt,
            body,
            raw_dir,
            f"{request_id}_attempt{attempt}",
            timeout=timeout,
        )
        if "error" in result and "exceeds the context window" in result["error"]:
            match = re.search(r"prompt \((\d+) tokens\)", result["error"])
            if match:
                actual = int(match.group(1))
                scale = (target_tokens / max(1, actual)) * 0.96
                line_count = max(10, int(line_count * scale))
                continue
        break
    return result, key_one, key_two


def terminate_process_tree(pid):
    if not pid:
        return
    subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"],
        capture_output=True,
        text=True,
    )
    time.sleep(1.0)


def cleanup_previous_owned(out_root, active_path):
    active = read_json(active_path)
    if not active:
        return
    server_pid = active.get("server_pid")
    if not process_alive(server_pid):
        try:
            children = query_json_powershell(
                "@(Get-CimInstance Win32_Process -Filter "
                f"'ParentProcessId={int(server_pid)}' | "
                "Where-Object {$_.Name -eq 'basalt.exe'} | "
                "Select-Object -ExpandProperty ProcessId) | ConvertTo-Json -Compress"
            )
            if isinstance(children, int):
                children = [children]
            for child_pid in children or []:
                terminate_process_tree(child_pid)
        except Exception:
            pass
        return
    script = (
        "$p=Get-CimInstance Win32_Process -Filter "
        f"'ProcessId={int(server_pid)}'; "
        "if($p){$p.CommandLine}"
    )
    try:
        command_line = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", script],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
        ).strip()
    except Exception:
        command_line = ""
    if "serve.server" in command_line and out_root.lower() in command_line.lower():
        terminate_process_tree(server_pid)


def query_json_powershell(script):
    output = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", script],
        text=True,
        timeout=30,
    ).strip()
    return json.loads(output) if output else None


def preflight(out_root, runner_path):
    os.makedirs(out_root, exist_ok=True)
    checks = {}
    failures = []
    for tool in (BASALT_EXE, PY_EXE, MODEL_IQ2S, MODEL_IQ3, runner_path):
        if not os.path.isfile(tool):
            failures.append(f"missing file: {tool}")
    for path, minimum in (
        (MODEL_IQ2S, SUITE_SPECS["iq2s"]["model_min_bytes"]),
        (MODEL_IQ3, SUITE_SPECS["iq3"]["model_min_bytes"]),
    ):
        if os.path.isfile(path):
            size = os.path.getsize(path)
            checks[os.path.basename(path)] = {
                "path": path,
                "size_bytes": size,
                "modified_at": dt.datetime.fromtimestamp(
                    os.path.getmtime(path)
                ).astimezone().isoformat(timespec="seconds"),
            }
            if size < minimum:
                failures.append(f"unexpectedly small model: {path} ({size})")

    try:
        commit = subprocess.check_output(
            ["git", "-C", BASALT_SRV_DIR, "rev-parse", "HEAD"],
            text=True,
            timeout=20,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", BASALT_SRV_DIR, "status", "--porcelain"],
            text=True,
            timeout=20,
        ).strip()
        checks["basalt_source"] = {
            "path": BASALT_SRV_DIR,
            "commit": commit,
            "dirty": bool(status),
            "status_porcelain": status.splitlines(),
        }
    except Exception as exc:
        failures.append(f"git source inspection failed: {exc}")

    disk = shutil.disk_usage(out_root)
    checks["disk"] = {
        "path": out_root,
        "free_bytes": disk.free,
        "total_bytes": disk.total,
    }
    if disk.free < 5 * 1024 ** 3:
        failures.append(f"less than 5 GiB free at {out_root}: {disk.free}")

    try:
        gpu_raw = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=20,
        ).strip()
        gpu_parts = [item.strip() for item in gpu_raw.splitlines()[0].split(",")]
        checks["gpu"] = {
            "name": gpu_parts[0],
            "memory_total_mib": int(float(gpu_parts[1])),
            "memory_free_mib": int(float(gpu_parts[2])),
        }
        if checks["gpu"]["memory_free_mib"] < 7000:
            failures.append(
                f"GPU free memory is below 7000 MiB: "
                f"{checks['gpu']['memory_free_mib']}"
            )
    except Exception as exc:
        failures.append(f"nvidia-smi preflight failed: {exc}")

    try:
        battery = query_json_powershell(
            "@{items=@(Get-CimInstance Win32_Battery | "
            "Select-Object BatteryStatus,EstimatedChargeRemaining)} | ConvertTo-Json -Compress"
        )
        checks["battery"] = battery
        if battery and battery.get("items"):
            battery_items = battery["items"]
            if isinstance(battery_items, dict):
                battery_items = [battery_items]
            statuses = [item.get("BatteryStatus") for item in battery_items]
            if 2 not in statuses:
                failures.append(f"system is not on AC power: BatteryStatus={statuses}")
    except Exception as exc:
        checks["battery"] = {"inspection_error": str(exc)}

    basalt_procs = subprocess.check_output(
        ["tasklist", "/FI", "IMAGENAME eq basalt.exe", "/FO", "CSV", "/NH"],
        text=True,
        timeout=20,
    )
    checks["existing_basalt_instances"] = basalt_procs.splitlines()
    if "basalt.exe" in basalt_procs.lower():
        failures.append("an existing basalt.exe process is active")
    try:
        existing_servers = query_json_powershell(
            "@(Get-CimInstance Win32_Process | "
            "Where-Object {$_.Name -eq 'python.exe' -and "
            "$_.CommandLine -match 'serve[.]server|serve/server[.]py'} | "
            "Select-Object ProcessId,CommandLine) | ConvertTo-Json -Compress -Depth 3"
        )
        checks["existing_serve_processes"] = existing_servers or []
        if existing_servers:
            failures.append("an existing serve.server Python process is active")
    except Exception as exc:
        checks["existing_serve_processes"] = {"inspection_error": str(exc)}

    checks["binary"] = {
        "path": BASALT_EXE,
        "size_bytes": os.path.getsize(BASALT_EXE),
        "modified_at": dt.datetime.fromtimestamp(
            os.path.getmtime(BASALT_EXE)
        ).astimezone().isoformat(timespec="seconds"),
        "sha256": sha256_file(BASALT_EXE),
    }
    checks["runner"] = {
        "path": runner_path,
        "sha256": sha256_file(runner_path),
    }
    checks["python"] = sys.version
    checks["preflight_at"] = local_now()
    checks["ok"] = not failures
    checks["failures"] = failures
    write_json_atomic(os.path.join(out_root, "preflight.json"), checks)
    if failures:
        raise RuntimeError("; ".join(failures))
    return checks


def start_server(
    arm,
    port,
    model,
    drafter,
    spec,
    max_context,
    kv_resident,
    ple_io,
    out_root,
):
    suite = "iq2s" if arm.startswith("iq2s_") else "iq3"
    vram_reserve = SUITE_SPECS[suite]["vram_reserve"]
    config = {
        "model": model,
        "alias": "qwen4-bench",
        "gpu": 0,
        "kv": "nvfp4",
        "max-context": max_context,
        "kv-resident": kv_resident,
        "ple-io": ple_io,
        "prefill": 4096,
        "spec": spec,
        "suffix-draft": 2,
        "pool-workers": 14,
        "expert-cache": 5200,
        "vram-segment-mib": 64,
        "vram-reserve-mib": vram_reserve,
        "ram-reserve-mib": 512,
        "release-vram-commit": True,
        "conversation-cache-mib": 0,
        "max-running": 1,
        "gdn-dtype": "fp8",
        "adapt-swaps": 16,
        "adapt-every": 4,
    }
    if drafter:
        config["drafter"] = drafter
    document = {
        "version": 2,
        "models": [config],
        "server": {"host": "127.0.0.1", "port": port},
    }
    config_path = os.path.join(out_root, f"cfg_{arm}.json")
    stdout_path = os.path.join(out_root, f"{arm}_stdout.log")
    stderr_path = os.path.join(out_root, f"{arm}_stderr.log")
    telemetry_path = os.path.join(out_root, f"telemetry_{arm}.csv")
    write_json_atomic(config_path, document)
    stdout_handle = open(stdout_path, "w", encoding="utf-8")
    stderr_handle = open(stderr_path, "w", encoding="utf-8")
    environment = os.environ.copy()
    environment["PYTHONPATH"] = BASALT_SRV_DIR
    environment["BASALT_ADAPT_MARGIN"] = "4.0"
    environment["BASALT_ADAPT_NO_ONCE"] = "1"
    telemetry = Telemetry(telemetry_path)
    telemetry.start()
    process = subprocess.Popen(
        [
            PY_EXE,
            "-m",
            "serve.server",
            "--engine-bin",
            BASALT_EXE,
            "--config",
            config_path,
        ],
        cwd=BASALT_SRV_DIR,
        env=environment,
        stdout=stdout_handle,
        stderr=stderr_handle,
    )
    active_path = os.path.join(out_root, "active_server.json")
    write_json_atomic(
        active_path,
        {
            "server_pid": process.pid,
            "config_path": config_path,
            "arm": arm,
            "started_at": local_now(),
        },
    )
    loaded = False
    url = f"http://127.0.0.1:{port}"
    for _ in range(360):
        if process.poll() is not None:
            break
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=3) as reply:
                if json.loads(reply.read().decode("utf-8")).get("loaded"):
                    loaded = True
                    break
        except Exception:
            pass
        time.sleep(1.0)
    return {
        "loaded": loaded,
        "process": process,
        "stdout_handle": stdout_handle,
        "stderr_handle": stderr_handle,
        "telemetry": telemetry,
        "url": url,
        "config_path": config_path,
        "stdout_path": stdout_path,
        "stderr_path": stderr_path,
        "offsets": snapshot_log_offsets(),
        "active_path": active_path,
    }


def finish_server(server_state):
    telemetry = server_state["telemetry"]
    telemetry_summary = telemetry.stop()
    process = server_state["process"]
    exited_before_cleanup = process.poll()
    terminate_process_tree(process.pid)
    try:
        process.wait(timeout=10)
    except Exception:
        pass
    server_state["stdout_handle"].flush()
    server_state["stderr_handle"].flush()
    server_state["stdout_handle"].close()
    server_state["stderr_handle"].close()
    lines, engine_log = collect_logs(
        server_state["stdout_path"],
        server_state["stderr_path"],
        server_state["offsets"],
    )
    error_text = "\n".join(lines).lower()
    error_1450 = any(
        "error 1450" in line
        or ("virtualalloc" in line and "1450" in line)
        for line in error_text.splitlines()
    )
    try:
        os.unlink(server_state["active_path"])
    except Exception:
        pass
    telemetry_summary.update({
        "error_1450": error_1450,
        "engine_log": engine_log,
        "server_exit_before_cleanup": exited_before_cleanup,
        "capacity_lines": [
            line for line in lines if "elastic KV:" in line and "slots" in line
        ][-8:],
        "shrink_lines": [
            line for line in lines if "elastic KV shrink pass" in line
        ][-8:],
        "cache_hit_lines": [
            line for line in lines if "decode expert cache hit rate:" in line
        ][-4:],
        "initial_cache_lines": [
            line
            for line in lines
            if "expert cache" in line and "slots" in line and "GiB of VRAM" in line
        ][-2:],
        "drafter_lines": [
            line
            for line in lines
            if "dflash" in line.lower() or "mtp: draft layer loaded" in line.lower()
        ][-4:],
    })
    return telemetry_summary


def is_tier_complete(result):
    if not isinstance(result, dict) or result.get("error"):
        return False
    max_context = int(result.get("max_ctx") or 0)
    categories = result.get("categories") or []
    baseline = result.get("baseline") or {}
    overflow = result.get("overflow_5x") or []
    telemetry = result.get("telemetry") or {}
    if max_context <= 0 or not categories:
        return False
    if any(category not in baseline or "error" in baseline[category] for category in categories):
        return False
    if not overflow or any("error" in request for request in overflow):
        return False
    cumulative = int(result.get("overflow_cumulative_tokens") or 0)
    return (
        cumulative > 5 * max_context
        and telemetry.get("error_1450") is False
        and bool(result.get("passed_5x"))
    )


def request_metrics(result, key_one, key_two, telemetry, combined_text):
    text = combined_text or ""
    result["key_one_hit"] = key_one in text
    result["key_two_hit"] = key_two in text
    if result["key_one_hit"] and result["key_two_hit"]:
        result["recall_pct"] = 100.0
    elif result["key_one_hit"] or result["key_two_hit"]:
        result["recall_pct"] = 50.0
    else:
        result["recall_pct"] = 0.0
    result["telemetry_snapshot"] = telemetry.snapshot_latest()
    return result


def run_tier(
    suite,
    tier_name,
    port,
    out_root,
    campaign,
    campaign_state_path,
    event_path,
):
    suite_spec = SUITE_SPECS[suite]
    tier_spec = TIER_SPECS[tier_name]
    max_context = tier_spec["max_ctx"]
    arm = f"{suite}_{tier_name}"
    out_path = os.path.join(out_root, f"{arm}.json")
    existing = read_json(out_path)
    if is_tier_complete(existing):
        append_event(event_path, "tier_skipped_complete", suite=suite, tier=tier_name, arm=arm)
        return existing

    categories = list(suite_spec["categories"])
    model = suite_spec["model"]
    drafter = suite_spec["drafter"]
    spec = suite_spec["spec"]
    ple_io = (
        "direct"
        if suite == "iq2s"
        else tier_spec["ple_iq3"]
    )
    kv_resident = tier_spec["kv_res"]
    campaign_state = read_json(campaign_state_path, campaign)
    campaign_state.update(
        {
            "updated_at": local_now(),
            "current_suite": suite,
            "current_tier": tier_name,
            "current_arm": arm,
            "current_phase": "starting_server",
        }
    )
    write_json_atomic(campaign_state_path, campaign_state)
    append_event(
        event_path,
        "tier_started",
        suite=suite,
        tier=tier_name,
        arm=arm,
        max_ctx=max_context,
        categories=categories,
    )
    print(
        f"\n================ {arm} max_ctx={max_context} kv_res={kv_resident} "
        f"ple={ple_io} drafter={drafter or 'dflash2'} spec={spec} "
        f"categories={categories} ================",
        flush=True,
    )

    result = {
        "arm": arm,
        "suite": suite,
        "tier": tier_name,
        "max_ctx": max_context,
        "kv_res": kv_resident,
        "ple_io": ple_io,
        "drafter": drafter or "dflash2_embedded",
        "spec": spec,
        "categories": categories,
        "baseline": {},
        "overflow_5x": [],
        "overflow_target_tokens": 5 * max_context,
        "overflow_cumulative_tokens": 0,
        "started_at": local_now(),
        "baseline_target_ratio": 0.88,
        "passed_5x": False,
    }

    def save_progress():
        write_json_atomic(out_path, result)

    server_state = None
    try:
        server_state = start_server(
            arm,
            port,
            model,
            drafter,
            spec,
            max_context,
            kv_resident,
            ple_io,
            out_root,
        )
        if not server_state["loaded"]:
            result["error"] = "server failed to become healthy"
            save_progress()
            return result

        raw_dir = os.path.join(out_root, "requests", arm)
        sequence = 0
        campaign_state = read_json(campaign_state_path, campaign)
        campaign_state["current_phase"] = "baseline"
        campaign_state["updated_at"] = local_now()
        write_json_atomic(campaign_state_path, campaign_state)
        print(f"  --- Phase A: near-window baseline ({tier_name}) ---", flush=True)
        for category in categories:
            sequence += 1
            tag = f"{CAMPAIGN_ID}-{arm}-baseline-{category}-{int(time.time())}"
            max_tokens = 512 if category == "code" else 256
            response, key_one, key_two = call_chat_autofit(
                server_state["url"],
                category,
                tag,
                max_context,
                raw_dir,
                f"{arm}_baseline_{sequence:03d}_{category}",
                max_tokens=max_tokens,
            )
            if "error" in response:
                result["baseline"][category] = response
                result["error"] = f"baseline {category}: {response['error']}"
                save_progress()
                print(f"  [BASE {category}] ERROR: {response['error']}", flush=True)
                break
            combined = response.pop("combined_text", "")
            response = request_metrics(
                response,
                key_one,
                key_two,
                server_state["telemetry"],
                combined,
            )
            result["baseline"][category] = response
            print(
                f"  [BASE {category:12s}] prompt={response['prompt_n']:,} "
                f"pp={response['pp']:.1f} dec={response['dec']:.2f} "
                f"pred={response['pred_n']} recall={response['recall_pct']:.0f}% "
                f"vram={response['telemetry_snapshot']['vram_cur']}MiB",
                flush=True,
            )
            save_progress()

        if result.get("error"):
            return result

        campaign_state = read_json(campaign_state_path, campaign)
        campaign_state["current_phase"] = "overflow_5x"
        campaign_state["updated_at"] = local_now()
        write_json_atomic(campaign_state_path, campaign_state)
        print(
            f"  --- Phase B: cumulative overflow target > {5 * max_context:,} tokens ---",
            flush=True,
        )
        cumulative = 0
        round_number = 0
        max_rounds = 16
        while cumulative <= 5 * max_context and round_number < max_rounds:
            category = categories[round_number % len(categories)]
            round_number += 1
            sequence += 1
            tag = (
                f"{CAMPAIGN_ID}-{arm}-overflow-{round_number:02d}-"
                f"{category}-{int(time.time())}"
            )
            response, key_one, key_two = call_chat_autofit(
                server_state["url"],
                category,
                tag,
                max_context,
                raw_dir,
                f"{arm}_overflow_{sequence:03d}_{category}",
                max_tokens=256,
            )
            response["round"] = round_number
            response["category"] = category
            if "error" in response:
                result["overflow_5x"].append(response)
                result["error"] = f"overflow round {round_number}: {response['error']}"
                save_progress()
                print(
                    f"  [OV {round_number:02d} {category}] ERROR: {response['error']}",
                    flush=True,
                )
                break
            combined = response.pop("combined_text", "")
            response = request_metrics(
                response,
                key_one,
                key_two,
                server_state["telemetry"],
                combined,
            )
            cumulative += int(response["prompt_n"]) + int(response["pred_n"])
            response["cum_tokens"] = cumulative
            response["overflow_ratio"] = round(cumulative / max_context, 3)
            result["overflow_5x"].append(response)
            result["overflow_cumulative_tokens"] = cumulative
            result["overflow_ratio"] = round(cumulative / max_context, 3)
            print(
                f"  [OV {round_number:02d} {category:12s}] "
                f"prompt={response['prompt_n']:,} dec={response['dec']:.2f} "
                f"recall={response['recall_pct']:.0f}% "
                f"cumulative={cumulative:,} ({response['overflow_ratio']:.2f}x) "
                f"vram={response['telemetry_snapshot']['vram_cur']}MiB",
                flush=True,
            )
            save_progress()
    finally:
        if server_state is not None:
            server_result = finish_server(server_state)
            result["telemetry"] = server_result
            result["capacity_lines"] = server_result["capacity_lines"]
            result["shrink_lines"] = server_result["shrink_lines"]
            result["cache_hit_lines"] = server_result["cache_hit_lines"]
            result["initial_cache_lines"] = server_result["initial_cache_lines"]
            result["drafter_lines"] = server_result["drafter_lines"]

    successful_overflow = [
        item
        for item in result["overflow_5x"]
        if "error" not in item and int(item.get("dec") or 0) > 0
    ]
    all_responses_ok = (
        all("error" not in item for item in result["overflow_5x"])
        and all("error" not in item for item in result["baseline"].values())
        and len(result["baseline"]) == len(categories)
    )
    if successful_overflow:
        decode_rates = [item["dec"] for item in successful_overflow]
        prefill_rates = [
            item["pp"] for item in successful_overflow if item.get("pp", 0) > 0
        ]
        result["overflow_stats"] = {
            "rounds": len(result["overflow_5x"]),
            "successful_responses": len(successful_overflow),
            "dec_min": min(decode_rates),
            "dec_p50": round(statistics.median(decode_rates), 2),
            "dec_max": max(decode_rates),
            "pp_p50": round(statistics.median(prefill_rates), 1)
            if prefill_rates
            else 0.0,
            "all_responses_ok": all_responses_ok,
        }
    telemetry_error = bool(result.get("telemetry", {}).get("error_1450"))
    result["passed_5x"] = bool(
        cumulative > 5 * max_context
        and all_responses_ok
        and not telemetry_error
        and not result.get("error")
    )
    result["completed_at"] = local_now()
    save_progress()
    print(
        f"  [DONE {arm}] cumulative={result['overflow_cumulative_tokens']:,} "
        f"({result.get('overflow_ratio', 0):.2f}x) passed_5x={result['passed_5x']} "
        f"vram_peak={result.get('telemetry', {}).get('vram_peak', 0)}MiB "
        f"error1450={telemetry_error}",
        flush=True,
    )
    return result


def planned_arms(suite_filter=None):
    plans = []
    for suite, suite_spec in SUITE_SPECS.items():
        if suite_filter and suite != suite_filter:
            continue
        for tier in suite_spec["tiers"]:
            plans.append((suite, tier))
    return plans


def build_manifest(out_root, campaign_state):
    tier_summaries = []
    arm_names = [f"{suite}_{tier}" for suite, tier in planned_arms()]
    for arm in arm_names:
        result = read_json(os.path.join(out_root, f"{arm}.json"))
        if not result:
            tier_summaries.append({"arm": arm, "exists": False, "passed_5x": False})
            continue
        tier_summaries.append(
            {
                "arm": arm,
                "exists": True,
                "complete": is_tier_complete(result),
                "error": result.get("error"),
                "max_ctx": result.get("max_ctx"),
                "categories": result.get("categories"),
                "passed_5x": result.get("passed_5x", False),
                "overflow_cumulative_tokens": result.get(
                    "overflow_cumulative_tokens", 0
                ),
                "overflow_ratio": result.get("overflow_ratio", 0),
                "baseline": result.get("baseline", {}),
                "overflow_stats": result.get("overflow_stats", {}),
                "telemetry": result.get("telemetry", {}),
            }
        )
    files = []
    skipped = []
    for root, _, names in os.walk(out_root):
        for name in sorted(names):
            path = os.path.join(root, name)
            relative = os.path.relpath(path, out_root).replace("\\", "/")
            if relative in {"manifest.json", "campaign.lock"}:
                continue
            size = os.path.getsize(path)
            entry = {"path": relative, "size_bytes": size}
            if size <= 512 * 1024 * 1024:
                entry["sha256"] = sha256_file(path)
            else:
                skipped.append(relative)
            files.append(entry)
    manifest = {
        "schema_version": 1,
        "campaign_id": CAMPAIGN_ID,
        "generated_at": local_now(),
        "state": campaign_state.get("state"),
        "completed_tiers": campaign_state.get("completed_tiers", []),
        "failed_tiers": campaign_state.get("failed_tiers", []),
        "tiers": tier_summaries,
        "files": files,
        "large_files_without_sha256": skipped,
    }
    write_json_atomic(os.path.join(out_root, "manifest.json"), manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--suite", choices=list(SUITE_SPECS))
    parser.add_argument("--tiers", nargs="+")
    parser.add_argument("--out-root", default=OUT_ROOT_DEFAULT)
    parser.add_argument("--base-port", type=int, default=18940)
    args = parser.parse_args()
    if not args.all and not args.suite:
        parser.error("use --all or --suite")
    if args.tiers and args.all:
        parser.error("--tiers cannot be combined with --all")

    out_root = os.path.abspath(args.out_root)
    os.makedirs(out_root, exist_ok=True)
    lock_path = os.path.join(out_root, "campaign.lock")
    status_path = os.path.join(out_root, "status.json")
    event_path = os.path.join(out_root, "events.jsonl")
    active_path = os.path.join(out_root, "active_server.json")
    acquire_run_lock(lock_path)

    plan = planned_arms(args.suite) if not args.all else planned_arms()
    if args.tiers:
        requested = list(dict.fromkeys(args.tiers))
        valid = set(SUITE_SPECS[args.suite]["tiers"])
        unknown = [tier for tier in requested if tier not in valid]
        if unknown:
            release_run_lock(lock_path)
            raise SystemExit(f"unknown tier(s) for {args.suite}: {unknown}")
        plan = [(args.suite, tier) for tier in requested]

    existing_state = read_json(status_path)
    if existing_state:
        campaign_state = existing_state
        campaign_state.setdefault("completed_tiers", [])
        campaign_state.setdefault("failed_tiers", [])
    else:
        campaign_state = {
            "schema_version": 1,
            "campaign_id": CAMPAIGN_ID,
            "state": "new",
            "started_at": local_now(),
            "completed_tiers": [],
            "failed_tiers": [],
            "planned_tiers": [
                {"suite": suite, "tier": tier, "arm": f"{suite}_{tier}"}
                for suite, tier in planned_arms()
            ],
        }

    exit_code = 0
    try:
        cleanup_previous_owned(out_root, active_path)
        keep_awake()
        purge_standby()
        checks = preflight(out_root, os.path.abspath(__file__))
        campaign_state.update(
            {
                "state": "running",
                "runner_pid": os.getpid(),
                "updated_at": local_now(),
                "preflight_ok": checks["ok"],
                "basalt_commit": checks["basalt_source"]["commit"],
                "basalt_binary_sha256": checks["binary"]["sha256"],
            }
        )
        write_json_atomic(status_path, campaign_state)
        append_event(
            event_path,
            "campaign_started",
            runner_pid=os.getpid(),
            planned=[f"{suite}_{tier}" for suite, tier in plan],
        )

        for index, (suite, tier) in enumerate(plan):
            arm = f"{suite}_{tier}"
            result_path = os.path.join(out_root, f"{arm}.json")
            result = read_json(result_path)
            if is_tier_complete(result):
                completed = {
                    "suite": suite,
                    "tier": tier,
                    "arm": arm,
                    "overflow_ratio": result.get("overflow_ratio", 0),
                    "passed_5x": True,
                }
                campaign_state["completed_tiers"] = [
                    item
                    for item in campaign_state["completed_tiers"]
                    if item.get("arm") != arm
                ] + [completed]
                campaign_state["updated_at"] = local_now()
                write_json_atomic(status_path, campaign_state)
                append_event(event_path, "tier_resumed_as_complete", suite=suite, tier=tier, arm=arm)
                continue
            try:
                result = run_tier(
                    suite,
                    tier,
                    args.base_port + index,
                    out_root,
                    campaign_state,
                    status_path,
                    event_path,
                )
            except Exception as exc:
                result = {
                    "arm": arm,
                    "suite": suite,
                    "tier": tier,
                    "error": f"runner exception: {exc}",
                    "passed_5x": False,
                }
                write_json_atomic(result_path, result)
                append_event(event_path, "tier_exception", suite=suite, tier=tier, arm=arm, error=str(exc))

            if is_tier_complete(result):
                completed = {
                    "suite": suite,
                    "tier": tier,
                    "arm": arm,
                    "overflow_ratio": result.get("overflow_ratio", 0),
                    "passed_5x": True,
                }
                campaign_state["completed_tiers"] = [
                    item
                    for item in campaign_state["completed_tiers"]
                    if item.get("arm") != arm
                ] + [completed]
                campaign_state["failed_tiers"] = [
                    item
                    for item in campaign_state["failed_tiers"]
                    if item.get("arm") != arm
                ]
                append_event(
                    event_path,
                    "tier_completed",
                    suite=suite,
                    tier=tier,
                    arm=arm,
                    overflow_ratio=result.get("overflow_ratio", 0),
                )
            else:
                failed = {
                    "suite": suite,
                    "tier": tier,
                    "arm": arm,
                    "error": result.get("error", "strict completion checks failed"),
                }
                campaign_state["failed_tiers"] = [
                    item
                    for item in campaign_state["failed_tiers"]
                    if item.get("arm") != arm
                ] + [failed]
                append_event(event_path, "tier_failed", **failed)
            campaign_state["updated_at"] = local_now()
            campaign_state["current_phase"] = "between_tiers"
            write_json_atomic(status_path, campaign_state)

        expected_for_run = {f"{suite}_{tier}" for suite, tier in plan}
        completed_for_run = {
            item["arm"]
            for item in campaign_state["completed_tiers"]
            if item.get("arm") in expected_for_run
        }
        if completed_for_run == expected_for_run:
            campaign_state["state"] = "completed"
            exit_code = 0
        else:
            campaign_state["state"] = "completed_with_failures"
            exit_code = 1
        campaign_state["current_suite"] = None
        campaign_state["current_tier"] = None
        campaign_state["current_arm"] = None
        campaign_state["current_phase"] = "finished"
        campaign_state["updated_at"] = local_now()
        campaign_state["completed_at"] = local_now()
        write_json_atomic(status_path, campaign_state)
        append_event(
            event_path,
            "campaign_finished",
            state=campaign_state["state"],
            completed=[item["arm"] for item in campaign_state["completed_tiers"]],
            failed=campaign_state["failed_tiers"],
            manifest_tiers=len(planned_arms()),
        )
        build_manifest(out_root, campaign_state)
        return exit_code
    except Exception as exc:
        campaign_state.update(
            {
                "state": "failed",
                "updated_at": local_now(),
                "error": str(exc),
            }
        )
        write_json_atomic(status_path, campaign_state)
        append_event(event_path, "campaign_failed", error=str(exc))
        raise
    finally:
        release_run_lock(lock_path)


if __name__ == "__main__":
    sys.exit(main())
