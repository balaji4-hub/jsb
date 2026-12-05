"""Transparent loan affordability calculations for decision support."""
from __future__ import annotations
from typing import Any
import pandas as pd
from datetime import timedelta


def _emi(principal: float, annual_rate_pct: float, months: int) -> float:
    if principal <= 0 or months <= 0:
        return 0.0
    monthly_rate=annual_rate_pct/1200
    if monthly_rate == 0:
        return principal/months
    factor=monthly_rate*(1+monthly_rate)**months/((1+monthly_rate)**months-1)
    return principal*factor


def _principal_for_emi(emi: float, annual_rate_pct: float, months: int) -> float:
    if emi <= 0 or months <= 0:
        return 0.0
    monthly_rate=annual_rate_pct/1200
    if monthly_rate == 0:
        return emi*months
    factor=monthly_rate*(1+monthly_rate)**months/((1+monthly_rate)**months-1)
    return emi/factor


def assess_loan_readiness(
    transactions: pd.DataFrame,
    repayments: pd.DataFrame,
    forecast: pd.DataFrame,
    reserve: float,
    requested_principal: float,
    annual_rate_pct: float = 18.0,
    tenure_months: int = 36,
) -> dict[str, Any]:
    """Estimate EMI capacity from recent operating cash and scheduled obligations.

    The calculation annualizes the observed last 90 days to a monthly average,
    requires target DSCR >= 1.25, and treats the forecast reserve breach as a
    readiness blocker. It is an internal prototype assessment, not underwriting.
    """
    if requested_principal < 0 or annual_rate_pct < 0 or tenure_months < 1:
        raise ValueError("Loan amount/rate must be non-negative and tenure must be positive.")
    if transactions is None or transactions.empty:
        operating_monthly=0.0
        observation_days=0
    else:
        t=transactions.copy()
        end=t.txn_date.max()
        start=end-timedelta(days=89)
        recent=t[(t.txn_date>=start)&(t.txn_date<=end)]
        observation_days=int((end-start).days+1)
        categories=recent.category.astype(str).str.lower() if "category" in recent.columns else pd.Series("",index=recent.index)
        income=float(recent.loc[recent.signed_amount>0,"signed_amount"].sum())
        expenses=float(-recent.loc[(recent.signed_amount<0)&(~categories.str.contains("loan principal|repayment|asset purchase",regex=True)),"signed_amount"].sum())
        operating_monthly=(income-expenses)/max(observation_days/30,1)
    operating_monthly=max(0.0,operating_monthly)

    if repayments is None or repayments.empty:
        existing_monthly=0.0
    else:
        active=repayments[~repayments.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"])] if "status" in repayments.columns else repayments
        existing_monthly=float(active.amount.sum())/3.0
    dscr=None if existing_monthly<=0 else operating_monthly/existing_monthly
    capacity=max(0.0,operating_monthly/1.25-existing_monthly)
    safe_principal=_principal_for_emi(capacity,annual_rate_pct,tenure_months)
    requested_emi=_emi(requested_principal,annual_rate_pct,tenure_months)

    forecast_min=None
    below_days=0
    first_breach=None
    if forecast is not None and not forecast.empty:
        valid=forecast[forecast.closing_cash.notna()]
        if not valid.empty:
            forecast_min=float(valid.closing_cash.min())
            below=valid[valid.closing_cash<float(reserve)]
            below_days=int(len(below))
            if not below.empty:first_breach=below.iloc[0].date
    liquidity_breach=below_days>0
    dscr_ready=dscr is None or dscr>=1.25
    amount_ready=requested_emi<=capacity+0.01
    if liquidity_breach or not dscr_ready or not amount_ready:
        verdict="Not Ready"
    elif observation_days<60:
        verdict="Conditionally Ready"
    else:
        verdict="Ready"

    post=forecast.copy() if forecast is not None else pd.DataFrame()
    if not post.empty and requested_emi>0:
        post["loan_emi"] = 0.0
        for index,row in post.iterrows():
            day=int((row.date-post.iloc[0].date).days)+1
            if day>0 and day%30==0:
                post.at[index,"loan_emi"]=requested_emi
        post["closing_cash"] = post.closing_cash-post.loan_emi.cumsum()

    actions=[]
    if liquidity_breach:
        actions.append("Address the projected reserve breach before taking on another repayment.")
    if dscr is not None and dscr<1.25:
        actions.append("Improve operating cash generation or reduce existing scheduled debt service; the prototype target DSCR is 1.25.")
    if requested_emi>capacity:
        actions.append(f"Reduce the requested amount or extend the term; estimated EMI capacity is ?{capacity:,.0f} per month.")
    if observation_days<60:
        actions.append("Import at least 60 days of verified transaction history to improve this estimate.")
    if not actions:
        actions.append("Keep receivables current and maintain the minimum cash reserve before applying.")
    return {
        "verdict":verdict,"requested_principal":float(requested_principal),
        "estimated_emi":requested_emi,"safe_monthly_emi":capacity,
        "safe_max_principal":safe_principal,"operating_cash_monthly":operating_monthly,
        "existing_debt_service_monthly":existing_monthly,"dscr":dscr,
        "target_dscr":1.25,"forecast_min_cash":forecast_min,
        "first_reserve_breach":first_breach,"days_below_reserve":below_days,
        "observation_days":observation_days,"actions":actions,
        "post_loan_forecast":post,
        "disclaimer":"Illustrative decision support only. Not a credit approval, offer, or financial advice.",
    }
