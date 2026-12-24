"""Complex benchmark tier (~26K-45K prompt context, 1M tokens/domain default)."""
from __future__ import annotations

import json

from suites_common import extract_code, make_math_grader, make_python_grader, make_tool_grader

TIER = "complex"
DEFAULT_TARGET_TOKENS = 1_000_000


def build_math_suite(ctx_limit: int = 0):
    cases = [
        ("Compute the remainder when 7^2025 is divided by 100.", 7),
        ("Find the sum of all positive divisors of 360.", 1170),
        ("Solve 3x + 7y = 101 and 5x - 2y = 31 for x + y.", 15),
        ("How many 4-digit positive integers have strictly increasing digits from left to right?", 126),
        ("Evaluate the definite integral of (6x^2 - 4x + 3) dx from x = 0 to x = 4.", 108),
        ("In an arithmetic sequence, a_3 = 14 and a_11 = 46. What is the sum of the first 15 terms?", 495),
        ("Two fair 6-sided dice are rolled. Express the probability that their sum is divisible by 3 as a simplified decimal (2 decimal places, e.g. 0.33) or exact fraction.", 1 / 3),
        ("Compute gcd(4620, 1980) + lcm(18, 24).", 732),
        ("If x + 1/x = 5, find x^3 + 1/x^3.", 110),
        ("How many distinct permutations of the letters in MISSISSIPPI exist?", 34650),
        ("A cylindrical tank of radius 3 and height 10 is filled with water. Express Volume / pi as an integer.", 90),
        ("Find the 12th Fibonacci number where F_1 = 1, F_2 = 1, F_3 = 2.", 144),
        ("Find the sum of the roots of 2x^3 - 15x^2 + 19x - 6 = 0.", 7.5),
        ("How many trailing zeros does 125! have in base 10?", 31),
        ("Solve log2(x - 3) + log2(x + 3) = 4 for positive real x.", 5),
        ("A train travels 180 km at 60 km/h and returns 180 km at 90 km/h. What is the average speed (km/h) for the round trip?", 72),
        ("Compute Euler's totient phi(360).", 96),
        ("Find the determinant of the 2x2 matrix [[7, -3], [4, 5]].", 47),
        ("In a class of 40 students, 24 take Math, 18 take Physics, and 7 take neither. How many take both?", 9),
        ("Find the coefficient of x^3 in the expansion of (2x + 1)^5.", 80),
        ("What is the smallest positive integer n such that 3n == 1 (mod 17)?", 6),
        ("Find the area of a triangle with vertices (0, 0), (8, 2), and (4, 10).", 36),
        ("A bag has 5 red and 3 blue balls. Two are drawn without replacement. What is the probability both are red? Give fraction or decimal.", 5 / 14),
        ("Compute the sum 1*2 + 2*3 + 3*4 + ... + 10*11.", 440),
        ("If f(x) = x^3 - 6x^2 + 9x + 2, what is the sum of its local maximum and local minimum values?", 8),
        ("Convert binary 11010110 to base 10.", 214),
    ]
    filler = (
        "Reference Compendium - Algebraic & Combinatorial Identities: "
        "Vieta sum=-b/a; Euler totient phi(p^k)=p^k-p^(k-1); Legendre trailing zeros sum floor(n/5^k); "
        "Shoelace area = 0.5*|x1(y2-y3)+x2(y3-y1)+x3(y1-y2)|; C(n,k)=n!/(k!(n-k)!). "
    ) * (8 if ctx_limit and ctx_limit <= 32768 else 14)
    ctx = "\n".join(f"Sec-{i:03d}: {filler}" for i in range(34))
    tasks = [
        {
            "id": f"math-{idx:02d}",
            "prompt": f"Problem #{idx+1}: {q}\nKeep steps brief (<= 5 lines) and end strictly with `#### <number>`.",
            "max_tokens": 220,
            "grade": make_math_grader(ans),
        }
        for idx, (q, ans) in enumerate(cases)
    ]
    sys_msg = "You are a fast, exact competition mathematician. Solve concisely in at most 5 short lines and end with `#### <answer>`.\n\n" + ctx
    return sys_msg, tasks, None


