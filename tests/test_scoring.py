import pandas as pd
from finsight.scoring import WEIGHTS, financial_health_score


def test_score_weights_sum_to_one_hundred_and_is_bounded():
    result = financial_health_score({"available_cash": 100000, "minimum_reserve": 30000,
                                    "receivables": 10000, "overdue_receivables": 0,
                                    "net_cash_flow": 50000, "cash_received": 60000,
                                    "profit_margin_proxy": .3, "upcoming_repayments_30d": 1000},
                                   pd.DataFrame({"closing_cash": [100000, 95000]}), [], 20, 5)
    assert sum(WEIGHTS.values()) == 100
    assert 0 <= result["score"] <= 100
    assert result["band"] == "Healthy"
    assert len(result["components"]) == 6


def test_projected_cash_shortfall_reduces_liquidity_score_and_explains_drag():
    result = financial_health_score({"available_cash": 50000, "minimum_reserve": 30000,
                                     "receivables": 0, "overdue_receivables": 0,
                                     "net_cash_flow": 0, "cash_received": 0,
                                     "profit_margin_proxy": None, "upcoming_repayments_30d": 0},
                                    pd.DataFrame({"closing_cash": [25000, -5000]}),
                                    [{"severity": "Critical", "category": "Liquidity"}], 2, 0)
    assert result["components"]["liquidity"] == 10
    assert result["band"] in {"At Risk", "Critical"}
    assert result["top_factors"][0]["component"] == "liquidity"


def test_missing_cash_is_explicitly_low_coverage_and_not_a_fabricated_balance():
    result = financial_health_score({"available_cash": None, "minimum_reserve": 30000,
                                     "receivables": 0, "overdue_receivables": 0,
                                     "net_cash_flow": 0, "cash_received": 0,
                                     "profit_margin_proxy": None, "upcoming_repayments_30d": 0},
                                    pd.DataFrame(), [], 0, 0)
    assert result["components"]["data_coverage"] == 20
    assert result["components"]["liquidity"] == 35
    assert "not a validated credit score" in result["label"]
