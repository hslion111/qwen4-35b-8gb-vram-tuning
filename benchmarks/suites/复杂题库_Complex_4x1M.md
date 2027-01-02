# 复杂四项评测题库（Complex · 4 × 1M）

- Tier: `complex` | 默认单域目标: `1,000,000` tokens


## MATH（共 26 题，单轮上下文长度 63,020 chars）

### math-00 (max_tokens=220)

```text
Problem #1: Compute the remainder when 7^2025 is divided by 100.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-01 (max_tokens=220)

```text
Problem #2: Find the sum of all positive divisors of 360.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-02 (max_tokens=220)

```text
Problem #3: Solve 3x + 7y = 101 and 5x - 2y = 31 for x + y.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-03 (max_tokens=220)

```text
Problem #4: How many 4-digit positive integers have strictly increasing digits from left to right?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-04 (max_tokens=220)

```text
Problem #5: Evaluate the definite integral of (6x^2 - 4x + 3) dx from x = 0 to x = 4.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-05 (max_tokens=220)

```text
Problem #6: In an arithmetic sequence, a_3 = 14 and a_11 = 46. What is the sum of the first 15 terms?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-06 (max_tokens=220)

```text
Problem #7: Two fair 6-sided dice are rolled. Express the probability that their sum is divisible by 3 as a simplified decimal (2 decimal places, e.g. 0.33) or exact fraction.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-07 (max_tokens=220)

```text
Problem #8: Compute gcd(4620, 1980) + lcm(18, 24).
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-08 (max_tokens=220)

```text
Problem #9: If x + 1/x = 5, find x^3 + 1/x^3.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-09 (max_tokens=220)

```text
Problem #10: How many distinct permutations of the letters in MISSISSIPPI exist?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-10 (max_tokens=220)

```text
Problem #11: A cylindrical tank of radius 3 and height 10 is filled with water. Express Volume / pi as an integer.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-11 (max_tokens=220)

```text
Problem #12: Find the 12th Fibonacci number where F_1 = 1, F_2 = 1, F_3 = 2.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-12 (max_tokens=220)

```text
Problem #13: Find the sum of the roots of 2x^3 - 15x^2 + 19x - 6 = 0.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-13 (max_tokens=220)

```text
Problem #14: How many trailing zeros does 125! have in base 10?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-14 (max_tokens=220)

```text
Problem #15: Solve log2(x - 3) + log2(x + 3) = 4 for positive real x.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-15 (max_tokens=220)

```text
Problem #16: A train travels 180 km at 60 km/h and returns 180 km at 90 km/h. What is the average speed (km/h) for the round trip?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-16 (max_tokens=220)

```text
Problem #17: Compute Euler's totient phi(360).
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-17 (max_tokens=220)

```text
Problem #18: Find the determinant of the 2x2 matrix [[7, -3], [4, 5]].
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-18 (max_tokens=220)

```text
Problem #19: In a class of 40 students, 24 take Math, 18 take Physics, and 7 take neither. How many take both?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-19 (max_tokens=220)

```text
Problem #20: Find the coefficient of x^3 in the expansion of (2x + 1)^5.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-20 (max_tokens=220)

```text
Problem #21: What is the smallest positive integer n such that 3n == 1 (mod 17)?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-21 (max_tokens=220)

```text
Problem #22: Find the area of a triangle with vertices (0, 0), (8, 2), and (4, 10).
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-22 (max_tokens=220)

```text
Problem #23: A bag has 5 red and 3 blue balls. Two are drawn without replacement. What is the probability both are red? Give fraction or decimal.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-23 (max_tokens=220)

```text
Problem #24: Compute the sum 1*2 + 2*3 + 3*4 + ... + 10*11.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-24 (max_tokens=220)

```text
Problem #25: If f(x) = x^3 - 6x^2 + 9x + 2, what is the sum of its local maximum and local minimum values?
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```

### math-25 (max_tokens=220)

```text
Problem #26: Convert binary 11010110 to base 10.
Keep steps brief (<= 5 lines) and end strictly with `#### <number>`.
```


## TEXT（共 26 题，单轮上下文长度 173,334 chars）

### text-json-00 (max_tokens=180)

```text
Extract the catalog details for `SVC-00` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-01 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-01` from the catalog. Line 1 must mention port `8107`, line 2 must mention `team-B` and `us-west`, and line 3 must mention `http2` and SLA `99.19`.
```

### text-json-02 (max_tokens=180)

