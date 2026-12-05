from datetime import date, timedelta
import re
import numpy as np
import pandas as pd

def metrics(txns,start,end,opening_cash,invoices=None,repayments=None,assets=0,liabilities=0,outstanding_debt=None):
 source=txns.copy()
 t=source[(source.txn_date>=start)&(source.txn_date<=end)] if not source.empty else source
 balance_t=source[source.txn_date<=end] if not source.empty else source
 inflow=float(t.loc[t.signed_amount>0,"signed_amount"].sum()) if not t.empty else 0.
 gross_out=float(-t.loc[t.signed_amount<0,"signed_amount"].sum()) if not t.empty else 0.
 balance_in=float(balance_t.loc[balance_t.signed_amount>0,"signed_amount"].sum()) if not balance_t.empty else 0.
 balance_out=float(-balance_t.loc[balance_t.signed_amount<0,"signed_amount"].sum()) if not balance_t.empty else 0.
 op_exp=float(-t.loc[(t.signed_amount<0)&(~t.category.astype(str).str.lower().str.contains("loan principal|asset purchase",regex=True)),"signed_amount"].sum()) if not t.empty else 0.
 recv=overdue=upcoming=0.
 if invoices is not None and not invoices.empty:
  unpaid=invoices[invoices.status.str.lower().isin(["unpaid","open","pending","overdue"])]
  recv=float(unpaid.amount.sum());overdue=float(unpaid.loc[unpaid.due_date<date.today(),"amount"].sum())
 if repayments is not None and not repayments.empty:
  active=repayments[~repayments.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"])] if "status" in repayments.columns else repayments
  upcoming=float(active.loc[(active.due_date>=date.today())&(active.due_date<=date.today()+timedelta(days=30)),"amount"].sum())
 return {"available_cash":None if opening_cash is None else float(opening_cash)+balance_in-balance_out,"cash_received":inflow,"cash_outflows":gross_out,"operating_expenses_paid":op_exp,"operating_profit_proxy":inflow-op_exp,"profit_margin_proxy":None if inflow==0 else (inflow-op_exp)/inflow,"total_assets":float(assets),"total_liabilities":float(liabilities),"outstanding_debt":float(liabilities if outstanding_debt is None else outstanding_debt),"receivables":recv,"overdue_receivables":overdue,"upcoming_repayments_30d":upcoming,"net_cash_flow":inflow-gross_out,"cash_complete":opening_cash is not None}

def forecast(txns,start_cash,start_date,days=30,invoices=None,repayments=None,expense_growth_pct=0,delay_days=0,extra_expense=0,extra_repayment=0,repayment_date=None,extra_revenue=0,payables=None):
 """Project closing cash by day; start_cash is the opening balance on start_date."""
 if days<1:raise ValueError("Forecast horizon must include at least one day.")
 dates=[start_date+timedelta(days=i) for i in range(days)]
 ins={d:0. for d in dates};outs={d:0. for d in dates};items={d:[] for d in dates}
 if txns is not None and not txns.empty:
  for r in txns[(txns.txn_date>=start_date)&(txns.txn_date<=dates[-1])].itertuples():
   (ins if r.signed_amount>0 else outs)[r.txn_date]+=abs(float(r.signed_amount));items[r.txn_date].append("recorded transaction")
 if invoices is not None and not invoices.empty:
  for r in invoices.itertuples():
   if str(r.status).lower() in ("paid","received","settled","cancelled"):continue
   amount=float(r.amount)
   reference=getattr(r,"reference","")
   if pd.notna(reference) and str(reference).strip() and txns is not None and not txns.empty:
    ref=str(reference).strip().lower()
    incoming=txns[txns.signed_amount>0]
    if not incoming.empty:
     ref_col=incoming.reference.astype(str).str.strip().str.lower() if "reference" in incoming.columns else pd.Series("",index=incoming.index)
     desc_col=incoming.description.astype(str) if "description" in incoming.columns else pd.Series("",index=incoming.index)
     matches=incoming[(ref_col==ref)|desc_col.str.contains(re.escape(ref),case=False,regex=True,na=False)]
     amount=max(0.,amount-float(matches.signed_amount.sum()))
   if amount<=0:continue
   expected=getattr(r,"expected_date",None)
   if expected is None or pd.isna(expected):expected=r.due_date
   d=max(start_date,expected)+timedelta(days=delay_days)
   if d in ins:ins[d]+=amount;items[d].append("estimated invoice receipt")
 if repayments is not None and not repayments.empty:
  active=repayments[~repayments.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"])] if "status" in repayments.columns else repayments
  for r in active.itertuples():
   if start_date<=r.due_date<=dates[-1]:outs[r.due_date]+=float(r.amount);items[r.due_date].append("scheduled repayment")
 if payables is not None and not payables.empty:
  active=payables[~payables.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"]) ] if "status" in payables.columns else payables
  for r in active.itertuples():
   if start_date<=r.due_date<=dates[-1]:outs[r.due_date]+=float(r.amount);items[r.due_date].append("scheduled supplier bill")
 # Expense stress applies only to operating expense transactions, not debt or asset purchases.
 if expense_growth_pct and txns is not None and not txns.empty:
  categories=txns.category.astype(str).str.lower() if "category" in txns.columns else pd.Series("",index=txns.index)
  operating=txns[(txns.txn_date>=start_date)&(txns.txn_date<=dates[-1])&(txns.signed_amount<0)&(~categories.str.contains("loan|repayment|asset purchase|debt",regex=True))]
  for r in operating.itertuples():
   extra=abs(float(r.signed_amount))*expense_growth_pct/100;outs[r.txn_date]+=extra;items[r.txn_date].append("scenario operating-expense increase")
 if dates and extra_expense:outs[dates[0]]+=extra_expense;items[dates[0]].append("scenario one-time expense")
 if repayment_date in outs and extra_repayment:outs[repayment_date]+=extra_repayment;items[repayment_date].append("scenario repayment")
 if dates and extra_revenue:ins[dates[-1]]+=extra_revenue;items[dates[-1]].append("scenario revenue")
 cash=start_cash;rows=[]
 for d in dates:
  opening=cash;cash=None if cash is None else cash+ins[d]-outs[d]
  rows.append({"date":d,"opening_cash":opening,"inflows":ins[d],"outflows":outs[d],"closing_cash":cash,"items":", ".join(items[d]) or "No dated items"})
 return pd.DataFrame(rows)

def anomalies(txns,invoices=None):
 findings=[]
 if txns is None or txns.empty:return findings
 for i,r in txns[txns.duplicated(["txn_date","signed_amount","description"],keep=False)].iterrows():
  findings.append({"id":f"dup-{i}","severity":"Medium","method":"Exact date, amount, and description match","record":r.description,"records":[str(r.get("id",i))],"observed":float(r.signed_amount),"baseline":"matching transaction exists","explanation":"This transaction matches another record and may be a duplicate.","action":"Compare the original statements before removing either record."})
 expenses=txns.loc[txns.signed_amount<0,"signed_amount"].abs()
 if len(expenses)>=5:
  med=float(expenses.median());mad=float(np.median(np.abs(expenses-med)));threshold=med+max(3*1.4826*mad,med*1.5,1)
  for i,r in txns.loc[(txns.signed_amount<0)&(txns.signed_amount.abs()>threshold)].iterrows():
   findings.append({"id":f"large-{i}","severity":"Low","method":"Median absolute deviation threshold","record":r.description,"records":[str(r.get("id",i))],"observed":float(abs(r.signed_amount)),"baseline":threshold,"explanation":"Expense is unusually large compared with this dataset's pattern; this merits review, not a fraud conclusion.","action":"Confirm the payment and retain its supporting document."})
 now=date.today()
 recent=txns[(txns.txn_date>now-timedelta(days=30))&(txns.txn_date<=now)]
 prior=txns[(txns.txn_date>now-timedelta(days=60))&(txns.txn_date<=now-timedelta(days=30))]
 recent_revenue=float(recent.loc[recent.signed_amount>0,"signed_amount"].sum())
 prior_revenue=float(prior.loc[prior.signed_amount>0,"signed_amount"].sum())
 if prior_revenue>=10000 and prior_revenue-recent_revenue>=10000 and recent_revenue<prior_revenue*.7:
  findings.append({"id":"revenue-drop-30d","severity":"Medium","method":"Trailing 30-day revenue comparison","record":"Incoming transactions","records":recent.get("id",pd.Series(recent.index,index=recent.index)).astype(str).tolist(),"observed":recent_revenue,"baseline":prior_revenue,"explanation":f"Recorded cash receipts fell from ?{prior_revenue:,.0f} in the preceding 30 days to ?{recent_revenue:,.0f} in the latest 30 days.","action":"Check whether delayed customer payments, seasonality, or missing statement data explain the decrease."})
 if len(prior)>=10 and len(recent)>=prior.shape[0]*2 and len(recent)-len(prior)>=5:
  findings.append({"id":"frequency-spike-30d","severity":"Low","method":"Trailing 30-day transaction-count comparison","record":"Transaction activity","records":recent.get("id",pd.Series(recent.index,index=recent.index)).astype(str).tolist(),"observed":int(len(recent)),"baseline":int(len(prior)),"explanation":f"The latest 30 days contain {len(recent)} transactions versus {len(prior)} in the preceding 30-day window.","action":"Review the additional entries and confirm they reflect normal business activity."})
 if invoices is not None and not invoices.empty and "reference" in invoices.columns:
  for invoice in invoices[invoices.status.str.lower().isin(["unpaid","open","pending","overdue"])].itertuples():
   reference=str(invoice.reference).strip().lower()
   if reference:
    matched=txns[(txns.signed_amount>0)&((txns.reference.astype(str).str.lower()==reference)|(txns.description.astype(str).str.lower().str.contains(re.escape(reference),regex=True,na=False)))] if "reference" in txns.columns and "description" in txns.columns else txns.iloc[0:0]
    if not matched.empty:
     findings.append({"id":f"invoice-{invoice.id}","severity":"Medium","method":"Invoice reference matched to incoming transaction","record":str(invoice.reference),"records":matched.get("id",pd.Series(matched.index,index=matched.index)).astype(str).tolist(),"observed":float(invoice.amount),"baseline":"invoice remains unpaid","explanation":"An incoming transaction references an invoice still marked unpaid; reconcile its payment status.","action":"Verify the payment and update the invoice status if it was received."})
 if "category" in txns.columns and "description" in txns.columns:
  cash=txns[(txns.signed_amount<0)&txns.category.astype(str).str.contains("cash withdrawal|atm",case=False,regex=True)&(txns.signed_amount.abs()>20000)]
  for i,r in cash.iterrows():
   findings.append({"id":f"cash-{i}","severity":"Medium","method":"Cash withdrawal review threshold ?20,000","record":r.description,"records":[str(r.get("id",i))],"observed":float(abs(r.signed_amount)),"baseline":20000,"explanation":"A large cash withdrawal merits a record check; it is not evidence of misuse.","action":"Confirm the withdrawal purpose and retain receipts."})
 for finding in findings: finding["review_status"]="Needs review"
 return findings

def risks(fc,reserve,invoices=None,repayments=None,transactions=None,payables=None):
 out=[]
 if fc is not None and not fc.empty:
  below=fc[fc.closing_cash.notna()&(fc.closing_cash<reserve)]
  if not below.empty:
   r=below.iloc[0];out.append({"category":"Liquidity","severity":"Critical" if r.closing_cash<0 else "High","date":r.date,"amount":float(r.closing_cash),"explanation":f"Projected cash first falls to ₹{r.closing_cash:,.0f}, below the configured ₹{reserve:,.0f} reserve.","evidence":str(r.items),"action":"Follow up on due invoices, review discretionary spending, and discuss payment timing with suppliers."})
 if invoices is not None and not invoices.empty:
  late=invoices[invoices.status.str.lower().isin(["unpaid","open","pending","overdue"])&(invoices.due_date<date.today())]
  if not late.empty:out.append({"category":"Delayed receivables","severity":"Medium","date":date.today(),"amount":float(late.amount.sum()),"explanation":f"{len(late)} unpaid invoice(s) totaling ₹{late.amount.sum():,.0f} are past due.","evidence":", ".join(late.reference.astype(str).tolist()),"action":"Follow up with customers and confirm expected payment dates."})
 if invoices is not None and not invoices.empty and "customer" in invoices.columns:
  unpaid=invoices[invoices.status.str.lower().isin(["unpaid","open","pending","overdue"])]
  if not unpaid.empty:
   totals=unpaid.groupby("customer").amount.sum();total=float(totals.sum())
   if total>0 and float(totals.max())/total>=0.65:
    share=float(totals.max())/total;customer=str(totals.idxmax())
    out.append({"category":"Receivables concentration","severity":"Medium","date":date.today(),"amount":float(totals.max()),"explanation":f"{share:.0%} of unpaid receivables are due from one customer ({customer}).","evidence":f"Top balance ?{totals.max():,.0f} of ?{total:,.0f}.","action":"Monitor this customer's payment status and reduce exposure where practical."})
 if payables is not None and not payables.empty:
  active=payables[~payables.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"]) ] if "status" in payables.columns else payables
  overdue=active[active.due_date<date.today()]
  if not overdue.empty:
   out.append({"category":"Overdue supplier bills","severity":"Medium","date":date.today(),"amount":float(overdue.amount.sum()),"explanation":f"{len(overdue)} supplier bill(s) totaling ?{overdue.amount.sum():,.0f} are past due.","evidence":", ".join(overdue.reference.astype(str).tolist()),"action":"Confirm the payment status and agree a payment date with suppliers."})
  for item in active.itertuples():
   if not (date.today()<=item.due_date<=date.today()+timedelta(days=30)):continue
   row=fc.loc[fc.date==item.due_date] if fc is not None and not fc.empty else pd.DataFrame()
   if row.empty or pd.isna(row.iloc[0].closing_cash):continue
   closing=float(row.iloc[0].closing_cash)
   if closing<reserve:
    out.append({"category":"Supplier payment pressure","severity":"Critical" if closing<0 else "High","date":item.due_date,"amount":float(item.amount),"explanation":f"After supplier bill {item.reference or item.supplier} of ?{item.amount:,.0f}, projected closing cash is ?{closing:,.0f}, below the configured reserve.","evidence":str(item.reference or item.supplier),"action":"Check the supplier due date, expected receipts, and options to agree payment timing."})
 if transactions is not None and not transactions.empty:
  now=date.today()
  recent=float(transactions[(transactions.txn_date>now-timedelta(days=30))&(transactions.txn_date<=now)&(transactions.signed_amount<0)].signed_amount.abs().sum())
  prior=float(transactions[(transactions.txn_date>now-timedelta(days=60))&(transactions.txn_date<=now-timedelta(days=30))&(transactions.signed_amount<0)].signed_amount.abs().sum())
  if prior>=10000 and recent>prior*1.2 and recent-prior>=10000:
   out.append({"category":"Rising expenses","severity":"Medium","date":now,"amount":recent-prior,"explanation":f"Operating outflows are up {(recent/prior-1):.0%} in the recent 30 days versus the preceding 30 days.","evidence":f"Recent ?{recent:,.0f}; preceding ?{prior:,.0f}.","action":"Review category-level spending and check whether the increase is recurring or seasonal."})
 if repayments is not None and not repayments.empty and fc is not None and not fc.empty:
  active=repayments[~repayments.status.astype(str).str.lower().isin(["paid","completed","settled","cancelled"])] if "status" in repayments.columns else repayments
  for item in active.itertuples():
   if not (date.today()<=item.due_date<=date.today()+timedelta(days=30)):continue
   row=fc.loc[fc.date==item.due_date]
   if row.empty or pd.isna(row.iloc[0].closing_cash):continue
   closing=float(row.iloc[0].closing_cash)
   if closing<reserve:
    out.append({"category":"Repayment risk","severity":"Critical" if closing<0 else "High","date":item.due_date,"amount":float(item.amount),"explanation":f"After the scheduled {item.label} of ?{item.amount:,.0f}, projected closing cash is ?{closing:,.0f}, below the configured reserve.","evidence":str(item.label),"action":"Review expected receipts and contact the lender early if payment timing may be difficult."})
 return out

def rupees(v):
 if v is None or pd.isna(v):return "Incomplete"
 val = float(v)
 n=str(int(round(abs(val))));last=n[-3:];head=n[:-3]
 while len(head)>2:last=head[-2:]+","+last;head=head[:-2]
 num_str = head+","+last if head else last
 if val < 0:
  return f"🔻 -₹{num_str}"
 return f"₹{num_str}"


