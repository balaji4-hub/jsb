from datetime import date, timedelta
import pandas as pd
import pytest
from finsight.loan import assess_loan_readiness


def test_safe_emi_and_principal_are_bounded_by_dscr_capacity():
    today=date.today()
    txns=pd.DataFrame([{"txn_date":today-timedelta(days=day),"signed_amount":value,"category":"sales" if value>0 else "supplier"}
                       for day,value in [(10,100000),(20,90000),(40,110000),(50,-50000),(70,-55000),(80,-45000)]])
    reps=pd.DataFrame([{"amount":15000,"due_date":today+timedelta(days=15),"status":"scheduled"}])
    fc=pd.DataFrame([{"date":today+timedelta(days=1),"closing_cash":160000},{"date":today+timedelta(days=30),"closing_cash":120000}])
    result=assess_loan_readiness(txns,reps,fc,30000,300000,18,36)
    assert result["safe_monthly_emi"]>=0
    assert result["estimated_emi"]>0
    assert result["safe_max_principal"]>=0
    assert result["target_dscr"]==1.25
    assert not result["post_loan_forecast"].empty


def test_reserve_breach_blocks_loan_readiness():
    today=date.today()
    txns=pd.DataFrame([{"txn_date":today-timedelta(days=day),"signed_amount":value,"category":"sales" if value>0 else "supplier"}
                       for day,value in [(10,80000),(20,70000),(40,80000),(50,-30000),(70,-35000),(80,-25000)]])
    reps=pd.DataFrame(columns=["amount","due_date","status"])
    fc=pd.DataFrame([{"date":today+timedelta(days=1),"closing_cash":25000},{"date":today+timedelta(days=8),"closing_cash":-1000}])
    result=assess_loan_readiness(txns,reps,fc,30000,10000,18,36)
    assert result["verdict"]=="Not Ready"
    assert result["days_below_reserve"]==2
    assert result["actions"]


def test_invalid_loan_inputs_return_validation_error():
    with pytest.raises(ValueError):
        assess_loan_readiness(pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),30000,-1000,18,36)