```text
Extract the catalog details for `SVC-02` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-03 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-03` from the catalog. Line 1 must mention port `8121`, line 2 must mention `team-D` and `cn-north`, and line 3 must mention `ws` and SLA `99.37`.
```

### text-json-04 (max_tokens=180)

```text
Extract the catalog details for `SVC-04` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-05 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-05` from the catalog. Line 1 must mention port `8135`, line 2 must mention `team-F` and `us-west`, and line 3 must mention `http2` and SLA `99.55`.
```

### text-json-06 (max_tokens=180)

```text
Extract the catalog details for `SVC-06` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-07 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-07` from the catalog. Line 1 must mention port `8149`, line 2 must mention `team-B` and `cn-north`, and line 3 must mention `ws` and SLA `99.73`.
```

### text-json-08 (max_tokens=180)

```text
Extract the catalog details for `SVC-08` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-09 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-09` from the catalog. Line 1 must mention port `8163`, line 2 must mention `team-D` and `us-west`, and line 3 must mention `http2` and SLA `99.1`.
```

### text-json-10 (max_tokens=180)

```text
Extract the catalog details for `SVC-10` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-11 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-11` from the catalog. Line 1 must mention port `8177`, line 2 must mention `team-F` and `cn-north`, and line 3 must mention `ws` and SLA `99.28`.
```

### text-json-12 (max_tokens=180)

```text
Extract the catalog details for `SVC-12` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-13 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-13` from the catalog. Line 1 must mention port `8191`, line 2 must mention `team-B` and `us-west`, and line 3 must mention `http2` and SLA `99.46`.
```

### text-json-14 (max_tokens=180)

```text
Extract the catalog details for `SVC-14` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-15 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-15` from the catalog. Line 1 must mention port `8205`, line 2 must mention `team-D` and `cn-north`, and line 3 must mention `ws` and SLA `99.64`.
```

### text-json-16 (max_tokens=180)

```text
Extract the catalog details for `SVC-16` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-17 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-17` from the catalog. Line 1 must mention port `8219`, line 2 must mention `team-F` and `us-west`, and line 3 must mention `http2` and SLA `99.82`.
```

### text-json-18 (max_tokens=180)

```text
Extract the catalog details for `SVC-18` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-19 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-19` from the catalog. Line 1 must mention port `8233`, line 2 must mention `team-B` and `cn-north`, and line 3 must mention `ws` and SLA `99.19`.
```

### text-json-20 (max_tokens=180)

```text
Extract the catalog details for `SVC-20` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-21 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-21` from the catalog. Line 1 must mention port `8247`, line 2 must mention `team-D` and `us-west`, and line 3 must mention `http2` and SLA `99.37`.
```

### text-json-22 (max_tokens=180)

```text
Extract the catalog details for `SVC-22` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-23 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-23` from the catalog. Line 1 must mention port `8261`, line 2 must mention `team-F` and `cn-north`, and line 3 must mention `ws` and SLA `99.55`.
```

### text-json-24 (max_tokens=180)

```text
Extract the catalog details for `SVC-24` from the system manual and return strictly a single valid JSON object with keys `service`, `port` (int), `owner`, `sla` (float), `region`, `proto` and a 1-sentence `summary`. Output raw JSON only.
```

### text-sum-25 (max_tokens=180)

```text
Write exactly 3 concise numbered Markdown lines (1., 2., 3.) summarizing `SVC-25` from the catalog. Line 1 must mention port `8275`, line 2 must mention `team-B` and `us-west`, and line 3 must mention `http2` and SLA `99.73`.
```


## CODING（共 26 题，单轮上下文长度 129,993 chars）

### code-00 (max_tokens=350)

```text
Write a complete Python 3 function `merge_intervals(intervals)`: Merge overlapping [start, end] integer intervals and return sorted list.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-01 (max_tokens=350)

```text
Write a complete Python 3 function `is_valid_parens(s)`: Return True iff string s of '()[]{}' brackets is balanced and properly nested.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-02 (max_tokens=350)

```text
Write a complete Python 3 function `topological_sort(n, edges)`: Given n nodes 0..n-1 and directed edges [u,v] (u before v), return valid topological list or [] if cycle exists.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-03 (max_tokens=350)

```text
Write a complete Python 3 function `semver_compare(a, b)`: Compare semantic versions 'MAJOR.MINOR.PATCH': return -1 if a<b, 0 if a==b, 1 if a>b.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-04 (max_tokens=350)

```text
Write a complete Python 3 function `flatten_dict(d, sep='.')`: Flatten nested dicts joining keys with sep; non-dict values stay unchanged.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-05 (max_tokens=350)

