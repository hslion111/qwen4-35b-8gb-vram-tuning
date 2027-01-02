"""Simple benchmark tier (~12K-15K lighter context, foundational tasks, 500K tokens/domain default)."""
from __future__ import annotations

import json

from suites_common import extract_code, make_math_grader, make_python_grader, make_tool_grader

TIER = "simple"
DEFAULT_TARGET_TOKENS = 500_000


def build_math_suite(ctx_limit: int = 0):
    cases = [
        ("Compute 18 * 25 + 40.", 490),
        ("What is 15% of 240?", 36),
        ("Solve 3x + 5 = 26 for x.", 7),
        ("Find the perimeter of a rectangle with width 7 and length 12.", 38),
        ("What is the arithmetic mean of 12, 18, 24, and 30?", 21),
        ("Compute 2^8 - 56.", 200),
        ("A book costs $18. With a 20% discount, how much does it cost in dollars?", 14.4),
        ("Divide 1440 by 16.", 90),
        ("If a car travels 75 km/h for 3 hours, how many km does it cover?", 225),
        ("Find the area of a triangle with base 14 and height 9.", 63),
        ("Compute 1 + 2 + 3 + ... + 20.", 210),
        ("What is the remainder when 97 is divided by 9?", 7),
        ("Solve 5x = 135 for x.", 27),
        ("How many minutes are in 4.5 hours?", 270),
        ("Compute sqrt(225) + sqrt(144).", 27),
        ("A box has 24 red apples and 16 green apples. What percentage of apples are red?", 60),
        ("Find the least common multiple lcm(12, 15).", 60),
        ("Compute 3.5 * 14.", 49),
        ("If y = 4x - 3 and x = 6, what is y?", 21),
        ("How many days are there in 8 weeks?", 56),
        ("Compute 1000 - 387.", 613),
        ("What is the greatest common divisor gcd(48, 72)?", 24),
        ("Convert 0.75 to percentage (give the number only, e.g. 75).", 75),
        ("A rectangle has area 84 and width 7. What is its length?", 12),
        ("Compute 9^2 + 4^3.", 145),
        ("If 4 notebooks cost $12, how much do 7 notebooks cost in dollars?", 21),
    ]
    filler = (
        "Basic Arithmetic Quick Sheet: percent(p, v)=p*v/100; rectangle perimeter=2*(w+l); "
        "triangle area=0.5*base*height; speed*time=distance; mean=sum/count. "
    ) * 7
    ctx = "\n".join(f"Note-{i:03d}: {filler}" for i in range(28))
    tasks = [
        {
            "id": f"simple-math-{idx:02d}",
            "prompt": f"Easy Math #{idx+1}: {q}\nShow 1-2 brief lines and end strictly with `#### <number>`.",
            "max_tokens": 110,
            "grade": make_math_grader(ans),
        }
        for idx, (q, ans) in enumerate(cases)
    ]
    sys_msg = "You are a helpful, accurate math assistant. Keep answers short and end with `#### <answer>`.\n\n" + ctx
    return sys_msg, tasks, None


