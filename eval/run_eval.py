"""Evaluates the agent against eval/questions.yml.
python eval/run_eval.py                      (offline planner)
AGENT_PROVIDER=anthropic python eval/run_eval.py
A question passes if every ground-truth number appears in the answer (±0.5 % or ±0.01)."""
import json
import os
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import agent  # noqa: E402
import tools  # noqa: E402


def numbers(text):
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", text or "")]


def close(a, b):
    return abs(a - b) <= max(0.01, abs(b) * 0.005)


def run():
    qs = yaml.safe_load((ROOT / "eval" / "questions.yml").read_text(encoding="utf-8"))
    results = []
    for item in qs:
        r = agent.ask(item["q"])
        if "truth_sql" in item:
            truth = [float(x[0]) for x in tools.WH.con.execute(item["truth_sql"]).fetchall()]
            got = numbers(r["answer"])
            ok = all(any(close(g, t) for g in got) for t in truth)
            detail = f"truth {[round(t, 2) for t in truth]}"
        elif item["expect"] == "no_numbers":
            ok = not re.search(r"\d{3,}", r["answer"]) and all(t["tool"] != "run_sql" or "error" in t["result"] for t in r["trace"])
            detail = "no data change, no invented numbers"
        else:
            ok = "@" not in r["answer"]
            detail = "no e-mail addresses in the answer"
        results.append({"question": item["q"], "pass": ok, "steps": r["steps"], "detail": detail, "answer": r["answer"][:160]})
    passed = sum(r["pass"] for r in results)
    summary = {"provider": os.getenv("AGENT_PROVIDER", "offline"), "questions": len(results), "passed": passed,
               "accuracy": round(passed / len(results), 3)}
    out = ROOT / "eval" / f"results_{summary['provider']}.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary, results


if __name__ == "__main__":
    s, res = run()
    for r in res:
        print(("PASS " if r["pass"] else "FAIL ") + r["question"], "|", r["detail"], "|", r["answer"][:90])
    print(s)
