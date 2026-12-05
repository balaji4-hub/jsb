"""Supplier payable register calculations."""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any
import pandas as pd


def payable_summary(payables: pd.DataFrame, as_of: date | None = None) -> dict[str, Any]:
    """Summarize unpaid supplier bills and their aging without counting paid rows."""
    as_of=as_of or date.today()
    if payables is None or payables.empty:
        active=pd.DataFrame(columns=["amount","due_date","status"])
    else:
        active=payables.copy()
        if "status" in active.columns:
            active=active[~active.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"])]
    total=float(active.amount.sum()) if not active.empty else 0.0
    overdue=active[active.due_date<as_of] if not active.empty else active
    due7=active[(active.due_date>=as_of)&(active.due_date<=as_of+timedelta(days=7))] if not active.empty else active
    due30=active[(active.due_date>=as_of)&(active.due_date<=as_of+timedelta(days=30))] if not active.empty else active
    ages={"1-30 days":0.0,"31-60 days":0.0,"61-90 days":0.0,"90+ days":0.0}
    for item in overdue.itertuples():
        days=(as_of-item.due_date).days
        bucket="1-30 days" if days<=30 else "31-60 days" if days<=60 else "61-90 days" if days<=90 else "90+ days"
        ages[bucket]+=float(item.amount)
    return {"open_count":int(len(active)),"open_amount":total,
            "overdue_amount":float(overdue.amount.sum()) if not overdue.empty else 0.0,
            "due_7_days":float(due7.amount.sum()) if not due7.empty else 0.0,
            "due_30_days":float(due30.amount.sum()) if not due30.empty else 0.0,
            "aging":ages}