def build_text_suite(ctx_limit: int = 0):
    records = []
    for i in range(26):
        port = 8100 + i * 7
        owner = f"team-{chr(65 + (i % 6))}"
        sla = round(99.1 + (i % 9) * 0.09, 2)
        region = ["ap-east", "us-west", "eu-central", "cn-north"][i % 4]
        proto = ["grpc", "http2", "sse-json", "ws"][i % 4]
        records.append(f"RECORD SVC-{i:02d} | port={port} | owner={owner} | sla={sla} | region={region} | proto={proto} | note=service-{i:02d}-active")

    filler = (
        "Operational Architecture Manual: Each microservice registers a unique port, owning engineering squad, regional cluster, "
        "transport protocol, and availability SLO target inside the production configuration catalog. "
    ) * (9 if ctx_limit and ctx_limit <= 32768 else 14)
    chunks = []
    for i in range(88):
        chunks.append(f"DocPage-{i:03d}: {filler}")
        if i % 3 == 0 and (i // 3) < len(records):
            chunks.append("CATALOG_ENTRY :: " + records[i // 3])
    ctx = "\n".join(chunks)

    tasks = []
    for i in range(26):
        port = 8100 + i * 7
        owner = f"team-{chr(65 + (i % 6))}"
        sla = round(99.1 + (i % 9) * 0.09, 2)
        region = ["ap-east", "us-west", "eu-central", "cn-north"][i % 4]
        proto = ["grpc", "http2", "sse-json", "ws"][i % 4]
        svc = f"SVC-{i:02d}"
        if i % 2 == 0:
            prompt = (
                f"Extract the catalog details for `{svc}` from the system manual and return strictly a single valid JSON object "
                f"with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only."
            )
            def make_g_json(s=svc, pt=port, ow=owner, sl=sla, rg=region, pr=proto):
                def grade(txt, _):
                    try:
                        obj = json.loads(extract_code(txt))
                        ok = (
                            obj.get("service") == s
                            and int(obj.get("port", -1)) == pt
                            and obj.get("owner") == ow
                            and abs(float(obj.get("sla", -1)) - sl) < 0.02
                            and obj.get("region") == rg
                            and obj.get("proto") == pr
                            and isinstance(obj.get("summary"), str) and len(obj["summary"]) >= 8
                        )
                        return ok, f"parsed={obj}"
                    except Exception as e:
                        return False, f"json err: {e}"
                return grade
            tasks.append({"id": f"text-json-{i:02d}", "prompt": prompt, "max_tokens": 180, "grade": make_g_json()})
        else:
            prompt = (
                f"Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `{svc}` from the catalog. "
                f"Line 1 must mention port `{port}`, line 2 must mention `{owner}` and `{region}`, and line 3 must mention `{proto}` and SLA `{sla}`."
            )
            def make_g_sum(pt=str(port), ow=owner, rg=region, pr=proto, sl=str(sla)):
                def grade(txt, _):
                    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                    if len(lines) != 3:
                        return False, f"expected 3 lines, got {len(lines)}"
                    ok = (
                        lines[0].startswith("1.") and pt in lines[0]
                        and lines[1].startswith("2.") and ow in lines[1] and rg in lines[1]
                        and lines[2].startswith("3.") and pr in lines[2] and sl in lines[2]
                    )
                    return ok, f"lines={len(lines)}"
                return grade
            tasks.append({"id": f"text-sum-{i:02d}", "prompt": prompt, "max_tokens": 180, "grade": make_g_sum()})

    sys_msg = "You are a precise technical documentation and structured extraction engine. Follow formatting constraints strictly.\n\n" + ctx
    return sys_msg, tasks, None


def build_coding_suite(ctx_limit: int = 0):
    problems = [
        ("merge_intervals(intervals)", "Merge overlapping [start, end] integer intervals and return sorted list.",
         "assert merge_intervals([[1,3],[2,6],[8,10],[15,18]]) == [[1,6],[8,10],[15,18]]\nassert merge_intervals([[1,4],[4,5]]) == [[1,5]]\nassert merge_intervals([]) == []"),
        ("is_valid_parens(s)", "Return True iff string s of '()[]{}' brackets is balanced and properly nested.",
         "assert is_valid_parens('()[]{}') is True\nassert is_valid_parens('([{}])') is True\nassert is_valid_parens('([)]') is False\nassert is_valid_parens('') is True"),
        ("topological_sort(n, edges)", "Given n nodes 0..n-1 and directed edges [u,v] (u before v), return valid topological list or [] if cycle exists.",
         "res = topological_sort(4, [[0,1],[0,2],[1,3],[2,3]])\nassert res[0] == 0 and res[-1] == 3 and len(res) == 4\nassert topological_sort(2, [[0,1],[1,0]]) == []"),
        ("semver_compare(a, b)", "Compare semantic versions 'MAJOR.MINOR.PATCH': return -1 if a<b, 0 if a==b, 1 if a>b.",
         "assert semver_compare('1.2.10', '1.2.2') == 1\nassert semver_compare('2.0.0', '2.0.0') == 0\nassert semver_compare('0.9.9', '1.0.0') == -1"),
        ("flatten_dict(d, sep='.')", "Flatten nested dicts joining keys with sep; non-dict values stay unchanged.",
         "assert flatten_dict({'a': {'b': 1, 'c': {'d': 2}}, 'e': 3}) == {'a.b': 1, 'a.c.d': 2, 'e': 3}\nassert flatten_dict({}) == {}"),
        ("sliding_window_max(nums, k)", "Return list of maximums for each contiguous window of size k in O(n).",
         "assert sliding_window_max([1,3,-1,-3,5,3,6,7], 3) == [3,3,5,5,6,7]\nassert sliding_window_max([1], 1) == [1]"),
        ("coin_change_min(coins, amount)", "Return minimum number of coins to sum to amount, or -1 if impossible.",
         "assert coin_change_min([1,2,5], 11) == 3\nassert coin_change_min([2], 3) == -1\nassert coin_change_min([1], 0) == 0"),
        ("longest_unique_substr(s)", "Return length of longest substring without repeating characters.",
         "assert longest_unique_substr('abcabcbb') == 3\nassert longest_unique_substr('bbbbb') == 1\nassert longest_unique_substr('pwwkew') == 3\nassert longest_unique_substr('') == 0"),
        ("binary_search_rotated(nums, target)", "Search target in rotated sorted unique int array; return index or -1.",
         "assert binary_search_rotated([4,5,6,7,0,1,2], 0) == 4\nassert binary_search_rotated([4,5,6,7,0,1,2], 3) == -1"),
        ("edit_distance(a, b)", "Return Levenshtein minimum edit distance between strings a and b.",
         "assert edit_distance('kitten', 'sitting') == 3\nassert edit_distance('horse', 'ros') == 3\nassert edit_distance('', 'abc') == 3"),
        ("group_anagrams(words)", "Group anagrams together; return list of sorted word groups sorted by first element.",
         "g = sorted([sorted(x) for x in group_anagrams(['eat','tea','tan','ate','nat','bat'])])\nassert g == [['ate','eat','tea'],['bat'],['nat','tan']]"),
        ("rle_encode(s)", "Run-length encode ASCII letters: 'aaabbc' -> 'a3b2c1', '' -> ''.",
         "assert rle_encode('aaabbc') == 'a3b2c1'\nassert rle_encode('') == ''\nassert rle_encode('xyz') == 'x1y1z1'"),
        ("spiral_order(matrix)", "Return elements of m x n matrix in clockwise spiral order.",
         "assert spiral_order([[1,2,3],[4,5,6],[7,8,9]]) == [1,2,3,6,9,8,7,4,5]\nassert spiral_order([]) == []"),
        ("kth_largest(nums, k)", "Return the k-th largest element (1-indexed) in unsorted nums.",
         "assert kth_largest([3,2,1,5,6,4], 2) == 5\nassert kth_largest([3,2,3,1,2,4,5,5,6], 4) == 4"),
        ("ipv4_valid(s)", "Return True iff s is strict IPv4 dotted quad with no leading zeros (except '0').",
         "assert ipv4_valid('192.168.0.1') is True\nassert ipv4_valid('255.255.255.0') is True\nassert ipv4_valid('01.2.3.4') is False\nassert ipv4_valid('256.1.1.1') is False"),
        ("roman_to_int(s)", "Convert Roman numeral string (I..MMMCMXCIX) to integer.",
         "assert roman_to_int('III') == 3\nassert roman_to_int('LVIII') == 58\nassert roman_to_int('MCMXCIV') == 1994"),
        ("meeting_rooms_min(intervals)", "Given [start, end] meeting intervals, return minimum conference rooms needed.",
         "assert meeting_rooms_min([[0,30],[5,10],[15,20]]) == 2\nassert meeting_rooms_min([[7,10],[2,4]]) == 1\nassert meeting_rooms_min([]) == 0"),
        ("parse_sse_events(raw)", "Parse raw SSE text into list of JSON-parsed dict payloads ignoring comments and '[DONE]'.",
         "out = parse_sse_events(': ping\\n\\ndata: {\"a\":1}\\n\\ndata: {\"b\":2}\\n\\ndata: [DONE]\\n\\n')\nassert out == [{'a':1},{'b':2}]"),
        ("lru_simulate(cap, ops)", "Simulate LRU cache with ops [['put',k,v], ['get',k]]; return list of get results (-1 on miss).",
         "assert lru_simulate(2, [['put',1,1],['put',2,2],['get',1],['put',3,3],['get',2],['get',3]]) == [1,-1,3]"),
        ("word_break(s, word_dict)", "Return True iff s can be segmented into sequence of dictionary words.",
         "assert word_break('leetcode', ['leet','code']) is True\nassert word_break('catsandog', ['cats','dog','sand','and','cat']) is False"),
        ("eval_rpn(tokens)", "Evaluate Reverse Polish Notation integer list with +,-,*,/ (truncating toward zero).",
         "assert eval_rpn(['2','1','+','3','*']) == 9\nassert eval_rpn(['4','13','5','/','+']) == 6\nassert eval_rpn(['10','6','9','3','+','-11','*','/','*','17','+','5','+']) == 22"),
        ("subarray_sum_k(nums, k)", "Count total continuous subarrays whose sum equals k.",
         "assert subarray_sum_k([1,1,1], 2) == 2\nassert subarray_sum_k([1,2,3], 3) == 2"),
        ("can_jump(nums)", "Return True iff you can reach last index from index 0 where nums[i] is max jump length.",
         "assert can_jump([2,3,1,1,4]) is True\nassert can_jump([3,2,1,0,4]) is False"),
        ("invert_nested_tree(node)", "Invert binary tree represented as dict {'val':x,'left':..., 'right':...} or None.",
         "t={'val':1,'left':{'val':2,'left':None,'right':None},'right':{'val':3,'left':None,'right':None}}\ninv=invert_nested_tree(t)\nassert inv['left']['val']==3 and inv['right']['val']==2"),
        ("rate_limit_allow(timestamps, limit, window)", "Given sorted timestamps, iterate sequentially tracking allowed events (max `limit` inside [t-window+1, t]); return boolean list.",
         "assert rate_limit_allow([1,2,2,5,6], 2, 3) == [True,True,False,True,True]"),
        ("dedupe_preserve_order(items)", "Deduplicate list of hashable items preserving first-seen order.",
         "assert dedupe_preserve_order([3,1,2,1,3,4]) == [3,1,2,4]\nassert dedupe_preserve_order([]) == []"),
    ]
    filler = (
        "Python Standard Library & Algorithm Guidelines: Write pure, self-contained Python 3 functions using standard library only "
        "(collections, heapq, json, math, re). Avoid non-deterministic iteration, handle empty inputs safely, and respect O(N)/O(N log N) time bounds. "
    ) * 14
    ctx = "\n".join(f"CodeRule-{i:03d}: {filler}" for i in range(35))
    tasks = [
        {
            "id": f"code-{idx:02d}",
            "prompt": f"Write a complete Python 3 function `{sig}`: {desc}\nOutput ONLY a single ```python code block with imports if needed, no prose.",
            "max_tokens": 350,
            "grade": make_python_grader(tests_code),
        }
        for idx, (sig, desc, tests_code) in enumerate(problems)
    ]
    sys_msg = "You are a senior Python systems engineer. Write clean, bug-free Python 3 code only inside ```python blocks.\n\n" + ctx
    return sys_msg, tasks, None


def build_agent_suite(ctx_limit: int = 0):
    tools = [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a slice of a file from the workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}},
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_code",
                "description": "Search codebase with regex pattern.",
                "parameters": {
                    "type": "object",
                    "properties": {"pattern": {"type": "string"}, "directory": {"type": "string"}},
                    "required": ["pattern", "directory"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_tests",
                "description": "Run unit test suite for a target package.",
                "parameters": {
                    "type": "object",
                    "properties": {"package": {"type": "string"}, "race": {"type": "boolean"}},
                    "required": ["package"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "sql_readonly",
                "description": "Execute a read-only SELECT query on ledger DB.",
                "parameters": {
                    "type": "object",
                    "properties": {"db": {"type": "string", "enum": ["ai-gateway", "agent-hub"]}, "query": {"type": "string"}},
                    "required": ["db", "query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "http_healthcheck",
                "description": "Check live /healthz endpoint of a node.",
                "parameters": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}, "detail": {"type": "boolean"}},
                    "required": ["url"],
                },
            },
        },
    ]

    scenarios = [
        ("Inspect lines 160 to 230 of pkg/relay/reporter.go to check Flush() batching.", "read_file", lambda a: "reporter.go" in a.get("path", "") and a.get("start_line") == 160),
        ("Search D:/shared/ai-gateway/producer for references to MaxReportBatchEvents.", "search_code", lambda a: "MaxReportBatchEvents" in a.get("pattern", "") and "producer" in a.get("directory", "")),
        ("Run race-detector unit tests for the pkg/relay package.", "run_tests", lambda a: "relay" in a.get("package", "") and a.get("race") is True),
        ("Query agent-hub SQLite DB read-only for the latest 5 rows in usage_record.", "sql_readonly", lambda a: a.get("db") == "agent-hub" and "select" in a.get("query", "").lower() and "usage_record" in a.get("query", "").lower()),
        ("Probe http://<TAILSCALE_HOST_A>:3020/healthz with detailed telemetry enabled.", "http_healthcheck", lambda a: "<TAILSCALE_HOST_A>:3020" in a.get("url", "") and a.get("detail") is True),
        ("Read lines 1 to 90 of fusion/core/entry/worker_ingest.py.", "read_file", lambda a: "worker_ingest.py" in a.get("path", "") and a.get("start_line") == 1),
        ("Search D:/shared/agent-hub/fusion for where ttft_ms is computed.", "search_code", lambda a: "ttft_ms" in a.get("pattern", "") and "fusion" in a.get("directory", "")),
        ("Run unit tests (race=false) for upstream/new-api/controller.", "run_tests", lambda a: "controller" in a.get("package", "")),
        ("Check total swift-1.5-Qwen3.8-flash-Next tokens in the ai-gateway DB logs table read-only.", "sql_readonly", lambda a: a.get("db") == "ai-gateway" and "select" in a.get("query", "").lower() and "logs" in a.get("query", "").lower()),
        ("Check basic /healthz on http://127.0.0.1:8788 without detail.", "http_healthcheck", lambda a: "127.0.0.1:8788" in a.get("url", "") and a.get("detail", False) is False),
        ("Read lines 58 to 140 of producer/smoother.go.", "read_file", lambda a: "smoother.go" in a.get("path", "") and a.get("start_line") == 58),
        ("Search D:/shared/ai-gateway/work for ParseReportTargets.", "search_code", lambda a: "ParseReportTargets" in a.get("pattern", "") and "work" in a.get("directory", "")),
        ("Run race tests on the producer package.", "run_tests", lambda a: "producer" in a.get("package", "") and a.get("race") is True),
        ("Read-only query agent-hub usage_daily for today's worker rows.", "sql_readonly", lambda a: a.get("db") == "agent-hub" and "select" in a.get("query", "").lower() and "usage_daily" in a.get("query", "").lower()),
        ("Check http://127.0.0.1:3425/healthz to verify Magpie liveness.", "http_healthcheck", lambda a: "3425" in a.get("url", "")),
        ("Read lines 1 to 60 of proxy-gw/pricing.yaml.", "read_file", lambda a: "pricing.yaml" in a.get("path", "") and a.get("end_line") == 60),
        ("Search D:/shared/agent-hub/proxy-gw for qwen3.8-flash.", "search_code", lambda a: "qwen3.8-flash" in a.get("pattern", "") and "proxy-gw" in a.get("directory", "")),
        ("Execute work package tests with race detector enabled.", "run_tests", lambda a: "work" in a.get("package", "") and a.get("race") is True),
        ("Inspect ai-gateway DB usage_weekly table read-only for week 2026-11-16.", "sql_readonly", lambda a: a.get("db") == "ai-gateway" and "usage_weekly" in a.get("query", "").lower() and "select" in a.get("query", "").lower()),
        ("Probe http://<TAILSCALE_HOST_B>:3010/healthz with detail=true.", "http_healthcheck", lambda a: "<TAILSCALE_HOST_B>:3010" in a.get("url", "") and a.get("detail") is True),
        ("Read lines 40 to 120 of upstream/new-api/controller/worker_ingest.go.", "read_file", lambda a: "worker_ingest.go" in a.get("path", "") and a.get("start_line") == 40),
        ("Search D:/shared/ai-gateway/pkg/relay for PersistState.", "search_code", lambda a: "PersistState" in a.get("pattern", "") and "relay" in a.get("directory", "")),
        ("Run tests for ratio_setting package cleanly.", "run_tests", lambda a: "ratio_setting" in a.get("package", "")),
        ("Query agent-hub DB fusion_usage_ext read-only where origin='worker'.", "sql_readonly", lambda a: a.get("db") == "agent-hub" and "fusion_usage_ext" in a.get("query", "").lower() and "select" in a.get("query", "").lower()),
        ("Check detailed health of http://<TAILSCALE_HOST_C>:8796/healthz.", "http_healthcheck", lambda a: "8796" in a.get("url", "") and a.get("detail") is True),
        ("Read lines 1 to 40 of deploy/start.sh.", "read_file", lambda a: "start.sh" in a.get("path", "")),
    ]
    filler = (
        "Agent Execution Policy & Tool Contract: Choose exactly one minimal, read-only or verification tool matching the operator instruction. "
        "Prefer targeted line ranges for read_file, SELECT-only SQL queries on ai-gateway or agent-hub, and explicit package names for run_tests. "
    ) * 14
    ctx = "\n".join(f"AgentRule-{i:03d}: {filler}" for i in range(38))
    tasks = [
        {
            "id": f"agent-{idx:02d}",
            "prompt": f"Task #{idx+1}: {inst}\nInvoke the single appropriate tool immediately.",
            "max_tokens": 160,
            "grade": make_tool_grader(exp_tool, check_fn),
        }
        for idx, (inst, exp_tool, check_fn) in enumerate(scenarios)
    ]
    sys_msg = "You are an autonomous SRE agent. Call exactly one appropriate tool per request using valid arguments.\n\n" + ctx
    return sys_msg, tasks, tools


BUILDERS = {
    "math": build_math_suite,
    "text": build_text_suite,
    "coding": build_coding_suite,
    "agent": build_agent_suite,
}
