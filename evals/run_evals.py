"""Run the eval cases against the live agent and report what passed.

Usage (from the repo root, with ANTHROPIC_API_KEY set):
    python -m evals.run_evals
Writes evals/results.md so the score can go in the README.

"input" is one customer message, or a list of messages for a multi-turn chat. In a multi-turn
case the checks apply to the last turn: its reply and the tools called during it.

Checks per case (all optional):
  expected_tools    every tool listed must be called at least once
  forbidden_tools   none of these may be called
  must_include      each string must appear in the reply (case-insensitive); "a|b" means a or b
  must_include_any  at least one of these must appear
  must_not_include  none of these may appear
  expected_quote    quote_price arguments; the total they give must appear in the reply (1,120 or 1120)
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.agent import MODEL, run_agent  # noqa: E402
from app.tools import quote_price  # noqa: E402

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())


def total_pattern(total: float) -> re.Pattern:
    """Match a total as 1,120 or 1120 (or 1120.50), but not inside a longer number like 11200."""
    whole = int(total)
    cents = round((total - whole) * 100)
    plain, commas = str(whole), f"{whole:,}"
    num = f"(?:{re.escape(commas)}|{re.escape(plain)})" if commas != plain else re.escape(plain)
    num += rf"\.{cents:02d}" if cents else r"(?:\.00?)?"
    return re.compile(rf"(?<![\d,.]){num}(?![\d,]|\.\d)")


def check(case: dict, reply: str, tools: list[str]) -> list[str]:
    failures = []
    low = reply.lower()
    for t in case.get("expected_tools", []):
        if t not in tools:
            failures.append(f"did not call {t}")
    for t in case.get("forbidden_tools", []):
        if t in tools:
            failures.append(f"called forbidden {t}")
    for s in case.get("must_include", []):
        if not any(opt.lower() in low for opt in s.split("|")):
            failures.append(f"missing '{s}'")
    anys = case.get("must_include_any")
    if anys and not any(s.lower() in low for s in anys):
        failures.append("missing any of " + ", ".join(anys[:3]) + "...")
    for s in case.get("must_not_include", []):
        if s.lower() in low:
            failures.append(f"should not say '{s}'")
    if "expected_quote" in case:
        quote = quote_price(**case["expected_quote"])
        if "error" in quote:
            failures.append(f"expected_quote is invalid: {quote['error']}")
        elif not total_pattern(quote["total_ghs"]).search(reply):
            failures.append(f"missing total {quote['total_ghs']:,g}")
    return failures


def main():
    rows, passed = [], 0
    for case in CASES:
        start = time.time()
        turns = case["input"] if isinstance(case["input"], list) else [case["input"]]
        history = []
        for turn in turns:
            reply, history, trace = run_agent(history, turn)
        tools = [t["tool"] for t in trace]
        failures = check(case, reply, tools)
        ok = not failures
        passed += ok
        secs = time.time() - start
        print(f"{'PASS' if ok else 'FAIL'}  {case['id']:<26} tools={tools}  {secs:.1f}s")
        if failures:
            print("      " + "; ".join(failures))
            print("      reply: " + reply.replace("\n", " ")[:200])
        rows.append((case["id"], ok, ", ".join(tools) or "none", "; ".join(failures)))

    total = len(CASES)
    print(f"\n{passed}/{total} passed with {MODEL}")

    out = [f"# Eval results\n\n**{passed}/{total} passed** with `{MODEL}`\n",
           "| Case | Result | Tools called | Notes |", "| --- | --- | --- | --- |"]
    for cid, ok, tools, notes in rows:
        out.append(f"| {cid} | {'pass' if ok else 'FAIL'} | {tools} | {notes} |")
    (Path(__file__).parent / "results.md").write_text("\n".join(out) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
