"""Shared code extraction and numeric/SQLite/tool helpers for reusable LLM benchmarks."""
from __future__ import annotations

import fractions
import json
import re


def extract_code(text: str) -> str:
    """Extract content from a markdown fenced block (any language tag) or return stripped text."""
    m = re.findall(r"```[a-zA-Z0-9_-]*\s*\n(.*?)```", text, re.S)
    if m:
        return m[0].strip()
    return text.strip()


def normalize_num(s: str) -> float:
    """Parse integer, decimal, or simple fraction string into float."""
    s = s.strip().replace(",", "").rstrip(".")
    if s.startswith("$") or s.startswith("`"):
        s = s.strip("$` ")
    if "/" in s and not any(c.isalpha() for c in s):
        return float(fractions.Fraction(s))
    return float(s)


def make_math_grader(expected: float):
    def grade(txt: str, _tool_calls: list[dict]) -> tuple[bool, str]:
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        m = re.findall(r"####\s*([^\s]+)", txt)
        if m:
            cand = m[-1]
        elif lines:
            nums = re.findall(r"-?\d+(?:\.\d+|/\d+)?", lines[-1])
            cand = nums[-1] if nums else ""
        else:
            cand = ""
        if not cand:
            return False, "no numeric answer parsed"
        try:
            val = normalize_num(cand)
            ok = abs(val - expected) <= max(1e-2, abs(expected) * 1e-3)
            return ok, f"got={cand} exp={expected}"
        except Exception as e:
            return False, f"parse err {cand}: {e}"

    return grade


def make_python_grader(tests_code: str):
    def grade(txt: str, _tool_calls: list[dict]) -> tuple[bool, str]:
        code = extract_code(txt)
        ns: dict = {}
        try:
            exec(compile(code, "<gen>", "exec"), ns, ns)
            exec(compile(tests_code, "<test>", "exec"), ns, ns)
            return True, "tests passed"
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"

    return grade


def make_tool_grader(expected_tool: str, check_fn):
    def grade(txt: str, tool_calls: list[dict]) -> tuple[bool, str]:
        if tool_calls:
            tc = tool_calls[0]
            name = tc.get("name", "")
            try:
                args = json.loads(tc.get("arguments") or "{}")
            except Exception as e:
                return False, f"bad tool args json: {e}"
            ok = (name == expected_tool) and bool(check_fn(args))
            return ok, f"native tool={name} args={args}"
        try:
            obj = json.loads(extract_code(txt))
            name = obj.get("name") or obj.get("tool")
            args = obj.get("arguments") or obj.get("args") or {}
            ok = (name == expected_tool) and bool(check_fn(args))
            return ok, f"text tool={name} args={args}"
        except Exception as e:
            return False, f"no tool call parsed: {e}"

    return grade