```text
Write a complete Python 3 function `sliding_window_max(nums, k)`: Return list of maximums for each contiguous window of size k in O(n).
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-06 (max_tokens=350)

```text
Write a complete Python 3 function `coin_change_min(coins, amount)`: Return minimum number of coins to sum to amount, or -1 if impossible.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-07 (max_tokens=350)

```text
Write a complete Python 3 function `longest_unique_substr(s)`: Return length of longest substring without repeating characters.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-08 (max_tokens=350)

```text
Write a complete Python 3 function `binary_search_rotated(nums, target)`: Search target in rotated sorted unique int array; return index or -1.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-09 (max_tokens=350)

```text
Write a complete Python 3 function `edit_distance(a, b)`: Return Levenshtein minimum edit distance between strings a and b.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-10 (max_tokens=350)

```text
Write a complete Python 3 function `group_anagrams(words)`: Group anagrams together; return list of sorted word groups sorted by first element.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-11 (max_tokens=350)

```text
Write a complete Python 3 function `rle_encode(s)`: Run-length encode ASCII letters: 'aaabbc' -> 'a3b2c1', '' -> ''.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-12 (max_tokens=350)

```text
Write a complete Python 3 function `spiral_order(matrix)`: Return elements of m x n matrix in clockwise spiral order.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-13 (max_tokens=350)

```text
Write a complete Python 3 function `kth_largest(nums, k)`: Return the k-th largest element (1-indexed) in unsorted nums.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-14 (max_tokens=350)

```text
Write a complete Python 3 function `ipv4_valid(s)`: Return True iff s is strict IPv4 dotted quad with no leading zeros (except '0').
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-15 (max_tokens=350)

```text
Write a complete Python 3 function `roman_to_int(s)`: Convert Roman numeral string (I..MMMCMXCIX) to integer.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-16 (max_tokens=350)

```text
Write a complete Python 3 function `meeting_rooms_min(intervals)`: Given [start, end] meeting intervals, return minimum conference rooms needed.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-17 (max_tokens=350)

```text
Write a complete Python 3 function `parse_sse_events(raw)`: Parse raw SSE text into list of JSON-parsed dict payloads ignoring comments and '[DONE]'.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-18 (max_tokens=350)

```text
Write a complete Python 3 function `lru_simulate(cap, ops)`: Simulate LRU cache with ops [['put',k,v], ['get',k]]; return list of get results (-1 on miss).
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-19 (max_tokens=350)

```text
Write a complete Python 3 function `word_break(s, word_dict)`: Return True iff s can be segmented into sequence of dictionary words.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-20 (max_tokens=350)

```text
Write a complete Python 3 function `eval_rpn(tokens)`: Evaluate Reverse Polish Notation integer list with +,-,*,/ (truncating toward zero).
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-21 (max_tokens=350)

```text
Write a complete Python 3 function `subarray_sum_k(nums, k)`: Count total continuous subarrays whose sum equals k.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-22 (max_tokens=350)

```text
Write a complete Python 3 function `can_jump(nums)`: Return True iff you can reach last index from index 0 where nums[i] is max jump length.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-23 (max_tokens=350)

```text
Write a complete Python 3 function `invert_nested_tree(node)`: Invert binary tree represented as dict {'val':x,'left':..., 'right':...} or None.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-24 (max_tokens=350)

```text
Write a complete Python 3 function `rate_limit_allow(timestamps, limit, window)`: Given sorted timestamps, iterate sequentially tracking allowed events (max `limit` inside [t-window+1, t]); return boolean list.
Output ONLY a single ```python code block with imports if needed, no prose.
```

### code-25 (max_tokens=350)

