from datetime import date, timedelta
import pandas as pd
from finsight.analytics import forecast, metrics, risks
from finsight.demo_data import demo_profiles


def test_three_profiles_include_healthy_cash_starved_and_distressed_cases():
    profiles=demo_profiles(date.today())
    assert set(profiles)=={"healthy","cash_starved","distressed"}
    assert profiles["cash_starved"]["transactions"]
    assert "Cash-Starved" in profiles["cash_starved"]["name"]


def test_cash_starved_demo_triggers_reserve_breach_with_delayed_receivable():
    today=date.today();profile=demo_profiles(today)["cash_starved"]
    txns=pd.DataFrame([{"txn_date":x["date"],"signed_amount":x["amount"] if x["direction"]=="inflow" else -x["amount"],"category":x["category"],"reference":x["reference"],"description":x["description"]} for x in profile["transactions"]])
    invoices=pd.DataFrame(profile["invoices"]);repayments=pd.DataFrame(profile["repayments"])
    m=metrics(txns,txns.txn_date.min(),today,profile["opening_cash"],invoices,repayments)
    projection=forecast(txns,m["available_cash"],today+timedelta(days=1),30,invoices,repayments)
    warnings=risks(projection,profile["minimum_reserve"],invoices,repayments,txns)
    assert m["cash_received"]>m["operating_expenses_paid"]
    assert (projection.closing_cash<profile["minimum_reserve"]).any()
    assert any(x["category"]=="Liquidity" for x in warnings)


def test_healthy_demo_has_no_reserve_breach():
    today=date.today();profile=demo_profiles(today)["healthy"]
    txns=pd.DataFrame([{"txn_date":x["date"],"signed_amount":x["amount"] if x["direction"]=="inflow" else -x["amount"],"category":x["category"],"reference":x["reference"],"description":x["description"]} for x in profile["transactions"]])
    invoices=pd.DataFrame(profile["invoices"]);repayments=pd.DataFrame(profile["repayments"])
    m=metrics(txns,txns.txn_date.min(),today,profile["opening_cash"],invoices,repayments)
    projection=forecast(txns,m["available_cash"],today+timedelta(days=1),30,invoices,repayments)
    warnings=risks(projection,profile["minimum_reserve"],invoices,repayments,txns)
    assert not (projection.closing_cash<profile["minimum_reserve"]).any()
    assert not any(x["category"]=="Liquidity" for x in warnings)
