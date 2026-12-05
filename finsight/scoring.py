"""Transparent prototype financial-health score for FinSight.

This is a decision-support indicator, not a credit score or lending decision.
Each component uses bounded, documented rules; missing data lowers completeness
and is surfaced instead of being silently inferred.
"""
from __future__ import annotations

from typing import Any

WEIGHTS = {
    "liquidity": 30,
    "receivables": 20,
    "cash_flow": 15,
    "profitability": 15,
    "obligations": 10,
    "data_coverage": 10,
}


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def financial_health_score(
    metrics: dict[str, Any], forecast: Any, risks: list[dict[str, Any]],
    transaction_count: int = 0, invoice_count: int = 0,
) -> dict[str, Any]:
    """Return weighted score, band, component scores, and explainable drags."""
    cash = metrics.get("available_cash")
    reserve = max(0.0, float(metrics.get("minimum_reserve", 0) or 0))
    if cash is None:
        liquidity = 35
    elif cash < 0:
        liquidity = 0
    elif reserve and cash < reserve:
        liquidity = _clamp(25 + 45 * cash / reserve)
    else:
        liquidity = _clamp(70 + min(30, 30 * (cash - reserve) / max(reserve, 1)))
    if forecast is not None and not getattr(forecast, "empty", True):
        future = forecast[forecast["closing_cash"].notna()]
        if not future.empty:
            if (future["closing_cash"] < 0).any():
                liquidity = min(liquidity, 10)
            elif reserve and (future["closing_cash"] < reserve).any():
                liquidity = min(liquidity, 45)

    receivables = max(0.0, float(metrics.get("receivables", 0) or 0))
    overdue = max(0.0, float(metrics.get("overdue_receivables", 0) or 0))
    overdue_share = overdue / receivables if receivables else 0.0
    receivable_score = _clamp(100 - min(100, overdue_share * 125))

    net_flow = float(metrics.get("net_cash_flow", 0) or 0)
    receipts = max(0.0, float(metrics.get("cash_received", 0) or 0))
    cash_flow_score = 65 if receipts == 0 and transaction_count == 0 else _clamp(
        55 + 45 * max(-1.0, min(1.0, net_flow / max(receipts, 1)))
    )

    margin = metrics.get("profit_margin_proxy")
    profitability = 50 if margin is None else _clamp(50 + float(margin) * 125)

    upcoming = max(0.0, float(metrics.get("upcoming_repayments_30d", 0) or 0))
    if cash is None:
        obligation_score = 40 if upcoming else 65
    elif upcoming == 0:
        obligation_score = 85
    else:
        obligation_score = _clamp(100 * max(0.0, float(cash)) / upcoming)

    coverage = 20
    coverage += 40 if cash is not None else 0
    coverage += 20 if transaction_count >= 10 else (10 if transaction_count else 0)
    coverage += 20 if invoice_count >= 3 else (10 if invoice_count else 0)
    components = {
        "liquidity": liquidity,
        "receivables": receivable_score,
        "cash_flow": cash_flow_score,
        "profitability": profitability,
        "obligations": obligation_score,
        "data_coverage": coverage,
    }
    total_weight = sum(WEIGHTS.values())
    score = round(sum(components[key] * WEIGHTS[key] for key in WEIGHTS) / total_weight)
    band = "Healthy" if score >= 80 else "Watch" if score >= 65 else "At Risk" if score >= 45 else "Critical"
    labels = {
        "liquidity": "Cash and forecasted reserve coverage",
        "receivables": "Overdue share of receivables",
        "cash_flow": "Recorded net cash flow",
        "profitability": "Cash-based profit margin proxy",
        "obligations": "Cash coverage of near-term repayments",
        "data_coverage": "Completeness of imported records",
    }
    drags = sorted(
        ({"component": key, "label": labels[key], "score": components[key], "weight_pct": WEIGHTS[key],
          "weighted_drag": round((100 - components[key]) * WEIGHTS[key] / total_weight, 1)}
         for key in components),
        key=lambda item: item["weighted_drag"], reverse=True,
    )
    factors = [item for item in drags if item["weighted_drag"] > 0][:3]
    return {
        "score": score, "band": band, "components": components,
        "weights": WEIGHTS.copy(), "top_factors": factors,
        "label": "Internal prototype indicator; not a validated credit score.",
        "limitations": ["Uses available imported records only.", "Profitability is a cash-based proxy.",
                        "Incomplete records can materially change the result."],
    }
