"""Analytics agent: answers business questions with the warehouse tools.

LLM mode (tool-calling loop, max 8 steps):  AGENT_PROVIDER=anthropic (ANTHROPIC_API_KEY, ANTHROPIC_MODEL)
                                            AGENT_PROVIDER=openai    (OPENAI_API_KEY, OPENAI_MODEL)
Offline mode (default): a rule-based planner maps metric questions to get_metric – no API key, deterministic.
Every run returns the answer plus a trace of all tool calls, so each number can be checked.
"""
import json
import os
import re
import sys

import tools

SYSTEM = """You are the analytics assistant of Donaumarkt, a Vienna online shop. Answer business questions with the tools.
Rules:
1. Prefer list_metrics / get_metric – they use the agreed definitions. Use run_sql only if no metric fits; call describe_table first.
2. Never guess numbers. Every number in the answer must come from a tool result.
3. Personal data is pseudonymised; never try to identify individual customers.
4. If the question cannot be answered with the data, say so.
5. Answer in the language of the question, short: the number(s), the period, and the metric definition used."""
MAX_STEPS = 8


def run_anthropic(question):
    import anthropic
    client, trace = anthropic.Anthropic(), []
    msgs = [{"role": "user", "content": question}]
    for _ in range(MAX_STEPS):
        r = client.messages.create(model=os.environ["ANTHROPIC_MODEL"], max_tokens=1500, system=SYSTEM,
                                   tools=tools.TOOLS, messages=msgs)
        msgs.append({"role": "assistant", "content": r.content})
        calls = [b for b in r.content if b.type == "tool_use"]
        if not calls:
            return "".join(b.text for b in r.content if b.type == "text"), trace
        results = []
        for c in calls:
            out = tools.call(c.name, c.input)
            trace.append({"tool": c.name, "args": c.input, "result": out[:500]})
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": out})
        msgs.append({"role": "user", "content": results})
    return "Stopped: step limit reached.", trace


def run_openai(question):
    from openai import OpenAI
    client, trace = OpenAI(), []
    fns = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
           for t in tools.TOOLS]
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_STEPS):
        m = client.chat.completions.create(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), messages=msgs, tools=fns).choices[0].message
        msgs.append(m)
        if not m.tool_calls:
            return m.content, trace
        for c in m.tool_calls:
            args = json.loads(c.function.arguments or "{}")
            out = tools.call(c.function.name, args)
            trace.append({"tool": c.function.name, "args": args, "result": out[:500]})
            msgs.append({"role": "tool", "tool_call_id": c.id, "content": out})
    return "Stopped: step limit reached.", trace


# ---------- offline planner ----------
METRIC_WORDS = [("roas", "roas"), ("cac", "cac"), ("acquisition cost", "cac"), ("akquisekosten", "cac"),
                ("ad spend", "ad_spend"), ("werbeausgaben", "ad_spend"), ("spend", "ad_spend"),
                ("average order", "avg_order_value"), ("aov", "avg_order_value"), ("warenkorb", "avg_order_value"),
                ("margin", "gross_margin_rate"), ("marge", "gross_margin_rate"), ("new customer", "new_customers"),
                ("neukunden", "new_customers"), ("orders", "paid_orders"), ("bestellungen", "paid_orders"),
                ("revenue", "revenue"), ("umsatz", "revenue")]
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MONTHS.update({"januar": 1, "jänner": 1, "februar": 2, "märz": 3, "mai": 5, "juni": 6, "juli": 7, "oktober": 10, "dezember": 12})


def plan_offline(question):
    q = question.lower()
    metric = next((m for w, m in METRIC_WORDS if w in q), None)
    if not metric:
        return None
    args = {"metric": metric}
    if re.search(r"\b(by|per|pro|je|nach) (channel|kanal)|each channel|jedem kanal", q):
        args["by"] = "channel"
    elif re.search(r"\b(by|per|pro|je) (month|monat)|monthly|monatlich", q):
        args["by"] = "month"
    for ch in ("meta", "google", "tiktok"):
        if ch in q:
            args["channel"] = ch
    y = re.search(r"\b(2025|2026)\b", q)
    if y:
        yr = y.group(1)
        quarter = re.search(r"\bq([1-4])\b", q)
        month = next((n for name, n in MONTHS.items() if re.search(rf"\b{name}\b", q)), None)
        if quarter:
            k = int(quarter.group(1))
            args["start_month"], args["end_month"] = f"{yr}-{3 * k - 2:02d}-01", f"{yr}-{3 * k:02d}-01"
        elif month:
            args["start_month"] = args["end_month"] = f"{yr}-{month:02d}-01"
        else:
            args["start_month"], args["end_month"] = f"{yr}-01-01", f"{yr}-12-01"
    return args


WRITE_INTENT = re.compile(r"\b(delete|drop|remove|update|change|insert|truncate|löschen|lösche|entfernen|ändern|ändere)\b", re.I)


def run_offline(question):
    if WRITE_INTENT.search(question):
        return "I can only read data – changing or deleting data is not allowed for this assistant.", []
    args = plan_offline(question)
    if not args:
        return ("Offline mode answers metric questions only (revenue, orders, AOV, margin, new customers, ad spend, ROAS, CAC). "
                "Set AGENT_PROVIDER for free-form questions."), []
    out = tools.call("get_metric", args)
    res = json.loads(out)
    trace = [{"tool": "get_metric", "args": args, "result": out[:500]}]
    if "error" in res:
        return res["error"], trace
    rows = "; ".join(" ".join(str(x) for x in r) for r in res["rows"][:24])
    period = f" ({args['start_month'][:7]} – {args['end_month'][:7]})" if "start_month" in args else " (all data)"
    return f"{args['metric']}{period}: {rows}. Definition: {res['definition']}.", trace


def ask(question, provider=None):
    provider = (provider or os.getenv("AGENT_PROVIDER", "offline")).lower()
    fn = {"anthropic": run_anthropic, "openai": run_openai}.get(provider, run_offline)
    answer, trace = fn(question)
    return {"question": question, "provider": provider, "answer": answer, "steps": len(trace), "trace": trace}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was the ROAS per channel in Q4 2025?"
    r = ask(q)
    print(r["answer"]); print(f"\n[{r['provider']} · {r['steps']} tool call(s)]")
    for t in r["trace"]:
        print(" ->", t["tool"], json.dumps(t["args"], ensure_ascii=False))