```text
Write a complete Python 3 function `dedupe_preserve_order(items)`: Deduplicate list of hashable items preserving first-seen order.
Output ONLY a single ```python code block with imports if needed, no prose.
```


## AGENT（共 26 题，单轮上下文长度 144,882 chars）

- 工具清单: `['read_file', 'search_code', 'run_tests', 'sql_readonly', 'http_healthcheck']`

### agent-00 (max_tokens=160)

```text
Task #1: Inspect lines 160 to 230 of pkg/relay/reporter.go to check Flush() batching.
Invoke the single appropriate tool immediately.
```

### agent-01 (max_tokens=160)

```text
Task #2: Search D:/shared/ai-gateway/producer for references to MaxReportBatchEvents.
Invoke the single appropriate tool immediately.
```

### agent-02 (max_tokens=160)

```text
Task #3: Run race-detector unit tests for the pkg/relay package.
Invoke the single appropriate tool immediately.
```

### agent-03 (max_tokens=160)

```text
Task #4: Query agent-hub SQLite DB read-only for the latest 5 rows in usage_record.
Invoke the single appropriate tool immediately.
```

### agent-04 (max_tokens=160)

```text
Task #5: Probe http://<TAILSCALE_HOST_A>:3020/healthz with detailed telemetry enabled.
Invoke the single appropriate tool immediately.
```

### agent-05 (max_tokens=160)

```text
Task #6: Read lines 1 to 90 of fusion/core/entry/worker_ingest.py.
Invoke the single appropriate tool immediately.
```

### agent-06 (max_tokens=160)

```text
Task #7: Search D:/shared/agent-hub/fusion for where ttft_ms is computed.
Invoke the single appropriate tool immediately.
```

### agent-07 (max_tokens=160)

```text
Task #8: Run unit tests (race=false) for upstream/new-api/controller.
Invoke the single appropriate tool immediately.
```

### agent-08 (max_tokens=160)

```text
Task #9: Check total swift-1.5-Qwen3.8-flash-Next tokens in the ai-gateway DB logs table read-only.
Invoke the single appropriate tool immediately.
```

### agent-09 (max_tokens=160)

```text
Task #10: Check basic /healthz on http://127.0.0.1:8788 without detail.
Invoke the single appropriate tool immediately.
```

### agent-10 (max_tokens=160)

```text
Task #11: Read lines 58 to 140 of producer/smoother.go.
Invoke the single appropriate tool immediately.
```

### agent-11 (max_tokens=160)

```text
Task #12: Search D:/shared/ai-gateway/work for ParseReportTargets.
Invoke the single appropriate tool immediately.
```

### agent-12 (max_tokens=160)

```text
Task #13: Run race tests on the producer package.
Invoke the single appropriate tool immediately.
```

### agent-13 (max_tokens=160)

```text
Task #14: Read-only query agent-hub usage_daily for today's worker rows.
Invoke the single appropriate tool immediately.
```

### agent-14 (max_tokens=160)

```text
Task #15: Check http://127.0.0.1:3425/healthz to verify Magpie liveness.
Invoke the single appropriate tool immediately.
```

### agent-15 (max_tokens=160)

```text
Task #16: Read lines 1 to 60 of proxy-gw/pricing.yaml.
Invoke the single appropriate tool immediately.
```

### agent-16 (max_tokens=160)

```text
Task #17: Search D:/shared/agent-hub/proxy-gw for qwen3.8-flash.
Invoke the single appropriate tool immediately.
```

### agent-17 (max_tokens=160)

```text
Task #18: Execute work package tests with race detector enabled.
Invoke the single appropriate tool immediately.
```

### agent-18 (max_tokens=160)

```text
Task #19: Inspect ai-gateway DB usage_weekly table read-only for week 2026-11-16.
Invoke the single appropriate tool immediately.
```

### agent-19 (max_tokens=160)

```text
Task #20: Probe http://<TAILSCALE_HOST_B>:3010/healthz with detail=true.
Invoke the single appropriate tool immediately.
```

### agent-20 (max_tokens=160)

```text
Task #21: Read lines 40 to 120 of upstream/new-api/controller/worker_ingest.go.
Invoke the single appropriate tool immediately.
```

### agent-21 (max_tokens=160)

```text
Task #22: Search D:/shared/ai-gateway/pkg/relay for PersistState.
Invoke the single appropriate tool immediately.
```

### agent-22 (max_tokens=160)

```text
Task #23: Run tests for ratio_setting package cleanly.
Invoke the single appropriate tool immediately.
```

### agent-23 (max_tokens=160)

```text
Task #24: Query agent-hub DB fusion_usage_ext read-only where origin='worker'.
Invoke the single appropriate tool immediately.
```

### agent-24 (max_tokens=160)

```text
Task #25: Check detailed health of http://<TAILSCALE_HOST_C>:8796/healthz.
Invoke the single appropriate tool immediately.
```

### agent-25 (max_tokens=160)

```text
Task #26: Read lines 1 to 40 of deploy/start.sh.
Invoke the single appropriate tool immediately.
```
