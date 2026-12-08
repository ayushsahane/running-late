"""
Measures how often the AI agent writes a query that gets the right answer.

  python scripts/eval_agent.py                    # all questions (needs GEMINI_API_KEY)
  python scripts/eval_agent.py --only worst_adelaide_buses

Runs each question in eval/questions.yaml through the agent's SQL step, runs the
hand-written reference query on the same data, compares the results, and writes
eval/RESULTS.md. Uses the same serving tables as the website (WAREHOUSE in .env).
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from api.agent import MODEL, Agent, AgentError, run_sql  # noqa: E402
from api.store import Store  # noqa: E402


def norm(v):
    if isinstance(v, float):
        return round(v, 1)
    if isinstance(v, str):
        return v.strip().lower()
    return v


def matches(ref_cols, ref_rows, got_cols, got_rows, ordered: bool) -> tuple[bool, str]:
    if len(ref_rows) != len(got_rows):
        return False, f"{len(got_rows)} rows, expected {len(ref_rows)}"
    for i, _ in enumerate(ref_cols):
        want = [norm(r[i]) for r in ref_rows]
        found = False
        for j, _ in enumerate(got_cols):
            have = [norm(r[j]) for r in got_rows]
            if (have == want) if ordered else (sorted(map(str, have)) == sorted(map(str, want))):
                found = True
                break
        if not found:
            return False, f"no column matches reference '{ref_cols[i]}'"
    return True, ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="run one question id")
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between questions (free-tier rate limits)")
    args = ap.parse_args()

    cases = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text())
    if args.only:
        cases = [c for c in cases if c["id"] == args.only]
    store = Store()
    store.refresh()
    agent = Agent(store)

    results = []
    for n, case in enumerate(cases, 1):
        con = store.cursor()
        started = time.monotonic()
        try:
            plan = agent.generate_sql(case["question"], con)
            if case["sql"] is None:
                ok, why = plan.get("sql") is None, "" if plan.get("sql") is None else "answered instead of declining"
            elif not plan.get("sql"):
                ok, why = False, f"declined: {plan.get('reason', '')[:80]}"
            else:
                ref_cols, ref_rows = run_sql(case["sql"].strip(), con)
                ok, why = matches(ref_cols, ref_rows, plan["columns"], plan["rows"], case.get("ordered", False))
        except AgentError as exc:
            plan, ok, why = {}, False, f"error: {exc}"
        finally:
            con.close()
        secs = time.monotonic() - started
        results.append({**case, "ok": ok, "why": why, "agent_sql": plan.get("sql"), "secs": secs})
        print(f"[{n}/{len(cases)}] {'PASS' if ok else 'FAIL'} {case['id']} {why}")
        if n < len(cases):
            time.sleep(args.pause)

    passed = sum(r["ok"] for r in results)
    pct = 100 * passed / len(results) if results else 0
    lines = [
        "# Agent evaluation", "",
        f"**{passed} / {len(results)} correct ({pct:.0f}%)** with `{MODEL}`, "
        f"run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC on {len(results)} questions "
        f"(including {sum(c['sql'] is None for c in results)} the agent should decline).", "",
        "A question passes when the agent's query returns the same values as a hand-written reference query "
        "on the same data. See `eval/questions.yaml`.", "",
        "| Question | Result | Note | Time |", "|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['question']} | {'✅' if r['ok'] else '❌'} | {r['why'] or ''} | {r['secs']:.1f}s |")
    failures = [r for r in results if not r["ok"] and r.get("agent_sql")]
    if failures:
        lines += ["", "## Failed queries", ""]
        for r in failures:
            lines += [f"**{r['id']}**: {r['question']}", "", "```sql", r["agent_sql"], "```", ""]
    out = ROOT / "eval" / "RESULTS.md"
    if not args.only:
        out.write_text("\n".join(lines) + "\n")
        print(f"\n{passed}/{len(results)} correct ({pct:.0f}%). Written to {out.relative_to(ROOT)}")
    else:
        print(f"\n{passed}/{len(results)} correct")


if __name__ == "__main__":
    main()
