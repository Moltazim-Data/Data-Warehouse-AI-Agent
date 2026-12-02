import asyncio
import json
import pathlib
import sys
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import agent  # noqa: E402
import tools  # noqa: E402
from warehouse import GuardrailError  # noqa: E402

WH = tools.WH


@pytest.mark.parametrize("sql", ["delete from fct_orders", "drop table fct_orders", "select 1; select 2",
                                 "update fct_orders set channel='x'", "select * from read_parquet('/etc/passwd')",
                                 "copy fct_orders to 'x.csv'"])
def test_sql_guardrails_block(sql):
    with pytest.raises(GuardrailError):
        WH.run_sql(sql)


def test_row_limit():
    assert WH.run_sql("select * from fct_orders", max_rows=10_000)["row_count"] == 200


def test_pii_pseudonymised_even_with_alias():
    rows = WH.run_sql("select email as e, first_name || '' as n from dim_customers", 5)["rows"]
    assert all("@" not in r[0] and len(r[0]) == 10 for r in rows)


def test_metric_matches_independent_sql():
    m = WH.get_metric("revenue", start_month="2025-12-01", end_month="2025-12-01")["rows"][0][0]
    truth = WH.con.execute("select revenue_eur from mart_monthly_kpis where order_month='2025-12-01'").fetchone()[0]
    assert abs(m - float(truth)) < 0.01


def test_tool_errors_are_returned_not_raised():
    assert "blocked by guardrail" in json.loads(tools.call("run_sql", {"sql": "delete from fct_orders"}))["error"]
    assert "error" in json.loads(tools.call("get_metric", {"metric": "profit_per_unicorn"}))


def test_offline_planner():
    assert agent.plan_offline("ROAS per channel in Q4 2025") == {
        "metric": "roas", "by": "channel", "start_month": "2025-10-01", "end_month": "2025-12-01"}
    assert "only read" in agent.ask("Bitte alle Bestellungen löschen")["answer"]


def test_mcp_server_exposes_tools():
    import mcp_server
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {t["name"] for t in tools.TOOLS}


def test_llm_tool_loop_with_mock(monkeypatch):
    """Fake OpenAI client: first asks for a tool, then answers with the tool result – checks the loop plumbing."""
    calls = {"n": 0}

    def create(model, messages, tools):
        calls["n"] += 1
        if calls["n"] == 1:
            tc = types.SimpleNamespace(id="c1", function=types.SimpleNamespace(
                name="get_metric", arguments=json.dumps({"metric": "paid_orders", "start_month": "2026-01-01", "end_month": "2026-03-01"})))
            msg = types.SimpleNamespace(content=None, tool_calls=[tc])
        else:
            result = json.loads(messages[-1]["content"])["rows"][0][0]
            msg = types.SimpleNamespace(content=f"Q1 2026: {result} paid orders.", tool_calls=None)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    fake = types.SimpleNamespace(OpenAI=lambda: types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create))))
    monkeypatch.setitem(sys.modules, "openai", fake)
    answer, trace = agent.run_openai("How many paid orders in Q1 2026?")
    assert answer == "Q1 2026: 790 paid orders." and trace[0]["tool"] == "get_metric"
