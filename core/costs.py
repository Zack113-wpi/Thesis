"""Token and cost totals from an llm_calls table."""

from __future__ import annotations

import sqlite3

from core.model_config import ModelsConfig


def cost_report(conn: sqlite3.Connection, models: ModelsConfig, case_id: str | None = None,
                input_id: str | None = None, after_call_id: int | None = None,
                up_to_call_id: int | None = None) -> dict:
    """Totals per agent and model; optionally one case, one input, or a call_id range (after, up to)."""
    where, params = ["1=1"], []
    if after_call_id is not None:
        where.append("call_id > ?")
        params.append(after_call_id)
    if up_to_call_id is not None:
        where.append("call_id <= ?")
        params.append(up_to_call_id)
    if case_id is not None:
        where.append("json_extract(context, '$.case_id') = ?")
        params.append(case_id)
    if input_id is not None:
        where.append("json_extract(context, '$.input_id') = ?")
        params.append(input_id)
    rows = conn.execute(
        f"""SELECT agent, model, COUNT(*) AS calls,
                   SUM(status != 'ok') AS failed,
                   SUM(input_tokens) AS input_tokens, SUM(cached_tokens) AS cached_tokens,
                   SUM(output_tokens) AS output_tokens, SUM(reasoning_tokens) AS reasoning_tokens,
                   SUM(latency_ms) AS latency_ms
            FROM llm_calls WHERE {' AND '.join(where)} GROUP BY agent, model ORDER BY agent, model""",
        params,
    ).fetchall()
    out, total, unpriced = [], 0.0, set()
    for r in rows:
        row = dict(r)
        price = models.price(row["model"])
        if price is None:
            row["cost_usd"] = None
            unpriced.add(row["model"])
        else:
            fresh = row["input_tokens"] - row["cached_tokens"]
            row["cost_usd"] = (fresh * price.input + row["cached_tokens"] * price.cached_input
                               + row["output_tokens"] * price.output) / 1e6
            total += row["cost_usd"]
        out.append(row)
    return {"rows": out, "total_cost_usd": total, "unpriced_models": sorted(unpriced)}


def format_cost_report(report: dict) -> str:
    lines = [f"{'agent':32} {'model':24} {'calls':>5} {'failed':>6} {'in':>8} {'out':>7} {'reason':>7} {'USD':>9}"]
    for r in report["rows"]:
        cost = "n/a" if r["cost_usd"] is None else f"{r['cost_usd']:.4f}"
        lines.append(f"{r['agent']:32} {r['model']:24} {r['calls']:>5} {r['failed']:>6} {r['input_tokens']:>8} "
                     f"{r['output_tokens']:>7} {r['reasoning_tokens']:>7} {cost:>9}")
    lines.append(f"total (estimated, prices unverified): ${report['total_cost_usd']:.4f}")
    if report["unpriced_models"]:
        lines.append(f"no price configured for: {', '.join(report['unpriced_models'])}")
    return "\n".join(lines)