def build_text_suite(ctx_limit: int = 0):
    records = []
    for i in range(13):
        port = 7100 + i * 5
        owner = f"squad-{chr(65 + (i % 5))}"
        env = ["prod", "staging", "canary"][i % 3]
        records.append(f"ITEM APP-{i:02d} | port={port} | owner={owner} | env={env}")

    filler = (
        "Service Directory Overview: Each small internal application has an assigned listening port, "
        "maintaining squad, and target runtime environment recorded cleanly below. "
    ) * 6
    chunks = []
    for i in range(44):
        chunks.append(f"Section-{i:03d}: {filler}")
        if i % 3 == 0 and (i // 3) < len(records):
            chunks.append("DIR_ENTRY :: " + records[i // 3])
    ctx = "\n".join(chunks)

    tasks = []
    for i in range(26):
        rec_idx = i % len(records)
        port = 7100 + rec_idx * 5
        owner = f"squad-{chr(65 + (rec_idx % 5))}"
        env = ["prod", "staging", "canary"][rec_idx % 3]
        app = f"APP-{rec_idx:02d}"
        if i % 2 == 0:
            prompt = (
                f"Find `{app}` in the directory and return a valid JSON object with exact keys "
                f"`app`, `port` (int), `owner`, and `env`. Output JSON only."
            )
            def make_g_json(a=app, pt=port, ow=owner, ev=env):
                def grade(txt, _):
                    try:
                        obj = json.loads(extract_code(txt))
                        ok = obj.get("app") == a and int(obj.get("port", -1)) == pt and obj.get("owner") == ow and obj.get("env") == ev
                        return ok, f"parsed={obj}"
                    except Exception as e:
                        return False, f"json err: {e}"
                return grade
            tasks.append({"id": f"simple-text-json-{i:02d}", "prompt": prompt, "max_tokens": 110, "grade": make_g_json()})
        else:
            prompt = (
                f"Summarize `{app}` in exactly 2 lines:\n"
                f"1. Port: <port>\n"
                f"2. Owner: <owner> (<env>)"
            )
            def make_g_sum(pt=str(port), ow=owner, ev=env):
                def grade(txt, _):
                    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                    if len(lines) != 2:
                        return False, f"expected 2 lines, got {len(lines)}"
                    ok = lines[0].startswith("1.") and pt in lines[0] and lines[1].startswith("2.") and ow in lines[1] and ev in lines[1]
                    return ok, f"lines={len(lines)}"
                return grade
            tasks.append({"id": f"simple-text-sum-{i:02d}", "prompt": prompt, "max_tokens": 100, "grade": make_g_sum()})

    sys_msg = "You extract structured application metadata accurately and concisely.\n\n" + ctx
    return sys_msg, tasks, None


def build_coding_suite(ctx_limit: int = 0):
    problems = [
        ("add_all(nums)", "Return the sum of numbers in list nums (0 if empty).", "assert add_all([1,2,3,4]) == 10\nassert add_all([]) == 0"),
        ("is_even(n)", "Return True if integer n is even, else False.", "assert is_even(4) is True\nassert is_even(7) is False\nassert is_even(0) is True"),
        ("reverse_str(s)", "Return the reversed string s.", "assert reverse_str('abc') == 'cba'\nassert reverse_str('') == ''"),
        ("count_vowels(s)", "Count lowercase/uppercase vowels (a,e,i,o,u) in string s.", "assert count_vowels('Hello World') == 3\nassert count_vowels('xyz') == 0"),
        ("max_or_none(nums)", "Return maximum item in nums, or None if nums is empty.", "assert max_or_none([3,9,2]) == 9\nassert max_or_none([]) is None"),
        ("c_to_f(c)", "Convert Celsius float/int c to Fahrenheit: c * 9 / 5 + 32.", "assert c_to_f(0) == 32\nassert abs(c_to_f(100) - 212) < 1e-6"),
        ("sum_squares(n)", "Return 1^2 + 2^2 + ... + n^2 for n >= 0.", "assert sum_squares(3) == 14\nassert sum_squares(0) == 0"),
        ("is_palindrome(s)", "Return True iff string s reads the same forwards and backwards (case-sensitive).", "assert is_palindrome('radar') is True\nassert is_palindrome('abc') is False"),
        ("clamp(val, lo, hi)", "Clamp val into inclusive range [lo, hi].", "assert clamp(5, 1, 10) == 5\nassert clamp(-2, 0, 10) == 0\nassert clamp(99, 0, 10) == 10"),
        ("safe_get(d, key, default=None)", "Return d[key] if key is in dict d, else default.", "assert safe_get({'a':1}, 'a') == 1\nassert safe_get({'a':1}, 'b', 9) == 9"),
        ("unique_sorted(nums)", "Return sorted list of unique integers from nums.", "assert unique_sorted([3,1,2,1,3]) == [1,2,3]\nassert unique_sorted([]) == []"),
        ("word_count(text)", "Return whitespace-split word count in string text.", "assert word_count('hello world foo') == 3\nassert word_count('   ') == 0"),
        ("merge_two_dicts(a, b)", "Return new dict merging a and b where b overrides a on conflicts.", "assert merge_two_dicts({'x':1,'y':2}, {'y':9,'z':3}) == {'x':1,'y':9,'z':3}"),
        ("filter_positive(nums)", "Return list keeping only numbers > 0 in original order.", "assert filter_positive([-1,0,3,-2,5]) == [3,5]"),
        ("factorial_iter(n)", "Return n! iteratively for integer n >= 0.", "assert factorial_iter(0) == 1\nassert factorial_iter(5) == 120"),
        ("chunk_list(items, size)", "Split list items into sublists of length size (last may be shorter).", "assert chunk_list([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]\nassert chunk_list([], 2) == []"),
        ("flatten_once(nested)", "Flatten one level of list-of-lists into a single list.", "assert flatten_once([[1,2],[3],[4,5]]) == [1,2,3,4,5]\nassert flatten_once([]) == []"),
        ("count_freq(items)", "Return dict mapping each item in list to its count.", "assert count_freq(['a','b','a']) == {'a':2,'b':1}\nassert count_freq([]) == {}"),
        ("second_largest(nums)", "Return second largest distinct int in nums, or None if fewer than 2 distinct.", "assert second_largest([1,5,3,5]) == 3\nassert second_largest([4,4]) is None"),
        ("strip_empty_lines(text)", "Remove blank/whitespace-only lines and join remaining stripped lines with '\\n'.", "assert strip_empty_lines(' a \\n\\n b \\n  ') == 'a\\nb'"),
        ("kv_parse(line)", "Parse 'k1=v1 k2=v2' whitespace pairs into dict.", "assert kv_parse('host=db port=5432') == {'host':'db','port':'5432'}"),
        ("moving_sum(nums, k)", "Return list of sums of each contiguous slice of length k.", "assert moving_sum([1,2,3,4], 2) == [3,5,7]"),
        ("all_unique(items)", "Return True iff all elements in list items are distinct.", "assert all_unique([1,2,3]) is True\nassert all_unique([1,2,1]) is False"),
        ("truncate_str(s, max_len)", "If len(s) <= max_len return s, else return s[:max_len].", "assert truncate_str('abcdef', 3) == 'abc'\nassert truncate_str('ab', 5) == 'ab'"),
        ("pct_ratio(part, whole)", "Return round(part / whole * 100, 1), or 0.0 if whole == 0.", "assert pct_ratio(1, 4) == 25.0\nassert pct_ratio(1, 0) == 0.0"),
        ("join_non_empty(parts, sep=',')", "Join non-empty stripped strings from parts with sep.", "assert join_non_empty(['a', '', ' b ', '  ']) == 'a,b'"),
    ]
    filler = (
        "Python Helper Style Guide: Write simple, readable Python 3 functions using built-ins cleanly. "
        "Handle empty inputs explicitly and keep implementations concise inside a single ```python code block. "
    ) * 7
    ctx = "\n".join(f"HelperNote-{i:03d}: {filler}" for i in range(28))
    tasks = [
        {
            "id": f"simple-code-{idx:02d}",
            "prompt": f"Write a short Python 3 function `{sig}`: {desc}\nOutput ONLY a ```python code block.",
            "max_tokens": 150,
            "grade": make_python_grader(tests_code),
        }
        for idx, (sig, desc, tests_code) in enumerate(problems)
    ]
    sys_msg = "You are a Python developer writing clean, straightforward utility functions.\n\n" + ctx
    return sys_msg, tasks, None


def build_agent_suite(ctx_limit: int = 0):
    tools = [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a line range from a workspace file.",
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
                "name": "http_healthcheck",
                "description": "Check an HTTP /healthz endpoint.",
                "parameters": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}},
                    "required": ["url"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "sql_readonly",
                "description": "Run a read-only SELECT SQL query on ai-gateway or agent-hub.",
                "parameters": {
                    "type": "object",
                    "properties": {"db": {"type": "string", "enum": ["ai-gateway", "agent-hub"]}, "query": {"type": "string"}},
                    "required": ["db", "query"],
                },
            },
        },
    ]

    scenarios = [
        ("Call read_file on `README.md` lines 1 to 40.", "read_file", lambda a: "README.md" in a.get("path", "")),
        ("Check health endpoint `http://127.0.0.1:8788/healthz`.", "http_healthcheck", lambda a: "8788" in a.get("url", "")),
        ("Query `agent-hub` database with a SELECT on `usage_record`.", "sql_readonly", lambda a: a.get("db") == "agent-hub" and "select" in a.get("query", "").lower() and "usage_record" in a.get("query", "").lower()),
        ("Call read_file on `deploy/start.sh` lines 1 to 30.", "read_file", lambda a: "start.sh" in a.get("path", "")),
        ("Check health endpoint `http://127.0.0.1:3000/api/status`.", "http_healthcheck", lambda a: "3000" in a.get("url", "")),
        ("Query `ai-gateway` database with a SELECT on `logs`.", "sql_readonly", lambda a: a.get("db") == "ai-gateway" and "select" in a.get("query", "").lower() and "logs" in a.get("query", "").lower()),
        ("Call read_file on `proxy-gw/pricing.yaml` lines 1 to 50.", "read_file", lambda a: "pricing.yaml" in a.get("path", "")),
        ("Check health endpoint `http://<TAILSCALE_HOST_A>:3020/healthz`.", "http_healthcheck", lambda a: "3020" in a.get("url", "")),
        ("Query `agent-hub` database with a SELECT on `usage_daily`.", "sql_readonly", lambda a: a.get("db") == "agent-hub" and "select" in a.get("query", "").lower() and "usage_daily" in a.get("query", "").lower()),
        ("Call read_file on `proxy-gw/providers.yaml` lines 1 to 50.", "read_file", lambda a: "providers.yaml" in a.get("path", "")),
        ("Check health endpoint `http://127.0.0.1:3425/healthz`.", "http_healthcheck", lambda a: "3425" in a.get("url", "")),
        ("Query `ai-gateway` database with a SELECT on `options`.", "sql_readonly", lambda a: a.get("db") == "ai-gateway" and "select" in a.get("query", "").lower() and "options" in a.get("query", "").lower()),
        ("Call read_file on `pkg/relay/reporter.go` lines 1 to 80.", "read_file", lambda a: "reporter.go" in a.get("path", "")),
    ]
    filler = (
        "Simple Tool Routing Guide: Always invoke one of the three declared functions (`read_file`, `http_healthcheck`, `sql_readonly`) "
        "using the exact file path, URL, or SQLite database/table named in the user prompt. "
    ) * 7
    ctx = "\n".join(f"ToolNote-{i:03d}: {filler}" for i in range(25))
    tasks = [
        {
            "id": f"simple-agent-{idx:02d}",
            "prompt": f"Simple Task #{idx+1}: {scenarios[idx % len(scenarios)][0]} Call the matching tool directly.",
            "max_tokens": 90,
            "grade": make_tool_grader(scenarios[idx % len(scenarios)][1], scenarios[idx % len(scenarios)][2]),
        }
        for idx in range(26)
    ]
    sys_msg = "You are a simple SRE assistant. Invoke exactly one matching tool immediately.\n\n" + ctx
    return sys_msg, tasks, tools


BUILDERS = {
    "math": build_math_suite,
    "text": build_text_suite,
    "coding": build_coding_suite,
    "agent": build_agent_suite,
}
