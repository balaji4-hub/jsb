from datetime import date, timedelta
import pandas as pd
from finsight.payables import payable_summary


def test_payable_summary_totals_due_and_aging_buckets():
    today=date(2026,10,23)
    rows=pd.DataFrame([
        {"amount":1000,"due_date":today-timedelta(days=10),"status":"unpaid"},
        {"amount":2000,"due_date":today-timedelta(days=45),"status":"unpaid"},
        {"amount":3000,"due_date":today+timedelta(days=5),"status":"unpaid"},
        {"amount":9000,"due_date":today-timedelta(days=2),"status":"paid"},
    ])
    summary=payable_summary(rows,today)
    assert summary["open_count"]==3
    assert summary["open_amount"]==6000
    assert summary["overdue_amount"]==3000
    assert summary["due_7_days"]==3000
    assert summary["aging"]["1-30 days"]==1000
    assert summary["aging"]["31-60 days"]==2000


def test_empty_payable_summary_is_zeroed():
    summary=payable_summary(pd.DataFrame(),date.today())
    assert summary["open_count"]==0
    assert summary["open_amount"]==0
    assert not any(summary["aging"].values())
