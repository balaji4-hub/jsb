from datetime import timedelta
from .analytics import forecast

def simulate(txns,cash,today,invoices,repayments,reserve,delay_days=0,expense_pct=0,extra_expense=0,extra_repayment=0,repayment_date=None,extra_revenue=0,compare_date=None,payables=None):
 projection_start=today+timedelta(days=1)
 base=forecast(txns,cash,projection_start,30,invoices,repayments,payables=payables)
 scenario=forecast(txns,cash,projection_start,30,invoices,repayments,expense_pct,delay_days,extra_expense,extra_repayment,repayment_date,extra_revenue,payables=payables)
 def below(frame):
  s=frame[frame.closing_cash.notna()&(frame.closing_cash<reserve)]
  return len(s),None if s.empty else s.iloc[0].date
 def closing_on(frame,day):
  row=frame.loc[frame.date==day,"closing_cash"]
  return None if row.empty or row.isna().all() else float(row.iloc[0])
 bd,bdate=below(base);sd,sdate=below(scenario)
 if compare_date is None:compare_date=projection_start+timedelta(days=29)
 baseline_on=closing_on(base,compare_date);scenario_on=closing_on(scenario,compare_date)
 delta=None if baseline_on is None or scenario_on is None else scenario_on-baseline_on
 return {"baseline":base,"scenario":scenario,"baseline_min":None if base.closing_cash.isna().all() else float(base.closing_cash.min()),"scenario_min":None if scenario.closing_cash.isna().all() else float(scenario.closing_cash.min()),"baseline_days_below":bd,"scenario_days_below":sd,"baseline_shortage_date":bdate,"scenario_shortage_date":sdate,"compare_date":compare_date,"baseline_on_date":baseline_on,"scenario_on_date":scenario_on,"change_on_date":delta}
